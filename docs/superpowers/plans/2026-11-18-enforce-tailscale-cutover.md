# Enforce Tailscale cutover implementation plan

> Execution: inline in the existing worker, using the executing-plans skill;
> the user explicitly approved the cutover and delegated the bind choice.

**Goal:** Require bearer authentication and restrict the deployed gateway to
100.112.235.122:8088 while preserving identified local callers.

**Architecture:** Keep one uvicorn listener, using the existing BRAIN_HOST
unit expansion. Migrate the sole identified maintenance HTTP helper from a
hardcoded loopback URL to the deployed BRAIN_HOST/BRAIN_PORT plus token.
Backup health is independent of HTTP. Two listeners would add an unnecessary
service to maintain; no recurring loopback client was identified.

**Tech stack:** Existing FastAPI/uvicorn user service, dotenv, urllib, systemd.

**Spec:** User-approved 2026-11-18 enforcement cutover request in this session.

## Constraints and review focus

- No Mac access, push, PR, sudo writes, Postgres or Docker changes.
- Never output credentials, environment contents, request/response bodies or notes.
- Back up deployed .env, gateway unit and every modified maintenance file.
- Keep the existing token; Mac Studio is migrated, MacBook Pro is knowingly pending.
- Validate exact local listening address and both current LAN interfaces.
- Local helper must retain its content-type header and add bearer auth.
- Never execute the smoke script's database-writing body.
- Roll back to warn + original bind immediately on critical failure.

## Task 1: audit and local helper compatibility

- [x] Inspect maintenance, scripts, service definitions, cron and MCP configs;
  output only names, sanitized URLs and access metadata.
- [x] Identify historical loopback calls and the smoke helper's dynamic URL.
- [x] Back up live .env, gateway unit and live-gateway-smoke.py under a new
  protected timestamped directory outside the deployed gateway.
- [x] Update only the helper URL and Authorization header; compile the script
  and run extracted helper tests against fake requests, never its DB code.

## Task 2: deploy and verify

- [x] Atomically set AUTH_MODE=enforce and BRAIN_HOST=100.112.235.122 while
  retaining token and all other environment settings. Restart once.
- [x] Check /health 200, unauthenticated and wrong-token API 401, valid-token
  API 200; verify only Tailscale listener and refusal on LAN/loopback.
- [x] Execute only the maintenance helper's extracted HTTP function for a
  read-only local health/API check using the configured Tailscale URL.
- [x] Run maintenance.py --check once; require success.
- [x] Monitor service, health and authenticated API for five minutes, collect
  401 caller IPs without printing query strings, and distinguish test traffic.
- [x] Automatic rollback was armed; no critical failure occurred and no
  rollback was needed.

## Task 3: durable record and MacBook instructions

- [x] Update SECURITY_ROLLOUT.md to show actual current state and confirmed
  Mac Studio launcher; add 'Migrate the MacBook Pro' with ON-MacBook commands
  for SSH-to-Mac-Studio launcher configuration in Claude/Codex, connection
  checks and remote read-only verification; no token goes to the MacBook.
- [x] Validate documented shell/Python syntax; commit repo changes locally.
- [x] Refresh the existing registered report and report measured outcome,
  backups, unexpected 401 callers and accepted MacBook risk.

## Measured outcome

Cutover passed: sole Tailscale listener, required bearer auth, local HTTP
helper migrated and verified without DB writes, read-only backup health
passed. Five-minute watch completed 07:46:40 CET with 20 checks, zero errors,
zero restarts and zero unexpected 401 callers. Original files are protected
in /home/markus/second-brain-gateway.pre-enforce-20261118T074052+0100.
MacBook commands passed isolated documentation checks. No Mac access, push
or PR. Report refreshed in place; only documentation is changed in this repo.

Follow-up client discovery: the MacBook has no local MCP installation; it
starts MCP on the Mac Studio through SSH. The user is switching both entries
to the existing Studio launcher. The corrected report supersedes the earlier
local-install/token-transfer instructions; Studio IPs can represent MacBook
requests, and transitional 401s are expected until both clients restart.
