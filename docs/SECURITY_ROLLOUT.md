# Second Brain security cutover and recovery — 2026-11-18

## Current deployment

The user-approved cutover is deployed:

- `AUTH_MODE=enforce`; the existing generated token is retained in
  `/home/markus/second-brain-gateway/.env` with permissions 0600.
- The sole listener is **100.112.235.122:8088** (Tailscale). There is no LAN,
  wildcard or loopback listener. The unchanged user unit already expands
  `BRAIN_HOST` and `BRAIN_PORT`; no additional service or socket was needed.
- `/health` and the HTML shell remain public on Tailscale. Every `/api` path
  requires `Authorization: Bearer <token>`, compared with `hmac.compare_digest`.
  The web page has a password field that keeps the token only in page memory.
- Health returned 200; API requests with no token or a wrong token returned
  401; a valid token returned 200. Both P50 LAN addresses (192.168.178.26 and
  192.168.178.28) and 127.0.0.1 refused connections to port 8088.
- The five-minute post-cutover watch passed all 20 checks, completing at
  **07:46:40 CET**: no errors, service restarts or unexpected 401 callers.
  The deliberate missing/wrong-token 401 checks preceded the watch.

Nothing was pushed and no PR was created. No Mac was accessed or changed
by this worker. No Postgres or Docker configuration/data was changed.

## Clients and exposure findings

User-confirmed identities supersede the earlier unattributed IP findings:

- Mac Studio, user `bernhard`: Tailscale **100.124.184.44**; LAN addresses
  **192.168.178.34 and 192.168.178.45**. Claude Code and Codex are migrated.
  Both run `/Users/bernhard/.local/bin/second-brain-mcp-p50`, a launcher that
  exports `SECOND_BRAIN_TOKEN` from `~/.config/second-brain/token` and sets
  `SECOND_BRAIN_URL=http://100.112.235.122:8088` before starting the local
  checkout's venv executable. The user verified both clients Connected,
  authenticated health/API 200, and no unauthenticated caller warnings in
  the preceding 15 minutes. This is user-supplied Mac verification.
- MacBook Pro: LAN **192.168.178.42**, Tailscale **100.89.4.85**; one gateway
  request since November 1 at the original investigation. It is not migrated
  and is unreachable from the P50. The user explicitly accepted that it will
  need the separate migration below. LAN access now fails; unauthenticated
  Tailscale API calls receive 401 until migration.
- Original gateway access counts since November 1 were: 192.168.178.34 (62),
  192.168.178.45 (28), 100.124.184.44 (24), 127.0.0.1 (3), and
  192.168.178.42 (1), measured before this task's probes. Old access logs
  omitted user agents. Warning mode later logged only caller IP/user agent,
  with bounded and escaped user agents.
- The previous `0.0.0.0:8088` listener exposed the laptop's port on all IPv4
  interfaces. Root firewall rules remain unverified: read-only `sudo -n ufw
  status verbose` and `sudo -n nft list ruleset` required authentication. No
  sudo writes were attempted. Restricting the actual listening address now
  prevents this service from accepting connections on the LAN interfaces.

MCP settings remain `SECOND_BRAIN_URL` (default `http://localhost:8088`;
clients must now override it with the Tailscale URL),
`SECOND_BRAIN_TOKEN`, `SECOND_BRAIN_TIMEOUT_SECONDS`,
`SECOND_BRAIN_DEFAULT_PROJECT`, and `SECOND_BRAIN_SOURCE`. Legacy
`SECOND_BRAIN_API_KEY` / `SECOND_BRAIN_API_KEY_HEADER` remain supported;
bearer takes precedence if that header is also named Authorization. Fresh
installation exposed the MCP 2.x removal of `FastMCP`; the client is now
constrained to `mcp[cli]>=1.12.0,<2`.

## P50 local caller audit and compatibility

The cutover audit checked:

- `~/second-brain-maintenance`, `~/bin`, `~/.local/bin`, `~/rag-gateway`,
  user configuration and named Claude/Codex MCP configs.
- User and system service definitions, including backup/health services and
  timers; user cron and system cron directories. No user crontab was present.
  A final pass inspected 11 local files referenced by all loaded user/system
  services and found no additional gateway HTTP caller.
- Sanitized gateway access metadata. The original three loopback requests
  were health checks on November 9 and 11 and a manual API write on November 9.
  Later loopback requests were this task's read-only deployment probes.

Only `/home/markus/second-brain-maintenance/live-gateway-smoke.py` was
identified as an executable local HTTP caller needing migration. It built a
hardcoded loopback URL and sent no token. It now builds the URL from the
existing deployed `BRAIN_HOST` / `BRAIN_PORT` and includes the deployed
`SECOND_BRAIN_TOKEN` as a bearer header, preserving its content-type header.
The optional-token path still works with older warning/off deployments.

