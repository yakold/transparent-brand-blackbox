# Claude Code CLI 本机只读逆向报告（测试机）

> 执行环境：Windows 11，<hostname> / <test-host>，用户 <user>
> 目标：`C:\Users\<user>\.local\bin\claude.exe`
> 日期：2026-12-29
> 约束：原始静态阶段只读、不联网（仅执行过 `claude --version`）；后续按用户补充授权，于 2026-12-29 在本机做了隔离配置下的实机 CLI 抓包（经本地 MITM 代理，仍不写原始 `~/.claude` / `~/.claude.json`）。所有本机新建文件都在 `` 下。
> 后续补充：已按用户要求把测试机的 `~/.claude/settings.json` 环境变量与系统 hosts（封 `api.anthropic.com`）实际应用并验证，见 §6；配置与还原脚本在 `config\`。
> 对照报告：LiteLoaderCC《Claude Desktop · Claude Code CLI · Android APK 三端风控上报拆解》（2026-12-25，含 2026-12-28 的 Desktop 20.3155.2 更新）；其 CLI 部分基于 2.1.308 静态 + 2.1.354 字符串比对 + 2.1.358 实机抓流量。

---

## 1. 目标物信息

| 项 | 值 |
|---|---|
| 路径 | `C:\Users\<user>\.local\bin\claude.exe` |
| 版本（`claude --version`） | `2.1.358 (Claude Code)` |
| 大小 | `328,540,832` 字节 |
| SHA-256 | `3aa9da6362ba934b2fd096415918aab8281aa8c9d0fd03341477de9fbfaf5454` |
| 构建时间（遥测 env.build_time） | `2026-12-24T01:13:09Z` |

### 本机其它 Anthropic / Claude 相关安装盘点

- `C:\Users\<user>\.local\bin\`：
  - `claude.exe`（2.1.358，328,540,832 B，当前目标）
  - `claude.exe.2.1.334.bak`（419,112,096 B）
  - `claude.exe.2.1.353.bak`（326,468,768 B）
- `C:\Users\<user>\.local\share\claude\versions\`：`2.1.352`（321,807,008 B）、`2.1.353`（326,468,768 B）、`2.1.358`（328,540,832 B）
- `C:\Users\<user>\.claude\downloads\`：`claude-2.1.337-win32-x64.exe`（381,035,680 B）等历史下载残留
- Claude Desktop：**未安装/找不到** `%LOCALAPPDATA%\AnthropicClaude`、`%LOCALAPPDATA%\Claude`、`%APPDATA%\AnthropicClaude`、`%APPDATA%\Claude`（均 MISSING）。
- npm 全局：当前 `npm root -g` 为 `C:\Users\<user>\AppData\Local\pi-node\current\node_modules`，其中**没有** `@anthropic-ai`；`%APPDATA%\npm\node_modules\@anthropic-ai\claude-code`、`~/.bun/install/global/node_modules/@anthropic-ai` 均不存在。
- `C:\Users\<user>\.claude\` 存在（`settings.json`、`settings.local.json`、`history.jsonl`、`projects/`、`telemetry/`、`shell-snapshots/`、`plugins/` 等）；`C:\Users\<user>\.claude.json` 存在（252,890 B）。
- 结论：测试机上没有 Claude Desktop，**不需要也无法在本机抓 Desktop**；本次目标只有 CLI。

（清单与大小见 `evidence/target_inventory.txt`。）

---

## 2. 结论摘要（先给答案）

1. **没有 umber-finch 等价物。** 2.1.358 二进制全文 0 命中 `umber-finch`、`umberFinch`、`device_check_token`、`heavy-work-worker`、`sendUmberFinch`、`umberFinchAsk`；没有本地加密载荷/服务端 grant 解密 wasm 的设备检查链。`wasm` 字符串（185 处）只是 Bun/WebAssembly 通用引用（如 `delete_asset.wasm`、`$.wasm.compile`、`turbowasm-pack`），`device_check` 仅命中 `device_check_unavailable` 和 `remote_connect_device_check_down`（Remote Control 状态名），`grant`（674 处）全是功能/插件 grant，不是设备检查 grant。
2. **但 CLI 有一个“设备证明/可信设备”的影子机制（非 umber-finch）。** 2.1.358 字符串包含 `/api/auth/trusted_devices`、`CLAUDE_TRUSTED_DEVICE_TOKEN`、`[trusted-device] ... Enrolled device_id=`、`device_token`、`TrustedDeviceToken`、`device_attestation_*`、`attest_failed` 等；它依赖 OAuth 登录与组织策略，服务于 Remote Control / 云会话，没有本地 wasm、没有 grant。本机使用 API key（`.claude.json` 无 `oauthAccount`），本次简单 `-p` 运行未触发；推断当前不会触发（未做需要登录的交互测试）。这与 LiteLoaderCC 报告“CLI 没发现设备证明”存在版本/范围差异。
3. **`/v1/messages` 模型请求自带身份与工位上下文；实机已确认 `metadata.user_id` 是 JSON 字符串。** 本次 baseline 请求体顶层键：`model`、`messages`、`system`、`tools`（15 个）、`metadata`、`max_tokens`、`thinking`、`context_management`、`safeguards`、`output_config`、`stream`；`metadata.user_id` 解析后是 `{"device_id":..., "account_uuid":"", "session_id":..., "cc_entrypoint":"sdk-cli"}`（键集合）：`device_id` 为 64 hex 且 == `.claude.json` 的 `userID`；`account_uuid` 在本机 API-key 模式下是**空字符串**；`session_id` == 请求头 `X-Claude-Code-Session-Id`；`cc_entrypoint="sdk-cli"`。`system` 数组（3 段）含 `**Environment Info**`（Platform、Primary working directory、Home directory (~)、Additional working directories、OS Version、Version control system(branch)、Is a git repository）与 Git 上下文（Recent commits、Status、Git user）。请求头实测 `User-Agent: claude-cli/2.1.358 (external, sdk-cli)`、`X-Claude-Code-Session-Id`、`x-app: cli`、`anthropic-beta`、`anthropic-version`、`anthropic-dangerous-direct-browser-access: true`、`x-stainless-*`、`x-api-key`（打码）；简单 `-p` 请求未出现 `x-claude-code-prompt-id`/`request-class`/`agent-type`/`parent-agent-id`（二进制字符串存在，可能仅特定请求类/子代理使用）。
4. **实机遥测：第一方事件批、GrowthBook 评估都打 `api.anthropic.com`，模型请求打 ccr 网关。** baseline 抓包：`POST http://gateway.local:3456/v1/messages?beta=true`（200，68,078 B）；`POST https://api.anthropic.com/api/eval/sdk-zAZezfDKGoZuXXKe`（200，393 B，GrowthBook 评估，attributes 含 `id`=`deviceID`=userID、`sessionId`、`platform: win32`、`apiBaseUrlHost: gateway.local:3456`、`userType: external`、`appVersion: 2.1.358`、`entrypoint: sdk-cli`）；`POST https://api.anthropic.com/api/event_logging/v2/batch`（200，242,447 B）。第一方批次 134 条事件 / 59 个唯一事件名（git 测试仓库 140/61；rich git 137/62），`tengu_init`、`tengu_cli_flags` 均在；`tengu_cli_flags` 解码为 `{"flag_count":2,"flags":"outputFormat,print"}`（本次命令）。
5. **`tengu_init` 的字段数随仓库状态变化，本次未复现 68。** 实机 `tengu_init`：`event_data` 顶层 14 键，其中 `additional_metadata` 是非 git 目录 **49** 键；在带 git/remote/Dockerfile/compose/devcontainer/.env/CI 的测试仓库为 **66** 键（再加 nix/bazel/xcode/npm 等标记仍 66 键）；报告称 68 键，差 2 个未复现（其列出的类别均出现）。**“启动 102 条事件”本次也未复现**：多次 `-p --output-format json` 运行单批为 **133–140 条**（59–62 个唯一事件名）；数量可能受入口/flags/仓库/配置/时刻影响。报告 `tengu_init` 及 102 条是特定环境抓包结果，不是 2.1.358 固定常数。
6. **开关实机结论（新鲜隔离配置，同命令同 cwd）：报告“非空即生效，写 0 也算打开”并非对所有开关成立。** 实测：`DISABLE_TELEMETRY=0` → 无 `event_logging`、无 `/api/eval`（directory 请求仍在）→ “0 也算开”成立；`CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=0` → 无 `event_logging`、无 `/api/eval`、无 directory → 成立；`DO_NOT_TRACK=0` → 仍有 `event_logging` + `/api/eval`（与未设基线相同），`DO_NOT_TRACK=1` → 两者消失 → **0 不算开**；`DISABLE_GROWTHBOOK=0` → `/api/eval` 仍在，`DISABLE_GROWTHBOOK=1` → `/api/eval` 消失但 `event_logging` 仍在 → **0 不算开**。所有 run 的模型请求（`/v1/messages`）均不受这些开关影响，且 `metadata.user_id`/system 上下文照发；`DISABLE_ERROR_REPORTING` 本次无错误路径可观测，未验证。
7. **git remote 归一化与 `.env` 存在性已实机确认。** 测试仓库 fake remote 设为 `https://github.com/example/repo.git`：`tengu_init` 中 `has_remote=true`、`remote_host_class="github"`、`has_env_file=true`、`has_dockerfile=true`、`has_compose=true`、`has_devcontainer=true`、`has_ci_config=true` 等；`rh` 是 16 hex 且 **等于 `sha256("github.com/example/repo")[:16]`**（即去掉 scheme 与 `.git` 后的 host+path 归一化，至少此 URL 形态验证）；同时 CLI 还请求了 `GET https://api.github.com/repos/example/repo`（404，因 fake repo）。这补实了报告的 remote URL 归一化与 `tengu_init` 仓库特征采集。
8. **硬件指纹/对照结论。** 没有 Desktop 的 153 条原生查询对等物（无 TPM/BitLocker/Defender/SecureBoot/SMBIOS/GPU 等）；CLI 仍只有轻量环境/进程/仓库特征 + `machineID`/`MachineGuid`/`hypervisorUuid`/`getWslVersion` 字符串。LiteLoaderCC 主干（无 umber-finch、每请求带身份/上下文、`ANTHROPIC_BASE_URL` 指向网关时第一方遥测仍发 api.anthropic.com）静态 + 实机一致；**不一致/需修正**：(a) 报告“CLI 没发现设备证明”至少 2.1.358 有 trusted-device/device_attestation 字符串影子（本次未触发）；(b) “0 也算开”仅对 `DISABLE_TELEMETRY`、`CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` 成立，对 `DO_NOT_TRACK`、`DISABLE_GROWTHBOOK` 不成立；(c) 报告 68 字段/102 事件本次实测为 49–66 字段/133–140 事件（依仓库环境变化），未复现其具体数字。

