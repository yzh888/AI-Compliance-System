import { useEffect, useRef, useState } from "react";
import { api, type AgentEvent, type AssessmentCase, type DocumentInfo, type Finding, type LLMCall,
  type SourceOutcome } from "../api";
import { Card, Confidence, Empty, MODULE_LABEL, ModuleTag, Status, UploadButton, fmtTime } from "../ui";

const LIFECYCLE = ["PendingInformation", "Assessing", "PendingHumanReview", "Released"];

export default function CaseView({ caseId }: { caseId: string }) {
  const [c, setCase] = useState<AssessmentCase | null>(null);
  const [events, setEvents] = useState<AgentEvent[]>([]);
  const [tab, setTab] = useState<"risks" | "findings" | "trace">("risks");
  const refresh = useRef<number>();

  const load = () => api.getCase(caseId).then(setCase);

  useEffect(() => {
    load();
    setEvents([]);
    const source = new EventSource(api.eventsUrl(caseId));
    source.onmessage = (msg) => {
      setEvents((e) => [...e, JSON.parse(msg.data)]);
      window.clearTimeout(refresh.current);
      refresh.current = window.setTimeout(load, 250);
    };
    return () => source.close();
  }, [caseId]);

  if (!c) return <Empty>Loading case…</Empty>;
  const stepIndex = c.status === "Withheld" ? 3 : LIFECYCLE.indexOf(c.status);
  // Only light up "Pending information" if the case actually went through it.
  const askedForInfo = events.some((e) => e.stage === "PendingInformation");
  const stepClass = (i: number) =>
    i === stepIndex ? "now" : i < stepIndex && (i > 0 || askedForInfo) ? "done" : i === 0 && i < stepIndex ? "skipped" : "";

  return (
    <>
      <div className="case-head">
        <div>
          <h1>{c.business_name}</h1>
          <p className="muted">“{c.request.question}” · {c.case_id}</p>
        </div>
        <Status value={c.status} />
      </div>

      <ol className="lifecycle" title="AssessmentCase lifecycle (Figure M3)">
        {LIFECYCLE.map((s, i) => (
          <li key={s} className={stepClass(i)}>
            {i === 3 && c.status === "Withheld" ? "Withheld" : s.replace(/([a-z])([A-Z])/g, "$1 $2")}
          </li>
        ))}
      </ol>

      <div className="case-grid">
        <div className="col">
          <Card title="Live agent activity">
            <ul className="timeline">
              {events.map((e, i) => (
                <li key={i} className={`mod-border-${e.module}`}>
                  <span className="time">{fmtTime(e.timestamp)}</span>
                  <ModuleTag module={e.module} /> <b>{e.stage}</b>
                  <div>{e.message}</div>
                </li>
              ))}
              {events.length === 0 && <Empty>Waiting for the agents…</Empty>}
            </ul>
          </Card>
        </div>

        <div className="col wide">
          {c.status === "PendingInformation" && <InformationPanel c={c} onDone={load} />}
          {c.status === "PendingHumanReview" && <ReviewPanel c={c} onDone={load} />}
          {c.status === "Released" && (
            <Card title="Released to the owner" actions={<><a className="button" href={api.reportPdfUrl(c.case_id)}>Download PDF report</a>{" "}<a className="button" href={api.reportUrl(c.case_id)} target="_blank">Print view</a></>}>
              <p>These results passed the Manager's release rules{c.decisions.length ? " and were approved by a human reviewer" : ""}.
                An empty or short list is not a certificate of legal compliance.</p>
            </Card>
          )}

          {c.plan.length > 0 && (
            <Card title="Manager's plan (LLM decision)">
              <ul className="plan">
                {c.plan.map((p) => (
                  <li key={p.module}><ModuleTag module={p.module} /> {p.reason}
                    {p.target && <span className="muted"> → {p.target}</span>}</li>
                ))}
              </ul>
            </Card>
          )}

          <div className="tabs">
            <button className={tab === "risks" ? "active" : ""} onClick={() => setTab("risks")}>Ranked risks</button>
            <button className={tab === "findings" ? "active" : ""} onClick={() => setTab("findings")}>Findings & sources ({c.findings.length})</button>
            <button className={tab === "trace" ? "active" : ""} onClick={() => setTab("trace")}>LLM trace</button>
          </div>
          {tab === "risks" && <Risks c={c} />}
          {tab === "findings" && <Findings c={c} />}
          {tab === "trace" && <Trace caseId={c.case_id} status={c.status} />}
        </div>
      </div>
    </>
  );
}

