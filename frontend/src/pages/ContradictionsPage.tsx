import { Link } from "react-router-dom";
import { CheckCircle2, Eye, FileSearch, Upload } from "lucide-react";
import { useApp } from "@/context/AppContext";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";

export function ContradictionsPage() {
  const { analysis, openClause } = useApp();

  if (!analysis) {
    return (
      <Card className="p-10 text-center space-y-4">
        <FileSearch className="h-10 w-10 text-gold mx-auto" />
        <h2 className="font-serif text-2xl font-bold">Upload a contract to detect contradictions</h2>
        <Link to="/upload"><Button variant="gold"><Upload className="h-4 w-4" /> Upload Contract</Button></Link>
      </Card>
    );
  }

  return (
    <div className="space-y-6 animate-in fade-in duration-300">
      <div>
        <h1 className="font-serif text-3xl font-bold">Cross-Clause Contradictions</h1>
        <p className="text-sm text-muted-foreground mt-1">
          Powered by Sentence-BERT clause pairing, DeBERTa-v3 NLI contradiction scoring, and rules for conflicting dates, durations, caps, and governing law.
        </p>
      </div>

      {analysis.contradictions.length === 0 ? (
        <Card className="p-10 text-center space-y-3">
          <CheckCircle2 className="h-10 w-10 text-emerald-600 mx-auto" />
          <h2 className="font-serif text-xl font-bold">No contradictions detected</h2>
          <p className="text-sm text-muted-foreground">
            All related clause pairs in {analysis.filename} appear internally consistent under current NLI and rule checks.
          </p>
        </Card>
      ) : (
        <div className="space-y-4">
          {analysis.contradictions.map((c, idx) => (
            <Card key={idx} className="overflow-hidden border-l-4 border-l-red-700">
              <CardContent className="p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant={c.severity === "High" ? "high" : "medium"}>
                      {c.severity} Conflict
                    </Badge>
                    <Badge variant="outline">{c.conflict_type.replace(/_/g, " ")}</Badge>
                    <Badge variant="gold">{c.kind.toUpperCase()}</Badge>
                  </div>
                  <div className="text-xs font-semibold text-muted-foreground">
                    NLI: {Math.round(c.contradiction_score * 100)}% • Sim: {c.similarity.toFixed(2)}
                  </div>
                </div>

                <p className="text-sm leading-relaxed">{c.explanation}</p>

                <div className="grid gap-3 md:grid-cols-2">
                  <button
                    type="button"
                    onClick={() => openClause(c.clause_a_id)}
                    className="text-left rounded-lg border border-border bg-muted/50 p-3.5 hover:border-gold transition-colors cursor-pointer"
                  >
                    <div className="flex items-center justify-between text-xs font-bold text-gold mb-1">
                      <span>[{c.clause_a_id}] {c.clause_a_heading}</span>
                      <span className="inline-flex items-center gap-1">p.{c.clause_a_page} <Eye className="h-3 w-3" /></span>
                    </div>
                    <p className="text-xs text-foreground/85 leading-relaxed line-clamp-4">{c.clause_a_text}</p>
                  </button>

                  <button
                    type="button"
                    onClick={() => openClause(c.clause_b_id)}
                    className="text-left rounded-lg border border-border bg-muted/50 p-3.5 hover:border-gold transition-colors cursor-pointer"
                  >
                    <div className="flex items-center justify-between text-xs font-bold text-gold mb-1">
                      <span>[{c.clause_b_id}] {c.clause_b_heading}</span>
                      <span className="inline-flex items-center gap-1">p.{c.clause_b_page} <Eye className="h-3 w-3" /></span>
                    </div>
                    <p className="text-xs text-foreground/85 leading-relaxed line-clamp-4">{c.clause_b_text}</p>
                  </button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
