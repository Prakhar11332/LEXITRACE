import { Link } from "react-router-dom";
import { Download, AlertTriangle, FileSearch, CalendarClock, Scale, Upload } from "lucide-react";
import {
  Bar,
  BarChart,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useApp } from "@/context/AppContext";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const RISK_COLORS: Record<string, string> = {
  High: "#b91c1c",
  Medium: "#b45309",
  Low: "#15803d",
};

export function OverviewPage() {
  const { analysis } = useApp();

  if (!analysis) {
    return (
      <Card className="p-10 text-center space-y-4">
        <Scale className="h-10 w-10 text-gold mx-auto" />
        <h2 className="font-serif text-2xl font-bold">No document analyzed yet</h2>
        <p className="text-sm text-muted-foreground max-w-md mx-auto">
          Upload a PDF or DOCX contract to generate its executive summary, charts, risk counts, and downloadable PDF report.
        </p>
        <Link to="/upload">
          <Button variant="gold">
            <Upload className="h-4 w-4" /> Go to Upload
          </Button>
        </Link>
      </Card>
    );
  }

  const riskData = [
    { name: "High", value: analysis.risk_counts.High || 0 },
    { name: "Medium", value: analysis.risk_counts.Medium || 0 },
    { name: "Low", value: analysis.risk_counts.Low || 0 },
  ];

  const categoryData = Object.entries(analysis.summary.category_counts || {})
    .map(([name, value]) => ({ name, value }))
    .sort((a, b) => b.value - a.value);

  return (
    <div className="space-y-6 animate-in fade-in duration-300">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-serif text-3xl font-bold">Contract Overview</h1>
          <p className="text-sm text-muted-foreground mt-1">
            {analysis.filename} • {analysis.page_count} page(s) • {analysis.clause_count} clauses
          </p>
        </div>
        <a href={`/api/report/${analysis.doc_id}`} download>
          <Button variant="gold">
            <Download className="h-4 w-4" /> Download PDF Report
          </Button>
        </a>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="border-l-4 border-l-primary">
          <CardContent className="p-5">
            <div className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Total Clauses</div>
            <div className="font-serif text-3xl font-bold mt-1">{analysis.clause_count}</div>
            <div className="text-xs text-muted-foreground mt-1">{analysis.page_count} page(s) scanned</div>
          </CardContent>
        </Card>
        <Card className="border-l-4 border-l-red-700">
          <CardContent className="p-5">
            <div className="flex items-center justify-between text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              High Risk <AlertTriangle className="h-4 w-4 text-red-700 dark:text-red-400" />
            </div>
            <div className="font-serif text-3xl font-bold mt-1 text-red-700 dark:text-red-400">
              {analysis.risk_counts.High}
            </div>
            <div className="text-xs text-muted-foreground mt-1">{analysis.one_sided_count} one-sided flag(s)</div>
          </CardContent>
        </Card>
        <Card className="border-l-4 border-l-amber-600">
          <CardContent className="p-5">
            <div className="flex items-center justify-between text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              Contradictions <FileSearch className="h-4 w-4 text-amber-600 dark:text-amber-400" />
            </div>
            <div className="font-serif text-3xl font-bold mt-1 text-amber-700 dark:text-amber-400">
              {analysis.contradictions.length}
            </div>
            <div className="text-xs text-muted-foreground mt-1">SBERT + DeBERTa-v3 + rules</div>
          </CardContent>
        </Card>
        <Card className="border-l-4 border-l-gold">
          <CardContent className="p-5">
            <div className="flex items-center justify-between text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              Obligations <CalendarClock className="h-4 w-4 text-gold" />
            </div>
            <div className="font-serif text-3xl font-bold mt-1">{analysis.obligations.length}</div>
            <div className="text-xs text-muted-foreground mt-1">Extracted via spaCy parser</div>
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Risk Severity Distribution</CardTitle>
          </CardHeader>
          <CardContent className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={riskData}
                  dataKey="value"
                  nameKey="name"
                  innerRadius={56}
                  outerRadius={88}
                  paddingAngle={3}
                  isAnimationActive
                >
                  {riskData.map((entry) => (
                    <Cell key={entry.name} fill={RISK_COLORS[entry.name]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Clauses by Legal Category</CardTitle>
          </CardHeader>
          <CardContent className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={categoryData} layout="vertical" margin={{ left: 20, right: 16 }}>
                <XAxis type="number" allowDecimals={false} />
                <YAxis type="category" dataKey="name" width={105} tick={{ fontSize: 12 }} />
                <Tooltip />
                <Bar dataKey="value" fill="#a88438" radius={[0, 6, 6, 0]} isAnimationActive />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Executive Summary</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {analysis.summary.highlights.map((item, idx) => (
              <div key={idx} className="flex gap-2.5 text-sm leading-relaxed">
                <span className="text-gold font-bold">&bull;</span>
                <span>{item}</span>
              </div>
            ))}
            <p className="text-xs text-muted-foreground border-t border-border pt-3 mt-3 italic">
              {analysis.summary.disclaimer}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Extracted Key Entities</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            {[
              { label: "Parties", values: analysis.entities.parties },
              { label: "Dates", values: analysis.entities.dates },
              { label: "Monetary Amounts", values: analysis.entities.amounts },
              { label: "Durations", values: analysis.entities.durations },
            ].map(({ label, values }) => (
              <div key={label}>
                <div className="text-xs font-bold uppercase tracking-wider text-muted-foreground mb-1.5">
                  {label}
                </div>
                {values.length > 0 ? (
                  <div className="flex flex-wrap gap-1.5">
                    {values.map((v) => (
                      <Badge key={v} variant="outline">{v}</Badge>
                    ))}
                  </div>
                ) : (
                  <span className="text-xs text-muted-foreground italic">Not stated</span>
                )}
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
