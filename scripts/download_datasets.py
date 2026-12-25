"""Download all real LexiTrace datasets into data/ (gitignored).

Datasets:
1. CUAD v1 (JSON, CSV, full_contract_txt, full_contract_pdf) -> data/cuad/
2. ContractNLI (official Stanford NLP zip) -> data/contractnli/
3. LexDeMod (official adobe-research/LexDeMod repo) -> data/lexdemod/
4. LegalBench-RAG (cuad + contractnli parts from official Dropbox) -> data/legalbenchrag/
5. Module 4 version pairs built from real CUAD contracts -> data/version_pairs/

If any download fails, this script prints the manual link and target folder
and NEVER substitutes fabricated data.
"""

from __future__ import annotations

import json
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
import zipfile

from huggingface_hub import HfApi, hf_hub_download, snapshot_download
import requests

DATA_DIR = Path("data")
CUAD_DIR = DATA_DIR / "cuad"
CONTRACTNLI_DIR = DATA_DIR / "contractnli"
LEXDEMOD_DIR = DATA_DIR / "lexdemod"
LEGALBENCHRAG_DIR = DATA_DIR / "legalbenchrag"
VERSION_PAIRS_DIR = DATA_DIR / "version_pairs"

CONTRACTNLI_ZIP_URL = (
    "https://raw.githubusercontent.com/stanfordnlp/contract-nli/"
    "eced6528dd3c1d14d73f9a87df8f7bdbc03126f9/resources/contract-nli.zip"
)
LEXDEMOD_REPO_URL = "https://github.com/adobe-research/LexDeMod.git"
LEGALBENCHRAG_DROPBOX_VIEW_URL = (
    "https://www.dropbox.com/scl/fo/r7xfa5i3hdsbxex1w6amw/"
    "AID389Olvtm-ZLTKAPrw6k4?rlkey=5n8zrbk4c08lbit3iiexofmwg&st=0hu354cq&dl=0"
)
LEGALBENCHRAG_DROPBOX_DL_URL = (
    "https://www.dropbox.com/scl/fo/r7xfa5i3hdsbxex1w6amw/"
    "AID389Olvtm-ZLTKAPrw6k4?rlkey=5n8zrbk4c08lbit3iiexofmwg&st=0hu354cq&dl=1"
)