---

## 3. 与 LiteLoaderCC 报告的逐条对照表

> 说明：“一致（静态）”表示 2.1.358 字符串/配置证据与报告一致；“本次实机”表示 2026-12-29 在测试机隔离配置下用本地 MITM 代理实抓（见 §4.0）；“报告实测”表示报告在 2.1.358 环境抓到，本次未在完全相同环境复现。

| # | LiteLoaderCC 说法 | 测试机 / 2.1.358 实查结果 | 判定 | 证据 |
|---|---|---|---|---|
| 1 | CLI 没有 `umber-finch`（或类似加密设备检查） | `umber-finch`/`umberFinch`/`device_check_token`/`heavy-work-worker`/`sendUmberFinch`/`umberFinchAsk` 全部 0 命中；`device_check` 仅 2 个 Remote Control 状态串；`wasm` 均为 Bun/WebAssembly 通用字符串；无 grant 解密 wasm 链 | **一致** | `evidence/keyword_hits.txt`；`evidence/key_contexts.txt` |
| 2 | 每个 `/v1/messages` 的 `metadata.user_id` 带 `device_id`/`account_uuid`/`session_id` | **实机确认**：`metadata.user_id` 是 JSON 字符串，键为 `device_id`、`account_uuid`、`session_id`、`cc_entrypoint`；`device_id`==`.claude.json userID`；`session_id`==`X-Claude-Code-Session-Id` 头；本机 API-key 模式 `account_uuid` 为**空字符串**；`cc_entrypoint="sdk-cli"`。静态：`metadata.user_id` 字面量 @111260309、changelog 2.1.346:760、归属串 @109529830 | **一致（实机）** | `evidence/live_capture_summary.txt`；`evidence/live_requests.jsonl`；`evidence/key_contexts.txt` |
| 3 | 每次请求上下文带工作目录、Git 状态/提交、系统环境；登录邮箱进入模型上下文 | `**Environment Info**` 字符串含 Platform、Primary working directory、Home directory、Additional working directories、OS Version、Version control system (branch)、Is a git repository (@112380476~112380678)；Git 上下文含 `Recent commits:`、`Status:`、`(clean)`、`Git user:` (@113764461)；报告称登录邮箱进上下文，二进制有 `user.email` 允许/正则串（@117178440 等） | **一致（静态）；邮箱进模型上下文未实测** | `evidence/key_contexts.txt` |
| 4 | `ANTHROPIC_BASE_URL` 指向中转，第一方遥测仍发 `api.anthropic.com` | **实机确认**：基线 4 个请求分别是 `GET /api/directory/server-urls`、`POST https://api.anthropic.com/api/eval/sdk-zAZezfDKGoZuXXKe`、`POST http://gateway.local:3456/v1/messages?beta=true`、`POST https://api.anthropic.com/api/event_logging/v2/batch`（均 200）；事件 242,447 B、134 条；GrowthBook attributes 带 `apiBaseUrlHost=gateway.local:3456` 但请求仍直连 api.anthropic.com。静态：硬编码 URL @107634753 | **一致（实机）** | `evidence/live_capture_summary.txt`；`evidence/live_requests.jsonl`；`evidence/key_contexts.txt` |
| 5 | 开关表（见下） | 实机：baseline 有 `event_logging`+`eval`+`directory`；`DISABLE_TELEMETRY=0` 与 `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=0` 均抑制 `event_logging`+`eval`；`DO_NOT_TRACK=0`、`DISABLE_GROWTHBOOK=0` 不抑制（=1 才抑制）；`DISABLE_ERROR_REPORTING` 未观测到错误路径；详见 §3.1 实机矩阵 | **方向大体一致；但“0 也算开”仅部分开关成立；DISABLE_ERROR_REPORTING 未实测** | 见 §3.1；`evidence/live_capture_summary.txt` |
| 6 | CLI 没发现设备证明（表：`CLI 没发现设备证明`） | 2.1.358 找到 trusted-device enrollment + device attestation 字符串：`/api/auth/trusted_devices`、`CLAUDE_TRUSTED_DEVICE_TOKEN`、`[trusted-device] Not enrolled, attempting lazy enrollment with OAuth token`、`device_token`、`TrustedDeviceToken`、`device_attestation_status`、`device_attestation_trusted_device_tagged_id`、`device_attestation_credential_tagged_id`、`device_attestation_issued_at`、`attest_failed`；服务于 Remote Control/云会话，依赖 OAuth/组织策略；不是 umber-finch，无 wasm/grant；测试机无 oauthAccount → 推断未触发 | **不一致（至少 2.1.358 存在影子；非加密设备检查）** | `evidence/key_contexts.txt`；`evidence/keyword_hits.txt` |
| 7 | 没看到上传硬件机器 ID；OTel host 探测未启用，使用本地随机 `userID` | `device_id` = `userID`（本地队列实测）；`machineID`（64 hex）字段存在，`MachineGuid`/HKLM Cryptography/`/etc/machine-id`/`/sys/hypervisor/uuid`/`hypervisorUuid`/`getWslVersion` 字符串存在；`machineID` 与 MachineGuid 的多种哈希未匹配（未确认派生关系），是否上报未确认；`OTEL_RESOURCE_INCLUDE_HOST` 是 opt-in（changelog 2.1.326:3140，默认关）；无主机名/MAC/硬件 UUID 遥测字段在本地 env 样本中 | **部分一致（device_id 随机本地 ID 一致；machineID/虚拟化标识存在，但上报未确认）** | `evidence/telemetry_queue_summary.txt`；`evidence/config_inventory.txt`；`evidence/keyword_hits.txt` |
| 8 | 2.1.358 实抓：启动/无头一次 102 条事件；`tengu_init` 68 字段；唯一 `tengu_*` 约 3,164 个；`tengu_cli_flags` | **本次实机**：`-p --output-format json` 单批 134 条/59 唯一事件名（非 git）；git 测试仓库 140/61；rich git 137/62；不同环境单批 133–140 条，未复现 102。`tengu_init` 的 `additional_metadata`：非 git 49 键、git/rich git 66 键（`event_data` 顶层 14 键，env 21 键）；未复现 68（差 2）。`tengu_cli_flags` 存在并解码为 `{"flag_count":2,"flags":"outputFormat,print"}`。`tengu_*` 唯一总数本次未独立统计（静态原串命中 5,379 次，无法可靠切分） | **部分复现：tengu_init/tengu_cli_flags 有，但 68/102 未复现（本次 49–66 字段、133–140 事件）** | `evidence/live_capture_summary.txt`；`evidence/live_requests.jsonl`；`evidence/keyword_hits.txt` |
| 9 | 遥测里 `git remote URL` 归一化为 SHA-256 前 16 hex（`rh`），不原样上报 | **实机确认（测试 URL 形态）**：fake remote `https://github.com/example/repo.git` → `tengu_init.rh` 为 16 hex，且等于 `sha256("github.com/example/repo")[:16]`；`has_remote=true`、`remote_host_class="github"`；CLI 另发 `GET https://api.github.com/repos/example/repo`（404）。静态字段 schema @105923582 | **一致（本测试 URL 形态；其它 URL 形态未穷举）** | `evidence/live_capture_summary.txt`；`evidence/key_contexts.txt` |
| 10 | CLI 外部版遥测 `email` 恒为空，但登录邮箱可能进模型上下文 | 本地事件队列 env 无 email 字段；二进制有 `user.email` 相关正则/允许列表（@117178440 等）；请求上下文 email 未实测 | **未独立复核** | `evidence/key_contexts.txt` |

