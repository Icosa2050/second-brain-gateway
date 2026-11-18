# Second Brain hardening and Mac rollout — 2026-11-18

## Current deployment

The gateway is deployed at `/home/markus/second-brain-gateway` with
`AUTH_MODE=warn`, a freshly generated `SECOND_BRAIN_TOKEN` in `.env` (0600),
and its original `BRAIN_HOST=0.0.0.0`, `BRAIN_PORT=8088`. Warning mode accepts
all callers; it does **not** yet prevent unauthorized access. `/health` and
the HTML shell stay public even in enforcement mode. The web page now has a
password field for the token, which stays in page memory.

The gateway was restarted once. Health and read-only API checks passed via
127.0.0.1 and 100.112.235.122, with and without the token. No database or Docker
configuration was changed. Both repositories contain local commits only.

Protected full deployment backup:
`/home/markus/second-brain-gateway.pre-auth-20261118T064904+0100`
(directory 0700; its `.env` is 0600).

## Findings and limitations

- The listener is on all IPv4 interfaces, including networks the laptop joins.
  Root firewall rules could not be verified: `sudo -n ufw status verbose` and
  `sudo -n nft list ruleset` require interactive authentication. No sudo writes
  were attempted. Binding to all interfaces does not prove internet reachability.
- Gateway journals since November 1 showed client IPs 192.168.178.34 (62
  requests), 192.168.178.45 (28), 100.124.184.44 (24), 127.0.0.1 (3), and
  192.168.178.42 (1), at investigation time. The user confirmed that
  100.124.184.44 is Bernhard's Mac Studio; the other IPs are not attributed.
  Old access logs did not include user agents. Warning mode now records only
  unauthenticated callers' IP/user agent, with escaped, bounded user agents.
- No second-brain server appeared in the inspected P50 global `.claude.json`,
  `.codex/config.toml`, or named project MCP configuration files. This does not
  rule out other local clients; loopback calls exist in historical logs.
- MCP defaults to `SECOND_BRAIN_URL=http://localhost:8088`; other settings are
  `SECOND_BRAIN_TIMEOUT_SECONDS`, `SECOND_BRAIN_DEFAULT_PROJECT`,
  `SECOND_BRAIN_SOURCE`, and the legacy `SECOND_BRAIN_API_KEY` /
  `SECOND_BRAIN_API_KEY_HEADER`. New `SECOND_BRAIN_TOKEN` sends a bearer header.
  When unset, existing behavior is preserved. Bearer takes precedence if the
  legacy header is also named Authorization.
- Fresh installation exposed an existing dependency incompatibility: MCP 2.x
  removed `FastMCP`. The client now requires `mcp[cli]>=1.12.0,<2`.
- Confirmed Mac Studio client (user `bernhard`, Tailscale 100.124.184.44):
  Claude Code user-scope MCP server `second-brain`, configured in
  `/Users/bernhard/.claude.json`, running
  `/Users/bernhard/Development/second-brain-mcp/.venv/bin/second-brain-mcp`.
  This is a local checkout and venv, not a uv tool installation. Other Macs
  may use the same layout, but their details are unconfirmed.
- No Mac was accessed or changed by this task. Their migration and the
  enforcement cutover remain manual.

## 1. Install the local MCP commit on every Mac

The update has **not** been pushed to GitHub, so an ordinary GitHub pull will
not fetch it. Local MCP branch: `ao/dev/gateway-hardening/mcp-token` in
`/home/markus/Development/second-brain-mcp`, commit
`16fea396406ce1c3346ea5897a2eff9f615369b7`. Its working checkout is
`/tmp/second-brain-mcp-hardening`; the commit remains in the repository even
if that temporary checkout is removed.

On Bernhard's Mac Studio, run the following as `bernhard`; `$HOME` resolves
to `/Users/bernhard`. These commands update its existing local checkout and
venv, which already supplies the configured executable. On other Macs,
confirm their checkout and executable paths first. If SSH to the P50 is
available:

