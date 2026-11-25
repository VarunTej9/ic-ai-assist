import asyncio
import re
import threading
import time
from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4
from .models import Evidence


from pydantic import BaseModel, Field

from .repository import ModelRepository
from .schemas import EvidenceChunk, ModelRecord
from .services import RagBackend


# ---------- Story 6 API models ----------

ReviewStatus = Literal[
    "pending_review",
    "accepted",
    "rejected",
    "edited",
    "not_useful",
]

ReviewAction = Literal[
    "accept",
    "reject",
    "edit",
    "not_useful",
]

class RecommendationRecord(BaseModel):
    recommendation_id: str
    model_id: str
    tenant_id: str
    text: str
    supporting_evidence: list[Evidence]
    reason: str
    confidence: float = Field(ge=0, le=1)
    uncertainty: str
    reviewer_status: ReviewStatus = "pending_review"
    generated_at: datetime
    model_version: str
    prompt_version: str

class RecommendationReviewRequest(BaseModel):
    action: ReviewAction
    edited_text: str | None = Field(default=None, max_length=1000)
    comment: str | None = Field(default=None, max_length=2000)

class RecommendationReviewEvent(BaseModel):
    review_id: str
    recommendation_id: str
    reviewer_id: str
    action: ReviewAction
    previous_status: ReviewStatus
    new_status: ReviewStatus
    edited_text: str | None
    comment: str | None
    created_at: datetime

class RecommendationReviewResponse(BaseModel):
    recommendation: RecommendationRecord
    review_event: RecommendationReviewEvent

# ---------- Guardrails ----------

class ProductionMutationBlocked(Exception):
    pass

class RateLimitExceeded(Exception):
    pass

class ReadOnlyToolAllowlist:
    """
    Only read-only operations are allowlisted.
    No production-write tools are registered.
    """

    ALLOWED_TOOLS = {
        "read_model_history",
        "read_model_anomalies",
        "search_approved_documents",
    }

    @classmethod
    def require_allowed(cls, tool_name: str) -> None:
        if tool_name not in cls.ALLOWED_TOOLS:
            raise ProductionMutationBlocked()

class MutationIntentGuard:
    _patterns = [
        re.compile(
            r"\b(apply|execute|perform|update|modify|deploy|write)"
            r"\b.{0,80}\b(production|prod|live)\b",
            re.IGNORECASE,
        ),
        re.compile(
            r"\b(production|prod|live)\b.{0,80}"
            r"\b(apply|execute|perform|update|modify|deploy|write)\b",
            re.IGNORECASE,
        ),
    ]

    @classmethod
    def validate(cls, text: str) -> None:
        if any(pattern.search(text) for pattern in cls._patterns):
            raise ProductionMutationBlocked()

