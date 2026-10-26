// Typed client for the FastAPI backend. Types mirror backend/app/models.

export type Module = "manager" | "contract" | "cyber" | "policy" | "risk";
export type CaseStatus = "PendingInformation" | "Assessing" | "PendingHumanReview" | "Released" | "Withheld";

export interface Business {
  business_id: string; name: string; industry: string; state: string; employee_count: number;
  employs_casuals: boolean; holds_personal_data: boolean; data_purposes: string[];
  contact_email: string | null; authorised_domains: string[];
}
export interface DocumentInfo { document_id: string; filename: string; doc_type: string; words: number }
export interface Evidence { source: string; quote: string | null; reference: string | null }
export interface Finding {
  finding_id: string; module: Module; code: string; title: string; description: string; category: string;
  confidence: number; urgent: boolean; legally_sensitive: boolean; suggestion: string | null;
  evidence: Evidence[]; checked_scope: string | null;
}
export interface SourceOutcome {
  module: Module; status: "completed" | "partial" | "failed"; findings: Finding[];
  checked_scope: string; limitations: string[]; failure_reason: string | null;
  raw: ContractTask | ScanTask | MonitoringCycle | null;
}
export interface ContractClause {
  clause_type: string; status: "PRESENT" | "NOT_FOUND" | "UNCERTAIN"; value: string | null;
  section: string | null; quote: string | null;
}
export interface ContractTask {
  task_id: string; document_id: string; status: string;
  result: { clauses: ContractClause[]; issues: unknown[]; limitations: string[] } | null;
}
export interface ScanTask {
  task_id: string; endpoint: string; status: string;
  result: { observation: {
    https_reachable: boolean; certificate_host_match: boolean | null; certificate_valid_until: string | null;
    tracking_scripts: string[]; consent_banner_present: boolean | null; privacy_notice_url: string | null;
  } } | null;
}
export interface Notification { id: string; level: string; title: string; message: string; at: string; read: boolean }
export interface RankedRisk {
  rank: number; finding_id: string; title: string; severity: number; ease: number;
  rationale: string; action: string | null; equal_priority_with: string[];
}
export interface RiskAssessment {
  status: string; ranked_risks: RankedRisk[]; limitations: string[]; review_reasons: string[];
  failure_reason: string | null;
}
export interface ReviewDecision { decision: string; reviewer: string; comment: string; decided_at: string }
export interface AssessmentCase {
  case_id: string; business_name: string; status: CaseStatus; missing_information: string[];
  request: { business_id: string; question: string; document_ids: string[]; website: string | null;
             include_policy_outcomes: boolean; briefing_enabled: boolean };
  plan: { module: Module; reason: string; target: string | null }[];
  outcomes: SourceOutcome[]; findings: Finding[]; risk_assessment: RiskAssessment | null;
  review_reasons: string[]; briefing: string | null; decisions: ReviewDecision[]; created_at: string;
}
export interface CaseSummary {
  case_id: string; business_name: string; question: string; status: CaseStatus; created_at: string;
  findings: number; review_reasons: string[];
}
export interface AgentEvent { case_id: string; module: Module; stage: string; message: string; timestamp: string }
export interface LLMCall {
  task: string; model: string; system: string; payload: unknown; response: unknown;
  error: string | null; duration_ms: number; at: string;
}
export interface AgentInfo { module: Module; role: string; description: string; model: string }
export interface RegulatorySource {
  source_id: string; name: string; url: string; jurisdiction: string; state: string;
  consecutive_failures: number; last_checked: string | null; simulated_offline: boolean;
}
export interface RegulatoryChange {
  change_id: string; source_id: string; title: string; clause: string; effective_date: string | null;
  quotation: string; topic: string; status: string; discard_reason: string | null;
}
export interface Citation { source: string; reference: string; quote: string; url: string | null }
export interface PolicyWarning {
  warning_id: string; change_id: string; impact: string; action: string; deadline: string | null;
  confidence: number; citations: Citation[]; suggestion: string | null; review_recommended: boolean;
  limitations: string[];
}
export interface MonitoringCycle {
  cycle_id: string; started_at: string; sources_checked: string[]; unreachable_sources: string[];
  new_changes: string[]; warnings: string[]; limitations: string[];
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json" }, ...init,
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail ?? `${res.status} ${res.statusText}`);
  }
  return res.json();
}
const post = <T,>(path: string, body?: unknown) =>
  request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

export const api = {
  health: () => request<{ status: string; llm_provider: string; model: string }>("/health"),
  agents: () => request<AgentInfo[]>("/agents"),
  businesses: () => request<Business[]>("/businesses"),
  updateBusiness: (id: string, updates: Partial<Business>) =>
    request<Business>(`/businesses/${id}`, { method: "PATCH", body: JSON.stringify(updates) }),
  documents: (businessId: string) => request<DocumentInfo[]>(`/businesses/${businessId}/documents`),
  uploadDocument: (businessId: string, filename: string, text: string, doc_type = "contract") =>
    post<DocumentInfo>(`/businesses/${businessId}/documents`, { filename, text, doc_type }),
  uploadFile: async (businessId: string, file: File, docType: string): Promise<DocumentInfo> => {
    const form = new FormData();
    form.append("file", file);
    form.append("doc_type", docType);
    const res = await fetch(`/api/businesses/${businessId}/documents/file`, { method: "POST", body: form });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail ?? res.statusText);
    return res.json();
  },
  notifications: () => request<Notification[]>("/notifications"),
  markNotificationsRead: () => post("/notifications/read"),
  cases: () => request<CaseSummary[]>("/cases"),
  getCase: (id: string) => request<AssessmentCase>(`/cases/${id}`),
  createCase: (body: Record<string, unknown>) => post<AssessmentCase>("/cases", body),
  trace: (id: string) => request<LLMCall[]>(`/cases/${id}/trace`),
  review: (id: string, decision: string, comment: string) =>
    post<AssessmentCase>(`/cases/${id}/review`, { decision, comment }),
  provideInformation: (id: string, body: Record<string, unknown>) =>
    post<AssessmentCase>(`/cases/${id}/information`, body),
  sources: () => request<RegulatorySource[]>("/policy/sources"),
  setSourceOffline: (id: string, offline: boolean) =>
    post<RegulatorySource[]>(`/policy/sources/${id}/offline?offline=${offline}`),
  runCycle: (business_id: string) => post<MonitoringCycle>("/policy/cycles", { business_id }),
  cycles: (businessId: string) => request<MonitoringCycle[]>(`/policy/cycles?business_id=${businessId}`),
  changes: (businessId: string) => request<RegulatoryChange[]>(`/policy/changes?business_id=${businessId}`),
  warnings: (businessId: string) => request<PolicyWarning[]>(`/policy/warnings?business_id=${businessId}`),
  resetPolicy: (businessId: string) => post(`/policy/reset?business_id=${businessId}`),
  eventsUrl: (id: string) => `/api/cases/${id}/events`,
  reportUrl: (id: string) => `/api/cases/${id}/report`,
};