The helper's original behavior failed the cutover requirements; the patched
HTTP helper passed isolated URL, bearer, content-type and unset-token checks.
After cutover, **only its extracted HTTP function** was run for a read-only
health and recent-API check. Both passed. Its DB-writing smoke-test body was
never executed. Backup and freshness checks do not call the HTTP gateway;
`maintenance.py --check` verifies local checksums and Dropbox status directly.
Two historical maintenance text files contain older loopback references;
they are not scheduled callers. Use the current address in this report for
manual HTTP probes instead of copying those older examples.

One Tailscale listener was chosen because the sole identified HTTP helper
could be migrated safely. This avoids adding a second listener/service or an
unauthenticated loopback exception. No active loopback client was found in
the inspected locations; arbitrary scripts elsewhere cannot be ruled out.
The five-minute watch checks for unexpected callers and critical failures.

## Backups and deployed files

Current cutover backup, outside the deployed directory, directory mode 0700:

`/home/markus/second-brain-gateway.pre-enforce-20261118T074052+0100`

It contains:

- `.env` (0600), immediately before enforcement: warn mode and 0.0.0.0 bind.
- `second-brain-gateway.service`: the deployed user unit, unchanged by cutover.
- `live-gateway-smoke.py`: the original loopback/no-auth maintenance helper.

Changed deployed files: `/home/markus/second-brain-gateway/.env` and
`/home/markus/second-brain-maintenance/live-gateway-smoke.py`. The gateway was
restarted once for this cutover. The token and all other environment settings
were preserved. `app.py` was not changed during enforcement cutover.

The earlier warning-mode deployment has a protected full directory backup at
`/home/markus/second-brain-gateway.pre-auth-20261118T064904+0100`.
That earlier deployment introduced bearer modes and the web token field.

## Migrate the MacBook Pro

Run all commands in this section **ON the MacBook Pro**, logged in as its
normal user. The P50 cannot SSH into it. The steps use `$HOME` so they do not
assume the MacBook account name. Keep Tailscale connected to reach the P50.
Do not change the gateway back to warning mode for this migration.

### 1. Preserve the MacBook's current setup and update its checkout

Close Claude Code and Codex sessions before editing their config. Run:

```sh
umask 077
migration_backup="$HOME/.config/second-brain/migration-backup-$(date +%Y%m%dT%H%M%S)"
mkdir -p "$migration_backup"
chmod 700 "$HOME/.config/second-brain" "$migration_backup"
for item in "$HOME/.claude.json" "$HOME/.codex/config.toml" "$HOME/.local/bin/second-brain-mcp-p50" "$HOME/.config/second-brain/token"; do
  if test -f "$item"; then
    case "$item" in
      */config.toml) saved_name=codex-config.toml ;;
      */.claude.json) saved_name=claude.json ;;
      *) saved_name=$(basename "$item") ;;
    esac
    cp -p "$item" "$migration_backup/$saved_name"
    chmod 600 "$migration_backup/$saved_name"
  fi
done
printf 'MacBook migration backup: %s\n' "$migration_backup"
cd "$HOME/Development/second-brain-mcp"
git status --short
# Stop if this shows edits; preserve them before switching branches.
git branch --show-current > "$migration_backup/client-original-branch"
```

If the checkout is elsewhere, use its actual path here and in the launcher
below. This task's MCP update is local-only on the P50, **not on GitHub**;
an ordinary GitHub `git pull` will not retrieve it. If MacBook-to-P50 SSH is
available, run these commands individually, stopping on any error:

```sh
cd "$HOME/Development/second-brain-mcp"
git fetch ssh://markus@100.112.235.122/home/markus/Development/second-brain-mcp ao/dev/gateway-hardening/mcp-token
git switch -c gateway-bearer-auth-20261118 16fea396406ce1c3346ea5897a2eff9f615369b7
test -x .venv/bin/python || python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m unittest discover -s tests -v
```

If SSH is unavailable, on the P50 the user can export a code-only bundle:

```sh
git -C /home/markus/Development/second-brain-mcp bundle create /tmp/second-brain-mcp-token.bundle ao/dev/gateway-hardening/mcp-token
```

Transfer that bundle privately to the MacBook, then ON THE MACBOOK substitute
`git fetch /path/to/second-brain-mcp-token.bundle ao/dev/gateway-hardening/mcp-token`
for the SSH fetch; run the same switch/install/test commands afterward.
The expected MCP commit is `16fea396406ce1c3346ea5897a2eff9f615369b7`.

### 2. Put only the token into the MacBook's private token file

If MacBook-to-P50 SSH works, ON THE MACBOOK run the following. Token output
is redirected straight into a private file and never shown in the terminal:

