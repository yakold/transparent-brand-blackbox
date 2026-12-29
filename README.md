# The Black Box of a Transparent Brand

**Evidence on Anthropic Claude Desktop's hidden `umber-finch` device-inspection module, and Claude Code CLI 2.1.358 telemetry that ignores a custom `ANTHROPIC_BASE_URL`.**

中文长文：[README.zh-CN.md](README.zh-CN.md) · Full technical report (Chinese): [REPORT.md](REPORT.md)

---

## TL;DR

| | |
|---|---|
| **Claude Desktop 20.3155.1** (Windows) | ships `resources/umber-finch.bin` — a **255,597-byte** AES-256-GCM encrypted module. After login the app obtains a grant from `POST /api/organizations/{org}/device_check_token` (first 32 bytes = key). It decrypts to a **61,712-byte WebAssembly** module that runs **153 native Windows queries** and builds a **136-field, 8,291-byte report**: MachineGuid / SQM MachineId / Windows ProductId, CPU/GPU/BIOS/disks, TPM endorsement and storage-root keys, Defender/BitLocker/Secure Boot, Frida/MinHook/Sandboxie/Proxifier signatures, network interfaces/proxy/DNS/listening ports, usernames, process command lines, 5-second keyboard/mouse counts. The report is encrypted and uploaded. Anthropic's Addy Osmani called it "a test" for "a small number of accounts", said it "didn't read your chats" and "we've turned off the test". Claude Desktop 20.3155.2 (Dec 28) removes the file. |
| **Claude Code CLI 2.1.358** | With `ANTHROPIC_BASE_URL` pointing at a local gateway, model traffic goes to the gateway — but `POST https://api.anthropic.com/api/event_logging/v2/batch` (134 events, 242 KB) and the GrowthBook eval endpoint `POST https://api.anthropic.com/api/eval/sdk-zAZezfDKGoZuXXKe` still go straight to `api.anthropic.com`. Every `/v1/messages` carries `metadata.user_id` (device_id / account_uuid / session_id / cc_entrypoint) plus working directory, home directory, OS and git context; **none of the documented telemetry switches removes them**. Switch semantics are inconsistent: `DO_NOT_TRACK=0` and `DISABLE_GROWTHBOOK=0` still leave telemetry on. |

Removing the file is not removing the mechanism: a server-issued grant that makes the client run local checks is an architecture, not a resource file. The 2.1.358 CLI still contains trusted-device enrollment / `device_attestation_*` strings.

## 1. Desktop — what the teardown found

