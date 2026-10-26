import { useState, type ReactNode } from "react";
import { api, type DocumentInfo, type Module } from "./api";

export const MODULE_LABEL: Record<Module, string> = {
  manager: "Compliance Manager",
  contract: "Contract Agent",
  cyber: "Cybersecurity Agent",
  policy: "Policy Agent",
  risk: "Risk Analysis Agent",
};

export function ModuleTag({ module }: { module: Module }) {
  return <span className={`tag mod-${module}`}>{MODULE_LABEL[module]}</span>;
}

const STATUS_TONE: Record<string, string> = {
  Released: "good", Completed: "good", completed: "good", WarningIssued: "warn", UpToDate: "good",
  Active: "good", PendingHumanReview: "warn", PendingInformation: "warn", partial: "warn",
  Unreachable: "warn", Assessing: "info", Withheld: "bad", Failed: "bad", failed: "bad",
  Suspended: "bad", Discarded: "muted",
};

export function Status({ value }: { value: string }) {
  return <span className={`status ${STATUS_TONE[value] ?? "info"}`}>{value.replace(/([a-z])([A-Z])/g, "$1 $2")}</span>;
}

export function Card({ title, children, actions }: { title?: ReactNode; children: ReactNode; actions?: ReactNode }) {
  return (
    <section className="card">
      {(title || actions) && <div className="card-head"><h3>{title}</h3>{actions}</div>}
      {children}
    </section>
  );
}

export function Confidence({ value }: { value: number }) {
  const tone = value >= 0.75 ? "good" : value >= 0.6 ? "warn" : "bad";
  return <span className={`conf ${tone}`} title="Model confidence">{Math.round(value * 100)}%</span>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="empty">{children}</p>;
}

export const fmtTime = (iso: string) => new Date(iso).toLocaleTimeString();
export const fmtDate = (iso: string) => new Date(iso).toLocaleString();

/** Upload a .txt/.md/.docx/.pdf; the backend ingestion service turns it into text. */
export function UploadButton({ businessId, docType, onUploaded, label = "Upload document" }: {
  businessId: string; docType: "contract" | "policy"; onUploaded: (doc: DocumentInfo) => void; label?: string;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function pick(file: File) {
    setBusy(true); setError("");
    try { onUploaded(await api.uploadFile(businessId, file, docType)); }
    catch (e) { setError(String(e).replace(/^Error: /, "")); }
    finally { setBusy(false); }
  }
  return (
    <span className="upload">
      <label className="button">
        {busy ? "Reading…" : label}
        <input type="file" hidden accept=".txt,.md,.docx,.pdf"
          onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) pick(f); }} />
      </label>
      {error && <span className="error small"> {error}</span>}
    </span>
  );
}
