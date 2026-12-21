from dataclasses import dataclass
from typing import Annotated, cast

from fastapi import Depends, Request

from app.constants.auth import UserRole
from app.core.config import Settings
from app.core.errors import (
    ForbiddenError,
    NotAuthenticatedError,
    PasswordChangeRequiredError,
    RateLimitedError,
)
from app.core.rate_limit import RateLimitDecision, SlidingWindowLimiter, client_ip
from app.db.database import DatabaseServer
from app.db.models import User
from app.providers.chroma import VectorStoreServer
from app.providers.ollama import OllamaServer
from app.services.agent_service import AgentService
from app.services.auth import AuthService
from app.services.chats import ChatService
from app.services.documents import DocumentService
from app.services.graph_build import GraphBuildService
from app.services.graph_search import GraphSearchService
from app.services.mail_health import MailHealth
from app.services.messages import MessageService
from app.services.password_reset import PasswordResetMailer, PasswordResetService
from app.services.projects import ProjectService
from app.services.registration import RegistrationService, VerificationCodeMailer
from app.services.search import SearchService
from app.services.stats import StatsService
from app.services.users import UserService
from app.workers.job_runner import JobRunner

BEARER_SCHEME = "bearer"


@dataclass(frozen=True)
class RateLimiters:
    login_by_ip: SlidingWindowLimiter
    login_by_email: SlidingWindowLimiter
    refresh_by_ip: SlidingWindowLimiter
    register_by_ip: SlidingWindowLimiter
    register_by_email: SlidingWindowLimiter
    verify_by_ip: SlidingWindowLimiter
    verify_by_email: SlidingWindowLimiter
    forgot_by_ip: SlidingWindowLimiter
    forgot_by_email: SlidingWindowLimiter
    reset_by_ip: SlidingWindowLimiter
    api_by_user: SlidingWindowLimiter
    upload_by_user: SlidingWindowLimiter
    message_by_user: SlidingWindowLimiter


def get_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def get_ollama(request: Request) -> OllamaServer:
    return cast(OllamaServer, request.app.state.ollama)


def get_database(request: Request) -> DatabaseServer:
    return cast(DatabaseServer, request.app.state.database)


def get_vector_store(request: Request) -> VectorStoreServer:
    return cast(VectorStoreServer, request.app.state.vector_store)


def get_auth_service(request: Request) -> AuthService:
    return cast(AuthService, request.app.state.auth_service)


def get_user_service(request: Request) -> UserService:
    return cast(UserService, request.app.state.user_service)


def get_project_service(request: Request) -> ProjectService:
    return cast(ProjectService, request.app.state.project_service)


def get_document_service(request: Request) -> DocumentService:
    return cast(DocumentService, request.app.state.document_service)


def get_search_service(request: Request) -> SearchService:
    return cast(SearchService, request.app.state.search_service)


def get_agent_service(request: Request) -> AgentService:
    return cast(AgentService, request.app.state.agent_service)


def get_graph_build_service(request: Request) -> GraphBuildService:
    return cast(GraphBuildService, request.app.state.graph_build_service)


def get_graph_search_service(request: Request) -> GraphSearchService:
    return cast(GraphSearchService, request.app.state.graph_search_service)


def get_job_runner(request: Request) -> JobRunner:
    return cast(JobRunner, request.app.state.job_runner)


def get_chat_service(request: Request) -> ChatService:
    return cast(ChatService, request.app.state.chat_service)


def get_message_service(request: Request) -> MessageService:
    return cast(MessageService, request.app.state.message_service)


def get_stats_service(request: Request) -> StatsService:
    return cast(StatsService, request.app.state.stats_service)


def get_password_reset_service(request: Request) -> PasswordResetService:
    return cast(PasswordResetService, request.app.state.password_reset_service)


def get_password_reset_mailer(request: Request) -> PasswordResetMailer:
    return cast(PasswordResetMailer, request.app.state.password_reset_mailer)


def get_registration_service(request: Request) -> RegistrationService:
    return cast(RegistrationService, request.app.state.registration_service)


def get_verification_mailer(request: Request) -> VerificationCodeMailer:
    return cast(VerificationCodeMailer, request.app.state.verification_mailer)


def get_mail_health(request: Request) -> MailHealth:
    return cast(MailHealth, request.app.state.mail_health)


