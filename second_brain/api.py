"""Single-owner API. No default credentials and no external AI calls."""
from contextlib import asynccontextmanager
import hmac
import os
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from . import __version__
from .store import Store

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class NoteInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]
    body: str = Field(default="", max_length=100_000)
    project: str = Field(default="", max_length=100)
    source: str = Field(default="", max_length=2000)
    tags: list[ShortText] = Field(default_factory=list, max_length=30)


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

    @app.get("/health")
    def health():
        return {"status": "ok", "version": __version__}

    auth = [Depends(authorize)]

    @app.post("/api/v1/notes", response_model=Note, status_code=201, dependencies=auth)
    def create_note(note: NoteInput):
        return store.create(note.model_dump())

    @app.get("/api/v1/notes", response_model=list[Note], dependencies=auth)
    def list_notes(q: str = Query("", max_length=500), project: str = Query("", max_length=100),
                   limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)):
        return store.list(q, project, limit, offset)

    @app.get("/api/v1/notes/{key}", response_model=Note, dependencies=auth)
    def get_note(key: UUID):
        result = store.get(str(key))
        if result is None:
            raise HTTPException(404, "Note not found")
        return result

    @app.put("/api/v1/notes/{key}", response_model=Note, dependencies=auth)
    def update_note(key: UUID, note: NoteInput):
        result = store.update(str(key), note.model_dump())
        if result is None:
            raise HTTPException(404, "Note not found")
        return result

    @app.delete("/api/v1/notes/{key}", status_code=204, dependencies=auth)
    def delete_note(key: UUID):
        if not store.delete(str(key)):
            raise HTTPException(404, "Note not found")
        return Response(status_code=204)

    return app
