"""Optional R3: printable report for a released case (the browser's 'Save as PDF')."""

from __future__ import annotations

from html import escape

from ..models.case import AssessmentCase, BusinessProfile

SEVERITY = {1: "Limited", 2: "Material", 3: "High"}
EASE = {1: "Substantial effort", 2: "Moderate effort", 3: "Straightforward"}
MODULE = {"contract": "Contract review", "cyber": "Website security & privacy",
          "policy": "Regulatory changes", "manager": "Coordination", "risk": "Risk analysis"}


# TODO(Sharon): optional real PDF generation (e.g. reportlab); released cases only.
def render_report(case: AssessmentCase, profile: BusinessProfile) -> str:
    ra = case.risk_assessment
    by_id = {f.finding_id: f for f in case.findings}
    risks = ra.ranked_risks if ra else []

    risk_rows = "".join(f"""
      <tr><td class="rank">{r.rank}</td>
        <td><b>{escape(r.title)}</b><div class="muted">{escape(r.rationale)}</div>
          {_evidence(by_id.get(r.finding_id))}</td>
        <td><span class="sev s{r.severity}">{SEVERITY[r.severity]}</span></td>
        <td>{EASE[r.ease]}</td>
        <td>{escape(r.action or '')}</td></tr>""" for r in risks)

    scope_rows = "".join(
        f"<tr><td>{MODULE.get(o.module.value, o.module.value)}</td><td>{o.status.value}</td>"
        f"<td>{escape(o.checked_scope or o.failure_reason or '')}</td><td>{len(o.findings)}</td></tr>"
        for o in case.outcomes)
    limitations = "".join(f"<li>{escape(x)}</li>" for x in (ra.limitations if ra else []))
    decisions = "".join(f"<li><b>{escape(d.decision.value.replace('_', ' ').title())}</b> by {escape(d.reviewer)}, "
                        f"{d.decided_at:%d %b %Y %H:%M} UTC{' — ' + escape(d.comment) if d.comment else ''}</li>"
                        for d in case.decisions)
    reasons = "".join(f"<li>{escape(r)}</li>" for r in case.review_reasons)
    high = sum(1 for r in risks if r.severity == 3)
    quick = sum(1 for r in risks if r.ease == 3)

    return f"""<!doctype html><html><head><meta charset="utf-8">
<title>Compliance report — {escape(profile.name)}</title>
<style>
  @page {{ margin: 18mm; }}
  body {{ font-family: "Segoe UI", system-ui, sans-serif; color: #1b2330; margin: 32px auto; max-width: 960px; font-size: 13px; }}
  header {{ border-bottom: 3px solid #2f5bea; padding-bottom: 12px; margin-bottom: 18px; }}
  h1 {{ margin: 0; font-size: 24px; }} h2 {{ font-size: 16px; margin: 26px 0 8px; color: #2f5bea; }}
  .meta {{ color: #5b6575; margin-top: 4px; }}
  .kpis {{ display: flex; gap: 12px; margin: 14px 0; }}
  .kpi {{ flex: 1; border: 1px solid #e2e6ec; border-radius: 8px; padding: 10px 12px; }}
  .kpi b {{ display: block; font-size: 22px; }}
  table {{ border-collapse: collapse; width: 100%; }}
  td, th {{ border-bottom: 1px solid #e2e6ec; padding: 7px 8px; text-align: left; vertical-align: top; }}
  th {{ background: #f3f5f9; font-size: 11px; text-transform: uppercase; color: #5b6575; }}
  .rank {{ font-weight: 700; font-size: 16px; }} .muted {{ color: #5b6575; font-size: 12px; margin-top: 2px; }}
  .sev {{ padding: 2px 8px; border-radius: 4px; color: #fff; font-size: 11px; font-weight: 600; }}
  .s1 {{ background: #8994a5; }} .s2 {{ background: #b7791f; }} .s3 {{ background: #c53030; }}
  blockquote {{ margin: 6px 0 0; padding: 4px 8px; border-left: 3px solid #c6d2e6; background: #f7f9fc; font-size: 12px; }}
  .note {{ margin-top: 28px; padding: 10px 12px; background: #fff8e6; border-radius: 6px; font-size: 12px; }}
  @media print {{ body {{ margin: 0; }} tr {{ page-break-inside: avoid; }} }}
</style></head><body>
<header>
  <h1>Compliance report — {escape(profile.name)}</h1>
  <div class="meta">{escape(profile.industry)} · {escape(profile.state)} · {profile.employee_count} employees ·
    case {case.case_id} · status <b>{case.status.value}</b> · generated {case.updated_at:%d %b %Y}</div>
  <div class="meta">Question: “{escape(case.request.question)}”</div>
</header>

<div class="kpis">
  <div class="kpi"><b>{len(risks)}</b>ranked risks</div>
  <div class="kpi"><b>{high}</b>high impact</div>
  <div class="kpi"><b>{quick}</b>straightforward fixes</div>
  <div class="kpi"><b>{len(case.outcomes)}</b>sources checked</div>
</div>

<h2>What to fix first</h2>
<table><tr><th>#</th><th>Risk and evidence</th><th>Impact</th><th>Effort</th><th>Recommended action</th></tr>
{risk_rows or '<tr><td colspan="5">No supported findings in the checked scope.</td></tr>'}</table>

<h2>What was checked</h2>
<table><tr><th>Source</th><th>Status</th><th>Scope</th><th>Findings</th></tr>{scope_rows}</table>
{f'<h2>Limitations</h2><ul>{limitations}</ul>' if limitations else ''}

<h2>Human review</h2>
{f'<p>Escalated because:</p><ul>{reasons}</ul>' if reasons else '<p>No review was required by the release rules.</p>'}
<ul>{decisions}</ul>

<div class="note">This report prioritises issues to help a small business act; it is not legal advice.
An empty or short list is not a certificate of legal compliance. Severity and effort scores are
prioritisation aids, not legal determinations.</div>
<script>window.onload = () => window.print()</script></body></html>"""


def _evidence(finding) -> str:
    if finding is None:
        return ""
    quotes = [e for e in finding.evidence if e.quote and not e.quote.startswith(("http", "demo://"))][:2]
    if quotes:
        return "".join(f"<blockquote>“{escape(e.quote)}” — {escape(e.source)}"
                       f"{', ' + escape(e.reference) if e.reference else ''}</blockquote>" for e in quotes)
    return f'<div class="muted">Checked: {escape(finding.checked_scope)}</div>' if finding.checked_scope else ""