```sh
umask 077
mkdir -p "$HOME/.config/second-brain"
chmod 700 "$HOME/.config/second-brain"
if ssh markus@100.112.235.122 /home/markus/second-brain-gateway/.venv/bin/python - > "$HOME/.config/second-brain/token.new" <<'PYTOKEN'
from dotenv import dotenv_values
value = dotenv_values('/home/markus/second-brain-gateway/.env')['SECOND_BRAIN_TOKEN']
assert value
print(value)
PYTOKEN
then
  if test -s "$HOME/.config/second-brain/token.new"; then
    chmod 600 "$HOME/.config/second-brain/token.new"
    mv "$HOME/.config/second-brain/token.new" "$HOME/.config/second-brain/token"
  else
    rm -f "$HOME/.config/second-brain/token.new"
    printf 'No token received; stop here.\n' >&2
  fi
else
  rm -f "$HOME/.config/second-brain/token.new"
  printf 'SSH transfer failed; stop here and use a private channel.\n' >&2
fi
```

If SSH is unavailable, use a trusted password manager or another private
channel to copy the token already held in the Mac Studio's
`~/.config/second-brain/token` into the MacBook's same path. The user performs
that transfer. Create/edit the file privately with permissions 0600; do not
put the value into shell arguments, chat, logs or source control. Never copy
the whole P50 `.env`, which also contains DB credentials.

### 3. Create the same launcher arrangement as the Mac Studio

ON THE MACBOOK:

```sh
mkdir -p "$HOME/.local/bin"
cat > "$HOME/.local/bin/second-brain-mcp-p50" <<'SHLAUNCH'
#!/bin/sh
set +x
set -eu
token_file="$HOME/.config/second-brain/token"
if ! test -s "$token_file"; then
  printf 'Second Brain token file is missing or empty.\n' >&2
  exit 1
fi
SECOND_BRAIN_TOKEN=$(cat "$token_file")
export SECOND_BRAIN_TOKEN
export SECOND_BRAIN_URL=http://100.112.235.122:8088
exec "$HOME/Development/second-brain-mcp/.venv/bin/second-brain-mcp" "$@"
SHLAUNCH
chmod 700 "$HOME/.local/bin/second-brain-mcp-p50"
chmod 600 "$HOME/.config/second-brain/token"
```

The launcher reads the protected token at every process start. Its source
contains no token. Adjust the final executable path only if the checkout is
not at the location used above.

### 4. Point Claude Code and Codex at the launcher

For Claude Code, update the user-scope `second-brain` entry in
`~/.claude.json`. The script below preserves other servers/settings and
removes a stale inline token from this entry so the launcher is its source:

```sh
python3 - <<'PYCLAUDE'
from pathlib import Path
import json, os
os.umask(0o077)
cfg = Path.home()/'.claude.json'
config = json.loads(cfg.read_text()) if cfg.exists() else {}
entry = config.setdefault('mcpServers', {}).setdefault('second-brain', {})
entry.update(type='stdio', command=str(Path.home()/'.local/bin/second-brain-mcp-p50'), args=[])
entry.pop('url', None)
entry.setdefault('env', {}).pop('SECOND_BRAIN_TOKEN', None)
if cfg.exists():
    cfg.chmod(0o600)
cfg.write_text(json.dumps(config, indent=2)+'\n')
cfg.chmod(0o600)
PYCLAUDE
```

If the MacBook uses a different server name or project-scope entry, update
that actual entry instead of creating a duplicate. Preserve its configuration
backup first. Confirm scopes with `claude mcp list`.

For Codex, privately edit its existing `~/.codex/config.toml` entry. Use the
absolute launcher path; TOML does not expand `$HOME` or `~` in this value:

```toml
[mcp_servers.second-brain]
command = "/Users/YOUR_MACBOOK_USER/.local/bin/second-brain-mcp-p50"
args = []
```

Replace `YOUR_MACBOOK_USER` with the MacBook account name. Update the existing
server table rather than duplicating it; retain unrelated settings. An inline
`SECOND_BRAIN_TOKEN` is unnecessary and can be removed from this server's env
because the launcher exports it. Keep `~/.codex/config.toml` at mode 0600.

Fully restart both clients so they start the new launcher, then run:

```sh
claude mcp list
codex mcp list
```

Expect `second-brain` Connected in Claude Code. Confirm Codex lists the
launcher and that its MCP connection succeeds in a new session. Invoke
`recent(limit=1)` in each client and inspect results privately; do not paste
notes into shared logs. Connection listing checks MCP discovery; the real
tool call checks that the gateway accepts the process's bearer token.

### 5. Verify HTTP from the MacBook without printing stored data

ON THE MACBOOK:

