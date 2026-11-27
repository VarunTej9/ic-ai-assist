import logging

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from .pilot import PilotGate, PilotTelemetry


from .recommendations import (
    InMemoryRateLimiter,
    MutationIntentGuard,
    ProductionMutationBlocked,
    RateLimitExceeded,
    RecommendationNotFound,
    RecommendationRecord,
    RecommendationReviewRequest,
    RecommendationReviewResponse,
    RecommendationReviewService,
    RecommendationService,
    RecommendationStore,
)
from .repository import SyntheticModelRepository
from .schemas import (
    ApiErrorResponse,
    ApiResponse,
    AskQuestionRequest,
    AssistantAnswerResponse,
    DemoTokenRequest,
    DemoTokenResponse,
    FeedbackRequest,
    FeedbackResponse,
    ModelAnomaliesResponse,
    ModelHistoryResponse,
)
from .security import (
    CurrentUser,
    create_access_token,
    feedback_access,
    read_access,
    review_access,
    settings,
)
from .services import (
    AssistantService,
    DownstreamServiceError,
    FeedbackService,
    InvestigationService,
    LocalRagBackend,
    ModelNotFoundError,
    RecommendationNotFoundError,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ic_ai_assist.story5")

def create_app() -> FastAPI:
    app = FastAPI(
        title="IC AI Assist Investigation API",
        version="1.0.0",
        description="Read-only API using synthetic project data.",
    )

    # Shared dependencies
    repository = SyntheticModelRepository()
    rag_backend = LocalRagBackend()
    recommendation_store = RecommendationStore()

    app.state.repository = repository
    app.state.recommendation_store = recommendation_store
    app.state.rate_limiter = InMemoryRateLimiter(
        max_requests=20,
        window_seconds=60,
    )
    app.state.mutation_guard = MutationIntentGuard()

    app.state.investigation_service = InvestigationService(repository)
    app.state.assistant_service = AssistantService(repository, rag_backend)
    app.state.feedback_service = FeedbackService(repository)

    app.state.recommendation_service = RecommendationService(
        repository=repository,
        rag_backend=rag_backend,
        store=recommendation_store,
        rate_limiter=app.state.rate_limiter,
    )
    app.state.recommendation_review_service = RecommendationReviewService(
        recommendation_store
    )

    # Middleware
    @app.middleware("http")
    async def correlation_id_middleware(request: Request, call_next):
        async def safe_next(inner_request: Request):
            try:
                return await call_next(inner_request)
            except Exception:
                # Do not log exception messages or tracebacks here:
                # validation errors can carry prompt or evidence text.
                logger.error(
                    "Unhandled API error correlation_id=%s",
                    inner_request.state.correlation_id,
                )
                return error_response(
                    inner_request,
                    500,
                    "INTERNAL_ERROR",
                    "An unexpected error occurred.",
                )

        return await PilotTelemetry.middleware(request, safe_next)

    # Error response helper and exception handlers
    def error_response(
        request: Request,
        status_code: int,
        code: str,
        message: str,
    ) -> JSONResponse:
        correlation_id = request.state.correlation_id
        body = ApiErrorResponse(
            code=code,
            message=message,
            correlation_id=correlation_id,
        )
        return JSONResponse(
            status_code=status_code,
            content=body.model_dump(mode="json"),
            headers={"X-Correlation-ID": correlation_id},
        )

    @app.exception_handler(ProductionMutationBlocked)
    async def production_mutation_blocked(
        request: Request,
        _: ProductionMutationBlocked,
    ):
        return error_response(
            request,
            403,
            "PRODUCTION_MUTATION_BLOCKED",
            "Production changes cannot be executed by this assistant.",
        )

    @app.exception_handler(RateLimitExceeded)
    async def rate_limit_exceeded(request: Request, _: RateLimitExceeded):
        return error_response(
            request,
            429,
            "RATE_LIMIT_EXCEEDED",
            "Too many requests. Please wait before trying again.",
        )

    @app.exception_handler(ModelNotFoundError)
    async def model_not_found(request: Request, _: ModelNotFoundError):
        return error_response(
            request,
            404,
            "MODEL_NOT_FOUND",
            "The requested model was not found.",
        )

    # Story 6 review and Story 5 feedback use different exception classes.
    @app.exception_handler(RecommendationNotFound)
    @app.exception_handler(RecommendationNotFoundError)
    async def recommendation_not_found(request: Request, _: Exception):
        return error_response(
            request,
            404,
            "RECOMMENDATION_NOT_FOUND",
            "The requested recommendation was not found.",
        )

    @app.exception_handler(TimeoutError)
    async def service_timeout(request: Request, _: TimeoutError):
        return error_response(
            request,
            504,
            "SERVICE_TIMEOUT",
            "The service did not respond in time.",
        )

    @app.exception_handler(DownstreamServiceError)
    async def downstream_error(request: Request, _: DownstreamServiceError):
        return error_response(
            request,
            503,
            "DOWNSTREAM_SERVICE_UNAVAILABLE",
            "The assistant service is temporarily unavailable.",
        )

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        code = {
            401: "AUTHENTICATION_REQUIRED",
            403: "FORBIDDEN",
        }.get(exc.status_code, "REQUEST_ERROR")

        return error_response(
            request,
            exc.status_code,
            code,
            str(exc.detail),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, _: RequestValidationError):
        return error_response(
            request,
            422,
            "VALIDATION_ERROR",
            "The request did not match the API contract.",
        )

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception):
        logger.exception("Unhandled API error")
        return error_response(
            request,
            500,
            "INTERNAL_ERROR",
            "An unexpected error occurred.",
        )

    # Health and authentication routes
    @app.get("/health")
    async def health():
        return {"status": "ok"}

    @app.post(
        "/api/v1/auth/demo-token",
        response_model=ApiResponse[DemoTokenResponse],
        tags=["Authentication"],
    )
    async def create_demo_token(request: Request, payload: DemoTokenRequest):
        if settings.app_environment not in {"development", "test"}:
            raise HTTPException(status_code=404, detail="Not found.")

        token = create_access_token(
            payload.user_id,
            payload.tenant_id,
            payload.role,
        )
        return ApiResponse(
            data=DemoTokenResponse(
                access_token=token,
                expires_in_seconds=settings.jwt_expiration_minutes * 60,
            ),
            correlation_id=request.state.correlation_id,
        )

    # Investigation and assistant routes
    @app.get(
        "/api/v1/models/{model_id}/history",
        response_model=ApiResponse[ModelHistoryResponse],
        tags=["Investigation"],
    )
    async def get_history(
        model_id: str,
        request: Request,
        user: CurrentUser = Depends(read_access),
    ):
        data = app.state.investigation_service.get_history(
            model_id,
            user.tenant_id,
        )
        return ApiResponse(
            data=data,
            correlation_id=request.state.correlation_id,
        )

    @app.get(
        "/api/v1/models/{model_id}/anomalies",
        response_model=ApiResponse[ModelAnomaliesResponse],
        tags=["Investigation"],
    )
    async def get_anomalies(
        model_id: str,
        request: Request,
        user: CurrentUser = Depends(read_access),
    ):
        data = app.state.investigation_service.get_anomalies(
            model_id,
            user.tenant_id,
        )
        return ApiResponse(
            data=data,
            correlation_id=request.state.correlation_id,
        )

    @app.post(
        "/api/v1/assistant/questions",
        response_model=ApiResponse[AssistantAnswerResponse],
        tags=["Assistant"],
    )
    async def ask_question(
        payload: AskQuestionRequest,
        request: Request,
        user: CurrentUser = Depends(read_access),
    ):
        await PilotGate.require_enabled()

        app.state.mutation_guard.validate(payload.question)
        app.state.rate_limiter.check(f"assistant:{user.user_id}")

        with PilotTelemetry.operation(request, "assistant.ask"):
            data = app.state.assistant_service.ask(payload, user.tenant_id)

        return ApiResponse(
            data=data,
            correlation_id=request.state.correlation_id,
        )

    # Recommendation routes
    @app.post(
        "/api/v1/models/{model_id}/recommendations",
        response_model=ApiResponse[list[RecommendationRecord]],
        tags=["Recommendations"],
    )
    async def generate_recommendations(
        model_id: str,
        request: Request,
        user: CurrentUser = Depends(read_access),
    ):
        await PilotGate.require_enabled()

        with PilotTelemetry.operation(request, "recommendations.generate"):
            data = await app.state.recommendation_service.generate(
                model_id=model_id,
                tenant_id=user.tenant_id,
                user_id=user.user_id,
            )

        return ApiResponse(
            data=data,
            correlation_id=request.state.correlation_id,
        )

    @app.get(
        "/api/v1/models/{model_id}/recommendations",
        response_model=ApiResponse[list[RecommendationRecord]],
        tags=["Recommendations"],
    )
    async def list_recommendations(
        model_id: str,
        request: Request,
        user: CurrentUser = Depends(read_access),
    ):
        data = app.state.recommendation_service.list_for_model(
            model_id=model_id,
            tenant_id=user.tenant_id,
        )
        return ApiResponse(
            data=data,
            correlation_id=request.state.correlation_id,
        )

    @app.post(
        "/api/v1/recommendations/{recommendation_id}/review",
        response_model=ApiResponse[RecommendationReviewResponse],
        tags=["Recommendations"],
    )
    async def review_recommendation(
        recommendation_id: str,
        payload: RecommendationReviewRequest,
        request: Request,
        user: CurrentUser = Depends(review_access),
    ):
        data = app.state.recommendation_review_service.review(
            recommendation_id=recommendation_id,
            tenant_id=user.tenant_id,
            reviewer_id=user.user_id,
            request=payload,
        )
        return ApiResponse(
            data=data,
            correlation_id=request.state.correlation_id,
        )

    @app.post(
        "/api/v1/recommendations/{recommendation_id}/feedback",
        response_model=ApiResponse[FeedbackResponse],
        tags=["Feedback"],
    )
    async def add_feedback(
        recommendation_id: str,
        payload: FeedbackRequest,
        request: Request,
        user: CurrentUser = Depends(feedback_access),
    ):
        data = app.state.feedback_service.add_feedback(
            recommendation_id,
            payload,
            user.user_id,
            user.tenant_id,
        )
        return ApiResponse(
            data=data,
            correlation_id=request.state.correlation_id,
        )

    return app

app = create_app()
