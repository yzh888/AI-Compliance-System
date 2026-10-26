import { useEffect, useRef, useState } from "react";
import { api, type AgentEvent, type AssessmentCase, type Finding, type LLMCall } from "../api";
import { Card, Confidence, Empty, MODULE_LABEL, ModuleTag, Status, fmtTime } from "../ui";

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
          <li key={s} className={i < stepIndex ? "done" : i === stepIndex ? "now" : ""}>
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
            <Card title="Released to the owner" actions={<a className="button" href={api.reportUrl(c.case_id)} target="_blank">Export PDF report</a>}>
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
  return (
    <Card>
      {ra.ranked_risks.length === 0 ? <Empty>No supported findings in the checked scope.</Empty> : (
        <table>
          <thead><tr><th>#</th><th>Risk</th><th title="1 limited · 2 material · 3 high">Severity</th>
            <th title="1 substantial · 2 moderate · 3 straightforward">Ease</th><th>Recommended action</th></tr></thead>
          <tbody>
            {ra.ranked_risks.map((r) => (
              <tr key={r.finding_id}>
                <td>{r.rank}{r.equal_priority_with.length > 0 && <span className="muted" title="Equal priority disclosed (NFR R01)">=</span>}</td>
                <td><b>{r.title}</b><div className="muted small">{r.rationale}</div></td>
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

function Findings({ c }: { c: AssessmentCase }) {
  return (
    <>
      {c.outcomes.map((o, i) => (
        <Card key={i} title={<><ModuleTag module={o.module} /> <Status value={o.status} /></>}>
          {o.failure_reason && <p className="error">{o.failure_reason}</p>}
          {o.checked_scope && <p className="muted small">Scope: {o.checked_scope}</p>}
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
        <blockquote key={i}>“{e.quote}” <cite>— {e.source}{e.reference ? `, ${e.reference}` : ""}</cite></blockquote>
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

function InformationPanel({ c, onDone }: { c: AssessmentCase; onDone: () => void }) {
  const [email, setEmail] = useState("");
  const [website, setWebsite] = useState(c.request.website ?? "");
  const submit = () => api.provideInformation(c.case_id, {
    profile_updates: email ? { contact_email: email } : {}, website,
  }).then(onDone);
  return (
    <Card title="The Manager needs more information">
      <ul className="reasons">{c.missing_information.map((m, i) => <li key={i}>{m}</li>)}</ul>
      <label className="field">Privacy contact email<input value={email} onChange={(e) => setEmail(e.target.value)} placeholder="privacy@yourbusiness.com.au" /></label>
      <label className="field">Website<input value={website} onChange={(e) => setWebsite(e.target.value)} /></label>
      <button className="primary" onClick={submit}>Provide and resume</button>
    </Card>
  );
}
