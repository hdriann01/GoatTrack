"""Login dari tabel users dan pemeriksaan token; tidak menyimpan akun di kode."""

from hashlib import sha256
import secrets
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from jwt.exceptions import InvalidTokenError
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError
from sqlalchemy import Connection, text

from database import get_connection
from schemas import LoginResponse, UserRead
from settings import get_settings

password_hasher = PasswordHash.recommended()
# Menyamakan pekerjaan verifikasi untuk alamat email yang tidak ditemukan.
_dummy_hash = password_hasher.hash(secrets.token_urlsafe(32))
bearer = HTTPBearer(auto_error=False)
BearerCredentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
SESSION_PREFIX = "gt_session_"


def _token_hash(token: str) -> str:
    return sha256(token.encode("utf-8")).hexdigest()


def unauthorized() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail="Email/kata sandi salah atau sesi login tidak valid.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def authenticate(connection: Connection, email: str, password: str) -> LoginResponse:
    row = (
        connection.execute(
            text(
                "SELECT id, name, email, password_hash FROM users "
                "WHERE email = :email LIMIT 1"
            ),
            {"email": email.strip()},
        )
        .mappings()
        .one_or_none()
    )
    stored_hash = row["password_hash"] if row else _dummy_hash
    try:
        valid = password_hasher.verify(password, stored_hash)
    except (UnknownHashError, ValueError):
        valid = False
    if row is None or not valid:
        raise unauthorized()

    user = UserRead(id=row["id"], name=row["name"], email=row["email"])
    token = SESSION_PREFIX + secrets.token_urlsafe(32)
    connection.execute(
        text("INSERT INTO login_sessions (token_hash, user_id) VALUES (:hash, :user_id)"),
        {"hash": _token_hash(token), "user_id": user.id},
    )
    connection.commit()
    return LoginResponse(access_token=token, user=user)


def revoke_session(connection: Connection, credentials: HTTPAuthorizationCredentials | None) -> None:
    if credentials is None or not credentials.credentials.startswith(SESSION_PREFIX):
        return
    connection.execute(
        text("DELETE FROM login_sessions WHERE token_hash=:hash"),
        {"hash": _token_hash(credentials.credentials)},
    )
    connection.commit()


def get_user_id(
    credentials: BearerCredentials,
    connection: Annotated[Connection, Depends(get_connection)],
) -> int:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized()
    token = credentials.credentials
    if token.startswith(SESSION_PREFIX):
        user_id = connection.execute(
            text("SELECT user_id FROM login_sessions WHERE token_hash=:hash"),
            {"hash": _token_hash(token)},
        ).scalar_one_or_none()
        if user_id is None:
            raise unauthorized()
        return user_id

    # Token JWT dari versi lama tetap dapat dipakai sampai kedaluwarsa.
    try:
        payload = jwt.decode(
            token,
            get_settings().jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            issuer="goattrack-api",
            audience="goattrack-app",
            options={"require": ["sub", "exp", "iat", "iss", "aud"]},
        )
        user_id = int(payload["sub"])
        if user_id < 1:
            raise ValueError("ID tidak valid")
        return user_id
    except (InvalidTokenError, ValueError, TypeError):
        raise unauthorized() from None


def get_current_user(
    user_id: Annotated[int, Depends(get_user_id)],
    connection: Annotated[Connection, Depends(get_connection)],
) -> UserRead:
    row = (
        connection.execute(
            text("SELECT id, name, email FROM users WHERE id = :id"), {"id": user_id}
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise unauthorized()
    return UserRead(**row)
