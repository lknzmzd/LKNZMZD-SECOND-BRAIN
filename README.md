# LKNZMZD SECOND BRAIN

Local-first personal knowledge infrastructure for engineering notes, research and project decisions.

**Version 0.2.0 — Personal Knowledge Workspace.** Private browser dashboard, persistent notes, idea vault, research library, project collections, favorites, pins, activity and literal Unicode-aware search. No cloud services or LLM calls.

## Quick start (Windows PowerShell)

```powershell
git clone https://github.com/lknzmzd/LKNZMZD-SECOND-BRAIN.git
cd LKNZMZD-SECOND-BRAIN
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
$env:SECOND_BRAIN_TOKEN = (.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))")
.\.venv\Scripts\python.exe -m uvicorn second_brain.api:create_app --factory --host 127.0.0.1 --port 8081
```

Open **http://127.0.0.1:8081/** and unlock the workspace using the generated token. The token exists only in page memory; refreshing or locking requires it again. The API documentation remains at http://127.0.0.1:8081/docs (Authorize). To view it in the same terminal before starting the server, run `$env:SECOND_BRAIN_TOKEN`. Keep it private. Store your own random token securely if you want to reuse it between sessions.

Linux/macOS: create a virtual environment with `python3 -m venv .venv`, use `.venv/bin/python` instead of the Windows executable, and export the token with `export SECOND_BRAIN_TOKEN="$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(32))')"`.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | /health | Process health and version (public) |
| POST | /api/v1/notes | Create note |
| GET | /api/v1/notes | List/search; q, project, kind, tag, favorite, pinned, limit, offset |
| GET | /api/v1/summary | Workspace counts and projects |
| GET | /api/v1/activity | Recent create/edit/delete events |
| GET | /api/v1/notes/{id} | Read |
| PUT | /api/v1/notes/{id} | Replace editable fields |
| DELETE | /api/v1/notes/{id} | Permanently delete |

All knowledge endpoints require a bearer token. Existing PUT clients remain compatible: omitted new metadata fields are preserved. Dashboard updates and deletes use the previously read updated_at value as an If-Match header; stale writes return HTTP 409. Example request body:

```json
{"title":"Example design decision","body":"Record why we chose this approach.","project":"JARVIS","source":"Design review","tags":["architecture"]}
```

The SQLite database defaults to data/brain.sqlite3. Set SECOND_BRAIN_DB to a different private path if necessary. Search is literal substring matching, not semantic search. Offset pagination is not a stable snapshot under concurrent edits.

## Development

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

CI is configured for Windows and Ubuntu, Python 3.11 and 3.12, plus an Ubuntu Chromium browser smoke test.

## Workspace details

- Create records with a note, idea or research type; set project, source and tags.
- Browse project libraries, pin important notes, and mark favorites.
- Search literal text and filter by exact tag or record type.
- Write Markdown and preview headings (levels 1–3), lists, bold, italics, inline code and fenced code. Raw HTML, clickable links and remote images are deliberately not rendered.
- Activity lists the most recent 30 changes; the API retains the latest 1,000 content-free events. Titles shown are the current title, not a historical snapshot. Deleted notes' titles are not retained in the event table.
- Existing databases migrate automatically on start via an additive transaction. Back up the database while the server is stopped before upgrading. No prior activity is fabricated.
- This is a local-only dashboard, not a static Cloudflare deployment. No server or domain has been published.

## Security

Run on loopback only. A single shared owner token is not multi-user authorization. Do not expose directly to the internet. TLS, reverse proxy, request-size limits, rate limits, OS permissions, encrypted backups and deployment review are prerequisites for remote hosting. SQLite contents are not encrypted by this application. Git exclusions are defense-in-depth, not a secret store. Never commit private notes, backups or tokens. See docs/architecture.md.

## Roadmap

- v0.2: personal knowledge workspace and note organization (implemented).
- v0.3: controlled document ingestion and provenance.
- v0.4: semantic retrieval evaluation and index.
- v0.5: source-grounded assistant.
- v0.6: knowledge graph.
- v0.7+: permission-scoped ecosystem integrations and production hardening.
