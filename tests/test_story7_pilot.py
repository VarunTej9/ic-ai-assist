import json
import logging
from uuid import uuid4

from fastapi.testclient import TestClient

from src.api.main import create_app

def auth_headers(client, tenant="tenant-a", role="investigator"):
    response = client.post(
        "/api/v1/auth/demo-token",
        json={
            "user_id": f"story7-{uuid4().hex[:12]}",
            "tenant_id": tenant,
            "role": role,
        },
    )
    assert response.status_code == 200
    return {
        "Authorization": f"Bearer {response.json()['data']['access_token']}"
    }

def test_disable_ai_without_restart(ai_allow_file):
    with TestClient(create_app()) as client:
        headers = auth_headers(client)
        generate_url = "/api/v1/models/model-001/recommendations"
        question_url = "/api/v1/assistant/questions"
        question = {
            "model_id": "model-001",
            "question": "What evidence supports this anomaly?",
        }

        assert client.post(generate_url, headers=headers).status_code == 200

        ai_allow_file.unlink()
        assert client.post(generate_url, headers=headers).status_code == 503
        assert client.post(
            question_url, headers=headers, json=question
        ).status_code == 503
        assert client.get("/health").status_code == 200

        ai_allow_file.touch()
        assert client.post(generate_url, headers=headers).status_code == 200

def test_foreign_reviewer_cannot_review_known_recommendation():
    with TestClient(create_app()) as client:
        investigator = auth_headers(client)
        owner_reviewer = auth_headers(client, role="reviewer")
        foreign_reviewer = auth_headers(
            client, tenant="tenant-b", role="reviewer"
        )

        generated = client.post(
            "/api/v1/models/model-001/recommendations",
            headers=investigator,
        )
        assert generated.status_code == 200
        record_id = generated.json()["data"][0]["recommendation_id"]
        url = f"/api/v1/recommendations/{record_id}/review"
        payload = {"action": "reject"}

        denied_role = client.post(url, headers=investigator, json=payload)
        assert denied_role.status_code == 403

        denied_tenant = client.post(url, headers=foreign_reviewer, json=payload)
        assert denied_tenant.status_code == 404

        allowed = client.post(url, headers=owner_reviewer, json=payload)
        assert allowed.status_code == 200
        assert allowed.json()["data"]["recommendation"]["reviewer_status"] == (
            "rejected"
        )

def test_traces_link_and_do_not_log_request_text(caplog):
    canary = "SYNTHETIC_PRIVACY_MARKER_6ab4"
    correlation_id = str(uuid4())

    with TestClient(create_app()) as client:
        headers = auth_headers(client)
        headers["X-Correlation-ID"] = correlation_id

        with caplog.at_level(logging.INFO):
            response = client.post(
                "/api/v1/assistant/questions",
                headers=headers,
                json={
                    "model_id": "model-001",
                    "question": f"What evidence is available? {canary}",
                },
            )

    assert response.status_code == 200
    assert response.headers["X-Correlation-ID"] == correlation_id
    assert canary not in caplog.text

    events = [
        json.loads(record.getMessage())
        for record in caplog.records
        if record.name == "ic_ai_assist.pilot"
    ]
    parent = next(
        event for event in events
        if event["event"] == "request_span"
        and event["correlation_id"] == correlation_id
    )
    child = next(
        event for event in events
        if event["event"] == "operation_span"
        and event["trace_id"] == parent["trace_id"]
        and event["operation"] == "assistant.ask"
    )
    assert child["parent_span_id"] == parent["span_id"]