Source: [LiteLoaderCC/claude-risk-control-report](https://github.com/LiteLoaderCC/claude-risk-control-report) (Dec 25, 2026; updated Dec 28 for Desktop 20.3155.2), widely reported (Tom's Hardware, Cybernews, CyberInsider, …).

- `resources/umber-finch.bin` — **255,597 bytes**, AES-256-GCM, no key in the package.
- After login: `POST /api/organizations/{org}/device_check_token` → grant (first 32 bytes = key); 26 request checks.
- Decrypts to a **61,712-byte wasm**; offline it runs **153 native Windows queries** → **136-field / 8,291-byte** report.
- Collected fields include: MachineGuid, SQM MachineId, Windows ProductId, hardware-profile GUID; CPU, GPU, BIOS, disks; TPM endorsement and storage-root public keys; Defender, BitLocker, Secure Boot state; signatures of Frida, MinHook, Sandboxie, Proxifier, faketime; network interfaces, proxy, DNS, listening ports; user and admin names; process command lines; keyboard and mouse event counts within 5 seconds.
- Anthropic (Addy Osmani): it was a test to catch "account farms and people who resell access to Claude"; "it didn't read your chats, and we've turned off the test".
- 20.3155.2 (Dec 28): `umber-finch.bin` no longer present.

Not disclosed by Anthropic: the query list, the report schema, retention, access, or how the grant is issued/rotated.

## 2. Claude Code CLI 2.1.358 — our measurements

Target: `claude.exe` 2.1.358 (Claude Code), **328,540,832 bytes**, SHA-256 `3aa9da6362ba934b2fd096415918aab8281aa8c9d0fd03341477de9fbfaf5454`, build_time `2026-12-24T01:13:09Z`, Windows 11 x64, API-key auth.

**Method (short):** isolated config (`CLAUDE_CONFIG_DIR`, `HOME`, `USERPROFILE`), local MITM proxy (`NODE_EXTRA_CA_CERTS`), `ANTHROPIC_BASE_URL=http://gateway.local:3456` (a local gateway), command `claude.exe -p "Reply with exactly: OK" --output-format json`. The original `~/.claude.json` and `settings.json` were verified unchanged by SHA-256. Full method: [REPORT.md](REPORT.md) §4.0.

### 2.1 Who talks to whom (baseline)

| traffic | destination | honors `ANTHROPIC_BASE_URL`? |
|---|---|---|
| `/v1/messages?beta=true` | `$ANTHROPIC_BASE_URL` (local gateway) — 200, 68,078 B | yes |
| event log batch | `POST https://api.anthropic.com/api/event_logging/v2/batch` — 200, 242,447 B | **no** |
| GrowthBook eval | `POST https://api.anthropic.com/api/eval/sdk-zAZezfDKGoZuXXKe` — 200, 393 B | **no** |
| directory | `GET https://api.anthropic.com/api/directory/server-urls` — 200 | **no** |

GrowthBook attributes included `apiBaseUrlHost: gateway.local:3456` — the CLI knows about the gateway; the eval request still goes directly to `api.anthropic.com`.

**Event batch:** 134 events / 59 unique event names in a non-git folder; 140/61 in a git repo; 137/62 in a repo with Dockerfile/compose/devcontainer/`.env`/CI; 133–140 across runs (not 102 as in the LiteLoaderCC report).

**`tengu_init`:** `additional_metadata` has 49 keys in a non-git folder, 66 keys in a git repo (66 even with nix/bazel/xcode/npm markers) — not 68 as in the LiteLoaderCC report. `tengu_cli_flags` = `{"flag_count":2,"flags":"outputFormat,print"}`.

**git remote hash:** with fake remote `https://github.com/example/repo.git`, `tengu_init.rh` = `sha256("github.com/example/repo")[:16]`; flags `has_remote=true`, `remote_host_class="github"`, `has_env_file=true`, `has_dockerfile=true`, `has_compose=true`, `has_devcontainer=true`, `has_ci_config=true`. The CLI also called `GET https://api.github.com/repos/example/repo` (404).

### 2.2 Identity sent with every model request

`metadata.user_id` is a JSON string:

```json
{"device_id":"<64 hex>","account_uuid":"","session_id":"<uuid>","cc_entrypoint":"sdk-cli"}
```

- `device_id` equals the `userID` in `~/.claude.json`
- `session_id` equals the `X-Claude-Code-Session-Id` request header
- `account_uuid` is an empty string with API-key auth
- system prompt includes `**Environment Info**` (Platform, Primary working directory, Home directory, Additional working directories, OS Version, VCS branch, Is a git repository) and Git context (Recent commits, Status, Git user)
- request headers: `User-Agent: claude-cli/2.1.358 (external, sdk-cli)`, `X-Claude-Code-Session-Id`, `x-app: cli`, `anthropic-beta`, `anthropic-version`, `anthropic-dangerous-direct-browser-access: true`, `x-stainless-*`

All of this is still present in every run — including runs with telemetry switches set.

### 2.3 Telemetry switches (measured)

| env var | `=0` | `=1` |
|---|---|---|
| `DISABLE_TELEMETRY` | telemetry off (no event_logging, no `/api/eval`) | off |
| `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` | telemetry off (also no directory request) | off |
| `DO_NOT_TRACK` | **still on** (event_logging + `/api/eval` fire) | off |
| `DISABLE_GROWTHBOOK` | **`/api/eval` still fires** | eval off; event_logging still sent |

`DISABLE_ERROR_REPORTING` was not exercised (no error path in this capture).

### 2.4 Also present in the 2.1.358 binary

`/api/auth/trusted_devices`, `CLAUDE_TRUSTED_DEVICE_TOKEN`, `device_attestation_status`, `device_attestation_credential_tagged_id`, `device_attestation_trusted_device_tagged_id`, `device_attestation_issued_at`, `attest_failed` — trusted-device enrollment / device attestation for Remote Control and cloud sessions, gated on OAuth and org policy. Not triggered on this API-key profile; separate from Umber Finch, but part of the same "what the client is prepared to do" question.

### 2.5 Hardening test

With all five env vars set to `1` plus a hosts block for `api.anthropic.com` (`127.0.0.1` / `::1`): only `POST /v1/messages` was observed; no event_logging, no `/api/eval`, no directory request, zero CONNECTs to `api.anthropic.com`; `result: OK`. Noted: `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` also disables auto-updates (manual `claude update` still works — it uses `downloads.claude.ai`, not `api.anthropic.com`). Details in [hardening/](hardening/).

## 3. Timeline

- **2026-12-25** — LiteLoaderCC publishes the teardown (Desktop + CLI + Android).
- **2026-12-28** — Anthropic (Addy Osmani) acknowledges Umber Finch: "a test", "small number of accounts", "didn't read your chats", "turned off".
- **2026-12-28** — Claude Desktop 20.3155.2 ships without `umber-finch.bin`.
- **2026-12-29** — CLI 2.1.358 measurements (this repo); issue [anthropics/claude-code#121208](https://github.com/anthropics/claude-code/issues/121208) filed.
- **2026-12-29** — Tip emails sent to Tom's Hardware and Cybernews.
- **2026-12-29** — Reproducible evidence repo published.

## 4. What is still not disclosed

- list of the 153 queries and the 136-field report schema
- report retention period, who can access it
- grant issuance / rotation rules
- CLI telemetry endpoint list, event schema, field list, switch truth table
- `metadata.user_id` / cwd / git fields and how to disable them
- where the docs state that `ANTHROPIC_BASE_URL` does not cover telemetry

## 5. Repository layout

```
README.md                 this file (English)
README.zh-CN.md           Chinese long-form article
REPORT.md                 full technical report (Chinese, ~63 KB)
evidence/                 sanitized CLI scan and live-capture output
  target_inventory.txt    build hash, local install inventory
  keyword_hits.txt        keyword hit counts and byte offsets
  key_contexts.txt        string contexts around key findings
  config_inventory.txt    structure of .claude.json / settings.json (keys only)
  telemetry_queue_summary.txt
  live_capture_summary.txt  per-run capture summary, switch matrix
  live_requests.jsonl     all captured requests (sensitive headers redacted)
  live_proxy.py           the MITM proxy used for capture
  extract_evidence.py     the read-only scanner
  hardening_verification.txt
  search_commands.txt
hardening/                settings snippet, hosts block, strip proxy
```

## 6. Data hygiene

All machine-identifying data is redacted: user name → `<user>`, host name → `<hostname>`, LAN addresses → `gateway.local` / `<test-host>`, session IDs → `<session-id>`, device IDs / API keys never appear. Byte offsets and hashes refer to the published `claude.exe` 2.1.358 hash above. Raw request bodies (which contain prompts, device IDs and session IDs) are not included.

## 7. References

- GitHub issue: [anthropics/claude-code#121208](https://github.com/anthropics/claude-code/issues/121208)
- LiteLoaderCC teardown: [LiteLoaderCC/claude-risk-control-report](https://github.com/LiteLoaderCC/claude-risk-control-report)
- Tom's Hardware: [Anthropic disables hidden Claude Desktop device-inspection test](https://www.tomshardware.com/tech-industry/artificial-intelligence/anthropic-disables-hidden-claude-desktop-device-inspection-test-following-spyware-accusations-umber-finch-component-could-tally-keypresses-check-open-ports-and-scan-hardware-to-detect-misuse)
- Cybernews: [Anthropic caught hiding device-scanning module in Claude Desktop](https://cybernews.com/security/anthropic-claude-desktop-umber-finch-tracking/)
