from __future__ import annotations

import hmac
import json
import logging
import os
import re
from datetime import datetime, UTC
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from dotenv import load_dotenv
import psycopg
from psycopg.rows import dict_row
from psycopg.conninfo import make_conninfo


load_dotenv(Path(__file__).resolve().with_name(".env"))


def _env(name: str, default: str | None = None) -> str:
    value = os.getenv(name, default)
    if value is None:
        raise RuntimeError(f"Missing env var: {name}")
    return value


def db_conninfo() -> str:
    return make_conninfo(
        host=_env("DB_HOST", "127.0.0.1"),
        port=int(_env("DB_PORT", "55432")),
        dbname=_env("DB_NAME", "agent_memory"),
        user=_env("DB_USER", "postgres"),
        password=_env("DB_PASSWORD"),
    )


app = FastAPI(title="Second Brain Gateway", version="0.1.0")


class BearerAuth:
    """Authenticate all API paths before routing or reading request bodies."""

    def __init__(self, app, mode: str, token: str):
        if mode not in {"off", "warn", "enforce"}:
            raise RuntimeError("AUTH_MODE must be off, warn, or enforce")
        if mode == "enforce" and not token.strip():
            raise RuntimeError("SECOND_BRAIN_TOKEN is required in enforce mode")
        self.app, self.mode, self.token = app, mode, token.encode("utf-8")

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if scope["type"] == "http" and (path == "/api" or path.startswith("/api/")) and self.mode != "off":
            values = [v for k, v in scope.get("headers", []) if k.lower() == b"authorization"]
            parts = values[0].split(b" ", 1) if len(values) == 1 else []
            valid = (len(parts) == 2 and parts[0].lower() == b"bearer"
                     and bool(self.token) and hmac.compare_digest(parts[1], self.token))
            if not valid:
                if self.mode == "enforce":
                    from starlette.responses import JSONResponse
                    await JSONResponse({"detail": "Unauthorized"}, status_code=401,
                                       headers={"WWW-Authenticate": "Bearer"})(scope, receive, send)
                    return
                agent = next((v.decode("latin-1") for k, v in scope.get("headers", [])
                              if k.lower() == b"user-agent"), "")
                # JSON quoting prevents caller-controlled newlines from forging log entries.
                logging.getLogger("uvicorn.error").warning(
                    "Unauthenticated API caller ip=%s user_agent=%s",
                    json.dumps((scope.get("client") or ("unknown",))[0]), json.dumps(agent[:512]),
                )
        await self.app(scope, receive, send)


AUTH_MODE = os.getenv("AUTH_MODE", "off").strip().lower()
AUTH_TOKEN = os.getenv("SECOND_BRAIN_TOKEN", "")
# Validate even when uvicorn starts without lifespan handling.
BearerAuth(app, AUTH_MODE, AUTH_TOKEN)
app.add_middleware(BearerAuth, mode=AUTH_MODE, token=AUTH_TOKEN)


class RememberRequest(BaseModel):
    content: str = Field(min_length=2, max_length=20000)
    tags: list[str] = Field(default_factory=list)
    force: bool = False
    # Stable identity for a recurring fact. Saving again under the same key
    # supersedes the previous note instead of appending a rival copy.
    memory_key: str | None = Field(default=None, max_length=200)
    # Who wrote this note (claude, codex, ...). Defaults to the web UI.
    source: str | None = Field(default=None, max_length=50)


class RecallRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    limit: int = Field(default=10, ge=1, le=50)
    project: str | None = Field(default=None, max_length=200)
    tags: list[str] = Field(default_factory=list)


class ForgetRequest(BaseModel):
    id: str


class RetagRequest(BaseModel):
    """Add/remove tags in place. Selects either explicit ids or a whole project."""

    ids: list[str] = Field(default_factory=list)
    project: str | None = Field(default=None, max_length=200)
    add: list[str] = Field(default_factory=list)
    remove: list[str] = Field(default_factory=list)
    dry_run: bool = False


SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("openai_api_key", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("github_token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("private_key_block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("jwt_token", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")),
]


def detect_secret_markers(content: str, tags: list[str]) -> list[str]:
    haystack = content
    if tags:
        haystack += "\n" + ",".join(tags)
    hits: list[str] = []
    for name, pattern in SECRET_PATTERNS:
        if pattern.search(haystack):
            hits.append(name)
    return hits


def normalize_tags(tags: list[str]) -> list[str]:
    out: list[str] = []
    for t in tags:
        cleaned = t.strip().lower()
        if cleaned and cleaned not in out:
            out.append(cleaned)
    return out[:20]


def normalize_project(project: str | None) -> str | None:
    if not project:
        return None
    value = re.sub(r"[^a-zA-Z0-9._-]+", "-", project.strip().lower()).strip("-")
    return value or None


def normalize_memory_key(memory_key: str | None) -> str | None:
    if not memory_key:
        return None
    value = re.sub(r"[^a-zA-Z0-9._:-]+", "-", memory_key.strip().lower()).strip("-")
    return value or None


def normalize_source(source: str | None) -> str | None:
    if not source:
        return None
    value = re.sub(r"[^a-zA-Z0-9._-]+", "-", source.strip().lower()).strip("-")
    return value[:50] or None


def project_tag(project: str | None) -> str | None:
    normalized = normalize_project(project)
    if not normalized:
        return None
    return f"project:{normalized}"


def parse_tags_csv(tags: str | None) -> list[str]:
    if not tags:
        return []
    return normalize_tags(tags.split(","))


def conn() -> psycopg.Connection[Any]:
    return psycopg.connect(db_conninfo(), row_factory=dict_row)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "time": datetime.now(UTC).isoformat().replace("+00:00", "Z")}


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return """<!doctype html>
<html lang=\"en\"> 
<head>
<meta charset=\"utf-8\" />
<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />
<title>Second Brain</title>
<style>
:root { --bg:#0f172a; --card:#111827; --muted:#94a3b8; --text:#e2e8f0; --accent:#22c55e; --danger:#ef4444; }
* { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, sans-serif; }
body { margin:0; background:linear-gradient(160deg,#0b1220,#111827 40%,#0b1220); color:var(--text); }
main { max-width: 900px; margin: 0 auto; padding: 20px; }
.card { background: rgba(17,24,39,.92); border:1px solid #334155; border-radius:14px; padding:16px; margin-bottom:16px; }
h1 { font-size: 1.5rem; margin: 0 0 8px 0; }
p.sub { margin:0 0 8px 0; color: var(--muted); }
textarea, input { width:100%; border-radius:10px; border:1px solid #334155; background:#0b1220; color:var(--text); padding:10px; }
textarea { min-height: 130px; resize: vertical; }
.row { display:flex; gap:10px; flex-wrap:wrap; }
button { border:0; border-radius:10px; padding:10px 14px; color:#03120a; background:var(--accent); font-weight:600; }
button.secondary { background:#38bdf8; color:#032135; }
button.danger { background:var(--danger); color:white; }
small { color: var(--muted); }
pre { white-space: pre-wrap; }
.note { border:1px solid #334155; border-radius:10px; padding:10px; margin-top:10px; background:#0b1220; }
.meta { color:var(--muted); font-size:.85rem; margin-bottom:4px; }
#status { min-height: 1.2rem; color: var(--muted); }
</style>
</head>
<body>
<main>
  <h1>Second Brain Gateway</h1>
  <p class=\"sub\">Intranet text capture + recall</p>
  <div class=\"card\">
    <label for=\"token\">Gateway token (when required)</label>
    <input id=\"token\" type=\"password\" autocomplete=\"off\" placeholder=\"Bearer token; kept only on this page\" />
  </div>
  <div class=\"card\">
    <h3>Remember</h3>
    <textarea id=\"content\" placeholder=\"Write a thought, decision, snippet, reminder...\"></textarea>
    <div style=\"margin-top:8px\"><input id=\"tags\" placeholder=\"tags (comma separated), e.g. home,work,idea\" /></div>
    <div class=\"row\" style=\"margin-top:10px\">
      <button onclick=\"remember()\">Save Note</button>
      <button class=\"secondary\" onclick=\"recent()\">Load Recent</button>
    </div>
  </div>

  <div class=\"card\">
    <h3>Recall</h3>
    <div class=\"row\">
      <input id=\"query\" placeholder=\"Search your memory...\" style=\"flex:1\" />
      <input id=\"limit\" type=\"number\" min=\"1\" max=\"50\" value=\"10\" style=\"width:110px\" />
      <button class=\"secondary\" onclick=\"recall()\">Search</button>
    </div>
  </div>

  <p id=\"status\"></p>
  <div id=\"results\"></div>
</main>
<script>
const statusEl = document.getElementById('status');
const resultsEl = document.getElementById('results');

function apiFetch(path, options = {}){
  const headers = new Headers(options.headers || {});
  const token = document.getElementById('token').value;
  if(token) headers.set('Authorization', 'Bearer ' + token);
  return fetch(path, {...options, headers});
}

function setStatus(s){ statusEl.textContent = s; }
function esc(s){ return (s||'').replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c])); }

function renderNotes(notes){
  if(!notes || notes.length===0){ resultsEl.innerHTML = '<div class="card"><small>No results.</small></div>'; return; }
  resultsEl.innerHTML = notes.map(n => `
    <div class="card note">
      <div class="meta">${esc(n.created_at || '')} | source=${esc(n.source || '')} | id=${esc(n.id || '')}</div>
      <pre>${esc(n.content || '')}</pre>
      <div class="meta">tags: ${(n.tags||[]).map(esc).join(', ') || '-'}</div>
      <button class="danger" onclick="forget('${esc(n.id)}')">Forget</button>
    </div>
  `).join('');
}

async function remember(){
  const content = document.getElementById('content').value.trim();
  const tags = document.getElementById('tags').value.split(',').map(s=>s.trim()).filter(Boolean);
  if(!content){ setStatus('Please enter note text.'); return; }
  setStatus('Saving...');
  const r = await apiFetch('/api/remember', {method:'POST', headers:{'content-type':'application/json'}, body:JSON.stringify({content,tags})});
  const j = await r.json();
  if(!r.ok){ setStatus('Save failed: ' + (j.detail || r.status)); return; }
  setStatus('Saved.');
  document.getElementById('content').value='';
  recent();
}

async function recall(){
  const query = document.getElementById('query').value.trim();
  const limit = Number(document.getElementById('limit').value || 10);
  if(!query){ setStatus('Enter query first.'); return; }
  setStatus('Searching...');
  const r = await apiFetch('/api/recall', {method:'POST', headers:{'content-type':'application/json'}, body:JSON.stringify({query,limit})});
  const j = await r.json();
  if(!r.ok){ setStatus('Search failed: ' + (j.detail || r.status)); return; }
  setStatus(`Found ${j.results.length} result(s).`);
  renderNotes(j.results);
}

async function recent(){
  setStatus('Loading recent...');
  const r = await apiFetch('/api/recent?limit=20');
  const j = await r.json();
  if(!r.ok){ setStatus('Recent failed: ' + (j.detail || r.status)); return; }
  setStatus(`Showing ${j.results.length} recent notes.`);
  renderNotes(j.results);
}

async function forget(id){
  if(!confirm('Forget this note?')) return;
  setStatus('Forgetting...');
  const r = await apiFetch('/api/forget', {method:'POST', headers:{'content-type':'application/json'}, body:JSON.stringify({id})});
  const j = await r.json();
  if(!r.ok){ setStatus('Forget failed: ' + (j.detail || r.status)); return; }
  setStatus('Forgotten.');
  recent();
}

recent();
</script>
</body>
</html>
"""


@app.post("/api/remember")
def api_remember(req: RememberRequest) -> dict[str, Any]:
    content = req.content.strip()
    tags = normalize_tags(req.tags)
    if not content:
        raise HTTPException(status_code=400, detail="content is empty")
    if not req.force:
        markers = detect_secret_markers(content, tags)
        if markers:
            raise HTTPException(
                status_code=400,
                detail=(
                    "possible secret detected; save blocked. "
                    f"markers={','.join(markers)}. "
                    "If intentional, resend with force=true."
                ),
            )

    key = normalize_memory_key(req.memory_key)
    source = normalize_source(req.source) or "web_gateway"

    with conn() as c:
        prior_id: str | None = None
        if key:
            prior = c.execute(
                """
                SELECT id::text AS id
                FROM mcp_memory.memory_items
                WHERE memory_key = %s AND is_deleted = false
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (key,),
            ).fetchone()
            prior_id = prior["id"] if prior else None

        if prior_id:
            # Retire the old note first: memory_key carries a partial UNIQUE
            # index that ignores NULLs but not is_deleted, so the retired row
            # has to release the key before the new one can claim it. Keep the
            # key in metadata so the chain stays queryable, and leave
            # expires_at NULL because this is superseded history, not an
            # expired note.
            c.execute(
                """
                UPDATE mcp_memory.memory_items
                SET is_deleted = true,
                    memory_key = NULL,
                    metadata = COALESCE(metadata, '{}'::jsonb)
                               || jsonb_build_object('memory_key', %s::text, 'superseded_at', now()),
                    updated_at = now()
                WHERE id::text = %s
                """,
                (key, prior_id),
            )

        row = c.execute(
            """
            INSERT INTO mcp_memory.memory_items
              (content, keywords, metadata, memory_key, memory_type, scope, source, confidence, importance)
            VALUES
              (%s, %s::text[], %s::jsonb, %s, 'episodic', 'personal', %s, 0.9, 0.6)
            RETURNING id::text AS id, created_at
            """,
            (content, tags, json.dumps({"supersedes": prior_id} if prior_id else {}), key, source),
        ).fetchone()

        if prior_id:
            c.execute(
                """
                UPDATE mcp_memory.memory_items
                SET metadata = COALESCE(metadata, '{}'::jsonb)
                               || jsonb_build_object('superseded_by', %s::text)
                WHERE id::text = %s
                """,
                (row["id"], prior_id),
            )

    result: dict[str, Any] = {"ok": True, "id": row["id"], "created_at": row["created_at"]}
    if key:
        result["memory_key"] = key
    if prior_id:
        result["supersedes"] = prior_id
    return result


@app.post("/api/recall")
def api_recall(req: RecallRequest) -> dict[str, Any]:
    q = req.query.strip()
    if not q:
        raise HTTPException(status_code=400, detail="query is empty")
    lim = max(1, min(50, req.limit))
    requested_tags = normalize_tags(req.tags)
    p_tag = project_tag(req.project)
    if p_tag and p_tag not in requested_tags:
        requested_tags.append(p_tag)
    tag_filter = requested_tags or None

    with conn() as c:
        rows = c.execute(
            """
            WITH q AS (
              SELECT websearch_to_tsquery('english', %(query)s) AS strict_q
            ),
            qq AS (
              SELECT
                strict_q,
                -- Broad match: OR the terms so partial matches still surface.
                -- plainto_tsquery/websearch_to_tsquery AND every term, which made
                -- multi-word queries return nothing. Negation queries ("foo -bar")
                -- keep strict semantics; rewriting their & to | would invert intent.
                CASE
                  WHEN strict_q::text LIKE '%%!%%' THEN strict_q
                  ELSE NULLIF(replace(strict_q::text, ' & ', ' | '), '')::tsquery
                END AS loose_q
              FROM q
            )
            SELECT
              m.id::text AS id,
              m.content,
              m.source,
              m.memory_key,
              m.keywords AS tags,
              m.created_at,
              -- Rank on the broad query, then bonus notes that match every term,
              -- so full matches still sort above partial ones.
              COALESCE(ts_rank(m.content_tsv, qq.loose_q), 0)
                + CASE WHEN m.content_tsv @@ qq.strict_q THEN 1.0 ELSE 0.0 END AS rank
            FROM mcp_memory.memory_items m
            CROSS JOIN qq
            WHERE m.is_deleted = false
              AND (m.expires_at IS NULL OR m.expires_at > now())
              AND (
                m.content_tsv @@ qq.loose_q
                OR m.content ILIKE '%%' || %(query)s || '%%'
                OR EXISTS (
                  SELECT 1 FROM unnest(m.keywords) kw
                  WHERE kw ILIKE '%%' || %(query)s || '%%'
                )
              )
              AND (
                %(tags)s::text[] IS NULL
                OR COALESCE(m.keywords, ARRAY[]::text[]) && %(tags)s::text[]
              )
            ORDER BY rank DESC NULLS LAST, m.created_at DESC
            LIMIT %(limit)s
            """,
            {"query": q, "tags": tag_filter, "limit": lim},
        ).fetchall()

        if rows:
            ids = [r["id"] for r in rows]
            c.execute(
                "UPDATE mcp_memory.memory_items SET last_accessed_at = now() WHERE id::text = ANY(%s::text[])",
                (ids,),
            )

    return {"ok": True, "results": rows}


@app.get("/api/recent")
def api_recent(limit: int = 20, project: str | None = None, tags: str | None = None) -> dict[str, Any]:
    lim = max(1, min(50, limit))
    requested_tags = parse_tags_csv(tags)
    p_tag = project_tag(project)
    if p_tag and p_tag not in requested_tags:
        requested_tags.append(p_tag)
    tag_filter = requested_tags or None
    with conn() as c:
        rows = c.execute(
            """
            SELECT id::text AS id, content, source, memory_key, keywords AS tags, created_at
            FROM mcp_memory.memory_items
            WHERE is_deleted = false
              AND (expires_at IS NULL OR expires_at > now())
              AND (
                %s::text[] IS NULL
                OR COALESCE(keywords, ARRAY[]::text[]) && %s::text[]
              )
            ORDER BY created_at DESC
            LIMIT %s
            """,
            (tag_filter, tag_filter, lim),
        ).fetchall()
    return {"ok": True, "results": rows}


@app.get("/api/projects")
def api_projects(limit: int = 200) -> dict[str, Any]:
    lim = max(1, min(500, limit))
    with conn() as c:
        rows = c.execute(
            """
            SELECT
              substring(kw from 9) AS project,
              COUNT(*)::int AS count
            FROM mcp_memory.memory_items
            CROSS JOIN LATERAL unnest(COALESCE(keywords, ARRAY[]::text[])) AS kw
            WHERE is_deleted = false
              AND (expires_at IS NULL OR expires_at > now())
              AND kw LIKE 'project:%%'
              AND char_length(kw) > 8
            GROUP BY project
            ORDER BY count DESC, project ASC
            LIMIT %s
            """,
            (lim,),
        ).fetchall()
    return {"ok": True, "projects": rows}


@app.post("/api/retag")
def api_retag(req: RetagRequest) -> dict[str, Any]:
    """
    Add and/or remove tags on existing notes, preserving id and created_at.

    Without this, relabelling a note means re-creating and deleting it, which
    resets created_at and breaks the chronology the notes depend on.
    """
    add = normalize_tags(req.add)
    remove = normalize_tags(req.remove)
    if not add and not remove:
        raise HTTPException(status_code=400, detail="provide at least one tag in add or remove")

    p_tag = project_tag(req.project)
    if bool(req.ids) == bool(p_tag):
        raise HTTPException(status_code=400, detail="provide exactly one of ids or project")

    where = "m.id::text = ANY(%(ids)s::text[])" if req.ids else "%(ptag)s = ANY(COALESCE(m.keywords, ARRAY[]::text[]))"
    params = {"ids": req.ids, "ptag": p_tag, "add": add, "remove": remove}

    with conn() as c:
        if req.dry_run:
            rows = c.execute(
                f"""
                SELECT id::text AS id, keywords AS tags
                FROM mcp_memory.memory_items m
                WHERE m.is_deleted = false AND {where}
                """,
                params,
            ).fetchall()
            return {"ok": True, "dry_run": True, "matched": len(rows), "results": rows}

        rows = c.execute(
            f"""
            UPDATE mcp_memory.memory_items AS m
            SET keywords = COALESCE((
                  -- Dedupe by tag, keep first position, so existing tag order survives.
                  SELECT array_agg(kw ORDER BY first_pos)
                  FROM (
                    SELECT kw, MIN(ord) AS first_pos
                    FROM unnest(
                           COALESCE(m.keywords, ARRAY[]::text[]) || %(add)s::text[]
                         ) WITH ORDINALITY AS t(kw, ord)
                    WHERE kw <> ALL(%(remove)s::text[])
                    GROUP BY kw
                  ) s
                ), ARRAY[]::text[]),
                updated_at = now()
            WHERE m.is_deleted = false AND {where}
            RETURNING m.id::text AS id, m.keywords AS tags, m.updated_at
            """,
            params,
        ).fetchall()

    return {"ok": True, "updated": len(rows), "results": rows}


@app.post("/api/forget")
def api_forget(req: ForgetRequest) -> dict[str, Any]:
    with conn() as c:
        row = c.execute(
            """
            UPDATE mcp_memory.memory_items
            SET is_deleted = true,
                expires_at = COALESCE(expires_at, now()),
                -- Release the key: its UNIQUE index ignores NULL but not
                -- is_deleted, so a forgotten note would otherwise block that
                -- key forever. Keep it in metadata for traceability.
                memory_key = NULL,
                metadata = CASE
                  WHEN memory_key IS NULL THEN COALESCE(metadata, '{}'::jsonb)
                  ELSE COALESCE(metadata, '{}'::jsonb)
                       || jsonb_build_object('memory_key', memory_key)
                END,
                updated_at = now()
            WHERE id::text = %s
            RETURNING id::text AS id, updated_at
            """,
            (req.id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="note not found")
    return {"ok": True, "id": row["id"], "updated_at": row["updated_at"]}
