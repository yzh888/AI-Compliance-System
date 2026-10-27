"""R3 export as a real PDF file (released cases only), built with ReportLab.

Same content as the printable HTML report in report.py: summary figures,
ranked risks with evidence, what was checked, limitations, human review and
the disclaimer.
"""

from __future__ import annotations

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..models.case import AssessmentCase, BusinessProfile
from .report import EASE, MODULE, SEVERITY

INK, MUTED, ACCENT = colors.HexColor("#1b2330"), colors.HexColor("#5b6575"), colors.HexColor("#2f5bea")
SEV_COLOUR = {1: colors.HexColor("#8994a5"), 2: colors.HexColor("#b7791f"), 3: colors.HexColor("#c53030")}
LINE = colors.HexColor("#e2e6ec")


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=base["BodyText"], fontName="Helvetica", fontSize=9.5, leading=13,
                          textColor=INK, alignment=TA_LEFT)
    return {
        "title": ParagraphStyle("title", parent=body, fontName="Helvetica-Bold", fontSize=18, leading=22),
        "h2": ParagraphStyle("h2", parent=body, fontName="Helvetica-Bold", fontSize=12, leading=16,
                             textColor=ACCENT, spaceBefore=12, spaceAfter=6),
        "body": body,
        "muted": ParagraphStyle("muted", parent=body, fontSize=8.5, leading=11, textColor=MUTED),
        "quote": ParagraphStyle("quote", parent=body, fontSize=8.5, leading=11, leftIndent=6,
                                textColor=colors.HexColor("#334155"), fontName="Helvetica-Oblique"),
        "th": ParagraphStyle("th", parent=body, fontName="Helvetica-Bold", fontSize=8, textColor=MUTED),
        "kpi": ParagraphStyle("kpi", parent=body, fontName="Helvetica-Bold", fontSize=16, leading=19),
        "note": ParagraphStyle("note", parent=body, fontSize=8.5, leading=11, backColor=colors.HexColor("#fff8e6"),
                               borderPadding=6),
    }


def _p(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(text or ""), style)


def _table(rows, widths, header=True) -> Table:
    t = Table(rows, colWidths=widths, repeatRows=1 if header else 0)
    style = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.5, LINE),
             ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f3f5f9")))
    t.setStyle(TableStyle(style))
    return t


def render_report_pdf(case: AssessmentCase, profile: BusinessProfile) -> bytes:
    s = _styles()
    ra = case.risk_assessment
    risks = ra.ranked_risks if ra else []
    by_id = {f.finding_id: f for f in case.findings}
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=16 * mm,
                            bottomMargin=16 * mm, title=f"Compliance report - {profile.name}")
    width = A4[0] - 32 * mm
    story = [
        _p(f"Compliance report — {profile.name}", s["title"]),
        _p(f"{profile.industry}, {profile.state}, {profile.employee_count} employees. Case {case.case_id}, "
           f"status {case.status.value}, generated {case.updated_at:%d %b %Y}.", s["muted"]),
        _p(f"Question: “{case.request.question}”", s["muted"]),
        Spacer(1, 8),
    ]
    kpis = [(len(risks), "ranked risks"), (sum(1 for r in risks if r.severity == 3), "high impact"),
            (sum(1 for r in risks if r.ease == 3), "straightforward fixes"), (len(case.outcomes), "sources checked")]
    kpi_table = Table([[[_p(str(n), s["kpi"]), _p(label, s["muted"])] for n, label in kpis]],
                      colWidths=[width / 4] * 4)
    kpi_table.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.5, LINE), ("INNERGRID", (0, 0), (-1, -1), 0.5, LINE),
                                   ("TOPPADDING", (0, 0), (-1, -1), 6), ("LEFTPADDING", (0, 0), (-1, -1), 8)]))
    story += [kpi_table, _p("What to fix first", s["h2"])]

    rows = [[_p("#", s["th"]), _p("Risk and evidence", s["th"]), _p("Impact", s["th"]),
             _p("Effort", s["th"]), _p("Recommended action", s["th"])]]
    for r in risks:
        cell = [_p(r.title, ParagraphStyle("b", parent=s["body"], fontName="Helvetica-Bold")), _p(r.rationale, s["muted"])]
        f = by_id.get(r.finding_id)
        if f:
            quotes = [e for e in f.evidence if e.quote and not e.quote.startswith(("http", "demo://"))][:2]
            cell += [_p(f"“{e.quote}” — {e.source}{', ' + e.reference if e.reference else ''}", s["quote"]) for e in quotes]
            if not quotes and f.checked_scope:
                cell.append(_p(f"Checked: {f.checked_scope}", s["muted"]))
        sev = Paragraph(f'<font color="{SEV_COLOUR[r.severity].hexval()}"><b>{SEVERITY[r.severity]}</b></font>', s["body"])
        rows.append([_p(str(r.rank), s["body"]), cell, sev, _p(EASE[r.ease], s["body"]), _p(r.action or "", s["body"])])
    if len(rows) == 1:
        rows.append(["", _p("No supported findings in the checked scope.", s["body"]), "", "", ""])
    story.append(_table(rows, [8 * mm, width * 0.40, 18 * mm, 30 * mm, None]))

    story.append(_p("What was checked", s["h2"]))
    rows = [[_p(h, s["th"]) for h in ("Source", "Status", "Scope", "Findings")]]
    rows += [[_p(MODULE.get(o.module.value, o.module.value), s["body"]), _p(o.status.value, s["body"]),
              _p(o.checked_scope or o.failure_reason or "", s["muted"]), _p(str(len(o.findings)), s["body"])]
             for o in case.outcomes]
    story.append(_table(rows, [38 * mm, 22 * mm, None, 16 * mm]))

    if ra and ra.limitations:
        story.append(_p("Limitations", s["h2"]))
        story += [_p(f"• {x}", s["body"]) for x in ra.limitations]

    story.append(_p("Human review", s["h2"]))
    if case.review_reasons:
        story.append(_p("Escalated because:", s["body"]))
        story += [_p(f"• {x}", s["body"]) for x in case.review_reasons]
    else:
        story.append(_p("No review was required by the release rules.", s["body"]))
    for d in case.decisions:
        story.append(_p(f"• {d.decision.value.replace('_', ' ').title()} by {d.reviewer}, "
                        f"{d.decided_at:%d %b %Y %H:%M} UTC{' — ' + d.comment if d.comment else ''}", s["body"]))

    story += [Spacer(1, 12), KeepTogether(_p(
        "This report prioritises issues to help a small business act; it is not legal advice. An empty or short "
        "list is not a certificate of legal compliance. Severity and effort scores are prioritisation aids, not "
        "legal determinations.", s["note"]))]

    def footer(canvas, _doc):
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawString(16 * mm, 9 * mm, f"{profile.name} — compliance report — case {case.case_id}")
        canvas.drawRightString(A4[0] - 16 * mm, 9 * mm, f"Page {_doc.page}")

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
