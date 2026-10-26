import { useEffect, useState } from "react";
import { api, type Business, type DocumentInfo } from "../api";
import { Card } from "../ui";
import { go } from "../App";

const DEMO_SITES: Record<string, string> = { biz_cafe: "demo://harbourbean", biz_shop: "demo://koalathreads" };

export default function NewAssessment() {
  const [businesses, setBusinesses] = useState<Business[]>([]);
  const [businessId, setBusinessId] = useState("");
  const [docs, setDocs] = useState<DocumentInfo[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [website, setWebsite] = useState("");
  const [question, setQuestion] = useState("We are renewing our coffee supplier and want to know what to fix first.");
  const [policy, setPolicy] = useState(true);
  const [briefing, setBriefing] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.businesses().then((b) => { setBusinesses(b); setBusinessId(b[0]?.business_id ?? ""); });
  }, []);

  useEffect(() => {
    if (!businessId) return;
    api.documents(businessId).then((d) => {
      setDocs(d);
      setSelected(d.filter((x) => x.doc_type === "contract").map((x) => x.document_id));
    });
    setWebsite(DEMO_SITES[businessId] ?? "");
  }, [businessId]);

  const business = businesses.find((b) => b.business_id === businessId);

  async function upload(file: File) {
    const text = await file.text();
    const doc = await api.uploadDocument(businessId, file.name, text);
    setDocs((d) => [...d, doc]);
    setSelected((s) => [...s, doc.document_id]);
  }

  async function submit() {
    setBusy(true); setError("");
    try {
      const c = await api.createCase({
        business_id: businessId, question, document_ids: selected, website: website || null,
        include_policy_outcomes: policy, briefing_enabled: briefing,
      });
      go(`/cases/${c.case_id}`);
    } catch (e) {
      setError(String(e)); setBusy(false);
    }
  }

  return (
    <div className="grid2">
      <Card title="1. Business">
        <select value={businessId} onChange={(e) => setBusinessId(e.target.value)}>
          {businesses.map((b) => <option key={b.business_id} value={b.business_id}>{b.name}</option>)}
        </select>
        {business && (
          <dl className="profile">
            <dt>Industry</dt><dd>{business.industry}</dd>
            <dt>State</dt><dd>{business.state}</dd>
            <dt>Employees</dt><dd>{business.employee_count}{business.employs_casuals ? " (incl. casuals)" : ""}</dd>
            <dt>Personal data</dt><dd>{business.holds_personal_data ? business.data_purposes.join(", ") : "none"}</dd>
            <dt>Privacy contact</dt><dd>{business.contact_email ?? <em className="missing">not set</em>}</dd>
            <dt>Verified domains</dt><dd>{business.authorised_domains.join(", ")}</dd>
          </dl>
        )}
      </Card>

      <Card title="2. What should the team check?">
        <label className="field">Your question
          <textarea value={question} onChange={(e) => setQuestion(e.target.value)} rows={2} />
        </label>

        <div className="field">Supplier contracts (Contract Agent)
          {docs.filter((d) => d.doc_type === "contract").map((d) => (
            <label key={d.document_id} className="check">
              <input type="checkbox" checked={selected.includes(d.document_id)}
                onChange={(e) => setSelected((s) => e.target.checked ? [...s, d.document_id] : s.filter((x) => x !== d.document_id))} />
              {d.filename} <span className="muted">({d.words} words)</span>
            </label>
          ))}
          <input type="file" accept=".txt,.md" onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} />
        </div>

        <label className="field">Website (Cybersecurity Agent)
          <input value={website} onChange={(e) => setWebsite(e.target.value)} placeholder="https://… or demo://site" />
          <span className="muted">Only verified domains are scanned. Try an unverified one to see the agent refuse.</span>
        </label>

        <label className="check"><input type="checkbox" checked={policy} onChange={(e) => setPolicy(e.target.checked)} />
          Include regulatory changes (Policy Agent)</label>
        <label className="check"><input type="checkbox" checked={briefing} onChange={(e) => setBriefing(e.target.checked)} />
          Generate a reviewer briefing (optional A3)</label>

        {error && <p className="error">{error}</p>}
        <button className="primary" disabled={busy || !businessId} onClick={submit}>
          {busy ? "Submitting…" : "Submit to the Compliance Manager"}
        </button>
      </Card>
    </div>
  );
}
