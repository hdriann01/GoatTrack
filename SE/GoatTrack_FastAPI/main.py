from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Response
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import Connection, text
import uvicorn

from database import engine, get_connection
from auth import BearerCredentials, authenticate, get_current_user, revoke_session
from schemas import DatabaseHealth, LoginResponse, UserRead
from api import router as feature_router
from settings import BASE_DIR, get_settings

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        yield
    finally:
        engine.dispose()


app = FastAPI(title="GoatTrack API", version="0.4.1", lifespan=lifespan)
app.include_router(feature_router)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: SecretStr = Field(min_length=1, max_length=1024)

    model_config = {
        "json_schema_extra": {
            "examples": [{"email": "nama@contoh.com", "password": "isi_kata_sandi"}]
        }
    }


@app.get("/")
def read_root():
    return {"status": "Backend FastAPI berjalan!"}


@app.get("/health/database", response_model=DatabaseHealth, tags=["Pemeriksaan"])
def database_health(connection: Annotated[Connection, Depends(get_connection)]):
    row = (
        connection.execute(
            text(
                "SELECT DATABASE() AS database_name, VERSION() AS server_version, "
                "UTC_TIMESTAMP(3) AS checked_at"
            )
        )
        .mappings()
        .one()
    )
    return DatabaseHealth(
        status="connected",
        database=row["database_name"],
        server_version=row["server_version"],
        checked_at=row["checked_at"],
    )


@app.post("/login/", response_model=LoginResponse, tags=["Akun"])
def login(
    user: LoginRequest,
    response: Response,
    connection: Annotated[Connection, Depends(get_connection)],
):
    response.headers["Cache-Control"] = "no-store"
    return authenticate(connection, user.email, user.password.get_secret_value())


@app.get("/auth/me", response_model=UserRead, tags=["Akun"])
def current_user(user: Annotated[UserRead, Depends(get_current_user)]):
    return user


@app.post("/auth/logout", status_code=204, tags=["Akun"])
def logout(
    credentials: BearerCredentials,
    connection: Annotated[Connection, Depends(get_connection)],
):
    revoke_session(connection, credentials)
    return Response(status_code=204)


if __name__ == "__main__":
    # HTTP untuk pengujian jaringan lokal. Sertifikat lama tidak dimuat.
    uvicorn.run(
        "main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.api_reload,
        app_dir=str(BASE_DIR),
    )
