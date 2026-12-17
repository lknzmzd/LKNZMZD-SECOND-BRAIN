# LKNZMZD SECOND BRAIN

Local-first personal knowledge infrastructure for engineering notes, research and project decisions.

**Version 0.1.0 — Foundation.** Single-owner API, persistent notes and literal Unicode-aware search. No cloud services or LLM calls.

## Quick start (Windows PowerShell)

```powershell
git clone https://github.com/lknzmzd/LKNZMZD-SECOND-BRAIN.git
cd LKNZMZD-SECOND-BRAIN
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
$env:SECOND_BRAIN_TOKEN = (.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))")
.\.venv\Scripts\python.exe -m uvicorn second_brain.api:create_app --factory --host 127.0.0.1 --port 8081
```

Open http://127.0.0.1:8081/docs and use **Authorize** with the generated token. To view it in the same terminal before starting the server, run `$env:SECOND_BRAIN_TOKEN`. Keep it private. Store your own random token securely if you want to reuse it between sessions.

Linux/macOS: create a virtual environment with `python3 -m venv .venv`, use `.venv/bin/python` instead of the Windows executable, and export the token with `export SECOND_BRAIN_TOKEN="$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(32))')"`.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | /health | Process health and version (public) |
| POST | /api/v1/notes | Create note |
| GET | /api/v1/notes | List/search; q, project, limit, offset |
| GET | /api/v1/notes/{id} | Read |
| PUT | /api/v1/notes/{id} | Replace editable fields |
| DELETE | /api/v1/notes/{id} | Permanently delete |

All note endpoints require a bearer token. Example request body:

```json
{"title":"Example design decision","body":"Record why we chose this approach.","project":"JARVIS","source":"Design review","tags":["architecture"]}
```

The SQLite database defaults to data/brain.sqlite3. Set SECOND_BRAIN_DB to a different private path if necessary. Search is literal substring matching, not semantic search. Offset pagination is not a stable snapshot under concurrent edits.

## Development

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

CI is configured for Windows and Ubuntu, Python 3.11 and 3.12.

## Security

Run on loopback only. A single shared owner token is not multi-user authorization. Do not expose directly to the internet. TLS, reverse proxy, request-size limits, rate limits, OS permissions, encrypted backups and deployment review are prerequisites for remote hosting. SQLite contents are not encrypted by this application. Git exclusions are defense-in-depth, not a secret store. Never commit private notes, backups or tokens. See docs/architecture.md.

## Roadmap

- v0.2: personal knowledge workspace and note organization.
- v0.3: controlled document ingestion and provenance.
- v0.4: semantic retrieval evaluation and index.
- v0.5: source-grounded assistant.
- v0.6: knowledge graph.
- v0.7+: permission-scoped ecosystem integrations and production hardening.