```sh
cd "$HOME/Development/second-brain-mcp"
git status --short
# Stop here if there are uncommitted edits; preserve them first.
git fetch ssh://markus@100.112.235.122/home/markus/Development/second-brain-mcp ao/dev/gateway-hardening/mcp-token
git switch -c gateway-bearer-auth 16fea396406ce1c3346ea5897a2eff9f615369b7
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m unittest discover -s tests -v
```

If SSH is unavailable, on the P50 create a code-only Git bundle with
`git -C /home/markus/Development/second-brain-mcp bundle create /tmp/second-brain-mcp-token.bundle ao/dev/gateway-hardening/mcp-token`,
transfer it privately, and substitute
`git fetch /path/to/second-brain-mcp-token.bundle ao/dev/gateway-hardening/mcp-token`
for the fetch above. Never transfer the full gateway `.env`; it includes DB credentials.

## 2. Transfer only the token into a private Mac file

On each Mac, over your existing SSH/Tailscale connection:

```sh
umask 077
mkdir -p "$HOME/.config/second-brain"
chmod 700 "$HOME/.config/second-brain"
ssh markus@100.112.235.122 /home/markus/second-brain-gateway/.venv/bin/python - > "$HOME/.config/second-brain/token.new" <<'PY'
from dotenv import dotenv_values
value = dotenv_values('/home/markus/second-brain-gateway/.env')['SECOND_BRAIN_TOKEN']
assert value
print(value)
PY
# Continue only if SSH succeeded and token.new is nonempty.
test -s "$HOME/.config/second-brain/token.new" && mv "$HOME/.config/second-brain/token.new" "$HOME/.config/second-brain/token"
chmod 600 "$HOME/.config/second-brain/token"
```

The redirected output never displays the token. Without SSH, transfer only
this single value through a trusted password manager or equivalent private
channel. Do not put it into chat, shell arguments, URLs, or source control.

## 3. Configure and restart every Mac MCP client

Keep each client's other environment settings. Set:

- `SECOND_BRAIN_URL=http://100.112.235.122:8088`
- `SECOND_BRAIN_TOKEN` to the exact value from the private token file.
- The MCP command to the **absolute path of the newly installed**
  `.../second-brain-mcp/.venv/bin/second-brain-mcp`, with no arguments. An old
  uvx/GitHub command may still run code without bearer support.

For Bernhard's Mac Studio, close running Claude Code sessions, then run this
command as `bernhard`. It backs up `/Users/bernhard/.claude.json`, updates only
the existing user-scope `second-brain` entry, and reads the token from the
private file created in step 2. It preserves other environment settings and
servers and does not display credentials. Editing the file avoids putting
the token into `claude mcp add -e` shell arguments.

For other Claude Code installations, confirm the active config and server
name first; change `cfg` and `name` below if necessary. For Claude Desktop,
use `Path.home() / 'Library/Application Support/Claude/claude_desktop_config.json'`
as `cfg` instead.

```sh
python3 - <<'PYMAC'
from pathlib import Path
from datetime import datetime
import json, os, shutil
os.umask(0o077)
cfg = Path.home() / '.claude.json'
name = 'second-brain'
config = json.loads(cfg.read_text())
entry = config['mcpServers'][name]  # Verify the existing name; do not add a duplicate.
backup = cfg.with_name(cfg.name + '.bak-' + datetime.now().strftime('%Y%m%dT%H%M%S'))
shutil.copy2(cfg, backup)
backup.chmod(0o600)
entry['command'] = str(Path.home() / 'Development/second-brain-mcp/.venv/bin/second-brain-mcp')
entry['args'] = []
entry.setdefault('env', {}).update({
    'SECOND_BRAIN_URL': 'http://100.112.235.122:8088',
    'SECOND_BRAIN_TOKEN': (Path.home() / '.config/second-brain/token').read_text().strip(),
})
cfg.write_text(json.dumps(config, indent=2) + '\n')
cfg.chmod(0o600)
PYMAC
```

Start a new terminal/Claude Code session and check discovery:

```sh
claude mcp list
```

Expect the user-scope `second-brain` server to be connected, using
`/Users/bernhard/Development/second-brain-mcp/.venv/bin/second-brain-mcp`
on the Mac Studio. Then open Claude Code and invoke `recent(limit=1)` privately;
`claude mcp list` checks discovery/connection, while the tool call verifies
that the MCP subprocess can reach the HTTP gateway with the token. Do not
paste note results or client environment values into shared logs.

