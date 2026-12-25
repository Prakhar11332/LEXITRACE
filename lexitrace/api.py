"""FastAPI backend serving the LexiTrace React SPA and all 6 NLP modules.

Endpoints:
- POST /api/analyze/stream : SSE live progress for M1 -> M2 -> M3 -> M5 -> Summary (+ M6 index)
- POST /api/analyze        : Standard JSON analysis (also aliased at /analyze)
- GET  /api/document/{id}  : Retrieve cached analysis result
- POST /api/compare        : Compare two contract versions (Module 4)
- POST /api/ask            : Evidence-linked hybrid QA (Module 6)
- GET  /api/report/{id}    : Downloadable PDF report
- GET  /api/eval           : Real benchmark results from eval/results/summary.json
- GET  /api/health         : Server status & whether optional LLM key is set
"""

from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
import shutil
import tempfile
import uuid

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from lexitrace.module1.pipeline import process_document
from lexitrace.module2.analyze import analyze_clauses
from lexitrace.module3.contradict import detect_contradictions
from lexitrace.module4.compare import compare_documents
from lexitrace.module5.obligations import extract_entities, extract_obligations
from lexitrace.module6.qa import HybridRetriever, answer_question, has_llm_api_key
from lexitrace.report import build_contract_summary, generate_pdf_report

REPO_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIST = REPO_ROOT / "frontend" / "dist"
LEGACY_INDEX = REPO_ROOT / "static" / "index.html"
EVAL_SUMMARY_PATH = REPO_ROOT / "eval" / "results" / "summary.json"
SAMPLES_DIR = REPO_ROOT / "samples"
ALLOWED_EXTENSIONS = {".pdf", ".docx"}

app = FastAPI(title="LexiTrace", description="Unified Legal Document NLP Platform")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory session store for analyzed documents and their M6 retrieval indexes.
_SESSIONS: dict[str, dict] = {}


class AskRequest(BaseModel):
    doc_id: str
    question: str
    mode: str = "Exact quotes"
    depth: str = "Quick"


def _save_upload_temp(upload: UploadFile) -> tuple[str, Path]:
    """Validate extension and save an uploaded file to a temporary path."""
    filename = upload.filename or "document.pdf"
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file type. Please upload a .pdf or .docx file.",
        )
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        shutil.copyfileobj(upload.file, tmp)
        tmp_path = Path(tmp.name)
    upload.file.close()
    return filename, tmp_path


def _run_full_pipeline_sync(tmp_path: Path, filename: str) -> dict:
    """Execute M1 -> M2 -> M3 -> M5 -> M6 index -> Summary synchronously."""
    clauses = process_document(tmp_path)
    risks = [asdict(r) for r in analyze_clauses(clauses)]
    contradictions = [c.to_dict() for c in detect_contradictions(clauses, use_nli=True)]
    obligations = [o.to_dict() for o in extract_obligations(clauses)]
    entities = extract_entities(clauses).to_dict()
    page_count = max((c.page for c in clauses), default=0)
    summary = build_contract_summary(
        filename=filename,
        page_count=page_count,
        risks=risks,
        contradictions=contradictions,
        obligations=obligations,
        entities=entities,
    )

    doc_id = uuid.uuid4().hex[:12]
    retriever = HybridRetriever(clauses) if clauses else None

    result = {
        "doc_id": doc_id,
        "filename": filename,
        "page_count": page_count,
        "clause_count": len(risks),
        "risk_counts": summary["risk_counts"],
        "one_sided_count": summary["one_sided_count"],
        "clauses": risks,
        "contradictions": contradictions,
        "obligations": obligations,
        "entities": entities,
        "summary": summary,
        "llm_enabled": has_llm_api_key(),
    }
    _SESSIONS[doc_id] = {
        "result": result,
        "clauses": clauses,
        "retriever": retriever,
    }
    return result


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "llm_enabled": has_llm_api_key(),
        "eval_ready": EVAL_SUMMARY_PATH.exists(),
    }


