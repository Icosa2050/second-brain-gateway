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
- MacBook Pro: LAN **192.168.178.42**, Tailscale **100.89.4.85**. It has
  no local Second Brain client: Claude Code and Codex start MCP over SSH on
  `mac-studio-ts`. Their old command used P50 Wi-Fi URL
  `http://192.168.178.26:8088`. The user is changing both entries to the
  existing Mac Studio launcher; no token goes to the MacBook. These SSH-run
  clients explain gateway requests from the Studio's LAN addresses. The one
  request directly from .42 does not describe all MacBook-initiated use.
  Completion of the two config changes is pending user verification; Studio
  IPs may produce transitional 401s from legacy remote processes.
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

The MacBook has **no local Second Brain MCP client**. Its Claude Code and
Codex entries start the client on the Mac Studio through SSH. The old command
passed `SECOND_BRAIN_URL=http://192.168.178.26:8088`, the P50's Wi-Fi address.
That LAN address is intentionally unavailable after cutover. Replace the old
remote command with the already-migrated Mac Studio launcher. **No token or
MCP checkout needs to be copied to the MacBook.** The token stays in
`/Users/bernhard/.config/second-brain/token` on the Mac Studio.

The user is applying these changes. The worker has not accessed either Mac.
Run all commands below **ON the MacBook Pro**, using its normal account and
existing `mac-studio-ts` SSH alias. Keep Tailscale connected.

### 1. Check the SSH destination

The required command shape for each client's MCP process is:

```sh
ssh -T -o BatchMode=yes -o ConnectTimeout=8 mac-studio-ts env SECOND_BRAIN_SOURCE=claude SECOND_BRAIN_TIMEOUT_SECONDS=20 /Users/bernhard/.local/bin/second-brain-mcp-p50
```

Use `SECOND_BRAIN_SOURCE=codex` for Codex. This command starts the stdio MCP
server; it is the configuration command, not a standalone HTTP probe. The
launcher sets the Tailscale URL and reads the private token on the Mac Studio.
Do not retain the old `SECOND_BRAIN_URL=http://192.168.178.26:8088` argument
or add an inline token to either SSH command.

A harmless preflight, run on the MacBook, verifies noninteractive SSH and
that the existing remote launcher is executable without starting MCP:

```sh
ssh -T -o BatchMode=yes -o ConnectTimeout=8 mac-studio-ts test -x /Users/bernhard/.local/bin/second-brain-mcp-p50
```

Exit 0 means this preflight passed. If SSH fails, fix the existing alias/key
setup before proceeding; no change to gateway auth or bind is needed.

### 2. Back up both client configurations and update Claude Code

Close Claude Code and Codex sessions before editing. This script backs up
both configs and updates the existing user-scope `second-brain` entry in
`~/.claude.json`, preserving other servers/settings. If the actual server
name/scope differs, update that existing entry rather than adding a duplicate.

```sh
python3 - <<'PYSSHCLIENT'
from pathlib import Path
from datetime import datetime
import json, os, shutil
os.umask(0o077)
home = Path.home()
backup = home/'.config/second-brain-ssh-migration'/datetime.now().strftime('%Y%m%dT%H%M%S')
backup.mkdir(parents=True, mode=0o700)
for cfg, name in [(home/'.claude.json', 'claude.json'), (home/'.codex/config.toml', 'codex-config.toml')]:
    if cfg.exists():
        shutil.copy2(cfg, backup/name)
        (backup/name).chmod(0o600)
cfg = home/'.claude.json'
config = json.loads(cfg.read_text())
entry = config['mcpServers']['second-brain']
entry.update(type='stdio', command='/usr/bin/ssh', args=[
    '-T', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=8', 'mac-studio-ts',
    'env', 'SECOND_BRAIN_SOURCE=claude', 'SECOND_BRAIN_TIMEOUT_SECONDS=20',
    '/Users/bernhard/.local/bin/second-brain-mcp-p50',
])
entry.pop('url', None)
for name in ['SECOND_BRAIN_URL', 'SECOND_BRAIN_TOKEN']:
    entry.get('env', {}).pop(name, None)
cfg.chmod(0o600)
cfg.write_text(json.dumps(config, indent=2)+'\n')
print('Client config backups:', backup)
PYSSHCLIENT
```

