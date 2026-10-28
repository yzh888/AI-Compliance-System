"""Owner uploads: a real PDF contract is parsed into sections the Contract Agent can review (SCRUM-25)."""

import asyncio
import io

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.agents.evidence import split_sections
from app.llm import MockLLMClient
from app.agents.contract import ContractAgent
from app.services.ingestion import extract_text
from app.models.case import Document
from app.services.store import store

CONTRACT = [
    "SUPPLY AGREEMENT",
    "1. PARTIES",
    "This agreement is made between Harbour Bean Cafe and Southside Dairy Pty Ltd.",
    "2. PAYMENT",
    "The Customer must pay each invoice within 14 days of the invoice date.",
    "3. DELIVERY",
    "The Supplier must deliver milk promptly after each order is placed.",
]


def make_pdf(lines: list[str]) -> bytes:
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=A4)
    y = 800
    for line in lines:
        pdf.drawString(60, y, line)
        y -= 22
    pdf.save()
    return buf.getvalue()


def test_pdf_contract_is_parsed_into_sections_and_reviewed():
    text = extract_text("southside_dairy.pdf", make_pdf(CONTRACT))
    sections = {number: heading for number, heading, _ in split_sections(text)}
    assert sections == {"1": "PARTIES", "2": "PAYMENT", "3": "DELIVERY"}

    store.seed()
    doc = Document(business_id="biz_cafe", doc_type="contract", filename="southside_dairy.pdf", text=text)
    store.documents[doc.document_id] = doc
    task = asyncio.run(ContractAgent(MockLLMClient(latency_s=0)).review(doc.document_id))
    assert task.status.value == "Completed"
    codes = {i.rule for i in task.result.issues}
    assert {"C01", "C02"} <= codes  # no termination clause; "promptly" with no defined time
