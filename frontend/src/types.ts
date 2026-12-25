export interface ClauseItem {
  id: string;
  heading: string;
  page: number;
  text: string;
  category: string;
  confidence: number;
  risk_level: "High" | "Medium" | "Low";
  explanation: string;
  source?: "ml" | "rule";
  one_sided?: boolean;
  one_sided_reason?: string;
}

export interface ContradictionItem {
  clause_a_id: string;
  clause_a_page: number;
  clause_a_heading: string;
  clause_a_text: string;
  clause_b_id: string;
  clause_b_page: number;
  clause_b_heading: string;
  clause_b_text: string;
  kind: string;
  conflict_type: string;
  severity: "High" | "Medium";
  similarity: number;
  contradiction_score: number;
  explanation: string;
}

export interface ObligationItem {
  clause_id: string;
  page: number;
  heading: string;
  modality: "obligation" | "prohibition" | "entitlement";
  who: string;
  what: string;
  deadline: string;
  consequence: string;
  sentence: string;
}

export interface ContractEntities {
  parties: string[];
  dates: string[];
  amounts: string[];
  durations: string[];
}

export interface AnalysisSummary {
  filename: string;
  page_count: number;
  clause_count: number;
  risk_counts: { High: number; Medium: number; Low: number };
  category_counts: Record<string, number>;
  one_sided_count: number;
  contradiction_count: number;
  obligation_count: number;
  entities: ContractEntities;
  highlights: string[];
  disclaimer: string;
}

export interface DocumentAnalysis {
  doc_id: string;
  filename: string;
  page_count: number;
  clause_count: number;
  risk_counts: { High: number; Medium: number; Low: number };
  one_sided_count: number;
  clauses: ClauseItem[];
  contradictions: ContradictionItem[];
  obligations: ObligationItem[];
  entities: ContractEntities;
  summary: AnalysisSummary;
  llm_enabled: boolean;
}

export interface DiffToken {
  op: "equal" | "insert" | "delete";
  text: string;
}

export interface ClauseDiff {
  status: "added" | "deleted" | "modified" | "unchanged";
  clause_id: string;
  heading: string;
  page_v1: number | null;
  page_v2: number | null;
  v1_text: string;
  v2_text: string;
  similarity: number;
  material: boolean;
  change_types: string[];
  summary: string;
  word_diff: DiffToken[];
}

export interface VersionComparison {
  v1_name: string;
  v2_name: string;
  added_count: number;
  deleted_count: number;
  modified_count: number;
  unchanged_count: number;
  material_count: number;
  diffs: ClauseDiff[];
}

export interface EvidenceItem {
  clause_id: string;
  heading: string;
  page: number;
  quote: string;
  full_text: string;
  score: number;
  bm25_score: number;
  dense_score: number;
  bm25_rank: number;
  dense_rank: number;
}

export interface QAResponse {
  question: string;
  mode: string;
  depth: string;
  answered: boolean;
  answer: string;
  confidence: number;
  evidence: EvidenceItem[];
  note: string;
}

export interface PipelineStep {
  key: string;
  label: string;
  status: "idle" | "running" | "done" | "error";
  message: string;
}
