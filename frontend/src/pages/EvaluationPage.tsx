import { useEffect, useState } from "react";
import { BarChart3, CheckCircle2, Loader2 } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function EvaluationPage() {
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    fetch("/api/eval")
      .then(async (r) => {
        if (!r.ok) throw new Error((await r.json()).detail || "No eval results yet.");
        return r.json();
      })
      .then(setData)
      .catch((e) => setError(e.message));
  }, []);

  if (error) {
    return (
      <Card className="p-8 text-center space-y-2">
        <BarChart3 className="h-9 w-9 text-gold mx-auto" />
        <h2 className="font-serif text-xl font-bold">Evaluation results unavailable</h2>
        <p className="text-sm text-muted-foreground">{error}</p>
      </Card>
    );
  }

  if (!data) {
    return (
      <div className="flex items-center justify-center py-20 text-muted-foreground gap-2">
        <Loader2 className="h-5 w-5 animate-spin text-gold" /> Loading benchmark results...
      </div>
    );
  }

  const { m1, m2, m3, m4, m5, m6 } = data.modules;

  const m2ClassChart = Object.entries(m2?.per_class || {}).map(([cls, vals]: [string, any]) => ({
    cls,
    precision: vals.precision,
    recall: vals.recall,
    f1: vals.f1,
  }));

  const m6Chart = [
    { k: "K=1", recall: m6?.overall?.recall_at_1, precision: m6?.overall?.precision_at_1 },
    { k: "K=3", recall: m6?.overall?.recall_at_3, precision: m6?.overall?.precision_at_3 },
    { k: "K=5", recall: m6?.overall?.recall_at_5, precision: m6?.overall?.precision_at_5 },
  ];

  return (
    <div className="space-y-6 animate-in fade-in duration-300">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h1 className="font-serif text-3xl font-bold">Benchmark Evaluation</h1>
          <p className="text-sm text-muted-foreground mt-1">
            Real measured results loaded directly from <code>eval/results/summary.json</code> • Generated {data.generated_at} ({data.runtime_seconds}s)
          </p>
        </div>
        <Badge variant="gold">Zero Invented Numbers</Badge>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <Card>
          <CardHeader><CardTitle className="text-base">M1 · PDF Extraction (CUAD)</CardTitle></CardHeader>
          <CardContent className="space-y-1 text-sm">
            <div className="font-serif text-3xl font-bold text-gold">{(m1.avg_token_recall * 100).toFixed(1)}%</div>
            <p className="text-xs text-muted-foreground">Avg token recall across {m1.docs_evaluated} PDFs vs TXT</p>
            <p className="text-xs">Avg CER proxy: <strong>{m1.avg_char_error_rate}</strong></p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle className="text-base">M2 · Risk Detection (CUAD)</CardTitle></CardHeader>
          <CardContent className="space-y-1 text-sm">
            <div className="font-serif text-3xl font-bold text-gold">{(m2.accuracy * 100).toFixed(1)}%</div>
            <p className="text-xs text-muted-foreground">Accuracy • Macro F1: <strong>{m2.macro_f1}</strong></p>
            <p className="text-xs">Contract overlap: <strong className="text-emerald-700 dark:text-emerald-400">{m2.contract_overlap}</strong> ({m2.test_contracts} test contracts)</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle className="text-base">M3 · Contradiction (ContractNLI)</CardTitle></CardHeader>
          <CardContent className="space-y-1 text-sm">
            <div className="font-serif text-3xl font-bold text-gold">{m3.planted_contradictions.passed}/{m3.planted_contradictions.total}</div>
            <p className="text-xs text-muted-foreground">Planted conflicts caught (zero-shot DeBERTa-v3)</p>
            <p className="text-xs">ContractNLI 3-class acc: <strong>{m3.three_class_accuracy}</strong> • Contra F1: <strong>{m3.contradiction_binary.f1}</strong></p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle className="text-base">M4 · Version Compare (CUAD Pairs)</CardTitle></CardHeader>
          <CardContent className="space-y-1 text-sm">
            <div className="font-serif text-3xl font-bold text-gold">{m4.f1}</div>
            <p className="text-xs text-muted-foreground">F1 across {m4.pairs_evaluated} edited CUAD contracts</p>
            <p className="text-xs">P: <strong>{m4.precision}</strong> • R: <strong>{m4.recall}</strong> • Material R: <strong>{m4.material_change_recall}</strong></p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle className="text-base">M5 · Obligations &amp; Dates</CardTitle></CardHeader>
          <CardContent className="space-y-1 text-sm">
            <div className="font-serif text-3xl font-bold text-gold">{m5.lexdemod.deontic_f1}</div>
            <p className="text-xs text-muted-foreground">LexDeMod deontic F1 (obl/pro F1: <strong>{m5.lexdemod.obligation_prohibition_f1}</strong>)</p>
            <p className="text-xs">CUAD date accuracy: <strong>{(m5.cuad_date_extraction.accuracy * 100).toFixed(1)}%</strong> ({m5.cuad_date_extraction.matched}/{m5.cuad_date_extraction.contracts_evaluated})</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle className="text-base">M6 · Hybrid RAG (LegalBench-RAG)</CardTitle></CardHeader>
          <CardContent className="space-y-1 text-sm">
            <div className="font-serif text-3xl font-bold text-gold">{(m6.overall.recall_at_5 * 100).toFixed(1)}%</div>
            <p className="text-xs text-muted-foreground">Recall@5 over {m6.overall.queries_evaluated} queries</p>
            <p className="text-xs">R@3: <strong>{m6.overall.recall_at_3}</strong> • Unanswerable abstained: <strong>{m6.unanswerable.abstained}/{m6.unanswerable.total}</strong></p>
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>M2 Per-Class Precision, Recall &amp; F1</CardTitle></CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={m2ClassChart}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
                <XAxis dataKey="cls" tick={{ fontSize: 11 }} />
                <YAxis domain={[0, 1]} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Bar dataKey="precision" fill="#10213a" radius={[4, 4, 0, 0]} />
                <Bar dataKey="recall" fill="#a88438" radius={[4, 4, 0, 0]} />
                <Bar dataKey="f1" fill="#15803d" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>M6 LegalBench-RAG Retrieval (R@K &amp; P@K)</CardTitle></CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={m6Chart}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
                <XAxis dataKey="k" />
                <YAxis domain={[0, 1]} />
                <Tooltip />
                <Legend />
                <Bar dataKey="recall" name="Recall@K" fill="#a88438" radius={[4, 4, 0, 0]} />
                <Bar dataKey="precision" name="Precision@K" fill="#10213a" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader><CardTitle>M3 Planted Contradiction Test Cases</CardTitle></CardHeader>
        <CardContent className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
          {m3.planted_contradictions.cases.map((tc: any) => (
            <div key={tc.case} className="rounded-lg border border-border bg-muted/40 p-3 text-xs space-y-1">
              <div className="flex items-center justify-between font-bold">
                <span>{tc.case.replace(/_/g, " ")}</span>
                <CheckCircle2 className="h-4 w-4 text-emerald-600" />
              </div>
              <p className="text-muted-foreground">
                Expected: {tc.expected_contradiction ? "Conflict" : "Clean"} • Got: {tc.detected_contradiction ? "Conflict" : "Clean"}
              </p>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
