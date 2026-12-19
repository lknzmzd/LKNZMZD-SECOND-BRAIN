"""Single-owner API. No default credentials and no external AI calls."""
from contextlib import asynccontextmanager
import hmac
import os
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from . import __version__
from .store import Store, ConflictError

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


Kind = Literal["note", "idea", "research"]


class NoteInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]
    body: str = Field(default="", max_length=100_000)
    project: str = Field(default="", max_length=100)
    source: str = Field(default="", max_length=2000)
    tags: list[ShortText] = Field(default_factory=list, max_length=30)
    kind: Kind = "note"
    favorite: bool = False
    pinned: bool = False


class Note(NoteInput):
    id: UUID
    created_at: str
    updated_at: str


def create_app(db_path: Path | None = None, token: str | None = None) -> FastAPI:
    secret = token if token is not None else os.environ.get("SECOND_BRAIN_TOKEN", "")
    if len(secret) < 32 or not secret.isascii() or any(c.isspace() for c in secret):
        raise RuntimeError("Set SECOND_BRAIN_TOKEN to a random ASCII token of at least 32 characters.")
    store = Store(db_path if db_path is not None else Path(os.getenv("SECOND_BRAIN_DB", "data/brain.sqlite3")))
    bearer = HTTPBearer(auto_error=False)

    def authorize(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
        if credentials is None or not hmac.compare_digest(
            credentials.credentials.encode("utf-8"), secret.encode("ascii")
        ):
            raise HTTPException(401, "Invalid or missing bearer token", headers={"WWW-Authenticate": "Bearer"})

    @asynccontextmanager
    async def lifespan(app):
        store.initialize()
        yield

    app = FastAPI(title="LKNZMZD Second Brain", version=__version__, lifespan=lifespan)

    assets = Path(__file__).parent / "web"
    app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.middleware("http")
    async def private_headers(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/") or request.url.path == "/":
            response.headers["Cache-Control"] = "no-store"
        if request.url.path == "/" or request.url.path.startswith("/assets/"):
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; script-src 'self'; style-src 'self'; "
                "connect-src 'self'; img-src 'self'; base-uri 'none'; "
                "form-action 'none'; frame-ancestors 'none'"
            )
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.get("/", include_in_schema=False)
    def workspace():
        return FileResponse(assets / "index.html")

    @app.get("/health")
    def health():
        return {"status": "ok", "version": __version__}

    auth = [Depends(authorize)]

    @app.post("/api/v1/notes", response_model=Note, status_code=201, dependencies=auth)
    def create_note(note: NoteInput):
        return store.create(note.model_dump())

    @app.get("/api/v1/notes", response_model=list[Note], dependencies=auth)
    def list_notes(q: str = Query("", max_length=500), project: str = Query("", max_length=100),
                   limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
                   kind: Literal["", "note", "idea", "research"] = "",
                   favorite: bool | None = None, pinned: bool | None = None,
                   tag: str = Query("", max_length=80)):
        return store.list(q, project, limit, offset, kind, favorite, pinned, tag)

    @app.get("/api/v1/summary", dependencies=auth)
    def summary():
        return store.summary()

    @app.get("/api/v1/activity", dependencies=auth)
    def activity(limit: int = Query(30, ge=1, le=100)):
        return store.activity(limit)

    @app.get("/api/v1/notes/{key}", response_model=Note, dependencies=auth)
    def get_note(key: UUID):
        result = store.get(str(key))
        if result is None:
            raise HTTPException(404, "Note not found")
        return result

    @app.put("/api/v1/notes/{key}", response_model=Note, dependencies=auth)
    def update_note(key: UUID, note: NoteInput,
                    if_match: Annotated[str | None, Header()] = None):
        data = note.model_dump()
        # v0.1 clients omit these fields; do not silently reset their metadata.
        for name in ("kind", "favorite", "pinned"):
            if name not in note.model_fields_set:
                data.pop(name)
        try:
            result = store.update(str(key), data, if_match)
        except ConflictError as exc:
            raise HTTPException(409, str(exc)) from exc
        if result is None:
            raise HTTPException(404, "Note not found")
        return result

    @app.delete("/api/v1/notes/{key}", status_code=204, dependencies=auth)
    def delete_note(key: UUID, if_match: Annotated[str | None, Header()] = None):
        try:
            deleted = store.delete(str(key), if_match)
        except ConflictError as exc:
            raise HTTPException(409, str(exc)) from exc
        if not deleted:
            raise HTTPException(404, "Note not found")
        return Response(status_code=204)

    return app
