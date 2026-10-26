"""Optional R3: printable HTML report for a released case (browser 'Save as PDF')."""

from __future__ import annotations

from html import escape

from ..models.case import AssessmentCase, BusinessProfile


# TODO(Sharon): polish this report or generate a real PDF (e.g. reportlab); released cases only.
def render_report(case: AssessmentCase, profile: BusinessProfile) -> str:
    ra = case.risk_assessment
    by_id = {f.finding_id: f for f in case.findings}
    rows = "".join(
        f"<tr><td>{r.rank}</td><td>{escape(r.title)}</td><td>{r.severity}</td><td>{r.ease}</td>"
        f"<td>{escape(r.action or '')}</td><td>{escape(_evidence(by_id.get(r.finding_id)))}</td></tr>"
        for r in (ra.ranked_risks if ra else []))
    limitations = "".join(f"<li>{escape(x)}</li>" for x in (ra.limitations if ra else []))
    decisions = "".join(f"<li>{escape(d.decision.value)} by {escape(d.reviewer)} on "
                        f"{d.decided_at:%d %b %Y %H:%M} — {escape(d.comment)}</li>" for d in case.decisions)
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>Compliance report {case.case_id}</title>
<style>body{{font-family:system-ui,sans-serif;margin:32px;color:#1b1f24}}table{{border-collapse:collapse;width:100%}}
td,th{{border:1px solid #ccd;padding:6px 8px;text-align:left;vertical-align:top;font-size:13px}}
th{{background:#eef1f5}}.note{{color:#555;font-size:12px}}</style></head><body>
<h1>Compliance report — {escape(profile.name)}</h1>
<p>{escape(profile.industry)}, {escape(profile.state)}, {profile.employee_count} employees ·
case {case.case_id} · status {case.status.value}</p>
<p><b>Question:</b> {escape(case.request.question)}</p>
<h2>Ranked risks</h2>
<table><tr><th>#</th><th>Risk</th><th>Severity</th><th>Ease</th><th>Recommended action</th><th>Evidence</th></tr>
{rows or '<tr><td colspan="6">No supported findings in the checked scope.</td></tr>'}</table>
<h2>Checked scope and limitations</h2><ul>{limitations}</ul>
<h2>Human review</h2><ul>{decisions or '<li>No review was required.</li>'}</ul>
<p class="note">An empty or short finding list is not a certificate of legal compliance. Scores are
prioritisation aids, not legal determinations.</p>
<script>window.onload = () => window.print()</script></body></html>"""


def _evidence(finding) -> str:
    if not finding or not finding.evidence:
        return finding.checked_scope or "" if finding else ""
    e = finding.evidence[0]
    return f"{e.source} {e.reference or ''}: \"{e.quote or ''}\"".strip()
