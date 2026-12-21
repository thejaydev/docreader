from fastapi import APIRouter, BackgroundTasks, Request, Response

from app.api.dependencies import (
    AuthenticatedUser,
    AuthServiceDep,
    LimitersDep,
    MailHealthDep,
    PasswordResetMailerDep,
    PasswordResetServiceDep,
    RegistrationServiceDep,
    SettingsDep,
    VerificationMailerDep,
    caller_address,
    enforce,
    trace_id_of,
)
from app.constants.auth import REFRESH_COOKIE_NAME, REFRESH_COOKIE_PATH
from app.core.config import Settings
from app.schemas.auth import (
    AuthOptionsResponse,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    RegisterRequest,
    RegistrationStartedResponse,
    ResendCodeRequest,
    ResetPasswordRequest,
    TokenResponse,
    VerifyRegistrationRequest,
)
from app.schemas.users import UserResponse
from app.services.auth import AuthResult
from app.services.registration import RegistrationStarted

router = APIRouter(prefix="/auth", tags=["auth"])


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"


def _set_refresh_cookie(response: Response, result: AuthResult, settings: Settings) -> None:
    response.set_cookie(
        REFRESH_COOKIE_NAME,
        result.refresh_token,
        max_age=result.refresh_max_age,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
    )


def _clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        REFRESH_COOKIE_NAME,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
    )


def _token_response(result: AuthResult, response: Response, settings: Settings) -> TokenResponse:
    _no_store(response)
    _set_refresh_cookie(response, result, settings)
    return TokenResponse(
        access_token=result.access_token,
        expires_in=result.expires_in,
        user=UserResponse.model_validate(result.user, from_attributes=True),
    )


@router.get("/options", response_model=AuthOptionsResponse)
def options(settings: SettingsDep) -> AuthOptionsResponse:
    """Which optional sign-in features are switched on, so pages only offer what works."""
    return AuthOptionsResponse(
        registration_enabled=settings.registration_enabled,
        password_reset_enabled=settings.password_reset_enabled,
    )


def _started_response(started: RegistrationStarted) -> RegistrationStartedResponse:
    return RegistrationStartedResponse(
        expires_in_seconds=started.expires_in_seconds,
        resend_after_seconds=started.resend_after_seconds,
    )


@router.post("/register", response_model=RegistrationStartedResponse, status_code=202)
def register(
    body: RegisterRequest,
    request: Request,
    background: BackgroundTasks,
    registration: RegistrationServiceDep,
    mailer: VerificationMailerDep,
    mail_health: MailHealthDep,
    settings: SettingsDep,
    limiters: LimitersDep,
) -> RegistrationStartedResponse:
    """Step one of sign-up: email a 6-digit code. Answers the same for any address."""
    address = caller_address(request, settings)
    enforce(limiters.register_by_ip.hit(address))
    enforce(limiters.register_by_email.hit(body.email))
    if settings.registration_enabled:
        mail_health.require_working()
    started = registration.start(
        body.email,
        body.password.get_secret_value(),
        ip=address,
        trace_id=trace_id_of(request),
    )
    if started.message is not None:
        background.add_task(mailer.deliver, started.message)
    return _started_response(started)


@router.post("/register/resend", response_model=RegistrationStartedResponse, status_code=202)
def resend_code(
    body: ResendCodeRequest,
    request: Request,
    background: BackgroundTasks,
    registration: RegistrationServiceDep,
    mailer: VerificationMailerDep,
    mail_health: MailHealthDep,
    settings: SettingsDep,
    limiters: LimitersDep,
) -> RegistrationStartedResponse:
    """Email a new code, after a short wait. Answers the same whether or not one was sent."""
    address = caller_address(request, settings)
    enforce(limiters.register_by_ip.hit(address))
    enforce(limiters.register_by_email.hit(body.email))
    if settings.registration_enabled:
        mail_health.require_working()
    started = registration.resend(body.email, ip=address, trace_id=trace_id_of(request))
    if started.message is not None:
        background.add_task(mailer.deliver, started.message)
    return _started_response(started)


