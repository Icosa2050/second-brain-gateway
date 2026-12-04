# second-brain-gateway

Local-first HTTP gateway for second-brain memory storage and retrieval.

## Features
- Text memory capture and retrieval over REST.
- Server-side project/tag filtering in recall/recent APIs.
- Project index endpoint (`/api/projects`).
- Secret-pattern guard in `POST /api/remember` with explicit override (`force=true`).

## Endpoints
- `GET /health`
- `GET /`
- `POST /api/remember`
- `POST /api/recall`
- `GET /api/recent`
- `GET /api/projects`
- `POST /api/forget`

## Quick Start
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
.venv/bin/uvicorn app:app --host "${BRAIN_HOST:-127.0.0.1}" --port "${BRAIN_PORT:-8088}"
```

## Environment
- `DB_HOST`
- `DB_PORT`
- `DB_NAME`
- `DB_USER`
- `DB_PASSWORD`
- `BRAIN_HOST` (for systemd service command expansion)
- `BRAIN_PORT` (for systemd service command expansion)

## Systemd
An example user service file is included at:
- `deploy/systemd/second-brain-gateway.service`

## Security Notes
- All `/api` routes support bearer authentication; `/health` and the HTML shell remain public.
- `AUTH_MODE=off` (default) preserves old behavior; `warn` accepts requests and logs only unauthenticated caller IP/user agent; `enforce` requires `Authorization: Bearer <token>`.
- Set `SECOND_BRAIN_TOKEN` in the protected environment file; enforcement refuses to start without it. Comparisons use `hmac.compare_digest`.
- The web page accepts a token in a password field and keeps it only in page memory.
- `BRAIN_HOST` controls the included systemd unit. For direct uvicorn commands pass `--host` explicitly; uvicorn does not read `BRAIN_HOST` itself.
- Start migrations in `warn`; update every client before `enforce` or restricting the bind. Use Tailscale or TLS to protect tokens in transit. Never expose an unauthenticated gateway to untrusted networks.
- Run database-free security tests with `.venv/bin/python -m unittest discover -s tests -v`.
- Secret-pattern blocking is best-effort and intentionally conservative.

## Staged security rollout
See [the rollout and recovery guide](docs/SECURITY_ROLLOUT.md) for the current enforced Tailscale deployment, MacBook migration, Tailscale binding, enforcement checks, and rollback.