For Codex, back up `~/.codex/config.toml` (0600), and privately edit the
existing server's `command`, `args`, and environment, using this structure.
Replace the placeholder in your private editor, never a shell command:

```toml
[mcp_servers.second-brain]
command = "/Users/YOUR_USER/Development/second-brain-mcp/.venv/bin/second-brain-mcp"
args = []

[mcp_servers.second-brain.env]
SECOND_BRAIN_URL = "http://100.112.235.122:8088"
SECOND_BRAIN_TOKEN = "<private token value>"
```

Merge into existing tables rather than duplicating them; preserve other
settings. Fully restart Claude/Codex so the MCP subprocess receives the new
environment. In each client invoke `recent(limit=1)` as a real MCP check;
inspect results privately. On the P50, the caller should no longer produce
an `Unauthenticated API caller` warning. Test each Mac separately while its
identity/IP is known. Warning mode alone cannot prove all clients migrated.

Read-only HTTP verification on each Mac (prints statuses only):

```sh
python3 - <<'PY'
from pathlib import Path
from urllib.request import Request, urlopen
key = (Path.home()/'.config/second-brain/token').read_text().strip()
for path in ['/health', '/api/recent?limit=1']:
    req = Request('http://100.112.235.122:8088'+path,
                  headers={'Authorization': 'Bearer '+key})
    with urlopen(req, timeout=10) as response:
        response.read()  # Discard all response contents.
        print(path, response.status)
PY
```

Both responses should be 200. HTTP is acceptable here only over the trusted
Tailscale path; use TLS for any transport outside it.

## 4. Cut over only after all clients pass

**Not performed by this task.** Do not enforce or change the bind until the
Mac updates above are complete. Configure any P50 clients to use the same
Tailscale URL. This avoids needing two uvicorn listeners. After cutover,
localhost:8088 will no longer work; update any local probes as well. If a
client must retain localhost, postpone the bind change and plan a separate
loopback listener instead of assuming uvicorn can bind two hosts.

On the P50, save a protected pre-cutover backup and edit only these settings:

```sh
/home/markus/second-brain-gateway/.venv/bin/python - <<'PY'
from pathlib import Path
from datetime import datetime
import os, shutil
os.umask(0o077)
live = Path('/home/markus/second-brain-gateway')
backup = live.with_name('second-brain-gateway.pre-enforce-' + datetime.now().strftime('%Y%m%dT%H%M%S'))
backup.mkdir(mode=0o700)
for name in ['app.py', '.env']:
    shutil.copy2(live/name, backup/name)
(backup/'.env').chmod(0o600)
env = live/'.env'
lines = [line for line in env.read_text().splitlines()
         if not line.strip().startswith(('AUTH_MODE=', 'BRAIN_HOST='))]
env.write_text('\n'.join(lines)+'\nAUTH_MODE=enforce\nBRAIN_HOST=100.112.235.122\n')
env.chmod(0o600)
print('Pre-cutover backup:', backup)
PY
systemctl --user restart second-brain-gateway.service
systemctl --user is-active second-brain-gateway.service
ss -ltn 'sport = :8088'
```

Expect only `100.112.235.122:8088`, not `0.0.0.0:8088`. The Tailscale
interface must be present; if it is unavailable, the listener cannot start.

Repeat the authenticated HTTP and actual MCP checks on **every Mac** and on
any P50 client. Also verify enforcement from the P50; this prints no data:

```sh
/home/markus/second-brain-gateway/.venv/bin/python - <<'PY'
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from dotenv import dotenv_values
base = 'http://100.112.235.122:8088'
key = dotenv_values('/home/markus/second-brain-gateway/.env')['SECOND_BRAIN_TOKEN']
with urlopen(base+'/health', timeout=10) as response:
    assert response.status == 200
for value in [None, 'Bearer deliberately-wrong-token', 'Bearer '+key]:
    headers = {} if value is None else {'Authorization': value}
    try:
        with urlopen(Request(base+'/api/recent?limit=1', headers=headers), timeout=10) as response:
            status = response.status
            response.read()
    except HTTPError as error:
        status = error.code
    expected = 200 if value == 'Bearer '+key else 401
    assert status == expected, (status, expected)
    print('API status', status)
PY
```

