# Architecture decision record 001

Status: accepted for v0.1.0.

## Boundaries

HTTP API validates inputs and enforces a single-owner bearer token. Store owns SQL and transactions. SQLite stores note content, source labels, project labels, tags, UUIDs and UTC timestamps. No network is needed for note operations after dependency installation.

Use SQLite first to validate the product and keep development friction low. PostgreSQL/pgvector remain candidates when concurrent writers, remote hosting or measured search requirements justify them. Do not introduce Redis or Celery until background jobs exist.

The source field is a user-provided label, not a verified citation. Search uses Unicode casefolded substring matching over title, body, source and tags. It scans rows; evaluate indexed retrieval before importing large corpora. Do not claim semantic or AI capabilities before implementation.

## Threat model

The repository is public; runtime data must remain outside source control. The local machine and its OS permissions are the trust boundary. Anyone with the bearer token can read, modify or delete all notes. The application does not encrypt data or authenticate individual users. Untrusted file ingestion and outbound connector access are not implemented. Do not ingest employer or third-party confidential data without authorization.

Future integrations with JARVIS, Life OS and Control Center must use explicit scoped credentials, source identifiers, deletion propagation and consent boundaries. No unrestricted shared memory access.

## Release gates

Run the test matrix; verify restart persistence, denial of unauthenticated operations and invalid input handling. For remote deployment add HTTPS, secure authentication, backup/restore drills, request limits, log redaction and a threat review. No production deployment is claimed.


## v0.2 workspace

The local FastAPI service serves static HTML/CSS/JavaScript from packaged assets. The owner token is held in page memory, never written to browser storage. The UI uses only relative same-origin API endpoints; CSP blocks external scripts, images and connections. The Markdown preview renders a limited subset with programmatic DOM text nodes, not HTML injection.

A transactional migration adds kind, favorite and pinned fields with safe defaults; new activity events are written in the same transaction as mutations. Existing data remains intact. Activity is bounded and stores no note content, and is not an immutable audit log. Conditional mutations reject stale timestamps when supplied, while preserving compatibility with existing clients.

The dashboard is designed for local loopback use. Authorization does not protect against a compromised local device, extensions, or other processes with access to the token or SQLite file.
