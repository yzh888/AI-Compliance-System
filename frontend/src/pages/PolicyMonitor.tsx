import { useEffect, useState } from "react";
import { api, type Business, type DocumentInfo, type MonitoringCycle, type Notification, type PolicyWarning,
  type RegulatoryChange, type RegulatorySource } from "../api";
import { Card, Confidence, Empty, Status, UploadButton, fmtDate } from "../ui";

export default function PolicyMonitor() {
  const [businesses, setBusinesses] = useState<Business[]>([]);
  const [businessId, setBusinessId] = useState("");
  const [sources, setSources] = useState<RegulatorySource[]>([]);
  const [changes, setChanges] = useState<RegulatoryChange[]>([]);
  const [warnings, setWarnings] = useState<PolicyWarning[]>([]);
  const [cycles, setCycles] = useState<MonitoringCycle[]>([]);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.businesses().then((b) => { setBusinesses(b); setBusinessId(b[0]?.business_id ?? ""); });
  }, []);

  const [policies, setPolicies] = useState<DocumentInfo[]>([]);
  const [notices, setNotices] = useState<Notification[]>([]);

  const load = () => {
    if (!businessId) return;
    api.sources().then(setSources);
    api.changes(businessId).then(setChanges);
    api.warnings(businessId).then(setWarnings);
    api.cycles(businessId).then(setCycles);
    api.documents(businessId).then((d) => setPolicies(d.filter((x) => x.doc_type === "policy")));
    api.notifications().then((n) => setNotices(n.filter((x) => !x.read)));
  };
  useEffect(load, [businessId]);
  const dismiss = () => api.markNotificationsRead().then(() => setNotices([]));

  const run = async () => { setBusy(true); await api.runCycle(businessId); load(); setBusy(false); };
  const reset = async () => { await api.resetPolicy(businessId); load(); };
  const changeTitle = (id: string) => changes.find((c) => c.change_id === id)?.title ?? id;

  return (
    <>
      <div className="row between">
        <select value={businessId} onChange={(e) => setBusinessId(e.target.value)}>
          {businesses.map((b) => <option key={b.business_id} value={b.business_id}>{b.name} ({b.state})</option>)}
        </select>
        <div className="row">
          <button onClick={reset} title="Forget detected changes so the next cycle finds them again">Reset demo</button>
          <button className="primary" disabled={busy} onClick={run}>{busy ? "Running…" : "Run monitoring cycle now"}</button>
        </div>
      </div>

      {notices.length > 0 && (
        <div className="notice">
          <div>
            {notices.map((n) => <div key={n.id}><b>⚠ {n.title}.</b> {n.message}</div>)}
          </div>
          <button onClick={dismiss}>Dismiss</button>
        </div>
      )}

      <Card title="Internal policies the agent compares against (PolicyStore)"
        actions={<UploadButton businessId={businessId} docType="policy" label="Upload policy (.txt .docx .pdf)"
          onUploaded={(d) => setPolicies((p) => [...p, d])} />}>
        {policies.length === 0 ? <Empty>No internal policies yet: relevant changes will be reported as NO_POLICY.</Empty> : (
          <ul className="plan">{policies.map((p) => <li key={p.document_id}>{p.filename} <span className="muted">({p.words} words)</span></li>)}</ul>
        )}
      </Card>

      <div className="grid2">
        <Card title="Registered regulatory sources">
          <table>
            <thead><tr><th>Source</th><th>Scope</th><th>State</th><th>Simulate outage</th></tr></thead>
            <tbody>
              {sources.map((s) => (
                <tr key={s.source_id}>
                  <td><a href={s.url} target="_blank">{s.name}</a></td><td>{s.jurisdiction}</td>
                  <td><Status value={s.state} />{s.consecutive_failures > 0 && <span className="muted"> ×{s.consecutive_failures}</span>}</td>
                  <td><input type="checkbox" checked={s.simulated_offline}
                    onChange={(e) => api.setSourceOffline(s.source_id, e.target.checked).then(setSources)} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>

        <Card title="Recent cycles">
          {cycles.length === 0 ? <Empty>No cycles yet.</Empty> : (
            <ul className="plan">
              {cycles.slice(0, 5).map((c) => (
                <li key={c.cycle_id}>{fmtDate(c.started_at)} · {c.sources_checked.length} checked,
                  {" "}{c.new_changes.length} new, {c.warnings.length} warning(s)
                  {c.unreachable_sources.length > 0 && <span className="error"> · unreachable: {c.unreachable_sources.join(", ")}</span>}
                  {c.limitations.map((l, i) => <div key={i} className="muted small">{l}</div>)}
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <Card title="Detected changes and relevance screening (P1, P2)">
        <table>
          <thead><tr><th>Change</th><th>Clause</th><th>Effective</th><th>Topic</th><th>Status</th><th>Reason</th></tr></thead>
          <tbody>
            {changes.map((c) => (
              <tr key={c.change_id}>
                <td title={c.quotation}>{c.title}</td><td>{c.clause}</td><td>{c.effective_date}</td><td>{c.topic}</td>
                <td><Status value={c.status} /></td><td className="muted">{c.discard_reason}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      <Card title="Policy warnings (P3, P4)">
        {warnings.length === 0 && <Empty>No warnings.</Empty>}
        {warnings.map((w) => (
          <div key={w.warning_id} className="finding">
            <div className="finding-head">
              <span className="code">{w.impact}</span> <b>{changeTitle(w.change_id)}</b> <Confidence value={w.confidence} />
              {w.review_recommended && <span className="status warn">review recommended</span>}
              {w.deadline && <span className="muted"> · by {w.deadline}</span>}
            </div>
            <p>{w.action}</p>
            {w.suggestion && <p className="suggestion">💡 {w.suggestion}</p>}
            {w.citations.map((c, i) => (
              <blockquote key={i}>“{c.quote}” <cite>— {c.source}, {c.reference}</cite></blockquote>
            ))}
            {w.limitations.map((l, i) => <p key={i} className="muted small">{l}</p>)}
          </div>
        ))}
      </Card>
    </>
  );
}