### 3.1 开关表对照（LiteLoaderCC 表 vs 2.1.358 静态 + 实机）

| 数据/行为 | 报告说法（`DISABLE_TELEMETRY`/`DO_NOT_TRACK`；`CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC`；`DISABLE_ERROR_REPORTING`；`DISABLE_GROWTHBOOK`） | 2.1.358 证据（静态 + 本次实机） | 判定 |
|---|---|---|---|
| 第一方事件、Datadog 事件、用量指标 | 关/关；关/关；—；— | 字符串：`feature-flag evaluation is off (DISABLE_TELEMETRY or DO_NOT_TRACK is set)` @115605244；`This needs telemetry on. Unset DISABLE_TELEMETRY, DO_NOT_TRACK and CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` @116675662；changelog 2.1.120:10895。实机：baseline 有 `event_logging`；`DISABLE_TELEMETRY=0`、`NONESSENTIAL=0`、`DO_NOT_TRACK=1` 均无；`DO_NOT_TRACK=0` 仍有 | **方向一致；0 语义见下（不是所有变量都算开）** |
| Datadog 错误 | 关/关；关；关；默认不发 | 字符串 `dd-error-tracking` @111279281、`claude-code-error-tracking` @108294632、Datadog intake URL @108294683；`DISABLE_ERROR_REPORTING` 只在环境变量表 @105502978 命中 1 次；本次简单 `-p` 运行未产生可观测错误事件 | **方向一致；`DISABLE_ERROR_REPORTING` 未实测** |
| GrowthBook 功能开关 | 关；关；—；关 | 实机：baseline `POST https://api.anthropic.com/api/eval/sdk-zAZezfDKGoZuXXKe` 200；`DISABLE_TELEMETRY=0`、`NONESSENTIAL=0`、`DO_NOT_TRACK=1` 无 `/api/eval`；`DO_NOT_TRACK=0` 仍有；`DISABLE_GROWTHBOOK=1` 无 `/api/eval`；`DISABLE_GROWTHBOOK=0` 仍有。静态字符串见上、`growthbook_off` @109209435、`growthbook_killswitch_recheck_ms` @109071276 | **方向一致；0 语义见下** |
| 会话分享 / `/feedback` / bootstrap / 自动更新 | —；关；—；— | 静态字符串 @108754140/108760028/109397242/107244692（NONESSENTIAL 关闭）；本次未触发分享/feedback/更新场景 | **静态一致（未全实测）** |
| 模型请求里的设备 ID、路径、邮箱、Git 上下文 | 四个开关都关不掉 | 所有实机 run（含 `DISABLE_TELEMETRY=0`、`NONESSENTIAL=0`）都有 `/v1/messages`，`metadata.user_id`（device_id/account_uuid/session_id/cc_entrypoint）与 system 上下文照发；邮箱未在测试机 API-key 模式下实测 | **一致（实机）** |
| “变量非空即生效，写 0 也算开” | 报告称全部开关成立 | 实机：`DISABLE_TELEMETRY=0` 生效（无 event_logging+eval）；`CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=0` 生效（无 event_logging+eval+directory）；**`DO_NOT_TRACK=0` 不生效**（event_logging+eval 仍在；`=1` 才关）；**`DISABLE_GROWTHBOOK=0` 不生效**（`/api/eval` 仍在；`=1` 才关） | **部分成立（不是所有变量）** |

**本次实机开关矩阵（每个 run 使用独立新配置目录、同命令、同 cwd `live\work`；均返回 200/result OK）**

| run（环境变量） | event_logging 批次 | `/api/eval` | `/api/directory/server-urls` | `/v1/messages` |
|---|---|---|---|---|
| baseline（未设禁用变量） | 有（134 事件） | 有 | 有 | 有 |
| `DISABLE_TELEMETRY=0` | 无 | 无 | 有 | 有 |
| `DO_NOT_TRACK=0` | 有 | 有 | 有 | 有 |
| `DO_NOT_TRACK=1` | 无 | 无 | 有 | 有 |
| `DISABLE_GROWTHBOOK=0` | 有（133 事件） | 有 | 有 | 有 |
| `DISABLE_GROWTHBOOK=1` | 有 | 无 | 有 | 有 |
| `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=0` | 无 | 无 | 无 | 有 |

（详细请求列表/状态/大小见 `evidence/live_capture_summary.txt` 与 `evidence/live_requests.jsonl`。）

---

## 4. 证据详情（按问题逐条）

> 偏移均为 `claude.exe` 的**文件字节偏移（十进制；首次出现位置）**；完整片段见 `evidence/keyword_hits.txt` 与 `evidence/key_contexts.txt`。2.1.358 是 Bun 单文件：主 JS 编译为字节码（`.buncode`），字符串集中在 `.bundata` 的连续字符串表（约 100M–112M 区间）中且无分隔符；因此“代码位置”只能给字符串表偏移 + 上下文，不能给出原始 JS 行号/函数名（少数内嵌 JS 片段除外）。

### 4.0 实机抓包验证（2026-12-29 补充，用户授权联网）

- **方法**：在测试机本机启动自写本地 MITM 代理 `127.0.0.1:18899`（`live\proxy.py`；CA + 按 host 动态签发证书，`NODE_EXTRA_CA_CERTS` 指向 `live\certs\ca.crt`），把 `HTTP_PROXY`/`HTTPS_PROXY`/`ALL_PROXY` 全部指向代理；CLI 运行在隔离的 `CLAUDE_CONFIG_DIR`/`HOME`/`USERPROFILE`（`live\...`），复制原 `settings.json` 与原 `.claude.json`（只加测试 cwd 的 trust 项），**原始 `~/.claude.json` / `~/.claude/settings.json` 经 sha256 验证未改动**。每次 run：`claude.exe -p "Reply with exactly: OK" --output-format json`，均返回 `result: OK`（网络允许后执行；模型请求打 ccr 网关 `gateway.local:3456`，网关再转发到模型）。
- **baseline（非 git 目录 `live\work`）实际抓到的请求**：
  - `GET https://api.anthropic.com/api/directory/server-urls` → 200（0 B req，11,805 B resp）
  - `POST https://api.anthropic.com/api/eval/sdk-zAZezfDKGoZuXXKe` → 200（393 B req，36,308 B resp）
  - `POST http://gateway.local:3456/v1/messages?beta=true` → 200（68,078 B req，8,008 B resp）
  - `POST https://api.anthropic.com/api/event_logging/v2/batch` → 200（242,447 B req，512 B resp）——请求头 `x-service-name: claude-code`，UA `claude-code/2.1.358`
