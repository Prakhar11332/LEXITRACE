import { Link } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  BarChart3,
  CalendarClock,
  FileDiff,
  FileSearch,
  FileText,
  MessageSquareQuote,
  ShieldCheck,
  Upload,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";

const MODULES = [
  {
    num: "Module 1",
    title: "Legal Document Processing",
    desc: "PyMuPDF reading-order extraction, Tesseract OCR fallback, DOCX tables & styles, hierarchical clause segmentation, and spaCy/NLTK cleaning.",
    icon: FileText,
    to: "/upload",
  },
  {
    num: "Module 2",
    title: "Context-Aware Risk Detection",
    desc: "CUAD-trained word+char TF-IDF + calibrated LinearSVC (contract-level split) plus rule-based Indemnity, Confidentiality, and one-sided flags.",
    icon: AlertTriangle,
    to: "/risks",
  },
  {
    num: "Module 3",
    title: "Cross-Clause Contradictions",
    desc: "Sentence-BERT clause pairing with DeBERTa-v3 NLI contradiction scoring and deterministic rules for dates, caps, notice periods, and governing law.",
    icon: FileSearch,
    to: "/contradictions",
  },
  {
    num: "Module 4",
    title: "Contract Version Intelligence",
    desc: "3-pass clause alignment comparing two agreement versions with word-level red/green diffs and material change classification.",
    icon: FileDiff,
    to: "/compare",
  },
  {
    num: "Module 5",
    title: "Obligations & Deadlines",
    desc: "spaCy dependency parser + NER extracting who, what, deadline, and consequence—writing \"Not stated\" instead of guessing.",
    icon: CalendarClock,
    to: "/obligations",
  },
  {
    num: "Module 6",
    title: "Evidence-Linked Q&A",
    desc: "Hybrid BM25 + Sentence-BERT retrieval fused via RRF returning verbatim quotes, clause IDs, page numbers, and honest \"Not found\" abstentions.",
    icon: MessageSquareQuote,
    to: "/ask",
  },
];

export function HomePage() {
  return (
    <div className="space-y-10 animate-in fade-in duration-300">
      <section className="rounded-2xl border border-gold/35 bg-gradient-to-br from-navy via-[#152a49] to-[#1c365c] text-[#f6f3ec] p-8 md:p-12 shadow-xl relative overflow-hidden">
        <div className="absolute -right-12 -top-12 h-56 w-56 rounded-full border border-gold/20" />
        <div className="absolute -right-4 top-8 h-36 w-36 rounded-full border border-gold/15" />
        <div className="relative max-w-2xl space-y-5">
          <Badge variant="gold" className="bg-gold/20 text-[#f2d68a] border-gold/40">
            Unified Legal NLP Platform
          </Badge>
          <h1 className="font-serif text-4xl md:text-5xl font-bold tracking-tight leading-tight">
            Read contracts with precision, evidence, and full traceability.
          </h1>
          <p className="text-[#d7deea] text-base md:text-lg leading-relaxed">
            LexiTrace combines classical NLP, calibrated machine learning, Sentence-BERT retrieval,
            and DeBERTa-v3 inference to surface risks, contradictions, version edits, obligations,
            and verified answers—locally, without paid APIs.
          </p>
          <div className="flex flex-wrap gap-3 pt-2">
            <Link to="/upload">
              <Button variant="gold" size="lg">
                <Upload className="h-4 w-4" /> Analyze a Contract
              </Button>
            </Link>
            <Link to="/compare">
              <Button
                variant="outline"
                size="lg"
                className="border-[#f6f3ec]/30 bg-transparent text-[#f6f3ec] hover:bg-white/10"
              >
                <FileDiff className="h-4 w-4" /> Compare Two Versions
              </Button>
            </Link>
            <Link to="/evaluation">
              <Button
                variant="ghost"
                size="lg"
                className="text-[#f2d68a] hover:bg-white/10 hover:text-white"
              >
                <BarChart3 className="h-4 w-4" /> View Benchmarks
              </Button>
            </Link>
          </div>
          <p className="text-xs text-[#aab6c9] flex items-center gap-1.5 pt-1">
            <ShieldCheck className="h-3.5 w-3.5 text-gold" />
            Not legal advice. Every finding links back to its exact clause and page number.
          </p>
        </div>
      </section>

      <section className="space-y-4">
        <div className="flex items-end justify-between">
          <div>
            <h2 className="font-serif text-2xl font-bold">Six Integrated NLP Modules</h2>
            <p className="text-sm text-muted-foreground mt-1">
              Click any module below to explore its view once a document is uploaded.
            </p>
          </div>
        </div>
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {MODULES.map(({ num, title, desc, icon: Icon, to }) => (
            <Link key={num} to={to} className="group">
              <Card className="h-full hover:border-gold/60 hover:shadow-md transition-all duration-200">
                <CardHeader>
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold uppercase tracking-wider text-gold">
                      {num}
                    </span>
                    <Icon className="h-5 w-5 text-muted-foreground group-hover:text-gold transition-colors" />
                  </div>
                  <CardTitle className="mt-1">{title}</CardTitle>
                </CardHeader>
                <CardContent className="space-y-3">
                  <p className="text-sm text-muted-foreground leading-relaxed">{desc}</p>
                  <span className="inline-flex items-center gap-1 text-xs font-semibold text-primary dark:text-gold group-hover:gap-2 transition-all">
                    Open {num.split(" ")[0]} view <ArrowRight className="h-3 w-3" />
                  </span>
                </CardContent>
              </Card>
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}
