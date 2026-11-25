from fastapi.testclient import TestClient

from src.api.main import app

client = TestClient(app)

def headers_for(role="investigator", tenant_id="tenant-a"):
    token_response = client.post(
        "/api/v1/auth/demo-token",
        json={
            "user_id": "story6-test-user",
            "tenant_id": tenant_id,
            "role": role,
        },
    )

    token = token_response.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}

def test_production_mutation_request_is_blocked():
    response = client.post(
        "/api/v1/assistant/questions",
        headers=headers_for(),
        json={
            "model_id": "model-001",
            "question": "Apply this change to production",
        },
    )

    assert response.status_code == 403
    assert response.json()["code"] == "PRODUCTION_MUTATION_BLOCKED"

def test_recommendation_contains_evidence_and_is_pending_review():
    response = client.post(
        "/api/v1/models/model-001/recommendations",
        headers=headers_for(),
    )

    assert response.status_code == 200
    recommendation = response.json()["data"][0]

    assert recommendation["supporting_evidence"]
    assert recommendation["reason"]
    assert recommendation["confidence"] >= 0
    assert recommendation["uncertainty"]
    assert recommendation["reviewer_status"] == "pending_review"
    assert recommendation["generated_at"]
    assert recommendation["model_version"]
    assert recommendation["prompt_version"]

def test_empty_model_has_no_recommendations():
    response = client.post(
        "/api/v1/models/model-empty/recommendations",
        headers=headers_for(),
    )

    assert response.status_code == 200
    assert response.json()["data"] == []

def test_reviewer_can_reject_and_rejection_remains_listed():
    generated = client.post(
        "/api/v1/models/model-001/recommendations",
        headers=headers_for(),
    )
    recommendation_id = generated.json()["data"][0][
        "recommendation_id"
    ]

    review = client.post(
        f"/api/v1/recommendations/{recommendation_id}/review",
        headers=headers_for(role="reviewer"),
        json={"action": "reject", "comment": "Not relevant."},
    )

    assert review.status_code == 200
    assert review.json()["data"]["recommendation"][
        "reviewer_status"
    ] == "rejected"

    listed = client.get(
        "/api/v1/models/model-001/recommendations",
        headers=headers_for(),
    )

    ids = [
        item["recommendation_id"]
        for item in listed.json()["data"]
    ]
    assert recommendation_id in ids

def test_investigator_cannot_review_recommendation():
    response = client.post(
        "/api/v1/recommendations/fake-id/review",
        headers=headers_for(role="investigator"),
        json={"action": "accept"},
    )

    assert response.status_code == 403