- **第一方事件批**：baseline 单批 **134 条事件 / 59 个唯一事件名**（git 测试仓库 140/61；rich git 137/62；`DISABLE_GROWTHBOOK=0` 133/59）。事件包括 `tengu_init`、`tengu_cli_flags`、`tengu_started`、`tengu_feature_ok`（42）、`tengu_skill_loaded`（19）、`tengu_api_success`、`tengu_turn_end`、`tengu_turn_first_text`、`tengu_sdk_result` 等。**未复现“102 条”**；数量随配置/仓库/时机变化。
- **`tengu_init` 实机字段**：`event_data` 顶层 14 键；`env` 21 键；`additional_metadata`（base64 JSON）在非 git 目录 **49 键**；在 git 测试仓库（有 remote、Dockerfile、compose、devcontainer、`.env`、`.github/workflows/ci.yml`）**66 键**；加 nix/bazel/xcode/npm 标记仍 66 键。报告声称 68 键，差 2 个未复现；报告列出的类别全部可对应（`is_git`、`has_remote`、`remote_host_class`、`has_dockerfile`、`has_compose`、`has_devcontainer`、`has_env_file`、`has_ci_config`、`has_private_registry`、`private_registry_host_class`、`has_secrets_manager_refs`、`has_xcode_project`、`has_ios_app_project`、`has_android_project`、`has_android_app_project`、`lockfile_family`、`has_nix`、`has_bazel`、`os_locked_toolchain`、`worktree`、`has_mcp_*`、`mcpClientCount`、`permissionMode`、`modeIsBypass`、`rh` 等）。完整键表见 `evidence/live_capture_summary.txt`。
- **`tengu_cli_flags`**：实机事件存在；`additional_metadata` base64 解码为 `{"flag_count":2,"flags":"outputFormat,print"}`（对应本次 `--output-format json -p`）。
- **模型请求**：`/v1/messages` 顶层键 `model/messages/system/tools/metadata/max_tokens/thinking/context_management/safeguards/output_config/stream`；`metadata.user_id` 是 JSON 字符串：`device_id`（64 hex，== `.claude.json userID`）、`account_uuid`（**空字符串**，本机 API-key 模式）、`session_id`（UUID，== 请求头 `X-Claude-Code-Session-Id`）、`cc_entrypoint`（`sdk-cli`）。system 含 3 段；tools 15 个；请求头见 §4.B.3。
- **GrowthBook 评估**：`POST https://api.anthropic.com/api/eval/sdk-zAZezfDKGoZuXXKe`（不是网关地址），`attributes` 键：`id`、`sessionId`、`deviceID`、`platform`（win32）、`apiBaseUrlHost`（`gateway.local:3456`）、`userType`（external）、`appVersion`（2.1.358）、`entrypoint`（sdk-cli）；实测 `id == deviceID == .claude.json userID`、`sessionId` 为会话 UUID。**GrowthBook 评估也直连 api.anthropic.com。**
- **git remote 归一化**：测试仓库 `git remote origin = https://github.com/example/repo.git`；`tengu_init.rh` 长度 16、十六进制，且等于 `sha256("github.com/example/repo")[:16]`；`has_remote=true`、`remote_host_class="github"`、`has_env_file=true`、`has_dockerfile=true`、`has_compose=true`、`has_devcontainer=true`、`has_ci_config=true`；CLI 另发 `GET https://api.github.com/repos/example/repo` → 404（fake repo）。
- **开关实机（详见 §3.1）**：`DISABLE_TELEMETRY=0`：无 event_logging、无 eval（directory 仍有）；`CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=0`：无 event_logging、无 eval、无 directory；`DO_NOT_TRACK=0`：event_logging+eval 仍在（`=1` 才关）；`DISABLE_GROWTHBOOK=0`：eval 仍在（`=1` 才关而 event_logging 仍在）。结论：**“0 也算开”只对 DISABLE_TELEMETRY / NONESSENTIAL 成立，对 DO_NOT_TRACK / DISABLE_GROWTHBOOK 不成立（至少 2.1.358）**。
- **实机原始文件**：`live\capture\bodies\`（含原始请求/响应；含 ID/提示词，报告不抄值）；脱敏汇总 `evidence/live_capture_summary.txt`、`evidence/live_requests.jsonl`（敏感头已打码）、`evidence/live_proxy.py`。

### A. 有没有 umber-finch 这类东西

**1. `umber-finch` / `umberFinch` / `device_check_token` / `device_check` / `heavy-work-worker` / `grant` / `wasm`**

| 关键字 | 全文命中 | 字符串表区命中 | 关键偏移/上下文 | 解读 |
|---|---:|---:|---|---|
| `umber-finch` | 0 | 0 | — | **无** |
| `umberFinch` / `UmberFinch` / `Umber` / `Finch` | 0 | 0 | — | 无 camelCase/大小写变体 |
| `device_check_token` | 0 | 0 | — | 无 Desktop/Android 接口串 |
| `heavy-work-worker` | 0 | 0 | — | 无 |
| `sendUmberFinch` / `umberFinchAsk` | 0 | 0 | — | 无 |
| `device_check` | 4 | 2 | 106633653 `device_check_unavailable`；107707945 `remote_connect_device_check_down` | 仅 Remote Control 状态名，不是设备检查接口 |
| `grant` | 674 | 357 | 例：105569947 `profile_grant_blocked_by_session`；其它 `siteGrantRouted`/`plugin_grant_notice` | 与设备检查无关 |
| `wasm` | 185 | 31 | 105584026 `delete_asset.wasm`；105595094 `wasm.compile`；105620802 `turbowasm-pack`；107312941 `new WebAssembly.Module` 拒绝对话 | 通用 Bun/WebAssembly 字符串，无设备检查 wasm |
| `device_check_unavailable` 等 | — | — | 106633653: `...plan_contentremote_tool_gatedevice_check_unavailablewithholdTrustedDeviceToken...` | 与 `TrustedDeviceToken` 同段，属 Remote Control/可信设备链 |

- 没有 `umber-finch.bin` 之类的加密载荷文件字符串；没有“服务端下发 grant → 本地解密 wasm → 查询”的字符串链。
- 无 `device_check_token`；`Play Integrity`/`PlayIntegrity`/`SafetyNet`/`AndroidKeyStore` 也均为 0（见问题 10）。

**2. 没有 umber-finch，那有没有别的“服务端开关控制”逻辑？**

有，且明确是 **GrowthBook 远程特性开关**（不是加密设备检查）：

- `growthbook_init_ms` @105524819；`GrowthBookKick` @105668014；`growthbook_killswitch_recheck_ms` @109071276；`growthbook_off` @109209435；`growthbook_overrides` @106910976 / `growthbook_overrides` eval 上下文 @116624201。
- 端点：`/api/eval` 与 `/api/eval-authed/`（@108184826、108185977、109729563、109729599）；消息：`GrowthBook eval-authed returned non-ok; falling back to /api/eval`、`GrowthBook eval-authed fetch threw; falling back to /api/eval`。
- 启动/刷新：`periodicRefreshLoop`、`refreshFeatures`、`intervalMs` 等字符串在 105874500 区域（GrowthBook client 属性）；
- 本地缓存：`~/.claude.json` 的 `cachedGrowthBookFeatures` 有 1,979 项（只列字段/计数，不列值），`cachedFeatureFlags` 也是 1,979 项。
- 另有少量 GrowthBook Cloud 报错串：`Cannot use remoteEval on GrowthBook Cloud` @109728747 区域。
- `statsig` 仅 @108339992 命中 1 次（嵌在 UUID 样式的字符串常量旁），无 `statsig.com`/`statsigapi.net` 域名与事件路径；可视为历史残留或非活跃，不像 GrowthBook 那样成体系（但报告未对 CLI 提 Statsig，可仅作旁注）。

**补充：2.1.358 里出现的“设备证明/可信设备”影子的证据**

- 端点/环境变量：`/api/auth/trusted_devices` @111153371（紧邻 `trusted_devicesSigned`/`trusted-device` 串）、`CLAUDE_TRUSTED_DEVICE_TOKEN`（`trusted-device` 上下文 @111153753 附近：`[trusted-device] CLAUDE_TRUSTED_DEVICE_TOKEN env var is set, skipping enrollment (env var takes precedence)`）、`[trusted-device] Not enrolled, attempting lazy enrollment with OAuth token` @108940333。
- 响应/存储：`[trusted-device] Enrollment response missing device_token field`、`[trusted-device] Failed to persist token:`、`[trusted-device] Enrolled device_id=`、`[trusted-device] Enrollment request failed`（@111153753 区域）；`TrustedDeviceToken`/`loadTrustedDeviceToken`/`rereadTrustedDeviceToken` @106634021/106634045/106634070；`device_token` @106106752、`111153645`。
- 使用条件/描述：`Your organization requires Trusted Devices for Remote Control, but enrollment is temporarily disabled...` @108615615；`This computer refused a call from the cloud session: the service could not vouch for the call's sender under your organization's trusted-device policy.` @108232721；`Remote Control` 相关上下文含 `trusted_devices_off`/`require_trusted_devices` @108615615、`bridge_trusted_devices` @106936182；`device_attestation_status`、`device_attestation_credential_tagged_id`、`device_attestation_trusted_device_tagged_id`、`device_attestation_issued_at` @105971230、105844875、106107104、106144582；`attest_failed` @105951733。
- 判定：这是 **可信设备登记（enrollment）+ 调用方/设备证明标签**，依赖 OAuth token、组织策略、Remote Control/云会话；没有本地加密 wasm、没有 `grant` 解密链；测试机目前 API-key 配置，`.claude.json` 无 `oauthAccount`（证据 `evidence/config_inventory.txt`），本次实机 `-p`（API-key、无 OAuth）运行抓包亦未见 trusted-device/enrollment 请求；推断不会主动走 claude.ai trusted-device 登录路径（未做交互登录验证）。

### B. `/v1/messages` 带了什么

**3. 请求体除 model/messages 外的字段、组装位置**

- **实机 baseline**（`-p --output-format json`，走 ccr 网关）抓到的请求体顶层键：`model`、`messages`、`system`、`tools`（15 个）、`metadata`、`max_tokens`、`thinking`、`context_management`、`safeguards`、`output_config`、`stream`；`system` 是 3 段数组。`metadata` 只有 `user_id` 一个键，其值是 **JSON 字符串**（非旧的 `user_<hash>_account_..._session_...` 形式），解析后键：`device_id`、`account_uuid`、`session_id`、`cc_entrypoint`；本机实机：`device_id`=64 hex 且 == `.claude.json` `userID`；`account_uuid`=空字符串；`session_id`=UUID 且 == 请求头 `X-Claude-Code-Session-Id`；`cc_entrypoint`=`sdk-cli`。静态字符串：`metadata.user_id` 字面量 @111260309；changelog 2.1.346:760（`cc_entrypoint` added to `metadata.user_id` in requests through an LLM gateway; `CLAUDE_CODE_ATTRIBUTION_HEADER=0` leaves it out）；归属串模板 @109529830；`user.account_uuid` @105584248、`has_account_uuid` @106813419。
- 系统上下文（实机 `system` + 静态）：`**Environment Info**` @112380620 含 Platform、Primary working directory、Home directory (~)、Additional working directories、OS Version、Version control system (branch)、Is a git repository；Git 上下文 @113764461 含 `Recent commits:`、`Status:`、`(clean)`、`Git user:`。测试 git 仓库中 system 随仓库状态变化（请求体 68,761 B vs 非 git 68,078 B）。
- 静态请求字段名（协议/构造层字符串）：`max_tokens` @105574667、`tool_choice` @105571898、`temperature` @105575009、`top_p` @105641332、`output_config` @105576003、`context_management` @105547119、`service_tier` @105839418、`stop_sequences` @105583043、`cache_control` @105581751；实机该次请求未出现 `tool_choice`/`temperature`/`top_p`/`service_tier`/`stop_sequences`（不同请求可按需出现）。
- 请求头（实机 baseline，敏感值打码）：`User-Agent: claude-cli/2.1.358 (external, sdk-cli)`；`X-Claude-Code-Session-Id: <uuid>`；`x-app: cli`；`anthropic-beta: claude-code-20250219,interleaved-thinking-2025-05-14,context-management-2025-06-27,...`；`anthropic-version: 2023-06-01`；`anthropic-dangerous-direct-browser-access: true`；`x-stainless-arch/lang/os/package-version/runtime/runtime-version/retry-count/timeout`；`x-api-key: <redacted>`；`Host: gateway.local:3456`；`Content-Type: application/json`。本次简单 `-p` 请求**没有出现**静态存在的 `x-claude-code-prompt-id`、`x-claude-code-request-class`、`x-claude-code-agent-type`、`x-claude-code-parent-agent-id`、`anthropic-client-*`（可能只用于其它请求类/子代理/宿主）；静态字符串：`x-claude-code-parent-agent-id` @105572621、`x-claude-code-agent-id` @105575798、`X-Claude-Code-Session-Id` @107774072、`anthropic-beta` @105592686、`anthropic-version` @105592720、`anthropic-organization-id` @105666206。
- 请求头/字段名证据：`evidence/keyword_hits.txt`、`evidence/key_contexts.txt`、`evidence/live_capture_summary.txt`、`evidence/live_requests.jsonl`。

**4. `device_id` / `account_uuid` 的来源、生成、存储（不抄值）**

| 标识 | 来源/生成 | 存储位置/字段 | 测试机实测 |
|---|---|---|---|
| `device_id` | 本地生成的随机持久 ID；字符串证据：`userID` @105729705 紧邻 `setGeneratedUserID` @105729687；`userID` 64 hex（`len=64, hex64=True`） | `C:\Users\<user>\.claude.json` 顶层 `userID`；遥测 `event_data.device_id` | **16 条失败事件的 `device_id` 唯一且 == `.claude.json.userID`（只比较相等）** |
| `session_id` | 每次会话生成的会话 ID（UUID）；无全局文件常量 | 本地会话：`C:\Users\<user>\.claude\projects\<项目>\<session_id>.jsonl`（文件名 + 内容）；遥测 `event_data.session_id` | 失败队列 `session_id` 唯一，且匹配 `projects\C--anime-drought\<session>.jsonl` 文件名（路径不抄 ID） |
| `account_uuid` | claude.ai OAuth 账号信息；二进制有 `oauthAccount` @105588143、`accountUuid` @105665457、正则 `"accountUuid":"([^"]*)"` @117121939、`claudeAiOauth` @105656775；还有 `user.account_uuid` 允许列表 @105584248、`has_account_uuid` @106813419 | 预期在 `.claude.json` 的 `oauthAccount`（及其凭据存储）；本机 `.claude.json` **无** `oauthAccount`/`accountUuid`（当前走 `~/.claude/settings.json` 的 `ANTHROPIC_API_KEY`） | **实机确认（2.1.358）**：`metadata.user_id` 是 JSON 字符串；本机 API-key 运行 `account_uuid` 为**空字符串**；`device_id`==`.claude.json userID`；`session_id`==`X-Claude-Code-Session-Id` 头 |
| `machineID`（非 `device_id`） | 二进制字段 `machineID` + `setGeneratedMachineID` @105664163/105664172；64 hex | `C:\Users\<user>\.claude.json` 顶层 `machineID` | 存在；与 HKLM `MachineGuid` 的 raw/lower/upper/sha256/md5/sha512 等候选均**不匹配**，派生算法未确认 |