@app.get("/api/eval")
def get_eval_results() -> dict:
    """Return actual benchmark results saved by eval/run_all.py."""
    if not EVAL_SUMMARY_PATH.exists():
        raise HTTPException(
            status_code=404,
            detail="Evaluation results not found. Run 'python eval/run_all.py' first.",
        )
    return json.loads(EVAL_SUMMARY_PATH.read_text(encoding="utf-8"))


@app.get("/api/samples")
def list_samples() -> dict:
    files = sorted(
        p.name for p in SAMPLES_DIR.glob("*") if p.suffix.lower() in ALLOWED_EXTENSIONS
    )
    return {"samples": files}


@app.post("/api/analyze/stream")
def analyze_stream(file: UploadFile = File(...)) -> StreamingResponse:
    """Stream live SSE progress updates for each NLP module as the document runs."""
    filename, tmp_path = _save_upload_temp(file)

    def event_generator():
        try:
            yield _sse(
                "progress",
                {"step": "m1", "status": "running", "percent": 10, "message": f"Extracting and segmenting {filename}..."},
            )
            clauses = process_document(tmp_path)
            page_count = max((c.page for c in clauses), default=0)
            yield _sse(
                "progress",
                {"step": "m1", "status": "done", "percent": 25, "message": f"{len(clauses)} clauses across {page_count} page(s)."},
            )

            yield _sse(
                "progress",
                {"step": "m2", "status": "running", "percent": 35, "message": "Classifying risk clauses, Indemnity, Confidentiality & one-sidedness..."},
            )
            risks = [asdict(r) for r in analyze_clauses(clauses)]
            high_c = sum(1 for r in risks if r["risk_level"] == "High")
            yield _sse(
                "progress",
                {"step": "m2", "status": "done", "percent": 50, "message": f"Risk scan complete ({high_c} High risk)."},
            )

            yield _sse(
                "progress",
                {"step": "m3", "status": "running", "percent": 60, "message": "Pairing clauses with Sentence-BERT & checking contradictions with DeBERTa-v3..."},
            )
            contradictions = [c.to_dict() for c in detect_contradictions(clauses, use_nli=True)]
            yield _sse(
                "progress",
                {"step": "m3", "status": "done", "percent": 78, "message": f"{len(contradictions)} potential contradiction(s) found."},
            )

            yield _sse(
                "progress",
                {"step": "m5", "status": "running", "percent": 82, "message": "Extracting obligations, deadlines & entities with spaCy parser + NER..."},
            )
            obligations = [o.to_dict() for o in extract_obligations(clauses)]
            entities = extract_entities(clauses).to_dict()
            yield _sse(
                "progress",
                {"step": "m5", "status": "done", "percent": 92, "message": f"{len(obligations)} obligation(s) extracted."},
            )

            yield _sse(
                "progress",
                {"step": "m6", "status": "running", "percent": 95, "message": "Building hybrid BM25 + Sentence-BERT Q&A index..."},
            )
            doc_id = uuid.uuid4().hex[:12]
            retriever = HybridRetriever(clauses) if clauses else None
            summary = build_contract_summary(
                filename=filename,
                page_count=page_count,
                risks=risks,
                contradictions=contradictions,
                obligations=obligations,
                entities=entities,
            )
            result = {
                "doc_id": doc_id,
                "filename": filename,
                "page_count": page_count,
                "clause_count": len(risks),
                "risk_counts": summary["risk_counts"],
                "one_sided_count": summary["one_sided_count"],
                "clauses": risks,
                "contradictions": contradictions,
                "obligations": obligations,
                "entities": entities,
                "summary": summary,
                "llm_enabled": has_llm_api_key(),
            }
            _SESSIONS[doc_id] = {
                "result": result,
                "clauses": clauses,
                "retriever": retriever,
            }
            yield _sse(
                "progress",
                {"step": "m6", "status": "done", "percent": 100, "message": "Ready for evidence-linked Q&A."},
            )
            yield _sse("complete", result)
        except Exception as exc:
            yield _sse("error", {"message": f"Processing failed: {exc}"})
        finally:
            tmp_path.unlink(missing_ok=True)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/analyze/sample/{sample_name}")
