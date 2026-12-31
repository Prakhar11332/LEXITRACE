import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { CheckCircle2, FileUp, Loader2, Sparkles, XCircle } from "lucide-react";
import { useApp } from "@/context/AppContext";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import type { DocumentAnalysis } from "@/types";

export function UploadPage() {
  const { setAnalysis, steps, setSteps, resetSteps } = useApp();
  const navigate = useNavigate();
  const [file, setFile] = useState<File | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [isRunning, setIsRunning] = useState(false);
  const [percent, setPercent] = useState(0);
  const [error, setError] = useState("");

  const updateStep = (key: string, status: "running" | "done" | "error", message: string) => {
    setSteps((prev) =>
      prev.map((s) => (s.key === key ? { ...s, status, message } : s))
    );
  };

  const formatFetchError = (err: unknown) => {
    const msg = err instanceof Error ? err.message : "Analysis failed.";
    if (msg.toLowerCase().includes("failed to fetch")) {
      return "Cannot reach the LexiTrace backend (127.0.0.1:8000). Make sure uvicorn is running and try again.";
    }
    return msg;
  };

  const markRunningStepsError = (message: string) => {
    setSteps((prev) =>
      prev.map((s) => (s.status === "running" ? { ...s, status: "error", message } : s))
    );
  };

  const runStreamAnalysis = async (targetFile: File) => {
    setError("");
    setIsRunning(true);
    setPercent(5);
    resetSteps();

    const formData = new FormData();
    formData.append("file", targetFile);

    try {
      const response = await fetch("/api/analyze/stream", {
        method: "POST",
        body: formData,
      });

      if (!response.ok || !response.body) {
        const msg = await response.text();
        throw new Error(msg || "Failed to start analysis stream.");
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const chunks = buffer.split("\n\n");
        buffer = chunks.pop() || "";

        for (const chunk of chunks) {
          const eventMatch = chunk.match(/^event:\s*(.+)$/m);
          const dataMatch = chunk.match(/^data:\s*(.+)$/m);
          if (!eventMatch || !dataMatch) continue;
          const ev = eventMatch[1].trim();
          const data = JSON.parse(dataMatch[1]);

          if (ev === "progress") {
            setPercent(data.percent || 0);
            updateStep(data.step, data.status, data.message);
          } else if (ev === "error") {
            throw new Error(data.message || "Pipeline error.");
          } else if (ev === "complete") {
            setAnalysis(data as DocumentAnalysis);
            setPercent(100);
            setTimeout(() => navigate("/overview"), 450);
          }
        }
      }
    } catch (err) {
      const msg = formatFetchError(err);
      markRunningStepsError(msg);
      setError(msg);
    } finally {
      setIsRunning(false);
    }
  };

  const runSample = async (sampleName: string) => {
    setError("");
    setIsRunning(true);
    setPercent(15);
    resetSteps();
    updateStep("m1", "running", `Analyzing sample ${sampleName}...`);
    try {
      const res = await fetch(`/api/analyze/sample/${sampleName}`, { method: "POST" });
      if (!res.ok) throw new Error(await res.text());
      const data: DocumentAnalysis = await res.json();
      setSteps((prev) => prev.map((s) => ({ ...s, status: "done", message: "Completed" })));
      setPercent(100);
      setAnalysis(data);
      setTimeout(() => navigate("/overview"), 350);
    } catch (err) {
      const msg = formatFetchError(err);
      markRunningStepsError(msg);
      setError(msg);
    } finally {
      setIsRunning(false);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragActive(false);
    const dropped = e.dataTransfer.files?.[0];
    if (dropped) {
      setFile(dropped);
      setError("");
    }
  };

  return (
    <div className="space-y-6 animate-in fade-in duration-300">
      <div>
        <h1 className="font-serif text-3xl font-bold">Upload &amp; Analyze</h1>
        <p className="text-sm text-muted-foreground mt-1">
          Upload any PDF (including scanned OCR documents) or DOCX agreement to run all six LexiTrace modules with live progress.
        </p>
      </div>

      <Card>
        <CardContent className="p-6 space-y-5">
          <label
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={handleDrop}
            className={cn(
              "flex flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-12 text-center transition-all cursor-pointer",
              dragActive
                ? "border-gold bg-gold/10"
                : "border-border bg-muted/40 hover:border-gold/70 hover:bg-muted/70"
            )}
          >
            <FileUp className="h-10 w-10 text-gold mb-3" />
            <span className="font-serif text-lg font-semibold">
              {file ? file.name : "Drop your legal contract here, or click to browse"}
            </span>
            <span className="text-xs text-muted-foreground mt-1">
              {file
                ? `${Math.max(1, Math.round(file.size / 1024))} KB • Ready to analyze`
                : "Supports .pdf (digital or scanned) and .docx files"}
            </span>
            <input
              type="file"
              accept=".pdf,.docx"
              className="hidden"
              onChange={(e) => {
                const picked = e.target.files?.[0];
                if (picked) {
                  setFile(picked);
                  setError("");
                }
              }}
            />
          </label>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-semibold text-muted-foreground">Try sample:</span>
              <Button variant="outline" size="sm" disabled={isRunning} onClick={() => runSample("nda.docx")}>
                <Sparkles className="h-3.5 w-3.5 text-gold" /> samples/nda.docx
              </Button>
              <Button variant="outline" size="sm" disabled={isRunning} onClick={() => runSample("nda.pdf")}>
                <Sparkles className="h-3.5 w-3.5 text-gold" /> samples/nda.pdf
              </Button>
            </div>
            <Button
              variant="gold"
              size="lg"
              disabled={!file || isRunning}
              onClick={() => file && runStreamAnalysis(file)}
            >
              {isRunning ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" /> Running Pipeline...
                </>
              ) : (
                "Analyze Document"
              )}
            </Button>
          </div>

          {error && (
            <div className="rounded-lg border border-red-300 bg-red-50 dark:bg-red-950/50 dark:border-red-800 px-4 py-3 text-sm text-red-800 dark:text-red-200 flex items-center gap-2">
              <XCircle className="h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-2">
          <div className="flex items-center justify-between">
            <CardTitle>Live Module Pipeline</CardTitle>
            <span className="text-xs font-bold text-gold">{percent}%</span>
          </div>
          <div className="h-2 w-full rounded-full bg-muted overflow-hidden mt-2">
            <div
              className="h-full bg-gold transition-all duration-500 ease-out"
              style={{ width: `${percent}%` }}
            />
          </div>
        </CardHeader>
        <CardContent className="space-y-2.5 pt-2">
          {steps.map((step) => (
            <div
              key={step.key}
              className={cn(
                "flex items-center justify-between gap-4 rounded-lg border px-4 py-3 transition-all duration-300",
                step.status === "running" && "border-gold bg-gold/10",
                step.status === "done" && "border-emerald-300/80 bg-emerald-50/70 dark:border-emerald-800 dark:bg-emerald-950/30",
                step.status === "error" && "border-red-300 bg-red-50 dark:border-red-800 dark:bg-red-950/30",
                step.status === "idle" && "border-border bg-background/50"
              )}
            >
              <div>
                <div className="text-sm font-semibold">{step.label}</div>
                <div className="text-xs text-muted-foreground">{step.message}</div>
              </div>
              <div className="shrink-0">
                {step.status === "running" && <Loader2 className="h-5 w-5 text-gold animate-spin" />}
                {step.status === "done" && <CheckCircle2 className="h-5 w-5 text-emerald-600 dark:text-emerald-400" />}
                {step.status === "error" && <XCircle className="h-5 w-5 text-red-600" />}
                {step.status === "idle" && <span className="h-2.5 w-2.5 block rounded-full bg-border" />}
              </div>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