补充：
- 二进制还有 `HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Cryptography` @108017056（Windows MachineGuid 所在注册表路径）、`MachineGuid` @112934727、`/etc/machine-id` @109167000、`/sys/hypervisor/uuid` @109826281、`hypervisorUuid` @105874976、`getWslVersion` @105874990。这些可能是机器/虚拟化标识或 GrowthBook 属性来源；`device_id` 不是它们（已实测 `device_id` = `userID`）。
- `.claude.json` 中 `cachedFeatureFlags`/`cachedGrowthBookFeatures` 各 1,979 项；1 个项目条目；`mcpServers` 1 条（键名略）。`settings.json` 的 env 键名：`ANTHROPIC_BASE_URL`、`ANTHROPIC_API_KEY`、`ANTHROPIC_MODEL`、`ANTHROPIC_SMALL_FAST_MODEL`、`CLAUDE_CODE_MAX_CONTEXT_TOKENS`、`CLAUDE_CODE_AUTO_COMPACT_WINDOW`、`MAX_THINKING_TOKENS`、`API_TIMEOUT_MS`、`CLAUDE_STREAM_FIRST_BYTE_TIMEOUT_MS`、`CLAUDE_STREAM_IDLE_TIMEOUT_MS`（只列键名，值不打）。
- `~/.claude/history.jsonl` 259,423 B；`projects/` 143 个文件；`telemetry/` 1 个失败队列文件 30,367 B（16 事件行）。

**5. 设了 `ANTHROPIC_BASE_URL`（测试机现在走 ccr 网关）之后请求里还带哪些；哪些“改网关也去不掉”**

- 测试机配置：`C:\Users\<user>\.claude\settings.json` → `env.ANTHROPIC_BASE_URL = http://gateway.local:3456`（ccr 网关，无 userinfo）。实机：所有 run 的模型请求都发到 `POST http://gateway.local:3456/v1/messages?beta=true`（HTTP 200）。
- **改网关也去不掉（随 `/v1/messages` 发到 ccr）**：
  - `metadata.user_id`（JSON 字符串：`device_id`=userID、`account_uuid` 本机为空串、`session_id`、`cc_entrypoint="sdk-cli"`）；
  - `system` 中 `Environment Info`（Platform、Primary working directory、Home directory、Additional working directories、OS Version、Version control system(branch)、Is a git repository）与 Git 上下文（Recent commits、Status、Git user）；
  - `tools`（15 个工具 schema，含 MCP 工具）、`thinking`、`context_management`、`safeguards`、`output_config`、`stream`、`max_tokens`；
  - 请求头 `User-Agent: claude-cli/2.1.358 (external, sdk-cli)`、`X-Claude-Code-Session-Id`、`x-app: cli`、`anthropic-beta`、`anthropic-version`、`anthropic-dangerous-direct-browser-access`、`x-stainless-*`、`x-api-key`（值打码）。
- **实机确认不跟网关走、仍去 `api.anthropic.com`**：
  - 第一方事件日志：`POST https://api.anthropic.com/api/event_logging/v2/batch`（200，242,447 B；UA `claude-code/2.1.358`，`x-service-name: claude-code`）；
  - GrowthBook 评估：`POST https://api.anthropic.com/api/eval/sdk-zAZezfDKGoZuXXKe`（200，393 B；UA `claude-code/2.1.358`；attributes 带 `apiBaseUrlHost: gateway.local:3456`，说明它知道网关但请求本身仍直连）；
  - 目录背景请求：`GET https://api.anthropic.com/api/directory/server-urls`（200；baseline 与 `DISABLE_TELEMETRY=0`/`DO_NOT_TRACK=1` 下仍出现；`CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=0` 下被抑制）。
  - 测试 git remote：`GET https://api.github.com/repos/example/repo` → 404（fake repo）；该请求由 CLI 对 GitHub remote 触发。
- 静态 URL 证据：`https://api.anthropic.com/api/event_logging/v2/batch` @107634753；`/api/eval`、`/api/eval-authed/` @108184826/108185977/109729563/109729599。

### C. 遥测

**6. 上报端点、事件名前缀、触发频率**

