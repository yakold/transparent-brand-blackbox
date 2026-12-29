# 测试机 Claude Code 屏蔽配置（2026-12-29 已应用并验证）

本目录是 测试机（Windows 11 / <user>）上 Claude Code 2.1.358 的“少发包”配置与验证记录。
实际改动了两处系统/用户配置：

1. `C:\Users\<user>\.claude\settings.json`
   - 在原 `env` 中新增（原 `ANTHROPIC_BASE_URL`/`ANTHROPIC_API_KEY` 等原值保持不变）：
     ```json
     "DISABLE_TELEMETRY": "1",
     "DO_NOT_TRACK": "1",
     "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
     "DISABLE_GROWTHBOOK": "1",
     "DISABLE_ERROR_REPORTING": "1"
     ```
   - 顶层新增：
     ```json
     "skipWebFetchPreflight": true
     ```
   - 原文件备份：`config\settings.before.json`（含原 API key，勿外传）
   - 脱敏后的“已应用版本”：`config\settings.applied.redacted.json`
   - 可直接合并的片段：`config\settings.claude-hardening.snippet.json`

2. `C:\Windows\System32\drivers\etc\hosts`
   追加：
   ```
   # Claude Code (测试机): block Anthropic first-party API host; model traffic uses ccr gateway
   127.0.0.1 api.anthropic.com
   ::1 api.anthropic.com
   ```
   - 原 hosts 备份：`config\hosts.before.txt`
   - 应用脚本（需管理员/UAC）：`config\apply_hosts.ps1`；日志 `hosts_apply.log`
   - 还原脚本（需管理员/UAC）：`config\restore_hosts.ps1`（覆盖回 `hosts.before.txt` 并 flushdns）

可选：若想同时设置用户级环境变量（不依赖 settings.json），可运行 `set-user-env.ps1`（同样五项=1）；但不必要，已实测 settings.json 的 `env` 在启动早期生效。

## 验证结果（详见 `evidence\hardening_verification.txt`）

- 应用后（仅 settings.json 生效、进程环境变量不设）在隔离配置下实跑 `claude.exe -p "Reply with exactly: OK" --output-format json`：
  - 结果 `result: OK`；只抓到 `POST http://gateway.local:3456/v1/messages?beta=true`（200）；
  - **没有** `/api/event_logging/v2/batch`、**没有** `/api/eval`、**没有** `/api/directory/server-urls`，也 **没有** 任何到 `api.anthropic.com` 的连接。
- hosts 验证：`api.anthropic.com` 解析为 `127.0.0.1` / `::1`；`curl https://api.anthropic.com/` 139ms 内连接失败（HTTP 000）；关闭代理直连跑 claude `-p` 仍 `result: OK`（模型走 ccr）。
- 开关差异提醒：`DO_NOT_TRACK`、`DISABLE_GROWTHBOOK` 必须设成 `1` 才生效（写 `0` 在 2.1.358 实测等于未设）；`DISABLE_TELEMETRY`、`CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` 写 `0` 也生效（非空即开）。为避免歧义，实际配置全部用 `"1"`。
- **升级提醒**：`hosts` 屏蔽 `api.anthropic.com` 不影响升级（升级走 `downloads.claude.ai` / `releases.claude.com`，`claude update` 可手动执行；官方 API 账号/模型直连会受影响，但 测试机 走 ccr 网关不受影响）。**但 `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` 本身会关闭自动更新**（二进制字符串：`CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC normally turns auto-updates off, but not with this mirror set`）；如需自动更新，去掉该变量或定期手动 `claude update`。
- `skipWebFetchPreflight: true` 用于绕过 WebFetch 的 `api.anthropic.com` 域名预检（本次配置已写入）。

## 可选：ccr 前剥离身份的本地代理

脚本：`config\strip_proxy.py`
```powershell
python config\strip_proxy.py 3457 gateway.local 3456
```
然后把 Claude 的 `ANTHROPIC_BASE_URL` 改为 `http://127.0.0.1:3457`（当前实际配置保持直连 ccr，未改）。

它对 `POST /v1/messages*` 做：
- 删除 `metadata.user_id`（`device_id`/`account_uuid`/`session_id`/`cc_entrypoint` 随该 JSON 字符串一起删除；metadata 空则移除 metadata 字段）；
- 从文本块删除 ` - Primary working directory: ...`、` - Additional working directories: ...`、` - Home directory (~): ...`、` - Is a git repository: ...`；
- 删除含 `# gitStatus` 的 `<system-reminder>...</system-reminder>` 块（分支/Git user/Status/Recent commits）。

实测（隔离配置 + git 测试仓库 + hosts 屏蔽 + strip proxy）：请求 58,048 B → 57,116 B，`metadata` 移除、cwd 行 1、`Is a git repository` 行 1、gitStatus reminder 1 均被剥离；ccr 网关返回 200，`result: OK`。日志在 `strip_proxy.log`、剥离后的请求在 `last_sanitized_request.json`（含会话内容，勿外传）。
