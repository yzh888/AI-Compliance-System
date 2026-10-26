import { useEffect, useState } from "react";
import { api, type AgentInfo, type CaseSummary } from "../api";
import { Card, Empty, ModuleTag, Status, fmtDate } from "../ui";
import { go } from "../App";

export default function Dashboard() {
  const [agents, setAgents] = useState<AgentInfo[]>([]);
  const [cases, setCases] = useState<CaseSummary[]>([]);

  useEffect(() => {
    api.agents().then(setAgents);
    const load = () => api.cases().then(setCases);
    load();
    const timer = setInterval(load, 3000);
    return () => clearInterval(timer);
  }, []);

  return (
    <>
      <div className="hero">
        <div>
          <h1>Your AI compliance team</h1>
          <p>Five LLM agents review contracts, scan your website, watch regulators and rank what to fix first.
            High-impact or uncertain results go to a human compliance professional before you see them.</p>
        </div>
        <button className="primary" onClick={() => go("/new")}>Start an assessment</button>
      </div>

      <div className="agents">
        {agents.map((a) => (
          <div key={a.module} className={`agent mod-border-${a.module}`}>
            <ModuleTag module={a.module} />
            <strong>{a.role}</strong>
            <p>{a.description}</p>
          </div>
        ))}
      </div>

      <Card title="Assessment cases">
        {cases.length === 0 ? <Empty>No cases yet. Start an assessment to see the agents work.</Empty> : (
          <table>
            <thead><tr><th>Business</th><th>Question</th><th>Status</th><th>Findings</th><th>Created</th></tr></thead>
            <tbody>
              {cases.map((c) => (
                <tr key={c.case_id} className="clickable" onClick={() => go(`/cases/${c.case_id}`)}>
                  <td>{c.business_name}</td><td>{c.question}</td><td><Status value={c.status} /></td>
                  <td>{c.findings}</td><td>{fmtDate(c.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </>
  );
}