def analyze_sample(sample_name: str) -> dict:
    """Run full pipeline on a built-in file inside samples/ for instant demos."""
    target = (SAMPLES_DIR / sample_name).resolve()
    if not target.exists() or target.parent != SAMPLES_DIR.resolve():
        raise HTTPException(status_code=404, detail="Sample file not found.")
    return _run_full_pipeline_sync(target, target.name)


@app.post("/api/analyze")
@app.post("/analyze")
def analyze_document(file: UploadFile = File(...)) -> dict:
    """Accept an uploaded PDF or DOCX, run the full pipeline, and return JSON."""
    filename, tmp_path = _save_upload_temp(file)
    try:
        return _run_full_pipeline_sync(tmp_path, filename)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Processing failed: {exc}") from exc
    finally:
        tmp_path.unlink(missing_ok=True)


@app.get("/api/document/{doc_id}")
def get_document(doc_id: str) -> dict:
    session = _SESSIONS.get(doc_id)
    if not session:
        raise HTTPException(status_code=404, detail="Document session not found.")
    return session["result"]


@app.post("/api/compare")
def compare_versions(
    file_v1: UploadFile = File(...),
    file_v2: UploadFile = File(...),
) -> dict:
    """Compare two uploaded PDF or DOCX versions (Module 4)."""
    name1, path1 = _save_upload_temp(file_v1)
    name2, path2 = _save_upload_temp(file_v2)
    try:
        comp = compare_documents(path1, path2)
        comp.v1_name = name1
        comp.v2_name = name2
        return comp.to_dict()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Comparison failed: {exc}") from exc
    finally:
        path1.unlink(missing_ok=True)
        path2.unlink(missing_ok=True)


@app.post("/api/ask")
def ask_document(payload: AskRequest) -> dict:
    """Answer a question over an analyzed contract using Module 6 hybrid RAG."""
    session = _SESSIONS.get(payload.doc_id)
    if not session:
        raise HTTPException(status_code=404, detail="Document session not found. Upload a contract first.")
    res = answer_question(
        question=payload.question,
        clauses=session["clauses"],
        mode=payload.mode,
        depth=payload.depth,
        retriever=session["retriever"],
    )
    return res.to_dict()


@app.get("/api/report/{doc_id}")
def download_report(doc_id: str) -> Response:
    """Generate and download a PDF executive summary report for an analyzed contract."""
    session = _SESSIONS.get(doc_id)
    if not session:
        raise HTTPException(status_code=404, detail="Document session not found.")
    pdf_bytes = generate_pdf_report(session["result"])
    safe_name = Path(session["result"]["filename"]).stem.replace(" ", "_")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="LexiTrace_{safe_name}_report.pdf"'},
    )


# Serve built React assets if frontend/dist exists.
if (FRONTEND_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")


@app.get("/{full_path:path}")
def serve_spa(full_path: str):
    """Serve static frontend files or SPA index.html for all non-API routes."""
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API endpoint not found.")

    if FRONTEND_DIST.exists():
        candidate = (FRONTEND_DIST / full_path).resolve()
        if full_path and candidate.is_file() and FRONTEND_DIST.resolve() in candidate.parents:
            return FileResponse(candidate)
        index_file = FRONTEND_DIST / "index.html"
        if index_file.exists():
            return FileResponse(index_file)

    if LEGACY_INDEX.exists():
        return FileResponse(LEGACY_INDEX)
    raise HTTPException(status_code=404, detail="Frontend build not found.")
