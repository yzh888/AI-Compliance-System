"""Edge cases of the API and of the human-review / release rules (UC-01, R3, NFR M01)."""

import time

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.events import event_bus


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def finished(client, case_id, statuses=("PendingHumanReview", "Released", "PendingInformation", "Withheld")):
    for _ in range(100):
        case = client.get(f"/api/cases/{case_id}").json()
        if case["status"] in statuses:
            return case
        time.sleep(0.1)
    raise AssertionError(case["status"])


def test_unknown_ids_return_404(client):
    assert client.get("/api/cases/case_nope").status_code == 404
    assert client.get("/api/businesses/biz_nope").status_code == 404
    assert client.post("/api/policy/cycles", json={"business_id": "biz_nope"}).status_code == 404


def test_report_only_for_released_results_and_reject_withholds(client):
    case = finished(client, client.post("/api/cases", json={
        "business_id": "biz_cafe", "document_ids": ["doc_coffee"]}).json()["case_id"])
    assert case["status"] == "PendingHumanReview"
    assert client.get(f"/api/cases/{case['case_id']}/report").status_code == 409
    assert client.get(f"/api/cases/{case['case_id']}/report.pdf").status_code == 409
    case = client.post(f"/api/cases/{case['case_id']}/review",
                       json={"decision": "reject", "comment": "Evidence insufficient."}).json()
    assert case["status"] == "Withheld"
    assert client.get(f"/api/cases/{case['case_id']}/report.pdf").status_code == 409
    # a decided case cannot be reviewed again
    again = client.post(f"/api/cases/{case['case_id']}/review", json={"decision": "approve"})
    assert again.status_code == 409


def test_reviewer_can_ask_for_more_information(client):
    case = finished(client, client.post("/api/cases", json={
        "business_id": "biz_cafe", "document_ids": ["doc_coffee"]}).json()["case_id"])
    case = client.post(f"/api/cases/{case['case_id']}/review",
                       json={"decision": "more_information", "comment": "Upload the signed version."}).json()
    assert case["status"] == "PendingInformation"
    assert case["missing_information"] == ["Upload the signed version."]


def test_live_events_cover_every_agent(client):
    case = finished(client, client.post("/api/cases", json={
        "business_id": "biz_cafe", "document_ids": ["doc_coffee"], "website": "demo://harbourbean"}).json()["case_id"])
    events = event_bus.history(case["case_id"])  # what the SSE endpoint replays to a new subscriber
    modules = {e.module.value for e in events}
    assert {"manager", "policy", "contract", "cyber", "risk"} <= modules
    stages = [e.stage for e in events]
    assert "Extracting" in stages and "Checking" in stages


def test_empty_and_unsupported_uploads_are_rejected(client):
    empty = client.post("/api/businesses/biz_cafe/documents/file", data={"doc_type": "contract"},
                        files={"file": ("blank.txt", b"   ")})
    assert empty.status_code == 422
    exe = client.post("/api/businesses/biz_cafe/documents/file", data={"doc_type": "contract"},
                      files={"file": ("tool.exe", b"MZ\x90\x00")})
    assert exe.status_code == 422


def test_case_without_any_source_asks_for_information(client):
    case = finished(client, client.post("/api/cases", json={
        "business_id": "biz_cafe", "include_policy_outcomes": False}).json()["case_id"])
    assert case["status"] == "PendingInformation"
    assert any("at least one" in m for m in case["missing_information"])