def get_limiters(request: Request) -> RateLimiters:
    return cast(RateLimiters, request.app.state.limiters)


SettingsDep = Annotated[Settings, Depends(get_settings)]
OllamaDep = Annotated[OllamaServer, Depends(get_ollama)]
DatabaseDep = Annotated[DatabaseServer, Depends(get_database)]
VectorStoreDep = Annotated[VectorStoreServer, Depends(get_vector_store)]
AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
UserServiceDep = Annotated[UserService, Depends(get_user_service)]
ProjectServiceDep = Annotated[ProjectService, Depends(get_project_service)]
ChatServiceDep = Annotated[ChatService, Depends(get_chat_service)]
MessageServiceDep = Annotated[MessageService, Depends(get_message_service)]
StatsServiceDep = Annotated[StatsService, Depends(get_stats_service)]
DocumentServiceDep = Annotated[DocumentService, Depends(get_document_service)]
AgentServiceDep = Annotated[AgentService, Depends(get_agent_service)]
SearchServiceDep = Annotated[SearchService, Depends(get_search_service)]
GraphBuildServiceDep = Annotated[GraphBuildService, Depends(get_graph_build_service)]
GraphSearchServiceDep = Annotated[GraphSearchService, Depends(get_graph_search_service)]
JobRunnerDep = Annotated[JobRunner, Depends(get_job_runner)]
LimitersDep = Annotated[RateLimiters, Depends(get_limiters)]
MailHealthDep = Annotated[MailHealth, Depends(get_mail_health)]
PasswordResetServiceDep = Annotated[PasswordResetService, Depends(get_password_reset_service)]
PasswordResetMailerDep = Annotated[PasswordResetMailer, Depends(get_password_reset_mailer)]
RegistrationServiceDep = Annotated[RegistrationService, Depends(get_registration_service)]
VerificationMailerDep = Annotated[VerificationCodeMailer, Depends(get_verification_mailer)]


def trace_id_of(request: Request) -> str | None:
    trace_id = request.scope.get("state", {}).get("trace_id")
    return str(trace_id) if trace_id else None


def caller_address(request: Request, settings: Settings) -> str:
    return client_ip(
        peer=request.client.host if request.client else None,
        forwarded_for=request.headers.get("x-forwarded-for"),
        trust_proxy=settings.trust_proxy_headers,
    )


def enforce(decision: RateLimitDecision) -> None:
    if not decision.allowed:
        raise RateLimitedError(decision.retry_after_seconds)


def _bearer_token(request: Request) -> str:
    """Exactly one 'Authorization: Bearer <token>' header, or the caller is not authenticated."""
    values = request.headers.getlist("authorization")
    if len(values) != 1:
        raise NotAuthenticatedError("Expected exactly one Authorization header.")
    parts = values[0].split(" ")
    if len(parts) != 2 or parts[0].lower() != BEARER_SCHEME or not parts[1]:
        raise NotAuthenticatedError("Expected 'Authorization: Bearer <token>'.")
    return parts[1]


def authenticated_user(request: Request, auth: AuthServiceDep) -> User:
    """The logged-in user. Used directly only by routes a forced-password-change user may call."""
    return auth.authenticate(_bearer_token(request))


def current_user(user: Annotated[User, Depends(authenticated_user)]) -> User:
    if user.must_change_password:
        raise PasswordChangeRequiredError("The password must be changed first.")
    return user


def require_admin(user: Annotated[User, Depends(current_user)]) -> User:
    if user.role != UserRole.ADMIN:
        raise ForbiddenError("Administrator role required.")
    return user


AuthenticatedUser = Annotated[User, Depends(authenticated_user)]
CurrentUser = Annotated[User, Depends(current_user)]
AdminUser = Annotated[User, Depends(require_admin)]


def limit_api_calls(user: CurrentUser, limiters: LimitersDep) -> None:
    """One shared allowance per signed-in user across the routes that use this."""
    enforce(limiters.api_by_user.hit(str(user.id)))


def limit_uploads(user: CurrentUser, limiters: LimitersDep) -> None:
    """Uploads cost far more than other calls, so they have their own smaller allowance."""
    enforce(limiters.upload_by_user.hit(str(user.id)))


def limit_messages(user: CurrentUser, limiters: LimitersDep) -> None:
    """Every question costs a model run, so questions have their own smaller allowance."""
    enforce(limiters.message_by_user.hit(str(user.id)))
