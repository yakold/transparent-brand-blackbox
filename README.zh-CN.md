# 透明品牌的黑箱

> Claude Desktop「Umber Finch」设备检查模块，与 Claude Code CLI 2.1.358 遥测的独立核查
>
> 2026-12-29 · 全部证据脱敏，复现脚本随附
> English: [README.md](README.md) · 完整技术报告: [REPORT.md](REPORT.md)

Anthropic 在公开场合最爱讲的词是「安全、透明、负责任地部署」。2026 年 12 月前后，两件事把这两个词放到了放大镜下：

1. Claude Desktop 的安装包里藏了一个 **255 KB 的加密模块** `umber-finch.bin`：它等到服务端下发 grant 才解密运行，一次跑 **153 条原生 Windows 查询**，生成 **136 字段**的机器报告。
2. Claude Code CLI 2.1.358 这边，把 `ANTHROPIC_BASE_URL` 指向自己的网关后，模型请求确实走了网关；但第一方事件日志和 GrowthBook 特性开关请求**仍然直连 `api.anthropic.com`**。每个模型请求都带着可识别设备与工位的 `metadata.user_id`、工作目录、Git 上下文，而且没有任何一个官方开关能关掉这些。

下面分两部分的讲：**它做了什么（证据）**、**它说了什么（回应）**，以及 **到现在还没公开什么（缺口）**。

---

## 第一部分：Desktop 的 `umber-finch`

### 1. 发现

