import { useState } from "react";
import { FileDiff, FileUp, Loader2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import type { VersionComparison } from "@/types";

export function ComparePage() {
  const [fileV1, setFileV1] = useState<File | null>(null);
  const [fileV2, setFileV2] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<VersionComparison | null>(null);
  const [filter, setFilter] = useState<"all" | "material" | "added" | "deleted" | "modified">("all");

  const runCompare = async () => {
    if (!fileV1 || !fileV2) return;
    setLoading(true);
    setError("");
    const fd = new FormData();
    fd.append("file_v1", fileV1);
    fd.append("file_v2", fileV2);
    try {
      const res = await fetch("/api/compare", { method: "POST", body: fd });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Comparison failed");
      setResult(data);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Comparison failed");
    } finally {
      setLoading(false);
    }
  };

  const visibleDiffs = (result?.diffs || []).filter((d) => {
    if (filter === "all") return d.status !== "unchanged";
    if (filter === "material") return d.material;
    return d.status === filter;
  });

  return (
    <div className="space-y-6 animate-in fade-in duration-300">
      <div>
        <h1 className="font-serif text-3xl font-bold">Contract Version Compare</h1>
        <p className="text-sm text-muted-foreground mt-1">
          Upload two versions of a contract to detect added, deleted, modified, and material clauses with word-level highlighting.
        </p>
      </div>

      <Card>
        <CardContent className="p-6 space-y-4">
          <div className="grid gap-4 md:grid-cols-2">
            <label className="flex flex-col items-center justify-center rounded-xl border-2 border-dashed border-border bg-muted/40 p-6 cursor-pointer hover:border-gold transition-colors">
              <FileUp className="h-7 w-7 text-gold mb-2" />
              <span className="text-sm font-semibold">{fileV1 ? fileV1.name : "Upload Version 1 (.pdf / .docx)"}</span>
              <input type="file" accept=".pdf,.docx" className="hidden" onChange={(e) => setFileV1(e.target.files?.[0] || null)} />
            </label>
            <label className="flex flex-col items-center justify-center rounded-xl border-2 border-dashed border-border bg-muted/40 p-6 cursor-pointer hover:border-gold transition-colors">
              <FileUp className="h-7 w-7 text-gold mb-2" />
              <span className="text-sm font-semibold">{fileV2 ? fileV2.name : "Upload Version 2 (.pdf / .docx)"}</span>
              <input type="file" accept=".pdf,.docx" className="hidden" onChange={(e) => setFileV2(e.target.files?.[0] || null)} />
            </label>
          </div>
          <div className="flex justify-end">
            <Button variant="gold" disabled={!fileV1 || !fileV2 || loading} onClick={runCompare}>
              {loading ? <><Loader2 className="h-4 w-4 animate-spin" /> Comparing...</> : <><FileDiff className="h-4 w-4" /> Compare Versions</>}
            </Button>
          </div>
          {error && <p className="text-sm text-red-700 dark:text-red-400">{error}</p>}
        </CardContent>
      </Card>

      {result && (
        <>
          <div className="grid gap-3 sm:grid-cols-5">
            {[
              { label: "Material", val: result.material_count, cls: "text-gold" },
              { label: "Added", val: result.added_count, cls: "text-emerald-700 dark:text-emerald-400" },
              { label: "Deleted", val: result.deleted_count, cls: "text-red-700 dark:text-red-400" },
              { label: "Modified", val: result.modified_count, cls: "text-amber-700 dark:text-amber-400" },
              { label: "Unchanged", val: result.unchanged_count, cls: "text-muted-foreground" },
            ].map((s) => (
              <Card key={s.label}>
                <CardContent className="p-4 text-center">
                  <div className="text-xs uppercase tracking-wider text-muted-foreground font-semibold">{s.label}</div>
                  <div className={cn("font-serif text-2xl font-bold mt-1", s.cls)}>{s.val}</div>
                </CardContent>
              </Card>
            ))}
          </div>

          <div className="flex flex-wrap gap-2">
            {(["all", "material", "added", "deleted", "modified"] as const).map((f) => (
              <button
                key={f}
                type="button"
                onClick={() => setFilter(f)}
                className={cn(
                  "rounded-full border px-3.5 py-1 text-xs font-semibold capitalize cursor-pointer",
                  filter === f ? "bg-primary text-primary-foreground border-primary" : "bg-card border-border hover:border-gold"
                )}
              >
                {f === "all" ? "All Changes" : f}
              </button>
            ))}
          </div>

          <div className="space-y-3">
            {visibleDiffs.map((d, i) => (
              <Card key={i}>
                <CardHeader className="pb-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <CardTitle className="text-base">
                      <span className="text-gold mr-2">[{d.clause_id}]</span>
                      {d.heading || "Clause"}
                    </CardTitle>
                    <div className="flex items-center gap-1.5">
                      {d.material && <Badge variant="high">Material</Badge>}
                      <Badge variant={d.status === "added" ? "low" : d.status === "deleted" ? "high" : "medium"}>
                        {d.status}
                      </Badge>
                    </div>
                  </div>
                  <p className="text-xs text-muted-foreground">{d.summary}</p>
                </CardHeader>
                <CardContent>
                  <div className="rounded-lg border border-border bg-muted/40 p-3.5 text-sm leading-relaxed">
                    {d.word_diff.map((tok, ti) => (
                      <span
                        key={ti}
                        className={cn(
                          tok.op === "insert" && "bg-emerald-200/80 text-emerald-950 dark:bg-emerald-900/60 dark:text-emerald-100 rounded px-0.5",
                          tok.op === "delete" && "bg-red-200/80 text-red-950 line-through dark:bg-red-900/60 dark:text-red-100 rounded px-0.5"
                        )}
                      >
                        {tok.text}{" "}
                      </span>
                    ))}
                  </div>
                </CardContent>
              </Card>
            ))}
            {visibleDiffs.length === 0 && (
              <Card className="p-8 text-center text-sm text-muted-foreground">No changes match this filter.</Card>
            )}
          </div>
        </>
      )}
    </div>
  );
}