```sh
python3 - <<'PYVERIFY'
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
base = 'http://100.112.235.122:8088'
key = (Path.home()/'.config/second-brain/token').read_text().strip()
assert key
with urlopen(base+'/health', timeout=10) as response:
    assert response.status == 200
    response.read()
    print('health', response.status)
for value, expected in [(None, 401), ('Bearer deliberately-wrong-token', 401), ('Bearer '+key, 200)]:
    headers = {} if value is None else {'Authorization': value}
    try:
        with urlopen(Request(base+'/api/recent?limit=1', headers=headers), timeout=10) as response:
            status = response.status
            response.read()
    except HTTPError as error:
        status = error.code
    assert status == expected, (status, expected)
    print('API status', status)
PYVERIFY
```

Expected statuses: health 200; missing/wrong token 401; valid token 200.
The deliberate 401 probes will appear in the gateway access log under the
MacBook's Tailscale IP. Successful HTTP plus successful tool calls in both
clients complete migration. If a MacBook configuration change fails, restore
its saved client config/launcher from step 1; gateway enforcement remains in
place, and the original unmigrated client will still receive 401.

## P50 verification and rollback

Use `http://100.112.235.122:8088` for all P50 probes now; localhost:8088 is
intentionally unavailable. Useful read-only checks:

```sh
systemctl --user is-active second-brain-gateway.service
ss -ltn 'sport = :8088'
/usr/bin/python3 /home/markus/second-brain-maintenance/maintenance.py --check
```

Expected: active; sole local listening address 100.112.235.122:8088; healthy
backup checksums/Dropbox sync. Do not run the full live-gateway smoke script
for routine checks: its main body writes DB test records. Only its extracted
HTTP helper was exercised by this task.

If a critical cutover issue occurs, restore the immediate pre-enforce
configuration and helper, then restart the user gateway. These exact commands
return to **warn mode and the old 0.0.0.0 bind**, temporarily restoring the
previous exposure while the problem is investigated:

```sh
cp -p /home/markus/second-brain-gateway.pre-enforce-20261118T074052+0100/.env /home/markus/second-brain-gateway/.env
chmod 600 /home/markus/second-brain-gateway/.env
cp -p /home/markus/second-brain-gateway.pre-enforce-20261118T074052+0100/live-gateway-smoke.py /home/markus/second-brain-maintenance/live-gateway-smoke.py
systemctl --user restart second-brain-gateway.service
```

The backed-up gateway unit is byte-identical to the current unit; cutover did
not edit it, so no unit reload is needed for this rollback. Token-capable
clients remain compatible with warning mode. Verify health at the restored
loopback address and confirm service state. The five-minute watch performs
this rollback automatically on critical failures.

## Backup alert repair and backup health

All Second Brain backup/gateway units are user units under
`/home/markus/.config/systemd/user/`. The earlier alert failure was from
November 6: `logger` interpreted `--user` inside its message as an option and
exited before `notify-send` ran. Inserting `--` before the logger message fixed
it. The original unit is backed up at:

`/home/markus/.config/systemd/user/second-brain-backup-alert.service.bak-20261118T064910+0100`

The earlier unit verification and harmless test log/desktop notification
passed. The stale failed state was cleared. Historical ExecMainStatus=1 and
the November 6 exit timestamp can remain until the next real alert invocation;
that does not mean the current unit is failed. No backup was deliberately
broken or manually triggered to test the alert.

At cutover audit, the latest backup succeeded **2026-11-18 07:01:32 CET**,
and the scheduled health check succeeded **07:34:29 CET**; both timers were
active. After enforcing auth and restricting the bind, the read-only
`maintenance.py --check` passed again, verifying local checksums and Dropbox
sync. The next scheduled health check also succeeded at **07:49:35 CET**.
This check has no dependency on the gateway listener or bearer auth.

## Validation record

Earlier implementation validation: 10 database-free gateway tests and 6 MCP
tests passed. Gateway coverage included every API path, rejection before DB
access/validation, fail-closed configuration, constant-time comparison,
malformed/duplicate credentials, sanitized warning logs and public health.
MCP coverage included token headers, unset-token/legacy compatibility and
safe error text. The complete gateway router tests required host execution
because the sandbox hung on synchronous handlers; they passed there.

Current cutover validation: helper isolated checks and live extracted-helper
read-only checks passed; health/API auth matrix passed; exact socket binding
and LAN/loopback refusal passed; read-only backup health passed. The MacBook
instructions passed shell/Python syntax checks and isolated tests of launcher
token loading, stale-environment override, argument forwarding, Claude config
preservation and 0600 permissions. No Mac scripts were run on a real Mac.
The five-minute watch passed 20 checks and a final probe, with zero gateway
errors, zero service restarts and **zero 401 caller IPs during the watch**.
It completed at 2026-11-18 07:46:40 CET. The two deliberate missing/wrong-token
401 probes were verified before the watch and excluded from this count.
No rollback was needed. MacBook Pro migration remains the user's next step.
