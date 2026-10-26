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
    assert "F3" in codes                           # contract vs payment-times rule
    assert "AFFECTED" in codes                     # Sunday loading vs rostering policy s.4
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
    assert by_title["Mining Award: underground allowance"]["status"] == "Discarded"
    assert by_title["WHS: health and safety representatives"]["status"] == "Discarded"
    assert by_title["Hospitality Award: casual Sunday loading"]["status"] == "WarningIssued"
    warnings = client.get("/api/policy/warnings", params={"business_id": "biz_cafe"}).json()
    affected = next(w for w in warnings if w["impact"] == "AFFECTED" and "150%" in w["citations"][1]["quote"])
    assert affected["suggestion"] and not affected["review_recommended"]
    no_policy = [w for w in warnings if w["impact"] == "NO_POLICY"]
    assert no_policy and all(w["review_recommended"] for w in no_policy)  # 0.70 < t = 0.75


def test_unreachable_source_is_suspended_after_three_failures(client):
    client.post("/api/policy/sources/oaic/offline", params={"offline": True})
    for _ in range(3):
        client.post("/api/policy/cycles", json={"business_id": "biz_cafe"})
    assert store.sources["oaic"].state.value == "Suspended"
    client.post("/api/policy/sources/oaic/offline", params={"offline": False})
    assert store.sources["oaic"].state.value == "Active"
