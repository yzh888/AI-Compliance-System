import { useEffect, useState } from "react";
import { api, type CaseSummary } from "../api";
import { Card, Empty, fmtDate } from "../ui";
import { go } from "../App";

export default function ReviewQueue() {
  const [cases, setCases] = useState<CaseSummary[]>([]);
  useEffect(() => {
    const load = () => api.cases().then((all) => setCases(all.filter((c) => c.status === "PendingHumanReview")));
    load();
    const timer = setInterval(load, 3000);
    return () => clearInterval(timer);
  }, []);

  return (
    <Card title="Cases waiting for the Human Compliance Professional">
      {cases.length === 0 ? <Empty>Nothing to review.</Empty> : (
        <table>
          <thead><tr><th>Business</th><th>Why it was escalated</th><th>Findings</th><th>Created</th></tr></thead>
          <tbody>
            {cases.map((c) => (
              <tr key={c.case_id} className="clickable" onClick={() => go(`/cases/${c.case_id}`)}>
                <td>{c.business_name}</td><td>{c.review_reasons.join(" ")}</td><td>{c.findings}</td>
                <td>{fmtDate(c.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Card>
  );
}