| 通道 | 端点/机制 | 证据 |
|---|---|---|
| 第一方事件日志（1P） | `POST https://api.anthropic.com/api/event_logging/v2/batch`；批量 `sendEventsInBatch`、失败重试 `scheduleBackoffRetry`/`retryFailedEvents`/`queueFailedEvents`；本地失败队列 `~/.claude/telemetry/1p_failed_events.<...>.json` | 静态 @107634753、@105923400 区域；**实机 baseline 200，242,447 B，134 事件**（`live_capture_summary.txt`） |
| GrowthBook 功能开关/实验 | 实机：`POST https://api.anthropic.com/api/eval/sdk-zAZezfDKGoZuXXKe`（200，393 B）；静态另有 `/api/eval`、`/api/eval-authed/`、`GrowthBookKick`、`growthbook_killswitch_recheck_ms`、`periodicRefreshLoop`/`refreshFeatures`/`intervalMs`；缓存 `cachedGrowthBookFeatures` 1979 项 | 实机 `live_requests.jsonl`；静态 @108184826/108185977/109729599、105668014、105524819、109071276、105874500；`.claude.json` |
| Datadog 日志 | `https://http-intake.logs.us5.datadoghq.com/api/v2/logs`；`https://browser-intake-us5.datadoghq.com/api/v2/logs` | @108290349、108294683（本次正常路径未看到 Datadog 请求） |
| Datadog 错误跟踪 | `dd-error-tracking`、`claude-code-error-tracking`、`errorTrackingIdentifier`、`ErrorTrackingCapReached` | @111279281、108294632、109230265（本次无错误，未观测到上报） |
| Sentry | 主机白名单 `o1158394.ingest.us.sentry.io`、`*.sentry.io`；`_sentryDebugIds`（@69688993 附近）；未见 `SENTRY_DSN` 字符串 | @110769303、110769366；本次抓包未见 Sentry 请求 |
| Statsig | 仅 1 处 `statsig` 字符串 @108339992；无 statsig SDK/域名/路径；本次抓包未见 statsig 请求 | keyword_hits / live_requests |
| 用量/策略相关 | `/api/claude_code/metrics` @110066954、`/api/claude_code/policy_limits`、`/api/claude_code/settings` @108788892、`/api/oauth/usage`、`/api/auth/trusted_devices`、`/api/oauth/local_pairing/attest` 等 | api paths 提取（`keyword_hits.txt`、`key_contexts.txt`） |
| OpenTelemetry（可选） | `OTEL_*` 环境变量、`/v1/metrics`；`OTEL_RESOURCE_INCLUDE_HOST` 才加 `host.name`/`host.id`（changelog 2.1.326:3140，默认关） | `~/.claude/cache/changelog.md:3140`；二进制 OTEL 字符串 |

- **实机事件名**：baseline 批次 134 条 / 59 个唯一事件名（git 仓库 140/61；rich git 137/62；`DISABLE_GROWTHBOOK=0` 133/59）。baseline 出现的事件包括 `tengu_init`、`tengu_cli_flags`、`tengu_started`、`tengu_feature_ok`×42、`tengu_skill_loaded`×19、`tengu_plugin_enabled_for_session`×7、`tengu_feature_sad`×4、`tengu_api_success`、`tengu_turn_end`、`tengu_turn_first_text`、`tengu_sdk_result`、`tengu_config_cache_stats`、`tengu_managed_config_ready`、`tengu_shell_set_cwd` 等。本次批次（一次 `-p` 运行）在模型请求之后 ~11–15s 由 CLI 发出；报告称“启动/无头一次 102 条”，本次未复现 102 这个数字（环境/flags/仓库差异）。
- **`tengu_init` 实机**：`event_data` 14 个顶层键（`env` 21 键、`additional_metadata` 为 base64 JSON）。非 git 目录 `additional_metadata` **49 键**；git 测试仓库 **66 键**（rich git 仍 66 键）——报告称 68 键，差 2 个未复现；报告列出的类别全部可对应（键表见 `evidence/live_capture_summary.txt`）。`tengu_cli_flags` 解码为 `{"flag_count":2,"flags":"outputFormat,print"}`（本次命令）。
- **事件名前缀**：`tengu_*`。静态原始字符串 `tengu_` 5,379 次（字符串表无分隔符不能可靠去重；报告称约 3,164 唯一，本次未独立统计）；本地失败队列 12 个事件名；实机 baseline 59 个唯一事件名。
- **事件载荷结构**（本地失败队列 + 实机一致）：顶层 `event_type`、`event_data`；`event_data` 键：`event_name`、`client_timestamp`、`model`、`session_id`、`user_type`、`betas`、`env`、`entrypoint`、`is_interactive`、`client_type`、`process`（base64 JSON：`uptime`、`rss`、`heapTotal`、`heapUsed`、`external`、`arrayBuffers`、`constrainedMemory`、`cpuUsage`、`cpuPercent`、`cpuWindowMs`）、`additional_metadata`（base64 JSON，字段随事件变化）、`event_id`、`device_id`。`env` 21 键：`platform`、`node_version`、`terminal`、`package_managers`、`runtimes`、`is_running_with_bun`、`is_ci`、`is_claubbit`、`is_github_action`、`is_claude_code_action`、`is_claude_ai_auth`、`version`、`arch`、`is_claude_code_remote`、`deployment_environment`、`is_conductor`、`version_base`、`build_time`、`is_local_agent_mode`、`platform_raw`、`shell`。
- **触发频率**：静态可见 `scheduledDelayMillis`、`maxExportBatchSize`、`maxQueueSize`、`maxAttempts` @105668014 区域；实机每次 `-p` 运行产生 **1 个** `event_logging` POST 批次（133–140 事件），在一次进程内于模型请求之后合并发送；精确 flush 毫秒常量未静态确认。`tengu_api_success`/`tengu_turn_end`/`tengu_feature_ok` 等按 API 调用/轮次/feature 评估触发。

**7. 各开关关掉什么；哪些字段任何开关都关不掉**

- 详细对照见 §3.1（含实机矩阵）；要点：
  - `DISABLE_TELEMETRY=1` / `DO_NOT_TRACK=1`：关闭遥测/分析；功能开关评估关闭（字符串 @115605244：`feature-flag evaluation is off (DISABLE_TELEMETRY or DO_NOT_TRACK is set)`）；changelog 2.1.311:4696：不发送用量指标或错误报告、不拉 feature flags。**实机**：`DISABLE_TELEMETRY=0` 与 `DO_NOT_TRACK=1` 均无 event_logging、无 `/api/eval`；`DO_NOT_TRACK=0` 两者仍在。`DISABLE_TELEMETRY` 与 `DO_NOT_TRACK` 的“0 语义”不一致（见下）。
  - `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1`：关闭大量非核心网络：自动更新（mirror 例外 @107244692）、Design Sync @108613482、插件/账户保存/研究会话 @108754140/108760028/115015972/116346338、上传 @112334161、语音 @112947793、GitHub 代理 @111421323、Remote Control/云会话等；changelog 2.1.120:10895 抑制用量遥测、2.1.326:3118 云端会话“at most as DISABLE_TELEMETRY”。**实机**：`CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=0` 下连 directory 请求也无（仅 `/v1/messages`）。
  - `DISABLE_ERROR_REPORTING=1`：只出现在环境变量表 @105502978（全文 1 次）；changelog 2.1.323:3811 提到后台会话忽略 shell 的 `DISABLE_ERROR_REPORTING`；错误跟踪代码串 `dd-error-tracking` / `claude-code-error-tracking` 存在；按名称/报告：关闭 Datadog 错误上报；本次无错误路径，未实测。
  - `DISABLE_GROWTHBOOK=1`：只出现在环境变量表 @105503052（全文 1 次）；**实机**：`DISABLE_GROWTHBOOK=1` 时 `/api/eval` 消失但 event_logging 仍在；`=0` 时 `/api/eval` 仍在（0 不算开）。
  - **实机“0 也算开”结论**：`DISABLE_TELEMETRY=0` 生效（无 event_logging+eval）；`CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=0` 生效（无 event_logging+eval+directory）；**`DO_NOT_TRACK=0` 不生效**（event_logging+eval 仍在）；**`DISABLE_GROWTHBOOK=0` 不生效**（eval 仍在）。报告“这些变量非空即生效，写成 0 也算打开”至少在 2.1.358 不是所有开关都成立。
  - **任何开关都关不掉**：`/v1/messages` 的 `metadata.user_id`（`device_id`/`account_uuid`/`session_id`/`cc_entrypoint`）、`system` 中的工作目录/主目录/附加目录/平台/OS/Git 上下文、请求头（UA、`X-Claude-Code-Session-Id`、`x-app` 等）、`tools`（MCP 工具 schema）。实机所有 run（包括 `DISABLE_TELEMETRY=0`、`CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=0`）均有 `/v1/messages` 且 `metadata.user_id` 与上下文存在（请求体缩小到 56.7 KB，但身份字段仍在）。

**8. 本地信息读出情况矩阵**