@router.post("/register/verify", response_model=TokenResponse, status_code=201)
def verify_registration(
    body: VerifyRegistrationRequest,
    request: Request,
    response: Response,
    registration: RegistrationServiceDep,
    settings: SettingsDep,
    limiters: LimitersDep,
) -> TokenResponse:
    """Step two: the emailed code creates the account and signs it in."""
    address = caller_address(request, settings)
    enforce(limiters.verify_by_ip.hit(address))
    enforce(limiters.verify_by_email.hit(body.email))
    result = registration.verify(body.email, body.code, ip=address, trace_id=trace_id_of(request))
    return _token_response(result, response, settings)


@router.post("/forgot-password", status_code=202, response_class=Response)
def forgot_password(
    body: ForgotPasswordRequest,
    request: Request,
    background: BackgroundTasks,
    reset: PasswordResetServiceDep,
    mailer: PasswordResetMailerDep,
    mail_health: MailHealthDep,
    settings: SettingsDep,
    limiters: LimitersDep,
) -> Response:
    """Email a one-time reset link. The answer is the same whether or not the account exists."""
    address = caller_address(request, settings)
    enforce(limiters.forgot_by_ip.hit(address))
    enforce(limiters.forgot_by_email.hit(body.email))
    if settings.password_reset_enabled:
        mail_health.require_working()
    message = reset.request(body.email, ip=address, trace_id=trace_id_of(request))
    if message is not None:
        background.add_task(mailer.deliver, message)
    return Response(status_code=202)


@router.post("/reset-password", status_code=204, response_class=Response)
def reset_password(
    body: ResetPasswordRequest,
    request: Request,
    reset: PasswordResetServiceDep,
    settings: SettingsDep,
    limiters: LimitersDep,
) -> Response:
    """Set a new password with a valid reset link. Every session of the account is ended."""
    address = caller_address(request, settings)
    enforce(limiters.reset_by_ip.hit(address))
    reset.complete(
        body.token,
        body.new_password.get_secret_value(),
        ip=address,
        trace_id=trace_id_of(request),
    )
    response = Response(status_code=204)
    _no_store(response)
    return response


@router.post("/login", response_model=TokenResponse)
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    auth: AuthServiceDep,
    settings: SettingsDep,
    limiters: LimitersDep,
) -> TokenResponse:
    """Exchange an email and password for an access token and a refresh cookie."""
    address = caller_address(request, settings)
    enforce(limiters.login_by_ip.hit(address))
    enforce(limiters.login_by_email.hit(body.email))
    result = auth.login(
        body.email,
        body.password.get_secret_value(),
        ip=address,
        trace_id=trace_id_of(request),
    )
    return _token_response(result, response, settings)


@router.post("/refresh", response_model=TokenResponse)
def refresh(
    request: Request,
    response: Response,
    auth: AuthServiceDep,
    settings: SettingsDep,
    limiters: LimitersDep,
) -> TokenResponse:
    """Rotate the refresh cookie and issue a new access token."""
    address = caller_address(request, settings)
    enforce(limiters.refresh_by_ip.hit(address))
    result = auth.refresh(
        request.cookies.get(REFRESH_COOKIE_NAME), ip=address, trace_id=trace_id_of(request)
    )
    return _token_response(result, response, settings)


@router.post("/logout", status_code=204, response_class=Response)
def logout(request: Request, auth: AuthServiceDep, settings: SettingsDep) -> Response:
    """End this device's session. Works with only the cookie, so an expired token can log out."""
    auth.logout(
        request.cookies.get(REFRESH_COOKIE_NAME),
        ip=caller_address(request, settings),
        trace_id=trace_id_of(request),
    )
    response = Response(status_code=204)
    _clear_refresh_cookie(response, settings)
    return response


@router.get("/me", response_model=UserResponse)
def me(user: AuthenticatedUser, response: Response) -> UserResponse:
    """The logged-in user. Also open to users who still have to change their password."""
    _no_store(response)
    return UserResponse.model_validate(user, from_attributes=True)


@router.post("/change-password", response_model=TokenResponse)
def change_password(
    body: ChangePasswordRequest,
    request: Request,
    response: Response,
    user: AuthenticatedUser,
    auth: AuthServiceDep,
    settings: SettingsDep,
) -> TokenResponse:
    """Change your own password. Other devices are signed out; this one gets a fresh session."""
    result = auth.change_password(
        user.id,
        body.current_password.get_secret_value(),
        body.new_password.get_secret_value(),
        ip=caller_address(request, settings),
        trace_id=trace_id_of(request),
    )
    return _token_response(result, response, settings)
