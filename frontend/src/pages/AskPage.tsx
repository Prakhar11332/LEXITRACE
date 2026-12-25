import { useState } from "react";
import { Link } from "react-router-dom";
import { AlertCircle, Eye, Loader2, MessageSquareQuote, Upload } from "lucide-react";
import { useApp } from "@/context/AppContext";
import { PromptInput, type AnswerMode, type SearchDepth } from "@/components/ui/ai-chat-input";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import type { QAResponse } from "@/types";

const SUGGESTED = [
  "What are the termination conditions?",
  "What is the governing law?",
  "What are the confidentiality requirements?",
  "What happens if payment is delayed?",
];

interface ChatTurn {
  question: string;
  mode: AnswerMode;
  depth: SearchDepth;
  response?: QAResponse;
  error?: string;
}

export function AskPage() {
  const { analysis, openClause, llmEnabled } = useApp();
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [loading, setLoading] = useState(false);

  if (!analysis) {
    return (
      <Card className="p-10 text-center space-y-4">
        <MessageSquareQuote className="h-10 w-10 text-gold mx-auto" />
        <h2 className="font-serif text-2xl font-bold">Upload a contract to ask questions</h2>
        <p className="text-sm text-muted-foreground max-w-md mx-auto">
          Module 6 runs hybrid BM25 + Sentence-BERT search locally and cites exact quoted clauses or replies &ldquo;Not found&rdquo;.
        </p>
        <Link to="/upload"><Button variant="gold"><Upload className="h-4 w-4" /> Upload Contract</Button></Link>
      </Card>
    );
  }

  const handleAsk = async (question: string, meta: { mode: AnswerMode; depth: SearchDepth }) => {
    setLoading(true);
    setTurns((prev) => [...prev, { question, mode: meta.mode, depth: meta.depth }]);

    try {
      const res = await fetch("/api/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          doc_id: analysis.doc_id,
          question,
          mode: meta.mode,
          depth: meta.depth,
        }),
      });
      const data: QAResponse = await res.json();
      if (!res.ok) throw new Error((data as unknown as { detail?: string }).detail || "Question failed.");
      setTurns((prev) =>
        prev.map((t, idx) => (idx === prev.length - 1 ? { ...t, response: data } : t))
      );
    } catch (e) {
      setTurns((prev) =>
        prev.map((t, idx) =>
          idx === prev.length - 1
            ? { ...t, error: e instanceof Error ? e.message : "Failed to answer question." }
            : t
        )
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex flex-col min-h-[calc(100vh-7rem)] animate-in fade-in duration-300">
      <div className="mb-5">
        <h1 className="font-serif text-3xl font-bold">Ask the Contract</h1>
        <p className="text-sm text-muted-foreground mt-1">
          Hybrid BM25 + Sentence-BERT Q&amp;A over <strong>{analysis.filename}</strong>. Every answer links to verbatim evidence cards.
        </p>
      </div>

      <div className="flex-1 space-y-5 pb-6">
        {turns.length === 0 && (
          <Card className="p-6 space-y-4 bg-card/70">
            <p className="text-sm text-muted-foreground">
              Ask a question below, or try one of these common legal checks:
            </p>
            <div className="flex flex-wrap gap-2">
              {SUGGESTED.map((q) => (
                <button
                  key={q}
                  type="button"
                  onClick={() => handleAsk(q, { mode: "Exact quotes", depth: "Quick" })}
                  className="rounded-full border border-border bg-background px-3.5 py-1.5 text-xs font-medium hover:border-gold hover:bg-gold/10 transition-colors cursor-pointer"
                >
                  {q}
                </button>
              ))}
            </div>
          </Card>
        )}

        {turns.map((turn, idx) => (
          <div key={idx} className="space-y-3">
            {/* User bubble */}
            <div className="flex justify-end">
              <div className="max-w-xl rounded-2xl rounded-br-sm bg-primary text-primary-foreground px-4 py-3 text-sm shadow-sm">
                <p>{turn.question}</p>
                <div className="mt-1.5 text-[10px] opacity-75">
                  {turn.mode} • {turn.depth} search
                </div>
              </div>
            </div>

            {/* Assistant answer bubble */}
            <div className="flex justify-start">
              <div className="w-full max-w-3xl rounded-2xl rounded-bl-sm border border-border bg-card p-5 shadow-sm space-y-3">
                {!turn.response && !turn.error && (
                  <div className="flex items-center gap-2 text-sm text-muted-foreground">
                    <Loader2 className="h-4 w-4 animate-spin text-gold" /> Searching clauses with BM25 + Sentence-BERT...
                  </div>
                )}

                {turn.error && (
                  <div className="flex items-center gap-2 text-sm text-red-700 dark:text-red-400">
                    <AlertCircle className="h-4 w-4" /> {turn.error}
                  </div>
                )}

                {turn.response && (
                  <>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <Badge variant={turn.response.answered ? "low" : "medium"}>
                        {turn.response.answered ? "Evidence Found" : "Not found"}
                      </Badge>
                      <span className="text-xs text-muted-foreground">
                        Confidence: {Math.round(turn.response.confidence * 100)}%
                      </span>
                    </div>

                    <p className="text-sm leading-relaxed text-foreground font-medium">
                      {turn.response.answer}
                    </p>

                    {turn.response.note && (
                      <p className="text-xs text-muted-foreground italic">{turn.response.note}</p>
                    )}

                    {turn.response.evidence.length > 0 && (
                      <div className="space-y-2 pt-2 border-t border-border">
                        <div className="text-[11px] font-bold uppercase tracking-wider text-muted-foreground">
                          Evidence Cards (click to highlight clause)
                        </div>
                        <div className="grid gap-2 sm:grid-cols-2">
                          {turn.response.evidence.map((ev, eIdx) => (
                            <button
                              key={eIdx}
                              type="button"
                              onClick={() => openClause(ev.clause_id)}
                              className="text-left rounded-xl border border-border bg-muted/40 p-3 hover:border-gold hover:bg-gold/10 transition-all cursor-pointer"
                            >
                              <div className="flex items-center justify-between text-xs font-bold text-gold mb-1">
                                <span className="truncate">
                                  [{ev.clause_id}] {ev.heading}
                                </span>
                                <span className="inline-flex items-center gap-1 shrink-0 ml-1">
                                  p.{ev.page} <Eye className="h-3 w-3" />
                                </span>
                              </div>
                              <p className="text-xs text-foreground/85 line-clamp-3 leading-relaxed">
                                &ldquo;{ev.quote}&rdquo;
                              </p>
                              <div className="text-[10px] text-muted-foreground mt-1.5">
                                BM25 #{ev.bm25_rank} • Dense #{ev.dense_rank} ({ev.dense_score.toFixed(2)})
                              </div>
                            </button>
                          ))}
                        </div>
                      </div>
                    )}
                  </>
                )}
              </div>
            </div>
          </div>
        ))}
      </div>

      <div className="sticky bottom-0 bg-gradient-to-t from-background via-background to-transparent pt-4 pb-2">
        <PromptInput
          onSubmit={handleAsk}
          llmEnabled={llmEnabled}
          disabled={loading}
          placeholder="Ask about termination, liability caps, deadlines..."
        />
      </div>
    </div>
  );
}