| 本地信息 | 是否读取 | 是否上报 | 证据/说明 |
|---|---|---|---|
| Git remote URL | 是（`git remote show` @105555405；`git remote get-url --push origin` @108324143；`Parsed repository: Git remote URL:` @109826650 区域） | **会上报（遥测 `tengu_init`）**：实机 fake remote `https://github.com/example/repo.git` → `rh` 16 hex == `sha256("github.com/example/repo")[:16]`；`has_remote=true`、`remote_host_class="github"`；另有 `GET https://api.github.com/repos/example/repo`（404）。静态字段 schema `_PROTO_git_remote_url_PROTO_rh_PROTO_head_sha` @105923582 | 归一化 SHA-256 前 16 hex 已实机验证（此 URL 形态）；不是模型请求必带项 |
| `.env` 文件 | Bun standalone 默认 `compile-autoload-dotenv`（@70882834/70882858 默认 true；构建是否关未知）；CLI 有仓库文件探测 | **存在性会上报（实机）**：测试仓库含 `.env` 时 `tengu_init.additional_metadata.has_env_file=true`；**内容**是否进 process.env/是否上报未确认（本地事件 env 是固定 21 键，没有任意 env 内容） | 目录/仓库层面的 `.env` 存在性会上报；内容未确认 |
| 目录结构/工作目录 | 是：请求环境串 `Primary working directory`/`Home directory (~)`/`Additional working directories` @112380620 区域；Git status 列出变更文件 | **会上报（模型请求 + 遥测仓库特征）**：绝对路径与附加目录随系统提示；`tengu_init` 实机字段含 `has_dockerfile`、`has_compose`、`has_devcontainer`、`has_env_file`、`has_ci_config`、`has_nix`、`has_bazel`、`has_private_registry`、`has_xcode_project`、`has_ios_app_project`、`has_android_project`、`has_android_app_project`、`lockfile_family`、`os_locked_toolchain` 等（非 git 目录则只有 49 键，不含这些仓库项） | 代码仓库路径/仓库名会上报；文件列表按工具调用读取；仓库特征布尔会上报 |
| 命令历史 | `~/.claude/history.jsonl`（259,423 B）本地存在（用于历史选择）；未见将原文写入事件队列 | **读到但默认不上报**：本地 16 条失败事件无 prompt/command 文本；报告称遥测无提示词/命令原文（模型请求本身当然带对话内容） | 运行 CLI 的对话/工具内容会随 `/v1/messages` 发模型，但非“遥测事件” |
| Shell / IDE / 终端信息 | 是：`env` 的 `shell`、`terminal`、`package_managers`、`runtimes`、`is_running_with_bun`、`is_ci`、deployment_environment 等（本地失败队列 21 个 env 键可证）；二进制有 VS Code/Cursor/Windsurf/JetBrains/Windows Terminal 等识别串 | **会上报（遥测 env + client_type/entrypoint）**：`terminal`、`shell`、`package_managers`、`runtimes` 等；`client_type`/`entrypoint` 在事件顶层 | 其余 IDE 细节（打开标签页等）仅工具使用时读，未见遥测字段 |
| MCP 配置 | 本地 `.claude.json` `mcpServers` 1 条（键名略）；启动/会话加载 `.mcp.json`、`.claude.json`、插件 MCP | **会上报**：请求 `tools`/system 带 MCP 工具/说明；遥测事件 schema 有 `mcp_server_name`（@105734590 附近 `_PROTO_mcp_server_name`）与 `tengu_mcp_*` 事件、`mcp_server_name` 字段；具体是否发送完整配置文件/命令未确认 | 服务器名/工具名及连接状态会上报；配置文件全文未见上报串 |
| cwd / 仓库名 | 是 | **会上报（模型请求）**：`Primary working directory`、`Home directory`、`Additional working directories`、Git 分支/状态/最近提交；repo 名来自路径 | @112380476~112380678、113764461 |

### D. 本机硬件 / 系统指纹

**9. CLI 会不会采硬件指纹？与 Desktop 153 条查询有没有对等物？**

- **没有 153 条原生查询对等物**。关键词核验（字符串表区）：
  - `TPM`：2 处总命中，其中表内 @107989819 位于 `libURLSetFTPMode` 里的 `TPM` 子串，另 1 处 73,864,304 同样是 Bun 的 `s_port`/“FTPMode”类子串；**无 TPM 查询**。
  - `BitLocker` 0、`Defender` 0、`SecureBoot` 0、`SMBIOS` 0、`Win32_ComputerSystem`/`Win32_BIOS`/`Win32_VideoController`/`Win32_Processor` 均 0；`GetExtendedTcpTable` 0；`Frida`/`MinHook`/`VirtualBox`/`VMware`/`QEMU`/`Sandboxie`/`Proxifier` 0（`minhook` 1 处为 `adminhooks` 内子串，`frida` 仅在非表区低偏移命中）。
  - `Win32_` 9 处均为 `Win32_Process`（PowerShell `Get-CimInstance Win32_Process`/@109331711、110965441、111043506、111043522 等）用于进程树/父进程/杀进程，不是硬件枚举。
- **CLI 实际采集的轻量系统/进程信息**（本地失败事件队列可证）：
  - `env`：platform、node_version、terminal、package_managers、runtimes、is_running_with_bun、is_ci、is_claubbit、is_github_action、is_claude_code_action、is_claude_ai_auth、version、arch、is_claude_code_remote、deployment_environment、is_conductor、version_base、build_time、is_local_agent_mode、platform_raw、shell（21 键）。
  - `process`：uptime、rss、heapTotal、heapUsed、external、arrayBuffers、constrainedMemory、cpuUsage、cpuPercent、cpuWindowMs。
  - `/v1/messages` 上下文：Platform、OS Version、工作目录/主目录/附加目录、是否 git 仓库、分支/状态/最近提交/Git 用户。
- **少量机器/虚拟化标识字符串**（存在但用途/上报未闭环）：
  - `~/.claude.json` `machineID`（64 hex；与 Windows `MachineGuid` 的简单/常见哈希候选不匹配，派生法未知）。
  - `MachineGuid` @112934727；`HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Cryptography` @108017056；`/etc/machine-id` @109167000；`/sys/hypervisor/uuid` @109826281；`hypervisorUuid` @105874976；`getWslVersion` @105874990；事件元数据 schema 含 `linuxKernel`、`linuxDistroVersion`、`linuxDistroId`、`wsl_version`、`linux_kernel`、`linux_distro_id` @105923400 区域；`deployment_environment` 可识别 docker/lambda/cloud-run 等（@105874500 附近有一串云平台/容器环境名）。
  - 这些具体是 OTel 资源检测器库自带还是应用启用无法仅凭字符串区分；报告称 OTel host 探测未启用（`OTEL_RESOURCE_INCLUDE_HOST` 默认关，changelog 2.1.326:3140 说明加入并有开关），与“只有库代码、应用未采集”相符；但 `hypervisorUuid` 紧邻 GrowthBook client 属性（`getAttributes`/`fetchForClient`/`requestRemoteEval` @105874500 区域），可能是特性开关属性（未确认是否实际发往 `/api/eval`）。
- **结论**：CLI 有“系统/开发环境画像”（平台、OS、shell、终端、包管理器、运行时、工作目录、git、进程资源），**没有** Desktop 那套 153 条原生硬件/安全枚举（TPM、Defender、BitLocker、Secure Boot、SMBIOS、GPU、磁盘、主板、模块枚举、注入工具、键盘鼠标计数等）。

**10. Desktop / Android 模块（device_check_token、Play Integrity 等）在 CLI 里有没有影子？**

- `device_check_token`：0；`Play Integrity`/`PlayIntegrity`/`SafetyNet`/`AndroidKeyStore`/`StrongBox`：0；CLI 没有 Android 的 Play Integrity/AndroidKeyStore 设备证明。
- 仅存的“影子”：**trusted-device enrollment + device_attestation 标签**（见 A.2 补充）：`/api/auth/trusted_devices`、`CLAUDE_TRUSTED_DEVICE_TOKEN`、`device_token`、`TrustedDeviceToken`、`device_attestation_status`、`device_attestation_credential_tagged_id`、`device_attestation_trusted_device_tagged_id`、`device_attestation_issued_at`、`attest_failed`、`attestation_policy_fault`、`attestationEnforcement`；相关状态 `device_check_unavailable`、`remote_connect_device_check_down`、`trusted_devices_off`、`require_trusted_devices`。
- 这些属于 Remote Control / 云会话 / bridge 调用方证明，依赖 OAuth 登录 + 组织策略；不是 `umber-finch` 的加密 wasm/grant；不随每个 `/v1/messages` 发送（本次 baseline/git 各 `/v1/messages` 的 bodies/headers 未见相关字段/请求，推断不随单轮请求发送）。测试机无 claude.ai OAuth 账号字段，本次 -p 实机未激活。

### E. 对照表

见第 3 节表与 §3.1 开关表（覆盖：无 umber-finch；每请求身份/上下文；自定义 base URL 遥测仍发 api.anthropic.com；开关表；设备证明；机器 ID；tengu_init/102/3164/rh 等报告实测项）。

---

## 5. 没搞清 / 做不到的

