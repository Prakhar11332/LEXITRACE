import { useEffect, useRef } from "react";
import { FileText, X } from "lucide-react";
import { useApp } from "@/context/AppContext";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

export function ClauseViewer() {
  const { analysis, highlightedClauseId, closeClause, openClause } = useApp();
  const activeRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (highlightedClauseId && activeRef.current) {
      activeRef.current.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, [highlightedClauseId]);

  if (!highlightedClauseId || !analysis) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-black/45 backdrop-blur-[2px] animate-in fade-in duration-200"
      onClick={closeClause}
    >
      <aside
        onClick={(e) => e.stopPropagation()}
        className="flex h-full w-full max-w-xl flex-col border-l border-border bg-card shadow-2xl animate-in slide-in-from-right duration-300"
      >
        <div className="flex items-center justify-between border-b border-border px-5 py-4 bg-muted/50">
          <div className="flex items-center gap-2.5 min-w-0">
            <FileText className="h-5 w-5 text-gold shrink-0" />
            <div className="min-w-0">
              <h2 className="font-serif text-lg font-semibold truncate">{analysis.filename}</h2>
              <p className="text-xs text-muted-foreground">
                Document Viewer • Highlighting clause [{highlightedClauseId}]
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={closeClause}
            className="rounded-lg p-1.5 text-muted-foreground hover:bg-accent hover:text-foreground cursor-pointer"
            aria-label="Close document viewer"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-3">
          {analysis.clauses.map((clause) => {
            const isTarget = clause.id === highlightedClauseId;
            const riskVariant =
              clause.risk_level === "High"
                ? "high"
                : clause.risk_level === "Medium"
                ? "medium"
                : "low";

            return (
              <div
                key={clause.id}
                ref={isTarget ? activeRef : undefined}
                onClick={() => openClause(clause.id)}
                className={cn(
                  "rounded-xl border p-4 transition-all duration-300 cursor-pointer",
                  isTarget
                    ? "border-gold bg-gold/10 ring-2 ring-gold/40 shadow-md"
                    : "border-border bg-background/60 hover:bg-muted/60"
                )}
              >
                <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                  <div className="text-xs font-bold tracking-wide text-gold">
                    [{clause.id}] {clause.heading && <span className="text-foreground ml-1">{clause.heading}</span>}
                  </div>
                  <div className="flex items-center gap-1.5">
                    <Badge variant="outline" className="text-[10px]">
                      p.{clause.page}
                    </Badge>
                    <Badge variant={riskVariant} className="text-[10px]">
                      {clause.risk_level}
                    </Badge>
                  </div>
                </div>
                <p className="text-sm leading-relaxed whitespace-pre-wrap text-foreground/90">
                  {clause.text}
                </p>
                {isTarget && (
                  <p className="mt-2.5 border-t border-gold/30 pt-2 text-xs text-muted-foreground">
                    {clause.explanation}
                  </p>
                )}
              </div>
            );
          })}
        </div>
      </aside>
    </div>
  );
}
