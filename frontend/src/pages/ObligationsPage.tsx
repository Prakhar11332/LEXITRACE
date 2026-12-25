import { useState } from "react";
import { Link } from "react-router-dom";
import { CalendarClock, Eye, Upload } from "lucide-react";
import { useApp } from "@/context/AppContext";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";

export function ObligationsPage() {
  const { analysis, openClause } = useApp();
  const [query, setQuery] = useState("");
  const [modality, setModality] = useState<string>("all");

  if (!analysis) {
    return (
      <Card className="p-10 text-center space-y-4">
        <CalendarClock className="h-10 w-10 text-gold mx-auto" />
        <h2 className="font-serif text-2xl font-bold">Upload a contract to extract obligations</h2>
        <Link to="/upload"><Button variant="gold"><Upload className="h-4 w-4" /> Upload Contract</Button></Link>
      </Card>
    );
  }

  const rows = analysis.obligations.filter((o) => {
    const modOk = modality === "all" || o.modality === modality;
    const q = query.trim().toLowerCase();
    const qOk =
      !q ||
      `${o.who} ${o.what} ${o.deadline} ${o.consequence} ${o.clause_id}`.toLowerCase().includes(q);
    return modOk && qOk;
  });

  return (
    <div className="space-y-6 animate-in fade-in duration-300">
      <div>
        <h1 className="font-serif text-3xl font-bold">Obligations &amp; Deadlines</h1>
        <p className="text-sm text-muted-foreground mt-1">
          Extracted using spaCy dependency parsing and NER. Missing fields are explicitly marked <strong>"Not stated"</strong> instead of guessed.
        </p>
      </div>

      <div className="flex flex-wrap gap-3">
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search party, action, deadline, consequence..."
          className="flex-1 min-w-[220px] rounded-lg border border-border bg-card px-3.5 py-2 text-sm outline-none focus:ring-2 focus:ring-gold"
        />
        <select
          value={modality}
          onChange={(e) => setModality(e.target.value)}
          className="rounded-lg border border-border bg-card px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-gold"
        >
          <option value="all">All modalities</option>
          <option value="obligation">Obligation (shall / must)</option>
          <option value="prohibition">Prohibition (shall not)</option>
          <option value="entitlement">Entitlement (may)</option>
        </select>
      </div>

      <Card className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-muted/70 border-b border-border text-xs uppercase tracking-wider text-muted-foreground">
              <tr>
                <th className="px-4 py-3">Clause</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Who</th>
                <th className="px-4 py-3">What</th>
                <th className="px-4 py-3">Deadline</th>
                <th className="px-4 py-3">Consequence</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {rows.map((ob, idx) => (
                <tr
                  key={idx}
                  onClick={() => openClause(ob.clause_id)}
                  className="hover:bg-gold/10 transition-colors cursor-pointer"
                >
                  <td className="px-4 py-3 whitespace-nowrap font-semibold text-gold">
                    [{ob.clause_id}] <span className="text-muted-foreground text-xs">p.{ob.page}</span>
                    <Eye className="inline h-3 w-3 ml-1" />
                  </td>
                  <td className="px-4 py-3 whitespace-nowrap">
                    <Badge
                      variant={
                        ob.modality === "prohibition"
                          ? "high"
                          : ob.modality === "obligation"
                          ? "medium"
                          : "low"
                      }
                    >
                      {ob.modality}
                    </Badge>
                  </td>
                  <td className="px-4 py-3 font-medium">{ob.who}</td>
                  <td className="px-4 py-3 max-w-xs text-foreground/90">{ob.what}</td>
                  <td className="px-4 py-3 whitespace-nowrap text-xs">
                    {ob.deadline === "Not stated" ? (
                      <span className="italic text-muted-foreground">Not stated</span>
                    ) : (
                      <Badge variant="gold">{ob.deadline}</Badge>
                    )}
                  </td>
                  <td className="px-4 py-3 max-w-xs text-xs">
                    {ob.consequence === "Not stated" ? (
                      <span className="italic text-muted-foreground">Not stated</span>
                    ) : (
                      ob.consequence
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {rows.length === 0 && (
            <CardContent className="p-8 text-center text-sm text-muted-foreground">
              No obligations match your search.
            </CardContent>
          )}
        </div>
      </Card>
    </div>
  );
}