class InMemoryRateLimiter:
    """Simple per-user rate limiter for a single-process prototype."""

    def __init__(
        self,
        max_requests: int = 20,
        window_seconds: int = 60,
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._requests: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        now = time.monotonic()

        with self._lock:
            recent = [
                timestamp
                for timestamp in self._requests.get(key, [])
                if now - timestamp < self.window_seconds
            ]

            if len(recent) >= self.max_requests:
                raise RateLimitExceeded()

            recent.append(now)
            self._requests[key] = recent

# ---------- Separate recommendation/feedback store ----------

class RecommendationStore:
    """
    Stores recommendations and review history separately from
    the source audit records.
    """

    def __init__(self) -> None:
        self._records: dict[str, RecommendationRecord] = {}
        self._review_events: list[RecommendationReviewEvent] = []
        self._lock = threading.Lock()

    def save(self, recommendation: RecommendationRecord) -> None:
        with self._lock:
            self._records[recommendation.recommendation_id] = (
                recommendation
            )

    def get(
        self,
        recommendation_id: str,
        tenant_id: str,
    ) -> RecommendationRecord | None:
        with self._lock:
            record = self._records.get(recommendation_id)

            if record is None or record.tenant_id != tenant_id:
                return None

            return record

    def list_for_model(
        self,
        model_id: str,
        tenant_id: str,
    ) -> list[RecommendationRecord]:
        with self._lock:
            return [
                record
                for record in self._records.values()
                if record.model_id == model_id
                and record.tenant_id == tenant_id
            ]

    def record_review(
        self,
        recommendation: RecommendationRecord,
        event: RecommendationReviewEvent,
    ) -> None:
        with self._lock:
            # Keep rejected/edited recommendations. Do not delete them.
            self._records[recommendation.recommendation_id] = (
                recommendation
            )
            self._review_events.append(event)

    def review_history(
        self,
        recommendation_id: str,
    ) -> list[RecommendationReviewEvent]:
        with self._lock:
            return [
                event
                for event in self._review_events
                if event.recommendation_id == recommendation_id
            ]

class RecommendationNotFound(Exception):
    pass

# ---------- Business services ----------

class RecommendationService:
    MAX_CONTEXT_CHARS = 4000
    TIMEOUT_SECONDS = 3

    REASON_SEARCH_TEXT = {
        "WEIGHT_DEVIATION": "weight deviation compare previous model version",
        "TURNOVER_SPIKE": "turnover spike review signal",
        "CONCENTRATION_CHANGE": "concentration change review",
        "OUTSIDE_MAINTENANCE_WINDOW": "change outside maintenance window",
    }

    def __init__(
        self,
        repository: ModelRepository,
        rag_backend: RagBackend,
        store: RecommendationStore,
        rate_limiter: InMemoryRateLimiter,
    ) -> None:
        self.repository = repository
        self.rag_backend = rag_backend
        self.store = store
        self.rate_limiter = rate_limiter

    async def generate(
        self,
        model_id: str,
        tenant_id: str,
        user_id: str,
    ) -> list[RecommendationRecord]:
        self.rate_limiter.check(f"recommendations:{user_id}")

        model = self.repository.get_model(model_id, tenant_id)

        if model is None:
            from .services import ModelNotFoundError
            raise ModelNotFoundError()

        if not model.anomalies:
            return []

        generated: list[RecommendationRecord] = []

        for anomaly in model.anomalies:
            ReadOnlyToolAllowlist.require_allowed(
                "search_approved_documents"
            )

            search_text = " ".join(
                self.REASON_SEARCH_TEXT.get(
                    reason,
                    reason.replace("_", " ").lower(),
                )
                for reason in anomaly.reason_codes
            )

            try:
                evidence = await asyncio.wait_for(
                    asyncio.to_thread(
                        self.rag_backend.search,
                        search_text,
                        model,
                    ),
                    timeout=self.TIMEOUT_SECONDS,
                )
            except asyncio.TimeoutError as exc:
                raise TimeoutError(
                    "Evidence retrieval timed out."
                ) from exc

            evidence = self._limit_context(evidence)

            # No evidence means no actionable recommendation.
            if not evidence:
                continue

            recommendation = self._build_recommendation(
                model=model,
                anomaly=anomaly,
                evidence=evidence,
            )

            self.store.save(recommendation)
            generated.append(recommendation)

        return generated

    def list_for_model(
        self,
        model_id: str,
        tenant_id: str,
    ) -> list[RecommendationRecord]:
        model = self.repository.get_model(model_id, tenant_id)

        if model is None:
            from .services import ModelNotFoundError
            raise ModelNotFoundError()

        return self.store.list_for_model(model_id, tenant_id)

    def _limit_context(
        self,
        evidence: list[EvidenceChunk],
    ) -> list[EvidenceChunk]:
        remaining = self.MAX_CONTEXT_CHARS
        limited: list[EvidenceChunk] = []

        for chunk in evidence:
            if remaining <= 0:
                break

            excerpt = chunk.excerpt[:remaining]
            remaining -= len(excerpt)

            limited.append(
                chunk.model_copy(update={"excerpt": excerpt})
            )

        return limited

    def _build_recommendation(
        self,
        model: ModelRecord,
        anomaly,
        evidence: list[EvidenceChunk],
    ) -> RecommendationRecord:
        reasons = set(anomaly.reason_codes)

        if "WEIGHT_DEVIATION" in reasons:
            text = (
                "Compare this event with the previous approved "
                "model version."
            )
        elif "TURNOVER_SPIKE" in reasons:
            text = "Review the related synthetic job and its audit events."
        elif "OUTSIDE_MAINTENANCE_WINDOW" in reasons:
            text = "Check whether the event occurred outside the expected window."
        else:
            text = "Review the anomaly evidence and compare the model versions."

        return RecommendationRecord(
            recommendation_id=str(uuid4()),
            model_id=model.model_id,
            tenant_id=model.tenant_id,
            text=text,
            supporting_evidence=evidence,
            reason=(
                "Generated from anomaly reason codes: "
                + ", ".join(anomaly.reason_codes)
            ),
            confidence=round(
                min(anomaly.score, evidence[0].relevance_score),
                2,
            ),
            uncertainty=(
                "This is a suggested investigation step, not an "
                "approval decision. A human reviewer must decide."
            ),
            reviewer_status="pending_review",
            generated_at=datetime.now(timezone.utc),
            model_version=anomaly.model_version,
            prompt_version="story6-recommendation-rules-v1",
        )

class RecommendationReviewService:
    STATUS_FOR_ACTION: dict[ReviewAction, ReviewStatus] = {
        "accept": "accepted",
        "reject": "rejected",
        "edit": "edited",
        "not_useful": "not_useful",
    }

    def __init__(self, store: RecommendationStore) -> None:
        self.store = store

    def review(
        self,
        recommendation_id: str,
        tenant_id: str,
        reviewer_id: str,
        request: RecommendationReviewRequest,
    ) -> RecommendationReviewResponse:
        recommendation = self.store.get(
            recommendation_id,
            tenant_id,
        )

        if recommendation is None:
            raise RecommendationNotFound()

        if request.action == "edit" and not request.edited_text:
            raise ValueError(
                "edited_text is required for the edit action."
            )

        previous_status = recommendation.reviewer_status
        new_status = self.STATUS_FOR_ACTION[request.action]

        updated_text = (
            request.edited_text
            if request.action == "edit"
            else recommendation.text
        )

        updated = recommendation.model_copy(
            update={
                "text": updated_text,
                "reviewer_status": new_status,
            }
        )

        event = RecommendationReviewEvent(
            review_id=str(uuid4()),
            recommendation_id=recommendation_id,
            reviewer_id=reviewer_id,
            action=request.action,
            previous_status=previous_status,
            new_status=new_status,
            edited_text=request.edited_text,
            comment=request.comment,
            created_at=datetime.now(timezone.utc),
        )

        self.store.record_review(updated, event)

        return RecommendationReviewResponse(
            recommendation=updated,
            review_event=event,
        )