function Risks({ c }: { c: AssessmentCase }) {
  const ra = c.risk_assessment;
  if (!ra) return <Empty>The Risk Analysis Agent has not reported yet.</Empty>;
  if (ra.failure_reason) return <Card><p className="error">Risk assessment failed: {ra.failure_reason}</p></Card>;
  const rankOf = Object.fromEntries(ra.ranked_risks.map((r) => [r.finding_id, r.rank]));
  return (
    <Card>
      {ra.ranked_risks.length > 0 && <RiskMatrix c={c} />}
      {ra.ranked_risks.length === 0 ? <Empty>No supported findings in the checked scope. This is not a compliance certificate.</Empty> : (
        <table>
          <thead><tr><th>#</th><th>Risk</th><th title="1 limited · 2 material · 3 high">Severity</th>
            <th title="1 substantial · 2 moderate · 3 straightforward">Ease</th><th>Recommended action</th></tr></thead>
          <tbody>
            {ra.ranked_risks.map((r) => (
              <tr key={r.finding_id}>
                <td>{r.rank}</td>
                <td><b>{r.title}</b><div className="muted small">{r.rationale}</div>
                  {r.equal_priority_with.length > 0 && (
                    <div className="equal small" title="Equal priority disclosed (NFR R01)">
                      Equal priority with #{r.equal_priority_with.map((id) => rankOf[id]).sort((a, b) => a - b).join(", #")}; order kept by finding order.
                    </div>
                  )}</td>
                <td><span className={`sev sev${r.severity}`}>{r.severity}</span></td>
                <td>{r.ease}</td>
                <td>{r.action}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {ra.limitations.length > 0 && (
        <details><summary>Checked scope and limitations ({ra.limitations.length})</summary>
          <ul>{ra.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul></details>
      )}
    </Card>
  );
}

const SEV_LABEL = ["", "Limited", "Material", "High"];
const EASE_LABEL = ["", "Substantial", "Moderate", "Straightforward"];

/** Severity x ease grid: top-right cells are high-impact quick wins. */
function RiskMatrix({ c }: { c: AssessmentCase }) {
  const risks = c.risk_assessment?.ranked_risks ?? [];
  return (
    <div className="matrix-wrap">
      <div className="matrix-y">Impact ↑</div>
      <div className="matrix">
        {[3, 2, 1].map((sev) => [1, 2, 3].map((ease) => {
          const here = risks.filter((r) => r.severity === sev && r.ease === ease);
          return (
            <div key={`${sev}-${ease}`} className={`cell s${sev} e${ease}`} title={`${SEV_LABEL[sev]} impact, ${EASE_LABEL[ease]} fix`}>
              {here.map((r) => <span key={r.finding_id} className="dot" title={r.title}>{r.rank}</span>)}
            </div>
          );
        }))}
      </div>
      <div className="matrix-x"><span>Substantial</span><span>Effort to fix →</span><span>Straightforward</span></div>
    </div>
  );
}

function OutcomeDetails({ raw, module }: { raw: SourceOutcome["raw"]; module: string }) {
  if (!raw) return null;
  if (module === "contract" && "result" in raw && raw.result && "clauses" in raw.result) {
    return (
      <details className="details" open>
        <summary>Extracted clauses (UC T01)</summary>
        <table className="compact">
          <thead><tr><th>Clause</th><th>Status</th><th>Value</th><th>Source</th></tr></thead>
          <tbody>
            {raw.result.clauses.map((cl) => (
              <tr key={cl.clause_type}>
                <td>{cl.clause_type}</td>
                <td><span className={`status ${cl.status === "PRESENT" ? "good" : cl.status === "UNCERTAIN" ? "warn" : "bad"}`}>{cl.status}</span></td>
                <td>{cl.value ?? <span className="muted">—</span>}</td>
                <td className="muted small">{cl.section}{cl.quote && <div>“{cl.quote}”</div>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    );
  }
  if (module === "cyber" && "result" in raw && raw.result && "observation" in raw.result) {
    const o = raw.result.observation;
    const yes = (v: boolean | null) => (v === null ? "not observed" : v ? "yes" : "no");
    return (
      <details className="details" open>
        <summary>What the scanner observed (non-intrusive)</summary>
        <dl className="profile">
          <dt>Certificate matches host</dt><dd>{yes(o.certificate_host_match)}</dd>
          <dt>Certificate valid until</dt><dd>{o.certificate_valid_until ?? "unknown"}</dd>
          <dt>Tracking scripts</dt><dd>{o.tracking_scripts.length ? o.tracking_scripts.join(", ") : "none found"}</dd>
          <dt>Consent banner</dt><dd>{yes(o.consent_banner_present)}</dd>
          <dt>Privacy notice</dt><dd>{o.privacy_notice_url ?? "not found"}</dd>
        </dl>
      </details>
    );
  }
  if (module === "policy" && "sources_checked" in raw) {
    return (
      <p className="muted small">Monitoring cycle: {raw.sources_checked.length} source(s) checked, {raw.new_changes.length} new
        change(s), {raw.warnings.length} warning(s){raw.unreachable_sources.length ? `, unreachable: ${raw.unreachable_sources.join(", ")}` : ""}.
        {" "}<a href="#/policy">Open Policy monitor →</a></p>
    );
  }
  return null;
}

function Findings({ c }: { c: AssessmentCase }) {
  return (
    <>
      {c.outcomes.map((o, i) => (
        <Card key={i} title={<><ModuleTag module={o.module} /> <Status value={o.status} /></>}>
          {o.failure_reason && <p className="error">{o.failure_reason}</p>}
          {o.checked_scope && <p className="muted small">Scope: {o.checked_scope}</p>}
          <OutcomeDetails raw={o.raw} module={o.module} />
          {o.findings.map((f) => <FindingRow key={f.finding_id} f={f} />)}
          {o.status !== "failed" && o.findings.length === 0 && <Empty>No issues in the checked scope.</Empty>}
        </Card>
      ))}
    </>
  );
}

function FindingRow({ f }: { f: Finding }) {
  return (
    <div className="finding">
      <div className="finding-head">
        <span className="code">{f.code}</span> <b>{f.title}</b> <Confidence value={f.confidence} />
        {f.urgent && <span className="status bad">urgent</span>}
        {f.legally_sensitive && <span className="status warn">legally sensitive</span>}
      </div>
      <p>{f.description}</p>
      {f.suggestion && <p className="suggestion">💡 {f.suggestion}</p>}
      {f.evidence.filter((e) => e.quote).map((e, i) => (
        <blockquote key={i}>“{e.quote}” <cite>— {e.url ? <a href={e.url} target="_blank" rel="noreferrer">{e.source}</a> : e.source}{e.reference ? `, ${e.reference}` : ""}</cite></blockquote>
      ))}
      {f.checked_scope && <p className="muted small">Checked: {f.checked_scope}</p>}
    </div>
  );
}

function Trace({ caseId, status }: { caseId: string; status: string }) {
  const [calls, setCalls] = useState<LLMCall[]>([]);
  useEffect(() => { api.trace(caseId).then(setCalls); }, [caseId, status]);
  return (
    <Card title={`${calls.length} model call(s)`}>
      {calls.map((call, i) => (
        <details key={i} className="trace">
          <summary><code>{call.task}</code> · {call.model} · {call.duration_ms} ms {call.error && <span className="error">{call.error}</span>}</summary>
          <h4>System prompt</h4><pre>{call.system}</pre>
          <h4>Input</h4><pre>{JSON.stringify(call.payload, null, 2)}</pre>
          <h4>Output</h4><pre>{JSON.stringify(call.response, null, 2)}</pre>
        </details>
      ))}
    </Card>
  );
}

function ReviewPanel({ c, onDone }: { c: AssessmentCase; onDone: () => void }) {
  const [comment, setComment] = useState("");
  const decide = (d: string) => api.review(c.case_id, d, comment).then(onDone);
  return (
    <Card title="Human review required">
      <ul className="reasons">{c.review_reasons.map((r, i) => <li key={i}>{r}</li>)}</ul>
      {c.briefing && <div className="briefing"><b>Briefing for the reviewer ({MODULE_LABEL.manager}):</b><p>{c.briefing}</p></div>}
      <textarea placeholder="Reviewer comment" value={comment} onChange={(e) => setComment(e.target.value)} rows={2} />
      <div className="row">
        <button className="primary" onClick={() => decide("approve")}>Approve & release</button>
        <button onClick={() => decide("more_information")}>Request more information</button>
        <button className="danger" onClick={() => decide("reject")}>Reject</button>
      </div>
    </Card>
  );
}

/** UC-01 2a / 7a "more information": edit the profile, add or change documents, then resume from step 2. */
function InformationPanel({ c, onDone }: { c: AssessmentCase; onDone: () => void }) {
  const businessId = c.request.business_id;
  const [email, setEmail] = useState("");
  const [purposes, setPurposes] = useState("");
  const [website, setWebsite] = useState(c.request.website ?? "");
  const [docs, setDocs] = useState<DocumentInfo[]>([]);
  const [selected, setSelected] = useState<string[]>(c.request.document_ids);

  useEffect(() => { api.documents(businessId).then((d) => setDocs(d.filter((x) => x.doc_type === "contract"))); }, [businessId]);

  const submit = () => {
    const updates: Record<string, unknown> = {};
    if (email) updates.contact_email = email;
    if (purposes) updates.data_purposes = purposes.split(",").map((p) => p.trim()).filter(Boolean);
    return api.provideInformation(c.case_id, { profile_updates: updates, website, document_ids: selected }).then(onDone);
  };
  return (
    <Card title="The Manager needs more information">
      <ul className="reasons">{c.missing_information.map((m, i) => <li key={i}>{m}</li>)}</ul>
      <div className="grid2 tight">
        <label className="field">Privacy contact email
          <input value={email} onChange={(e) => setEmail(e.target.value)} placeholder="privacy@yourbusiness.com.au" /></label>
        <label className="field">Data purposes (comma separated)
          <input value={purposes} onChange={(e) => setPurposes(e.target.value)} placeholder="order fulfilment, marketing" /></label>
      </div>
      <label className="field">Website<input value={website} onChange={(e) => setWebsite(e.target.value)} /></label>
      <div className="field">Contracts to review
        {docs.map((d) => (
          <label key={d.document_id} className="check">
            <input type="checkbox" checked={selected.includes(d.document_id)}
              onChange={(e) => setSelected((s) => e.target.checked ? [...s, d.document_id] : s.filter((x) => x !== d.document_id))} />
            {d.filename}
          </label>
        ))}
        <div><UploadButton businessId={businessId} docType="contract" label="Attach another contract"
          onUploaded={(doc) => { setDocs((d) => [...d, doc]); setSelected((s) => [...s, doc.document_id]); }} /></div>
      </div>
      <button className="primary" onClick={submit}>Provide and resume</button>
    </Card>
  );
}