2026-12-27/28，LiteLoaderCC 项目公开了一份对 Anthropic 客户端三端（Desktop、CLI、Android）风控上报的拆解（[GitHub](https://github.com/LiteLoaderCC/claude-risk-control-report)），随后被 Tom's Hardware、Cybernews、CyberInsider 等媒体报道。Desktop 部分的核心发现：

- Windows 版 Claude Desktop 20.3155.1 的 `resources/umber-finch.bin`，是一个 **255,597 字节**的 AES-256-GCM 密文；
- 本地没有密钥。登录后，客户端向 `POST /api/organizations/{org}/device_check_token` 换取 grant（前 32 字节是解密密钥），同时做 26 项请求检查；
- 解密出来是一个 **61,712 字节的 WebAssembly**；
- 在 Windows 上离线运行，它执行 **153 条原生查询**，生成 **136 个字段、8,291 字节**的报告。

### 2. 它查什么

按公开拆解，报告涵盖：

- **机器标识**：MachineGuid、SQM MachineId、Windows ProductId、hardware-profile GUID
- **硬件**：CPU、GPU、BIOS、磁盘
- **安全状态**：TPM endorsement 与 storage-root 公钥、Defender、BitLocker、Secure Boot
- **调试 / 绕过环境的工具**：Frida、MinHook、Sandboxie、Proxifier、faketime 的签名
- **网络**：网络接口、代理、DNS、监听端口
- **用户**：用户名、管理员名、进程命令行
- **行为**：5 秒内的键盘 / 鼠标事件计数
- 最后：**加密上传**。

这不是「匿名统计」。这是一份能指到具体机器、具体人的硬件与环境档案。

### 3. Anthropic 的回应

Anthropic 员工 Addy Osmani 在 X 上承认了这个模块，大意是：这是**针对少数账号的测试**，目的是抓「account farms 和转卖 Claude 访问权的人」，「不看你的聊天内容」，「测试已经关掉了」。

12 月 28 日，Claude Desktop 20.3155.2 发布，`umber-finch.bin` 不在了。

### 4. 但删掉文件 ≠ 撤掉机制

删掉一个 `.bin`，和撤掉「服务端下发 grant → 客户端按名单执行本地检查」是两码事：后者是一套架构，不是资源文件。只要他们愿意，下一次换个名字、换个文件就能再来一遍。

CLI 里也有旁证。2.1.358 的二进制里有 `/api/auth/trusted_devices`、`CLAUDE_TRUSTED_DEVICE_TOKEN`、`device_attestation_status`、`device_attestation_credential_tagged_id`、`device_attestation_trusted_device_tagged_id`、`device_attestation_issued_at`、`attest_failed` 这一串字符串——「可信设备登记 + 设备证明」的机制，服务 Remote Control 和云会话，依赖 OAuth 与组织策略。在 API-key 配置下没有触发，但它确实在客户端里。

---

## 第二部分：CLI 2.1.358 的实测

上面的 Desktop 部分是公开逆向的结果；下面是我们自己的一手机器实测。

### 1. 方法

- 环境：Windows 11 测试机；`claude.exe` 2.1.358（328,540,832 字节，SHA-256 `3aa9da6362ba934b2fd096415918aab8281aa8c9d0fd03341477de9fbfaf5454`，build_time `2026-12-24T01:13:09Z`）
- 认证：API key；`ANTHROPIC_BASE_URL` 指向一个本地网关（`http://gateway.local:3456`）
- 抓包：隔离的 `CLAUDE_CONFIG_DIR` / `HOME` / `USERPROFILE` + 本地 MITM 代理（自签 CA，`NODE_EXTRA_CA_CERTS`）
- 命令：`claude.exe -p "Reply with exactly: OK" --output-format json`
- 原 `~/.claude.json` 与 `settings.json` 经 SHA-256 校验，全程未被改动

### 2. 一条命令的完整网络足迹

baseline（未设任何禁用变量）一次 `-p` 运行抓到的请求：

| # | 请求 | 返回 |
|---|---|---|
| 1 | `GET https://api.anthropic.com/api/directory/server-urls` | 200 |
| 2 | `POST https://api.anthropic.com/api/eval/sdk-zAZezfDKGoZuXXKe` | 200，393 B |
| 3 | `POST http://gateway.local:3456/v1/messages?beta=true` | 200，68,078 B |
| 4 | `POST https://api.anthropic.com/api/event_logging/v2/batch` | 200，242,447 B |

注意：**模型请求确实走了 `ANTHROPIC_BASE_URL`，但事件日志、GrowthBook、目录请求三条都直连 `api.anthropic.com`。**

GrowthBook 的 attributes 里还带着 `apiBaseUrlHost: gateway.local:3456`——它知道你在用网关，请求照样发 `api.anthropic.com`。

### 3. `metadata.user_id`：每个模型请求都带

`metadata.user_id` 是一个 JSON 字符串：

```json
{"device_id":"<64 hex>","account_uuid":"","session_id":"<uuid>","cc_entrypoint":"sdk-cli"}
```

实测：

- `device_id` == `~/.claude.json` 顶层 `userID`（64 hex）
- `session_id` == 请求头 `X-Claude-Code-Session-Id`
- `account_uuid` 在 API-key 模式下是**空字符串**
- `cc_entrypoint` = `sdk-cli`

`system` 提示里还带：

- `**Environment Info**`：Platform、Primary working directory、Home directory、Additional working directories、OS Version、VCS branch、Is a git repository
- Git 上下文：Recent commits、Status、Git user

**所有遥测开关都关不掉这些。** 每一份 run（包括把 `DISABLE_TELEMETRY` 等全部设上的）里，`/v1/messages` 依然带着 `metadata.user_id` 和这些上下文。

### 4. 开关真值表：写 0 不一定算开

| 环境变量 | =0 | =1 |
|---|---|---|
| `DISABLE_TELEMETRY` | 遥测关（无 event_logging、无 /api/eval） | 关 |
| `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` | 遥测关（连 directory 也没有） | 关 |
| `DO_NOT_TRACK` | **仍然发**（event_logging + /api/eval 都在） | 关 |
| `DISABLE_GROWTHBOOK` | **/api/eval 仍然发** | eval 关，但 event_logging 照发 |

LiteLoaderCC 报告说「变量非空即生效，写 0 也算打开」——在我们 2.1.358 的实测里，只有前两个成立；`DO_NOT_TRACK` 和 `DISABLE_GROWTHBOOK` 必须写 `1`。`DISABLE_ERROR_REPORTING` 这次没有错误路径，未实测。

### 5. 数字对不上 LiteLoaderCC 的地方（如实记录）

- `tengu_init` 的 `additional_metadata`：非 git 目录 **49** 个字段，git 仓库 **66** 个（加 nix/bazel/xcode/npm 仍 66）——报告说 68，差 2 个，没复现。
- 单批事件：**133–140 条**（59–62 个唯一事件名）——报告说 102，没复现。
- `tengu_cli_flags` 存在：`{"flag_count":2,"flags":"outputFormat,print"}`。
- `tengu_init.rh` = `sha256("github.com/example/repo")[:16]`（用假 remote 验证）；`has_env_file`、`has_dockerfile`、`has_compose`、`has_devcontainer`、`has_ci_config` 实测为 true；CLI 还请求了 `GET https://api.github.com/repos/example/repo`（404）。

数字随入口、flags、仓库状态、配置变化——**报告里的数字不是常数**。

### 6. 屏蔽之后的验证

把 5 个环境变量全设 `1`，`hosts` 里把 `api.anthropic.com` 指到 `127.0.0.1` / `::1` 之后：

- 只抓到 `POST /v1/messages`（200，56,703 B）
- 没有 event_logging、没有 /api/eval、没有 directory、没有到 `api.anthropic.com` 的 CONNECT
- `result: OK`

注意：`CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` 会连带**关掉自动更新**（手动 `claude update` 还能用，它走 `downloads.claude.ai`，不受 hosts 影响）。

---

## 第三部分：时间线

- **2026-12-25** — LiteLoaderCC 发布拆解（Desktop + CLI + Android）
- **2026-12-28** — Anthropic（Addy Osmani）承认 Umber Finch：是「测试」，「少数账号」，「不看聊天」，「已关掉」
- **2026-12-28** — Claude Desktop 20.3155.2 发布，`umber-finch.bin` 被移除
- **2026-12-29** — CLI 2.1.358 实测（本仓库）；提交 [anthropics/claude-code#121208](https://github.com/anthropics/claude-code/issues/121208)
- **2026-12-29** — 向 Tom's Hardware 和 Cybernews 发送线索邮件
- **2026-12-29** — 本证据仓库发布

---

## 第四部分：至今没公开的清单

| 项目 | 公开了吗 |
|---|---|
| 153 项查询的清单 | ❌ 没有 |
| 136 字段报告的 schema | ❌ 没有 |
| 报告的保留期限 | ❌ 没有 |
| 谁能访问这些报告 | ❌ 没有 |
| grant 的签发与轮换规则 | ❌ 没有 |
| CLI 遥测端点清单 | ❌ 没有 |
| CLI 事件 schema / 字段表 | ❌ 没有 |
| 开关真值表（含 `0` 的语义） | ❌ 没有 |
| `metadata.user_id` / 工作目录 / Git 字段以及怎么关 | ❌ 没有 |

「不看聊天」这句话，回答不了「扫描整台机器」这件事。

---

## 第五部分：透明的最低门槛（我们要求公开的）

1. **153 项查询 + 136 字段的完整清单**，以及加密载荷 / 密钥 / grant 的签发与轮换规则。
2. **数据保留期限、可访问方、跨境与第三方共享**。
3. **CLI 的完整事件 schema、端点、触发时机与开关真值表**——特别是「`0` 的语义」和「遥测关掉也关不掉请求身份 / 上下文」这两点。
4. **`metadata.user_id`、cwd、git 等随模型请求发送的字段清单**，以及「不跟 `ANTHROPIC_BASE_URL` 走的端点」清单。
5. **可验证性**：字段 schema、抓包复现步骤、版本对应关系、每次发布的透明度 diff，以及第三方审计。

少任何一条，「透明」就还是开在引号里的。

---

## 结语

最讽刺的是：它不是查不到，而是**选择性透明**——权限和风控都拉满，披露却靠外部逆向工程师替它补课。说「说一套做一套」不冤，至少「透明」这两个字，在它这里得打引号。

---

## 第六部分：自己复现

1. 准备好 2.1.358 的 `claude.exe`（SHA-256 见上），在一个隔离的配置目录里配好 `ANTHROPIC_BASE_URL`（指向你的本地网关）和 API key。
2. 起一个记录型本地代理（参考 [evidence/live_proxy.py](evidence/live_proxy.py)），设 `HTTP_PROXY`/`HTTPS_PROXY`/`ALL_PROXY` + `NODE_EXTRA_CA_CERTS`。
3. 跑 `claude.exe -p "Reply with exactly: OK" --output-format json`。
4. 看三类请求：`/v1/messages` 是否去你的网关；`api.anthropic.com/api/event_logging/v2/batch` 与 `/api/eval/sdk-zAZezfDKGoZuXXKe` 是否直连；`metadata.user_id` 里是否都有那四个键。

细节、偏移、字段数、开关矩阵都在 [REPORT.md](REPORT.md) 与 [evidence/](evidence/) 里。

---

## 数据脱敏说明

- 用户名 → `<user>`，主机名 → `<hostname>`，内网地址 → `gateway.local` / `<test-host>`
- 会话 ID → `<session-id>`；device_id、API key 一律不出现
- 文本里的字节偏移与哈希都指向上面的 `claude.exe` 2.1.358 的 SHA-256
- 原始请求体（含 prompt、device_id、session_id）不随仓库发布

## 参考

- GitHub issue：[anthropics/claude-code#121208](https://github.com/anthropics/claude-code/issues/121208)
- LiteLoaderCC 拆解：[LiteLoaderCC/claude-risk-control-report](https://github.com/LiteLoaderCC/claude-risk-control-report)
- Tom's Hardware：[Anthropic disables hidden Claude Desktop device-inspection test](https://www.tomshardware.com/tech-industry/artificial-intelligence/anthropic-disables-hidden-claude-desktop-device-inspection-test-following-spyware-accusations-umber-finch-component-could-tally-keypresses-check-open-ports-and-scan-hardware-to-detect-misuse)
- Cybernews：[Anthropic caught hiding device-scanning module in Claude Desktop](https://cybernews.com/security/anthropic-claude-desktop-umber-finch-tracking/)