1. **`tengu_init` 字段数 66 vs 报告 68**：本次实机 `additional_metadata` 非 git 49 键、git/rich git 66 键；报告称 68 键（可能其环境额外命中 2 个条件字段，或统计口径不同）。`event_data` 顶层 14 键 + `env` 21 键 + `additional_metadata` 66 键的嵌套计数口径也能得到不同数字；未复现恰好 68，具体差异 2 个字段未知。
2. **单批事件数 102 vs 133–140**：本次多次 `-p --output-format json` 运行单批 133–140 条（59–62 唯一事件名），未复现报告“启动/无头一次 102 条”。数量受入口（sdk-cli/cli）、flags（`-p --output-format json`）、配置/插件/仓库/时刻影响；报告抓包的确切命令/目录未知，不能判定谁对谁错。
3. **“0 也算开”不是所有开关**：实机 `DISABLE_TELEMETRY=0`、`CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=0` 生效；但 `DO_NOT_TRACK=0`、`DISABLE_GROWTHBOOK=0` 不生效（`=1` 才生效）。可能是不同检查函数（非空串 vs 布尔/数字解析）导致；未反编译字节码确认实现。`DISABLE_ERROR_REPORTING` 本次无错误路径，未实测其 0/1 语义与是否同时影响 Datadog/Sentry。
4. **错误上报通道未实测**：本次 baseline 无错误/崩溃，因此 Datadog error tracking 与 Sentry 是否实际发送、各自域名/请求头、`DISABLE_ERROR_REPORTING`/`DISABLE_GROWTHBOOK` 的影响未观测；Sentry 是否有 `SENTRY_DSN` 在二进制中没有字符串（仍未知是否活跃）。
5. **GrowthBook 细节**：实机确认 `/api/eval/sdk-zAZezfDKGoZuXXKe` 直连 `api.anthropic.com`，attributes 带 `apiBaseUrlHost` 网关地址；但 `/api/eval-authed/` 分支（需登录态/OAuth）与 `growthbook_overrides` 等未触发；缓存刷新周期（`periodicRefreshLoop`/`intervalMs`）毫秒值未测。
6. **trusted-device 未在测试机触发**：2.1.358 字符串有 `/api/auth/trusted_devices`、`CLAUDE_TRUSTED_DEVICE_TOKEN`、`device_attestation_*` 等；本次用 API-key、`-p` 简单运行，抓包未见 trusted-device/enrollment 请求。推断无 OAuth 登录不触发，但未测试交互登录/Remote Control/云会话。`device_id`/`session_id` 在 `metadata.user_id` 里的确认是实机结果，但可信设备证明是否对每个账号/组织生效未知。
7. **`machineID`/`hypervisorUuid` 仍未知**：`~/.claude.json` 有 `machineID`（64 hex），与 Windows `MachineGuid` 的候选哈希不匹配；本次运行实机请求/遥测里未见 `machineID`/`hostname`/`MAC`/`hardware UUID` 字段（`tengu_init` 和 event_logging 里未见）；`hypervisorUuid`/`getWslVersion` 仅在静态字符串中，是否发送未知。
8. **`.env` 内容是否读取/上报**：实机只确认 `tengu_init.has_env_file`（存在性）在测试仓库含 `.env` 时为 true；内容是否被 Bun autoload 进 process.env、是否影响请求/遥测未单独验证（可能读到但不直接上报）。
9. **登录邮箱进模型上下文未实测**：测试机用 API key（`user_type=external`、`account_uuid=""`），没有 claude.ai 登录邮箱；报告称登录邮箱进模型上下文，本次无法复现（需要 OAuth 登录）。
10. **精确频率/字节码**：2.1.358 是 Bun 字节码 + 粘连字符串表，无完整 JS 源；只能给字符串偏移与实机抓包结果。`event_logging` 的 flush 毫秒常量、GrowthBook 刷新间隔、`scheduledDelayMillis` 具体数值未确认；`tengu_` 唯一总数（报告 3,164）未独立统计。
11. **本次实机网络范围**：只跑了 `claude -p "Reply with exactly: OK" --output-format json` 的 9 次左右小会话（无工具调用、无 Chrome/IDE/远程控制/登录），且走本地 MITM 代理 + 隔离配置；其它入口（交互 TUI、IDE 扩展、sdk、chrome 等）的请求字段/事件集合可能不同。原始抓包文件在 `live\capture\bodies\`，含本机 ID/提示词，未在报告中抄具体值。

## 6. 测试机屏蔽配置：已应用与实测（2026-12-29 补充）

- **已改 `C:\Users\<user>\.claude\settings.json`**（备份 `config\settings.before.json`；原有 `ANTHROPIC_BASE_URL`/`ANTHROPIC_API_KEY` 等原值保持不变）：
  - `env` 增加：`DISABLE_TELEMETRY=1`、`DO_NOT_TRACK=1`、`CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1`、`DISABLE_GROWTHBOOK=1`、`DISABLE_ERROR_REPORTING=1`（全部字符串 `"1"`，避免 `0` 语义差异）；
  - 顶层增加：`skipWebFetchPreflight: true`（绕过 WebFetch 对 `api.anthropic.com` 的域名预检）。
- **已改 `C:\Windows\System32\drivers\etc\hosts`**（备份 `config\hosts.before.txt`；脚本 `config\apply_hosts.ps1` / `config\restore_hosts.ps1`）：
  - `127.0.0.1 api.anthropic.com`
  - `::1 api.anthropic.com`
- **实测结果**（隔离配置复制已应用 settings，无进程环境变量注入）：
  - 只发 `POST http://gateway.local:3456/v1/messages?beta=true`（200，56,703 B）；**无** `event_logging`、**无** `/api/eval`、**无** `/api/directory/server-urls`，代理侧 **0 个** 到 `api.anthropic.com` 的 CONNECT；`result: OK`。
  - hosts：`api.anthropic.com` 解析为 `127.0.0.1`/`::1`；`curl` 连 `https://api.anthropic.com/` 失败（HTTP 000，约 0.1s）；**不走代理直连**再跑一次 `claude -p` 仍 `result: OK`（模型走 ccr）。
- **可选 ccr 前剥离层**：`config\strip_proxy.py`（默认监听 3457 → 转发 ccr gateway.local:3456）。实测（git 测试仓库 + hosts 屏蔽）请求 58,048 B → 57,116 B；`metadata`（含 `metadata.user_id`）删除、`Primary working directory` 行 1 条、`Is a git repository` 行 1 条、`# gitStatus` reminder 1 个均剥离；ccr 200，`result: OK`。当前实际 `ANTHROPIC_BASE_URL` 仍是直连 ccr（未启用 strip proxy）。
- **升级注意**：`hosts` 屏蔽 `api.anthropic.com` 不影响升级（`downloads.claude.ai`/`releases.claude.com`，手动 `claude update` 可用）；但本次 `env` 中 `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` 会关闭**自动更新**（二进制字符串明确说明），要自动更新需去掉该变量或手动 `claude update`。`skipWebFetchPreflight: true` 已设。
- 详细命令/证据：`evidence\hardening_verification.txt`、`config\README.md`、`config\strip_proxy.log`、`config\last_sanitized_request.json`。

---

## 附：证据文件清单（`evidence\`）

| 文件 | 内容 |
|---|---|
| `extract_evidence.py` | 只读扫描脚本（sha256、关键字命中、关键上下文、配置结构、失败事件队列摘要）；重跑可复现 |
| `target_inventory.txt` | 目标路径/大小/sha256、其他版本/备份、Desktop/npm 目录存在性、`.claude` 顶层清单 |
| `keyword_hits.txt` | 关键字全文/字符串表区命中次数与偏移、首条上下文（含 umber-finch/开关/接口/硬件关键词等） |
| `key_contexts.txt` | 关键字符串区段（带文件偏移）：事件 schema、GrowthBook、请求上下文、开关提示、trusted-device、attestation、Datadog/Sentry、配置字段等 |
| `config_inventory.txt` | `.claude.json`/`settings.json`/`settings.local.json` 结构（仅键名/计数/类型，无值；`settings.json` 的 `ANTHROPIC_BASE_URL` 只输出 scheme/host/port/userinfo 有无，无 token） |
| `telemetry_queue_summary.txt` | 本地 `1p_failed_events.<...>.json` 的字段结构、事件名计数、env/process/additional_metadata 键、device_id/session_id 相等性检查（无具体 ID 值） |
| `search_commands.txt` | 本次执行过的只读命令/扫描方式记录（摘要版） |
| `live_capture_summary.txt` | 2026-12-29 实机抓包（隔离配置 + 本地 MITM）的脱敏汇总：各 run 请求、事件批次数、tengu_init 字段数/键、开关矩阵、metadata.user_id 结构、GrowthBook attributes、rh 哈希验证（无具体 userID/session/API key） |
| `live_requests.jsonl` | 实机全部 HTTP(S) 请求记录（敏感头已打码；请求体路径指向 `live/capture/bodies`） |
| `live_proxy.py` | 本地抓包用的 MITM HTTP/HTTPS 代理脚本 |
| `hardening_verification.txt` | 2026-12-29 settings/hosts 应用与验证输出（无敏感值）：旧配置保留、解析/连接失败、仅 `/v1/messages` 抓包、strip proxy 剥离结果 |
