"""Admin login: password hashes, sessions, and a limit against guessing passwords.

After a login the browser gets a random token and sends it with every request. We do not use a
cookie: the website and the API are different sites, and many phones block cookies between sites.
"""

import hashlib
import secrets
from datetime import timedelta
from threading import Semaphore

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import AdminSession, LoginAttempt, User

SESSION_LENGTH = timedelta(hours=12)
MAX_ATTEMPTS = 5
ATTEMPT_WINDOW = timedelta(minutes=15)
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 200
# Not the same number as in limits.py, so a login never waits for the chat.
LOCK = 10_000_000_001

# Argon2id is slow and needs memory on purpose: that makes guessing from a stolen hash expensive.
# 19 MiB and 2 rounds is a common recommendation, and small enough for our server.
_hasher = PasswordHasher(time_cost=2, memory_cost=19 * 1024, parallelism=1)
# Many logins at the same moment must not fill the memory of the server.
_hashing = Semaphore(2)
# For an unknown email we check this one, so the answer takes as long as for a real account.
_NOBODY = _hasher.hash(secrets.token_urlsafe(32))


class TooManyAttemptsError(Exception):
    def __init__(self, retry_after_s: int) -> None:
        super().__init__("Too many login attempts")
        self.retry_after_s = retry_after_s


def clean_email(email: str) -> str:
    return email.strip().lower().replace("\x00", "?")  # Postgres refuses this character.


def set_admin(session: Session, email: str, password: str) -> bool:
    """Creates an admin, or changes the password of an existing one. True if it is a new one."""
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise ValueError(
            f"The password needs {MIN_PASSWORD_LENGTH} to {MAX_PASSWORD_LENGTH} characters."
        )
    email = clean_email(email)
    password_hash = _hasher.hash(_to_bytes(password))
    user = session.scalar(select(User).filter_by(email=email))
    if user is None:
        session.add(User(email=email, password_hash=password_hash))
        return True
    user.password_hash = password_hash
    # Whoever knew the old password must be out at once.
    session.execute(delete(AdminSession).filter_by(user_id=user.id))
    return False


def log_in(
    session_factory: sessionmaker[Session], address: str, email: str, password: str
) -> str | None:
    """Returns the token of a new session, or None if the email or the password is wrong."""
    # Saved before we check the password, in its own transaction: a failed login must count.
    with session_factory.begin() as session:
        _count_attempt(session, address)

    with session_factory() as session:
        user = session.scalar(select(User).filter_by(email=clean_email(email)))
    stored = user.password_hash if user else _NOBODY
    if not _password_is_right(stored, password) or user is None:
        return None

    token = secrets.token_urlsafe(32)
    with session_factory.begin() as session:
        # Locked and compared again: the password may have been changed while we checked it.
        now_stored = select(User.password_hash).filter_by(id=user.id).with_for_update()
        if session.scalar(now_stored) != stored:
            return None
        session.execute(delete(LoginAttempt).filter_by(address=address))
        session.execute(delete(AdminSession).where(AdminSession.expires_at <= func.now()))
        session.add(
            AdminSession(
                token_hash=_token_hash(token),
                user_id=user.id,
                expires_at=func.now() + SESSION_LENGTH,
            )
        )
    return token


def find_admin(session: Session, token: str) -> str | None:
    """Returns the email of the admin, or None if the session does not exist or is over."""
    return session.scalar(
        select(User.email)
        .join(AdminSession, AdminSession.user_id == User.id)
        .where(AdminSession.token_hash == _token_hash(token), AdminSession.expires_at > func.now())
    )


def log_out(session: Session, token: str) -> None:
    session.execute(delete(AdminSession).filter_by(token_hash=_token_hash(token)))


def _count_attempt(session: Session, address: str) -> None:
    # One at a time. Otherwise many guesses in the same moment would all see a free place.
    session.execute(select(func.pg_advisory_xact_lock(LOCK)))
    # Older attempts do not count any more, and addresses are personal data.
    old = LoginAttempt.created_at <= func.now() - ATTEMPT_WINDOW
    session.execute(delete(LoginAttempt).where(old))
    count, oldest = session.execute(
        select(func.count(), func.min(LoginAttempt.created_at)).filter_by(address=address)
    ).one()
    if count >= MAX_ATTEMPTS:
        wait = oldest + ATTEMPT_WINDOW - session.scalar(select(func.now()))
        raise TooManyAttemptsError(int(wait.total_seconds()) + 1)
    session.add(LoginAttempt(address=address))


def _password_is_right(stored: str, password: str) -> bool:
    with _hashing:
        try:
            return _hasher.verify(stored, _to_bytes(password))
        except VerifyMismatchError:
            return False


def _token_hash(token: str) -> str:
    """A fast hash is enough: unlike a password, 32 random bytes cannot be guessed."""
    return hashlib.sha256(_to_bytes(token)).hexdigest()


def _to_bytes(text: str) -> bytes:
    """surrogatepass: a broken character is just a wrong password, not a crash."""
    return text.encode("utf-8", "surrogatepass")