def _download_file(url: str, dest: Path, timeout: int = 120) -> None:
    """Stream-download a URL to disk."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, stream=True, allow_redirects=True, timeout=timeout) as resp:
        resp.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in resp.iter_content(chunk_size=1024 * 256):
                if chunk:
                    f.write(chunk)


def download_cuad() -> bool:
    """Download CUAD v1 JSON, CSV, full TXT files, and link cached PDFs."""
    print("\n[1/5] Downloading CUAD v1...")
    CUAD_DIR.mkdir(parents=True, exist_ok=True)
    try:
        json_src = hf_hub_download(
            repo_id="theatticusproject/cuad",
            filename="CUAD_v1/CUAD_v1.json",
            repo_type="dataset",
        )
        shutil.copy2(json_src, CUAD_DIR / "CUAD_v1.json")

        csv_src = hf_hub_download(
            repo_id="theatticusproject/cuad",
            filename="CUAD_v1/master_clauses.csv",
            repo_type="dataset",
        )
        shutil.copy2(csv_src, CUAD_DIR / "master_clauses.csv")

        snap_dir = snapshot_download(
            repo_id="theatticusproject/cuad",
            repo_type="dataset",
            allow_patterns=["CUAD_v1/full_contract_txt/**", "CUAD_v1/full_contract_pdf/**"],
        )
        snap_root = Path(snap_dir) / "CUAD_v1"

        for sub in ("full_contract_txt", "full_contract_pdf"):
            target = CUAD_DIR / sub
            source = snap_root / sub
            if target.exists() or target.is_symlink():
                continue
            # Symlink to avoid duplicating hundreds of MB on disk.
            target.symlink_to(source)

        txt_count = len(list((CUAD_DIR / "full_contract_txt").rglob("*.txt")))
        pdf_count = len(
            [
                p
                for p in (CUAD_DIR / "full_contract_pdf").rglob("*")
                if p.suffix.lower() == ".pdf"
            ]
        )
        print(f"  OK: CUAD_v1.json, master_clauses.csv, {txt_count} TXTs, {pdf_count} PDFs")
        return True
    except Exception as exc:
        print(f"  FAILED CUAD: {exc}")
        print(f"  Manual link: https://huggingface.co/datasets/theatticusproject/cuad -> {CUAD_DIR}")
        return False


def download_contractnli() -> bool:
    """Download and unzip Stanford NLP ContractNLI dataset."""
    print("\n[2/5] Downloading ContractNLI...")
    if (CONTRACTNLI_DIR / "train.json").exists() and (CONTRACTNLI_DIR / "test.json").exists():
        print("  OK: Already present in data/contractnli/")
        return True

    CONTRACTNLI_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = CONTRACTNLI_DIR / "contract-nli.zip"
    try:
        _download_file(CONTRACTNLI_ZIP_URL, zip_path, timeout=180)
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(CONTRACTNLI_DIR)
        zip_path.unlink(missing_ok=True)

        # Flatten single nested folder if zip created one.
        for candidate in ("train.json", "dev.json", "test.json"):
            matches = list(CONTRACTNLI_DIR.rglob(candidate))
            if matches and matches[0].parent != CONTRACTNLI_DIR:
                shutil.copy2(matches[0], CONTRACTNLI_DIR / candidate)

        present = [p.name for p in CONTRACTNLI_DIR.glob("*.json")]
        print(f"  OK: ContractNLI extracted -> {present}")
        return True
    except Exception as exc:
        print(f"  FAILED ContractNLI: {exc}")
        print("  Manual link: https://stanfordnlp.github.io/contract-nli/ -> data/contractnli/")
        return False


def download_lexdemod() -> bool:
    """Clone adobe-research/LexDeMod (official host for abhilashasancheti/LexDeMod)."""
    print("\n[3/5] Downloading LexDeMod...")
    if LEXDEMOD_DIR.exists() and any(LEXDEMOD_DIR.iterdir()):
        print("  OK: Already present in data/lexdemod/")
        return True

    try:
        LEXDEMOD_DIR.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["git", "clone", "--depth", "1", LEXDEMOD_REPO_URL, str(LEXDEMOD_DIR)],
            check=True,
            capture_output=True,
            text=True,
        )
        print("  OK: Cloned adobe-research/LexDeMod into data/lexdemod/")
        return True
    except Exception as exc:
        print(f"  FAILED LexDeMod: {exc}")
        print(f"  Manual link: {LEXDEMOD_REPO_URL} -> {LEXDEMOD_DIR}")
        return False


def download_legalbenchrag() -> bool:
    """Download LegalBench-RAG (keeping cuad & contractnli benchmarks and corpus)."""
    print("\n[4/5] Downloading LegalBench-RAG...")
    bench_dir = LEGALBENCHRAG_DIR / "benchmarks"
    if (bench_dir / "cuad.json").exists() and (bench_dir / "contractnli.json").exists():
        print("  OK: Already present in data/legalbenchrag/")
        return True

    LEGALBENCHRAG_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = LEGALBENCHRAG_DIR / "legalbenchrag.zip"
    try:
        _download_file(LEGALBENCHRAG_DROPBOX_DL_URL, zip_path, timeout=300)
        if not zipfile.is_zipfile(zip_path):
            raise RuntimeError(
                "Downloaded file is not a valid zip archive (Dropbox may require browser download)."
            )

        with zipfile.ZipFile(zip_path, "r") as zf:
            members = zf.namelist()
            for member in members:
                lower = member.lower()
                # Keep only cuad and contractnli benchmarks and corpus folders.
                if (
                    "benchmarks/cuad" in lower
                    or "benchmarks/contractnli" in lower
                    or "corpus/cuad" in lower
                    or "corpus/contractnli" in lower
                ):
                    zf.extract(member, LEGALBENCHRAG_DIR)
        zip_path.unlink(missing_ok=True)

        # Normalize extracted folder locations if Dropbox wrapped them in a root directory.
        for sub in ("benchmarks", "corpus"):
            matches = [
                p for p in LEGALBENCHRAG_DIR.rglob(sub) if p.is_dir() and p.parent != LEGALBENCHRAG_DIR
            ]
            if matches and not (LEGALBENCHRAG_DIR / sub).exists():
                shutil.move(str(matches[0]), str(LEGALBENCHRAG_DIR / sub))

        found_benches = sorted(p.name for p in (LEGALBENCHRAG_DIR / "benchmarks").glob("*.json"))
        if not found_benches:
            raise RuntimeError("No cuad/contractnli benchmark JSONs found inside zip.")
        print(f"  OK: LegalBench-RAG extracted -> benchmarks={found_benches}")
        return True
    except Exception as exc:
        zip_path.unlink(missing_ok=True)
        print(f"  FAILED LegalBench-RAG: {exc}")
        print(f"  Manual link: {LEGALBENCHRAG_DROPBOX_VIEW_URL}")
        print("  Extract 'benchmarks/cuad.json', 'benchmarks/contractnli.json', and matching 'corpus/' into data/legalbenchrag/")
        return False


def build_cuad_version_pairs(num_pairs: int = 25, seed: int = 42) -> bool:
    """Create Module 4 evaluation version pairs from real CUAD contracts with exact edit keys."""
    print("\n[5/5] Generating Module 4 version pairs from CUAD contracts...")
    cuad_json = CUAD_DIR / "CUAD_v1.json"
    if not cuad_json.exists():
        print("  SKIPPED: data/cuad/CUAD_v1.json not found.")
        return False

    VERSION_PAIRS_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    contracts = json.loads(cuad_json.read_text(encoding="utf-8"))["data"]

    # Pick contracts with clean length (8k-45k chars) so diffs are realistic and fast.
    candidates = [
        c for c in contracts if 8000 <= len(c["paragraphs"][0]["context"]) <= 45000
    ]
    chosen = rng.sample(candidates, min(num_pairs, len(candidates)))

    added_clause_templates = [
        "\n\n99.1 Limitation of Liability Update. Neither party's aggregate liability shall exceed $250,000 for claims arising under this Agreement.\n",
        "\n\n99.2 Unilateral Termination for Convenience. Company may terminate this Agreement at any time without cause upon 15 days written notice.\n",
        "\n\n99.3 Non-Compete Covenant. Receiving Party shall not compete with Disclosing Party in any related market for three (3) years following termination.\n",
        "\n\n99.4 Data Security Audit. Provider shall submit to an annual independent security audit within 30 days of written request.\n",
    ]

    manifest = []
    for idx, contract in enumerate(chosen, start=1):
        title = contract["title"]
        v1_text = contract["paragraphs"][0]["context"]
        v2_text = v1_text
        edits = []

        # Edit 1: Modify a numeric day count / notice period if present.
        day_match = re.search(r"\b(\d{1,3})\s*(?:\(\d{1,3}\)\s*)?(days?|months?|years?)\b", v2_text, re.IGNORECASE)
        if day_match:
            old_val = day_match.group(0)
            num = int(day_match.group(1))
            new_num = num + 30 if "day" in day_match.group(2).lower() else num + 1
            new_val = re.sub(r"\d+", str(new_num), old_val, count=1)
            s, e = day_match.span()
            v2_text = v2_text[:s] + new_val + v2_text[e:]
            edits.append(
                {
                    "type": "modified",
                    "material": True,
                    "category": "date_or_duration",
                    "old": old_val,
                    "new": new_val,
                }
            )

        # Edit 2: Modify a dollar amount if present.
        money_match = re.search(r"\$\s?\d[\d,]*(?:\.\d{2})?", v2_text)
        if money_match:
            old_amt = money_match.group(0)
            digits = int(re.sub(r"[^\d]", "", old_amt.split(".")[0]))
            new_amt = f"${digits * 2:,}"
            s, e = money_match.span()
            v2_text = v2_text[:s] + new_amt + v2_text[e:]
            edits.append(
                {
                    "type": "modified",
                    "material": True,
                    "category": "amount",
                    "old": old_amt,
                    "new": new_amt,
                }
            )

        # Edit 3: Delete a substantial standalone paragraph if available.
        paragraphs = [p for p in v2_text.split("\n\n") if len(p.strip()) > 120]
        if len(paragraphs) >= 6:
            victim = paragraphs[len(paragraphs) // 2]
            v2_text = v2_text.replace(victim, "", 1)
            edits.append(
                {
                    "type": "deleted",
                    "material": True,
                    "category": "clause_removed",
                    "old": victim.strip()[:240],
                    "new": "",
                }
            )

        # Edit 4: Add a new known clause at the end.
        added_clause = added_clause_templates[(idx - 1) % len(added_clause_templates)]
        v2_text = v2_text.rstrip() + added_clause
        edits.append(
            {
                "type": "added",
                "material": True,
                "category": "clause_added",
                "old": "",
                "new": added_clause.strip()[:240],
            }
        )

        # Edit 5: Minor non-material wording tweak ("hereby agrees" / "effective" -> capitalization/space or typo-safe synonym).
        if "in accordance with" in v2_text:
            v2_text = v2_text.replace("in accordance with", "pursuant to", 1)
            edits.append(
                {
                    "type": "modified",
                    "material": False,
                    "category": "minor_wording",
                    "old": "in accordance with",
                    "new": "pursuant to",
                }
            )

        pair_dir = VERSION_PAIRS_DIR / f"pair_{idx:02d}"
        pair_dir.mkdir(parents=True, exist_ok=True)
        (pair_dir / "v1.txt").write_text(v1_text, encoding="utf-8")
        (pair_dir / "v2.txt").write_text(v2_text, encoding="utf-8")
        manifest.append(
            {
                "pair_id": f"pair_{idx:02d}",
                "source_contract": title,
                "v1_path": str(pair_dir / "v1.txt"),
                "v2_path": str(pair_dir / "v2.txt"),
                "edits": edits,
            }
        )

    (VERSION_PAIRS_DIR / "answer_key.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    print(f"  OK: Created {len(manifest)} version pairs + answer_key.json in data/version_pairs/")
    return True


def main() -> int:
    results = {
        "cuad": download_cuad(),
        "contractnli": download_contractnli(),
        "lexdemod": download_lexdemod(),
        "legalbenchrag": download_legalbenchrag(),
        "version_pairs": build_cuad_version_pairs(),
    }
    print("\n=== Dataset Download Summary ===")
    for name, ok in results.items():
        print(f"  {name:15s}: {'OK' if ok else 'FAILED'}")
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