Check service state and logs for a few minutes without dumping request
bodies, responses, or environment variables.

## 5. Rollback

For any failed cutover, restore `.env` from the **pre-enforce backup path
printed in step 4**, then restart the user gateway service. This returns to
warn mode, retains the new token and code, and restores the previous bind:

```sh
cp -p /home/markus/second-brain-gateway.pre-enforce-REPLACE_TIMESTAMP/.env /home/markus/second-brain-gateway/.env
chmod 600 /home/markus/second-brain-gateway/.env
systemctl --user restart second-brain-gateway.service
```

For a full rollback of this task's gateway deployment, restore the original
app and environment from the full backup (this removes bearer support):

```sh
cp -p /home/markus/second-brain-gateway.pre-auth-20261118T064904+0100/app.py /home/markus/second-brain-gateway/app.py
cp -p /home/markus/second-brain-gateway.pre-auth-20261118T064904+0100/.env /home/markus/second-brain-gateway/.env
chmod 600 /home/markus/second-brain-gateway/.env
systemctl --user restart second-brain-gateway.service
```

Verify `/health` and read-only API status at the restored bind. Token-capable
MCP clients remain backward compatible with the old gateway. On a Mac, restore
its backed-up client config and reinstall its previous client checkout only
if needed; never discard unrelated local edits.

## Backup alert diagnosis and repair

All relevant units are `systemctl --user` units in
`/home/markus/.config/systemd/user/`; no system units with these names exist.
The alert unit's first command contained an unquoted message including
`systemctl --user ...`. `logger` parsed `--user` as an option and failed;
its second command, `notify-send`, was never reached. This was a persistent
failure from November 6, not evidence of a current backup failure.

Changed only `second-brain-backup-alert.service`: inserted `--` before the
logger message. Its notification remains best-effort (`ExecStart=-...`).
There is no separate alert script. Unit backup:
`/home/markus/.config/systemd/user/second-brain-backup-alert.service.bak-20261118T064910+0100`.

Unit verification passed, the user manager was reloaded, and a separate
transient user service sent a harmless, explicitly labelled test log and
desktop notification successfully (exit 0). The real backup was never broken
or manually triggered. The stale alert failure was cleared. Its historical
`ExecMainStatus=1`/November 6 exit timestamp remain until a real new invocation;
its current `Result=success`, `ActiveState=inactive` show it is no longer failed.

Last backup success at investigation: **2026-11-18 06:03:30 CET**. A fresh
health check completed successfully at **06:49:11 CET**, reporting recent
local checksums and Dropbox sync verified. Both timers remained active.
The read-only health code is `/home/markus/second-brain-maintenance/maintenance.py --check`;
that script was inspected but not changed.

To undo the alert edit, restore the backed-up unit, then run
`systemctl --user daemon-reload`. That would reintroduce the known logger bug.

## Validation

- Gateway: 10 database-free unittest tests passed, including all API routes,
  real-router rejection before database/validation, fail-closed configuration,
  constant-time comparison, malformed/duplicate credentials, log sanitization,
  and public health. The full router tests ran outside the restrictive sandbox;
  its sync-handler execution hung inside the sandbox. A FastAPI dependency
  deprecation warning on Python 3.14 did not affect the tests.
- MCP: 6 tests passed, covering all endpoint request headers, unset-token and
  legacy-header compatibility, header precedence, and safe error text.
- Live gateway: health and API checks passed on loopback and Tailscale, both
  authenticated and unauthenticated as expected in warning mode. The three-minute
  watch passed all 12 checks with no errors or service restarts. Only test probes
  appeared during this window: user agents `second-brain-deployment-check` and
  `Python-urllib/3.14`. No Mac traffic was observed during this short watch.
- Backup alert: unit verification and test logger/desktop notification passed;
  fresh backup health check passed without writing to Postgres or Docker.
