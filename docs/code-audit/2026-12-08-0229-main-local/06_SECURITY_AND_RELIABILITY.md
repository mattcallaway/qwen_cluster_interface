# 06 — Security and Reliability

> Run `2026-12-08-0229-main-local` · Repo `qwen_cluster_interface` · Branch audited: **`main` (local checkout)** — no branch named `working-` exists in this repository; the user chose the local version · Commit `05ad9883b4ba3008405515fb2c95a69af6fc15b4`

## Summary

No CRITICAL issue was confirmed. The live service configuration is hardened as intended (`QC_ENV=production`, non-default secret key and admin password — checked by length/default-equality only; values never read into this report; bound to 127.0.0.1; `QC_KNOWN_HOSTS_PATH` set). Findings below are code-level.

| ID | Severity | Title | Confidence |
|---|---|---|---|
| [AUD-0002](03_COMPLETE_FINDINGS.md#aud-0002) | HIGH | Sandbox SSH client trusts any host key (AutoAddPolicy) and never persists/pins it | High confidence |
| [AUD-0009](03_COMPLETE_FINDINGS.md#aud-0009) | MEDIUM | Broad exception swallowing: 183 non-test `except ...: pass/continue` sites (122 bandit B110) hide failures | Confirmed |
| [AUD-0037](03_COMPLETE_FINDINGS.md#aud-0037) | MEDIUM | Installed environment has 58 known dependency advisories, including 10 in `pypdf` 6.21.1 which parses user-uploaded PDFs | High confidence |
| [AUD-0038](03_COMPLETE_FINDINGS.md#aud-0038) | MEDIUM | Unescaped `innerHTML` sinks in chat context preview and observatory tables (DOM XSS if any rendered string is attacker-influenced) | High confidence |
| [AUD-0006](03_COMPLETE_FINDINGS.md#aud-0006) | LOW | Session tokens are stateless: logout does not revoke, and cookie lifetime ignores configuration | Confirmed |
| [AUD-0007](03_COMPLETE_FINDINGS.md#aud-0007) | LOW | `POST /login` has no CSRF protection (login CSRF) and rate-limits only by IP+username | High confidence |
| [AUD-0008](03_COMPLETE_FINDINGS.md#aud-0008) | LOW | Local GPU inference daemon exposes unauthenticated mutating endpoints on loopback | Confirmed |
| [AUD-0015](03_COMPLETE_FINDINGS.md#aud-0015) | LOW | Standing Watch parses untrusted RSS/Atom with stdlib `xml.etree` instead of defusedxml | High confidence |
| [AUD-0022](03_COMPLETE_FINDINGS.md#aud-0022) | LOW | Pipeline-parallel stage server binds all interfaces; unauthenticated vps_agent URL opener allows `file:` schemes | Suspected |
| [AUD-0023](03_COMPLETE_FINDINGS.md#aud-0023) | INFO | Enrollment token IDs and operational identifiers are committed in report documents | High confidence |

## Authentication and authorization

- Session token = HMAC(`user:timestamp`) with `QC_SECRET_KEY`; compare uses `hmac.compare_digest`. Cookie is `httponly`, `samesite=lax`, `secure` when HTTPS (routes/auth.py:157-164). Stateless (no revocation) — [AUD-0006](03_COMPLETE_FINDINGS.md#aud-0006).
- CSRF token is derived from the session cookie (auth.py:99-116); form routes use `_guard`/`verify_csrf`; API routes use bearer/session `_auth(...)`. Login form lacks CSRF — [AUD-0007](03_COMPLETE_FINDINGS.md#aud-0007). The `app` has a single operator identity; project-level authorization checks exist only in the artifact routes (`_user_can_access_project`). Multi-user isolation was **not** assessed.
- Failed-login rate limit is persisted in a `login_attempts` table.

## Trust boundaries reviewed

- **Uploads (new):** 25 MiB transport cap, ZIP-bomb pre-checks, `defusedxml`, directive stripping, `untrusted_document` provenance — covered by 5 tests that pass. Open items: [AUD-0016](03_COMPLETE_FINDINGS.md#aud-0016), [AUD-0037](03_COMPLETE_FINDINGS.md#aud-0037) (pypdf advisories), [AUD-0038](03_COMPLETE_FINDINGS.md#aud-0038) (render-side escaping).
- **Worker → controller:** lease/credential/provenance checks are strict (they are what fail the old orchestrator tests, AUD-0031). Not weakened.
- **Controller → sandbox host (SSH):** host-key trust gap — [AUD-0002](03_COMPLETE_FINDINGS.md#aud-0002).
- **SSRF:** pinned-socket fetcher with dedicated tests (`test_ssrf_advanced`, `test_stage08c2_browser_egress`) pass; not independently attacked.
- **Subprocess/exec:** bandit found no `shell=True`; `eval/exec/pickle` only in `docs/verified-work/rehearsal/*` (rehearsal scripts, not runtime). chmod 0o666/0o1777 hits (bandit B103 HIGH) are deliberate temp-dir handling (`protected_repo_verifier.py:1320`, `vps_agent/executor.py:1050`) — INFO, not a finding.

## Reliability and data integrity

- SQLite opened with WAL, `foreign_keys=ON`, 30 s busy timeout (database.py:12-18); migrations are atomic with pre-migration backup (`test_migrations`, `test_stage08a` pass).
- Append-only triggers protect `worker_executions`, `orchestration_events`, plan revisions.
- **Gaps:** swallowed exceptions [AUD-0009](03_COMPLETE_FINDINGS.md#aud-0009); silent ingestion truncation [AUD-0016](03_COMPLETE_FINDINGS.md#aud-0016); orchestrator happy path unverified [AUD-0031](03_COMPLETE_FINDINGS.md#aud-0031).
- Race conditions, resource leaks, and non-idempotent jobs were **not** systematically analyzed beyond reading the touched code and observing test results.

## Not assessed

Intrusive/dynamic security testing (explicitly out of scope), TLS/reverse-proxy deployment, Windows service ACLs, the VPS/Pi/laptop host hardening, secrets in untracked files, and the 187 untracked working-tree entries.
