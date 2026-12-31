import { useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, Eye, Upload } from "lucide-react";
import { useApp } from "@/context/AppContext";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { cn } from "@/lib/utils";

const RISK_FILTERS = ["All", "High", "Medium", "Low", "One-sided"] as const;

export function RisksPage() {
  const { analysis, openClause } = useApp();
  const [riskFilter, setRiskFilter] = useState<(typeof RISK_FILTERS)[number]>("All");
  const [categoryFilter, setCategoryFilter] = useState<string>("All");

  if (!analysis) {
    return (
      <Card className="p-10 text-center space-y-4">
        <AlertTriangle className="h-10 w-10 text-gold mx-auto" />
        <h2 className="font-serif text-2xl font-bold">Upload a contract to inspect risks</h2>
        <Link to="/upload"><Button variant="gold"><Upload className="h-4 w-4" /> Upload Contract</Button></Link>
      </Card>
    );
  }

  const categories = ["All", ...Array.from(new Set(analysis.clauses.map((c) => c.category))).sort()];
  const filtered = analysis.clauses.filter((c) => {
    const riskOk =
      riskFilter === "All"
        ? true
        : riskFilter === "One-sided"
        ? Boolean(c.one_sided)
        : c.risk_level === riskFilter;
    const catOk = categoryFilter === "All" || c.category === categoryFilter;
    return riskOk && catOk;
  });

  return (
    <div className="space-y-6 animate-in fade-in duration-300">
      <div>
        <h1 className="font-serif text-3xl font-bold">Risk Clause Detection</h1>
        <p className="text-sm text-muted-foreground mt-1">
          CUAD-trained ML classifier + explicitly labeled rule-based Indemnity &amp; Confidentiality + one-sidedness flags. Click any card to highlight it in the Document Viewer.
        </p>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2">
          {RISK_FILTERS.map((f) => (
            <button
              key={f}
              type="button"
              onClick={() => setRiskFilter(f)}
              className={cn(
                "rounded-full border px-3.5 py-1.5 text-xs font-semibold transition-all cursor-pointer",
                riskFilter === f
                  ? "bg-primary text-primary-foreground border-primary"
                  : "bg-card border-border hover:border-gold"
              )}
            >
              {f}
            </button>
          ))}
        </div>

        <select
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
          className="rounded-lg border border-border bg-card px-3 py-1.5 text-xs font-semibold outline-none focus:ring-2 focus:ring-gold"
        >
          {categories.map((cat) => (
            <option key={cat} value={cat}>
              Category: {cat}
            </option>
          ))}
        </select>
      </div>

      <div className="space-y-3">
        {filtered.length === 0 ? (
          <Card className="p-8 text-center text-sm text-muted-foreground">
            No clauses match the selected filters.
          </Card>
        ) : (
          filtered.map((clause) => {
            const variant =
              clause.risk_level === "High"
                ? "high"
                : clause.risk_level === "Medium"
                ? "medium"
                : "low";
            return (
              <Card
                key={clause.id}
                onClick={() => openClause(clause.id)}
                className="hover:border-gold hover:shadow-md transition-all cursor-pointer"
              >
                <CardContent className="p-5 space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="font-serif text-base font-semibold">
                      <span className="text-gold mr-2">[{clause.id}]</span>
                      {clause.heading || "Clause"}
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge variant="outline">{clause.category}</Badge>
                      <Badge variant="secondary" className="text-[10px]">
                        {clause.source === "rule" ? "Rule-based" : "ML"}
                      </Badge>
                      {clause.one_sided && <Badge variant="gold">One-sided</Badge>}
                      <Badge variant={variant}>{clause.risk_level} Risk</Badge>
                      <span className="text-xs font-semibold text-muted-foreground ml-1">
                        {clause.source === "rule" ? "Rule match" : `${Math.round(clause.confidence * 100)}%`} • p.{clause.page}
                      </span>
                    </div>
                  </div>
                  <p className="text-sm text-foreground/90 leading-relaxed">{clause.explanation}</p>
                  <div className="flex items-center justify-between text-xs text-muted-foreground pt-1">
                    <span className="truncate max-w-2xl">{clause.text}</span>
                    <span className="inline-flex items-center gap-1 text-gold font-semibold shrink-0 ml-3">
                      <Eye className="h-3.5 w-3.5" /> View in doc
                    </span>
                  </div>
                </CardContent>
              </Card>
            );
          })
        )}
      </div>
    </div>
  );
}
