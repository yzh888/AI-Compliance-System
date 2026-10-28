"""End-to-end tests of UC-01 with the offline mock LLM (no network, no API key)."""

import time

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.store import store


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def wait_for(client, case_id, statuses=("PendingHumanReview", "Released", "PendingInformation", "Withheld")):
    for _ in range(100):
        case = client.get(f"/api/cases/{case_id}").json()
        if case["status"] in statuses:
            return case
        time.sleep(0.1)
    raise AssertionError(f"case stuck in {case['status']}")


def test_health(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert len(client.get("/api/agents").json()) == 5


def test_cafe_full_assessment_is_escalated(client):
    case = client.post("/api/cases", json={
        "business_id": "biz_cafe", "document_ids": ["doc_coffee"], "website": "demo://harbourbean"}).json()
    case = wait_for(client, case["case_id"])

    assert case["status"] == "PendingHumanReview"
    codes = {f["code"] for f in case["findings"]}
    assert {"C01", "C02", "C03"} <= codes          # contract checklist
    assert "F3" in codes                           # supplier-only price change vs unfair contract terms rule
    assert "AFFECTED" in codes                     # e.g. Payday Super vs quarterly super in the pay policy
    assert {"W02", "W03"} <= codes                 # trackers without consent, privacy notice gaps
    assert case["risk_assessment"]["status"] == "Completed"
    assert case["risk_assessment"]["ranked_risks"][0]["severity"] == 3
    assert case["briefing"]
    assert client.get(f"/api/cases/{case['case_id']}/trace").json()  # LLM calls were recorded

    # human approves -> released -> report export allowed
    case = client.post(f"/api/cases/{case['case_id']}/review",
                       json={"decision": "approve", "comment": "Checked against award."}).json()
    assert case["status"] == "Released"
    assert client.get(f"/api/cases/{case['case_id']}/report").status_code == 200
    pdf = client.get(f"/api/cases/{case['case_id']}/report.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF") and len(pdf.content) > 2000


def test_missing_information_then_resume(client):
    case = client.post("/api/cases", json={"business_id": "biz_shop", "website": "demo://koalathreads"}).json()
    case = wait_for(client, case["case_id"])
    assert case["status"] == "PendingInformation"
    assert any("contact email" in m for m in case["missing_information"])

    client.post(f"/api/cases/{case['case_id']}/information",
                json={"profile_updates": {"contact_email": "support@koalathreads.com.au"}})
    case = wait_for(client, case["case_id"], statuses=("PendingHumanReview", "Released"))
    w01 = [f for f in case["findings"] if f["code"] == "W01"]
    assert w01 and w01[0]["urgent"]                # expired certificate is urgent
    assert case["status"] == "PendingHumanReview"


def test_unauthorised_website_fails_scan(client):
    case = client.post("/api/cases", json={"business_id": "biz_cafe", "website": "https://google.com",
                                           "include_policy_outcomes": False}).json()
    case = wait_for(client, case["case_id"])
    cyber = next(o for o in case["outcomes"] if o["module"] == "cyber")
    assert cyber["status"] == "failed" and "authorisation" in cyber["failure_reason"]
    assert case["status"] == "PendingHumanReview"   # a failed check is never shown as compliant


def test_policy_relevance_screening(client):
    changes = client.get("/api/policy/changes", params={"business_id": "biz_cafe"}).json()
    by_title = {c["title"]: c for c in changes}
    assert by_title["Scams Prevention Framework for banks, telcos and digital platforms"]["status"] == "Discarded"
    assert by_title["Gender equality reporting for employers with 100 or more employees"]["status"] == "Discarded"
    assert by_title["Payday Super: new rules starting 1 July 2026"]["status"] == "WarningIssued"
    warnings = client.get("/api/policy/warnings", params={"business_id": "biz_cafe"}).json()
    payday = next(w for w in warnings if w["impact"] == "AFFECTED" and "quarterly" in w["citations"][1]["quote"])
    assert payday["suggestion"] and not payday["review_recommended"]
    assert payday["citations"][0]["url"].startswith("https://www.fairwork.gov.au/")  # real source, real page
    no_policy = [w for w in warnings if w["impact"] == "NO_POLICY"]
    assert no_policy and all(w["review_recommended"] for w in no_policy)  # 0.70 < t = 0.75


def test_clean_contract_has_no_issues_but_full_clause_record(client):
    case = client.post("/api/cases", json={"business_id": "biz_cafe", "document_ids": ["doc_cleaning"],
                                           "include_policy_outcomes": False}).json()
    case = wait_for(client, case["case_id"])
    contract = next(o for o in case["outcomes"] if o["module"] == "contract")
    assert contract["status"] == "completed" and contract["findings"] == []
    clauses = contract["raw"]["result"]["clauses"]
    assert {c["status"] for c in clauses} == {"PRESENT"} and len(clauses) == 6
    assert case["status"] == "Released"  # nothing needs review
    assert any("not a compliance certificate" in lim for lim in case["risk_assessment"]["limitations"])


def test_upload_docx_and_pdf_errors(client):
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml",
                   '<w:document><w:body><w:p><w:r><w:t>1. PARTIES</w:t></w:r></w:p>'
                   '<w:p><w:r><w:t>This agreement is made between A Pty Ltd and B Pty Ltd for the supply of goods.</w:t></w:r></w:p>'
                   '</w:body></w:document>')
    res = client.post("/api/businesses/biz_cafe/documents/file", data={"doc_type": "contract"},
                      files={"file": ("supplier.docx", buf.getvalue())})
    assert res.status_code == 201 and res.json()["words"] > 10
    assert "1. PARTIES" in store.documents[res.json()["document_id"]].text
    bad = client.post("/api/businesses/biz_cafe/documents/file", data={"doc_type": "contract"},
                      files={"file": ("scan.png", b"\x89PNG")})
    assert bad.status_code == 422


def test_conflict_between_policy_and_other_agent_is_escalated(client):
    from app.agents.manager import ComplianceManagerAgent
    from app.models.case import AssessmentCase, AssessmentRequest
    from app.models.common import Finding, Module, SourceOutcome, SourceStatus
    from app.models.policy import ChangeStatus

    payment = next(c for c in store.changes.values()
                   if c.business_id == "biz_cafe" and c.topic == "unfair contract terms")
    old_status, payment.status = payment.status, ChangeStatus.UP_TO_DATE
    try:
        case = AssessmentCase(request=AssessmentRequest(business_id="biz_cafe"))
        case.outcomes = [SourceOutcome(module=Module.CONTRACT, status=SourceStatus.COMPLETED, findings=[
            Finding(module=Module.CONTRACT, code="F3", title="Possible unfair contract term",
                    description="supplier-only price change", category="unfair contract terms", confidence=0.9)])]
        reasons = ComplianceManagerAgent._conflicts(None, case)
        assert reasons and "Conflicting results on unfair contract terms" in reasons[0]
    finally:
        payment.status = old_status


def test_unreachable_source_is_suspended_after_three_failures(client):
    client.post("/api/policy/sources/oaic/offline", params={"offline": True})
    for _ in range(3):
        client.post("/api/policy/cycles", json={"business_id": "biz_cafe"})
    assert store.sources["oaic"].state.value == "Suspended"
    assert any("suspended" in n["title"] for n in client.get("/api/notifications").json())
    client.post("/api/policy/sources/oaic/offline", params={"offline": False})
    assert store.sources["oaic"].state.value == "Active"