The script never reads a token file or displays credentials. It removes
legacy inline URL/token settings from this entry; the remote launcher owns
those settings. Unrelated environment settings are preserved.

### 3. Update Codex's existing SSH entry

Privately edit the existing entry in `~/.codex/config.toml` to use the same
remote launcher with the Codex source. Merge into its actual server table;
do not duplicate it or replace unrelated settings:

```toml
[mcp_servers.second-brain]
command = "/usr/bin/ssh"
args = [
  "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "mac-studio-ts",
  "env", "SECOND_BRAIN_SOURCE=codex", "SECOND_BRAIN_TIMEOUT_SECONDS=20",
  "/Users/bernhard/.local/bin/second-brain-mcp-p50",
]
```

Remove the old remote LAN URL argument. Do not add a token to this entry;
remove any obsolete inline `SECOND_BRAIN_URL` / `SECOND_BRAIN_TOKEN` env
settings for this server. Keep the config protected:

```sh
chmod 600 "$HOME/.codex/config.toml"
```

### 4. Restart both clients and verify actual tool calls

Start fresh Claude Code and Codex sessions so the old SSH-launched MCP
processes are replaced. ON THE MACBOOK run:

```sh
claude mcp list
codex mcp list
```

Expect Claude Code's `second-brain` to be Connected. Confirm Codex lists the
SSH/remote-launcher command and its MCP connection succeeds in a new session.
Invoke `recent(limit=1)` from each client and inspect the results privately.
Connection listing checks stdio MCP discovery; the actual tool call verifies
that the remote process reaches the authenticated gateway. Do not paste note
contents or configuration environments into shared logs.

If needed, ON THE MACBOOK this read-only SSH probe performs the HTTP checks
**on the Mac Studio** and prints only statuses; the token never leaves it:

```sh
ssh -T -o BatchMode=yes -o ConnectTimeout=8 mac-studio-ts /Users/bernhard/Development/second-brain-mcp/.venv/bin/python - <<'PYREMOTEHTTP'
from pathlib import Path
from urllib.request import Request, urlopen
key = (Path('/Users/bernhard/.config/second-brain/token')).read_text().strip()
assert key
for path in ['/health', '/api/recent?limit=1']:
    request = Request('http://100.112.235.122:8088'+path,
                      headers={'Authorization': 'Bearer '+key})
    with urlopen(request, timeout=10) as response:
        assert response.status == 200
        response.read()
        print(path, response.status)
PYREMOTEHTTP
```

Gateway requests from these MacBook clients originate on the **Mac Studio**.
A Studio source IP alone therefore does not establish which Mac initiated
the tool call. Until both client entries are switched and their old MCP
processes restarted, 401s from the Studio's IPs may come from the legacy
remote processes. The old LAN URL itself produces a connection failure;
any legacy process reaching Tailscale without the token receives 401.
These transitional failures are expected; keep gateway enforcement enabled.

If a MacBook config edit fails, restore the corresponding backup from step 2
and restart that client. This restores its old SSH setup, which still cannot
access the enforced gateway until the launcher change is applied. No P50 or
Mac Studio rollback is required for a MacBook configuration issue.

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
and LAN/loopback refusal passed; read-only backup health passed. The corrected MacBook
instructions use the existing SSH-to-Mac-Studio launcher, with no local MCP
installation or token transfer. Shell/Python/TOML syntax checks passed, as
did isolated tests of exact SSH arguments, config preservation/backups and
0600 permissions; no local token was created or read. No SSH commands or
scripts were run on a real Mac by this worker.
The five-minute watch passed 20 checks and a final probe, with zero gateway
errors, zero service restarts and **zero 401 caller IPs during the watch**.
It completed at 2026-11-18 07:46:40 CET. The two deliberate missing/wrong-token
401 probes were verified before the watch and excluded from this count.
No rollback was needed. The user is updating the MacBook's two SSH entries;
verification of those new sessions remains pending. Later Studio-source 401s
during that transition do not change the historical watch result above.

Documentation follow-up snapshot at **2026-11-18 08:01:13 CET**: enforcement
and the sole Tailscale listener were unchanged; sanitized journal inspection
found zero 401s in the preceding 15 minutes. This is a point-in-time P50
observation, not verification that both MacBook sessions have been updated.
