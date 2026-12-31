"""Login of the admins, and the part of the API that only they can use.

  POST   /api/admin/login   {"email", "password"} -> {"token", "email"}
  GET    /api/admin/me      -> {"email"}
  POST   /api/admin/logout  -> 204

The pages have their own files: documents.py, conversations.py, tickets.py and usage.py.

Every request except the login needs the header "Authorization: Bearer <token>".
Errors look like in the chat: {"detail": {"code"}}
  401 "wrong_login"        the email or the password is wrong; we do not say which one
  401 "not_logged_in"      no token, a wrong one, or the session is over
  429 "too_many_attempts"  with "retry_after_s"
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, SecretStr

from app import auth
from app.api import conversations, documents, tickets, usage
from app.limits import client_address
from app.logs import logger

# auto_error=False: we send our own 401 with a code.
Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]


def require_admin(request: Request, credentials: Credentials) -> str:
    """Returns the email of the admin who sent the request."""
    if credentials:
        with request.app.state.session_factory() as session:
            if email := auth.find_admin(session, credentials.credentials):
                return email
    raise HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        {"code": "not_logged_in"},
        headers={"WWW-Authenticate": "Bearer"},
    )


public_router = APIRouter(prefix="/api/admin", tags=["admin"])
# Every new admin address belongs on this router, so that nobody can forget the check.
router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


class Login(BaseModel):
    email: Annotated[str, Field(max_length=254)]
    # SecretStr prints as "**********", so the password cannot appear in a log by accident.
    password: Annotated[SecretStr, Field(min_length=1, max_length=auth.MAX_PASSWORD_LENGTH)]


@public_router.post("/login")
def login(body: Login, request: Request, response: Response) -> dict[str, str]:
    request_id = request.state.request_id
    try:
        token = auth.log_in(
            request.app.state.session_factory,
            client_address(request),
            body.email,
            body.password.get_secret_value(),
        )
    except auth.TooManyAttemptsError as error:
        logger.warning("login_blocked", extra={"fields": {"request_id": request_id}})
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            {"code": "too_many_attempts", "retry_after_s": error.retry_after_s},
            headers={"Retry-After": str(error.retry_after_s)},
        ) from None
    if token is None:
        # Without the email: people sometimes type the password into the wrong field.
        logger.warning("login_failed", extra={"fields": {"request_id": request_id}})
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, {"code": "wrong_login"})
    response.headers["Cache-Control"] = "no-store"
    return {"token": token, "email": auth.clean_email(body.email)}


@router.get("/me")
def me(email: Annotated[str, Depends(require_admin)]) -> dict[str, str]:
    return {"email": email}


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, credentials: Credentials) -> None:
    with request.app.state.session_factory.begin() as session:
        auth.log_out(session, credentials.credentials)


for page in (documents, conversations, tickets, usage):
    router.include_router(page.router)
