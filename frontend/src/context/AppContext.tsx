import React, { createContext, useContext, useEffect, useState } from "react";
import type { DocumentAnalysis, PipelineStep } from "@/types";

interface AppContextValue {
  analysis: DocumentAnalysis | null;
  setAnalysis: (data: DocumentAnalysis | null) => void;
  highlightedClauseId: string | null;
  openClause: (clauseId: string) => void;
  closeClause: () => void;
  theme: "light" | "dark";
  toggleTheme: () => void;
  llmEnabled: boolean;
  steps: PipelineStep[];
  setSteps: React.Dispatch<React.SetStateAction<PipelineStep[]>>;
  resetSteps: () => void;
}

export const INITIAL_STEPS: PipelineStep[] = [
  { key: "m1", label: "Module 1 · Processing", status: "idle", message: "PDF/DOCX extraction, OCR, segmentation & cleaning" },
  { key: "m2", label: "Module 2 · Risk Detection", status: "idle", message: "CUAD ML classifier + rule Indemnity/Confidentiality" },
  { key: "m3", label: "Module 3 · Contradictions", status: "idle", message: "Sentence-BERT + DeBERTa-v3 NLI + rule checks" },
  { key: "m5", label: "Module 5 · Obligations", status: "idle", message: "Who, what, deadline & consequence (spaCy parser/NER)" },
  { key: "m6", label: "Module 6 · Q&A Index", status: "idle", message: "Hybrid BM25 + Sentence-BERT retrieval index" },
];

const AppContext = createContext<AppContextValue | undefined>(undefined);

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [analysis, setAnalysis] = useState<DocumentAnalysis | null>(null);
  const [highlightedClauseId, setHighlightedClauseId] = useState<string | null>(null);
  const [llmEnabled, setLlmEnabled] = useState(false);
  const [steps, setSteps] = useState<PipelineStep[]>(INITIAL_STEPS);
  const [theme, setTheme] = useState<"light" | "dark">(() => {
    const saved = typeof window !== "undefined" ? localStorage.getItem("lexitrace-theme") : null;
    return saved === "dark" ? "dark" : "light";
  });

  useEffect(() => {
    const root = document.documentElement;
    if (theme === "dark") root.classList.add("dark");
    else root.classList.remove("dark");
    localStorage.setItem("lexitrace-theme", theme);
  }, [theme]);

  useEffect(() => {
    fetch("/api/health")
      .then((r) => r.json())
      .then((d) => setLlmEnabled(Boolean(d.llm_enabled)))
      .catch(() => {});
  }, []);

  const toggleTheme = () => setTheme((prev) => (prev === "dark" ? "light" : "dark"));
  const openClause = (clauseId: string) => setHighlightedClauseId(clauseId);
  const closeClause = () => setHighlightedClauseId(null);
  const resetSteps = () => setSteps(INITIAL_STEPS.map((s) => ({ ...s })));

  return (
    <AppContext.Provider
      value={{
        analysis,
        setAnalysis,
        highlightedClauseId,
        openClause,
        closeClause,
        theme,
        toggleTheme,
        llmEnabled,
        steps,
        setSteps,
        resetSteps,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be used inside AppProvider");
  return ctx;
}
