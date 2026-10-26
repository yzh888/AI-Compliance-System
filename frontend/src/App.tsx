import { useEffect, useState } from "react";
import { api } from "./api";
import Dashboard from "./pages/Dashboard";
import NewAssessment from "./pages/NewAssessment";
import CaseView from "./pages/CaseView";
import ReviewQueue from "./pages/ReviewQueue";
import PolicyMonitor from "./pages/PolicyMonitor";

// Tiny hash router: #/, #/new, #/cases/<id>, #/review, #/policy
function useRoute(): string[] {
  const read = () => window.location.hash.replace(/^#\/?/, "").split("/").filter(Boolean);
  const [route, setRoute] = useState(read);
  useEffect(() => {
    const onChange = () => setRoute(read());
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}

export const go = (path: string) => { window.location.hash = path; };

const NAV = [
  ["", "Dashboard"],
  ["new", "New assessment"],
  ["review", "Human review"],
  ["policy", "Policy monitor"],
];

export default function App() {
  const route = useRoute();
  const [model, setModel] = useState("");
  const [unread, setUnread] = useState(0);
  useEffect(() => {
    api.health().then((h) => setModel(`${h.llm_provider} · ${h.model}`)).catch(() => setModel("backend offline"));
    const poll = () => api.notifications().then((n) => setUnread(n.filter((x) => !x.read).length)).catch(() => {});
    poll();
    const timer = setInterval(poll, 5000);
    return () => clearInterval(timer);
  }, []);

  let page;
  if (route[0] === "new") page = <NewAssessment />;
  else if (route[0] === "cases" && route[1]) page = <CaseView caseId={route[1]} />;
  else if (route[0] === "review") page = <ReviewQueue />;
  else if (route[0] === "policy") page = <PolicyMonitor />;
  else page = <Dashboard />;

  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand">
          <span className="logo">◆</span> AI Small Business Compliance
        </div>
        <nav>
          {NAV.map(([path, label]) => (
            <a key={path} href={`#/${path}`} className={(route[0] ?? "") === path ? "active" : ""}>
              {label}{path === "policy" && unread > 0 && <span className="badge">{unread}</span>}
            </a>
          ))}
        </nav>
        <span className="model" title="LLM provider in use">{model}</span>
      </header>
      <main>{page}</main>
    </div>
  );
}
