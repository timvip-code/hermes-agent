# Hermes 隔离新版 Smoke Test Brief

更新时间：2026-04-30 19:19 CST

你现在运行的是 Hermes 隔离新版测试环境，不是生产环境。

请先完整阅读本文，再开始测试。目标不是继续开发新功能，而是验证：新版 Hermes + Tim 本地关键补丁，在真实运行态下是否足够稳定，可以进入生产切换阶段。

---

## 1. 你是谁、你在哪里

当前工作目录应为：

```bash
/home/tim/hermes-agent-upgrade-test
```

当前 git 分支应为：

```bash
tim/upgrade-test-20260430
```

当前补丁 commit：

```text
1749cb4cff1e322a500df3cf5fbe079ebf7399a8 fix: port Tim local patches onto upstream Hermes
```

生产仓库在：

```bash
/home/tim/.hermes/hermes-agent
```

生产仓库当前仍停在旧 main：

```text
main...origin/main [ahead 6, behind 842]
HEAD f419a103 fix: normalize tool messages during memory flush
```

重要：不要在生产仓库里运行 `hermes update`，不要切生产分支，不要改 systemd 服务。你只做隔离测试和报告。

---

## 2. 这次隔离启动的意义

Hermes 官方上游已经领先当前生产环境约 842 个 commits。官方新版包含大量 gateway、provider、cron、skills、TUI/dashboard 修复和新能力，长期不升级会累积技术债。

但 Tim 的生产环境里有本地核心补丁，直接 `hermes update` 可能覆盖这些关键修复，尤其是：

- Weixin gateway 的跨 event loop send 问题
- iLink / Weixin 代理直连策略
- gateway agent cache TTL 24h
- provider / vision / multimodal 消息兼容问题
- GPT-5.5 / Codex / auxiliary provider 兼容问题

所以当前策略是：

1. 不动生产。
2. 在隔离 worktree 基于最新 `origin/main` 移植必要补丁。
3. 先跑单元测试和独立 review。
4. 再启动隔离版做真实 smoke test。
5. smoke test 全通过后，再考虑受控切生产。

你现在负责第 4 步：运行态 smoke test。

---

## 3. 已经完成的工作

隔离 worktree 已经完成本地补丁移植并提交。

移植内容：

1. `gateway/platforms/weixin.py`
   - direct Weixin sends 优先投递到 live adapter 所属 event loop。
   - 避免跨 loop 复用 aiohttp `ClientSession`。
   - live adapter/loop 不可用时保留临时 session fallback。

2. `gateway/run.py`
   - gateway agent cache idle TTL 保持 24 小时：`86400`。
   - 目的是避免微信长任务 1 小时空闲后上下文被回收。

3. `run_agent.py`
   - pre-call sanitizer 继续处理 invalid role、orphan tool result、missing tool result。
   - 但必须保留 native multimodal image parts。
   - 注意：第一版曾经错误地把 `image_url` / `input_image` 无条件转文本，独立 reviewer 已抓出并已修复。

4. `tools/vision_tools.py`
   - `auxiliary.vision.max_tokens` 可配置。
   - 默认 1024。

5. `agent/auxiliary_client.py`
   - Codex auxiliary adapter 把 tool-role 消息转成 user-role 文本，提升 Responses API 兼容性。

6. 回归测试
   - Weixin direct send owner-loop dispatch
   - gateway cache TTL 24h
   - multimodal content preservation
   - vision max_tokens config/default
   - Codex auxiliary tool-role hardening

验证结果：

```text
compileall passed
pytest targeted set: 176 passed, 16 warnings
independent reviewer round 2 passed
```

warnings 是 lark/websockets deprecation warning，不是本次补丁失败。

详细报告：

```bash
/home/tim/wiki/scratch/2026-04-30-1858-hermes-upgrade-test-patch-port.md
```

恢复点：

```bash
/home/tim/.hermes/restore_point.md
```

---

## 4. 你的测试与修复边界

你不是只读观察员。你是隔离新版 Hermes 的测试/修复工程师。

你可以做：

- 在 `/home/tim/hermes-agent-upgrade-test` 里运行命令。
- 启动隔离版 Hermes CLI/gateway。
- 做只读检查。
- 做真实 Weixin smoke test。
- **如果发现 bug，在隔离仓库内直接修复。**
- **为每个 bug 先写失败测试，再做最小修复，再跑验证。**
- **把隔离仓库内的代码/测试/文档改动提交到当前测试分支。**
- 写测试报告。

你不可以做：

- 不要运行生产仓库里的 `hermes update`。
- 不要修改 `/home/tim/.hermes/hermes-agent` 的分支或代码。
- 不要改 systemd production service 指向。
- 不要覆盖 Tim 当前生产 gateway。
- 不要改 `/home/tim/.hermes/config.yaml`、`/home/tim/.hermes/.env`、生产 profiles、生产 skills，除非 Tim 明确授权。
- 不要把 token、密钥、连接串写进报告；如必须提到，用 `[REDACTED]`。

如果必须启动 gateway，优先用隔离端口/前台临时进程，不要替换现有 systemd 服务。

### 4.1 遇到问题时必须自驱修复

如果 smoke test 发现问题，不要把“让 Tim 转告别人修”作为结论。你必须先在隔离仓库内按下面流程处理：

1. **复现**：保存最小复现命令、日志、错误栈。
2. **写测试**：在 `tests/` 下添加或修改最小失败测试，先跑出 RED。
3. **最小修复**：只改隔离仓库内相关代码，不夹带重构。
4. **验证**：跑新增测试、相关测试、必要的 compile/py_compile。
5. **提交**：`git add` + `git commit`，commit message 用 `fix:` / `test:` / `docs:` 前缀。
6. **报告**：在最终报告中写清楚 bug、根因、修改文件、测试结果、commit hash。

允许修复的范围：

```text
/home/tim/hermes-agent-upgrade-test/**
```

禁止修复/修改的范围：

```text
/home/tim/.hermes/hermes-agent/**          # 生产 Hermes 源码
/home/tim/.hermes/config.yaml             # 生产配置
/home/tim/.hermes/.env                    # 生产密钥
/home/tim/.config/systemd/user/**         # 生产 systemd service
/home/tim/.hermes/agent_bus/**            # 生产 Agent Bus，除非只读检查
```

如果某个问题必须修改生产配置才能验证，停止并在报告里写：`BLOCKED: requires production config change`，不要擅自改。

---

## 5. 测试前检查

先执行：

```bash
cd /home/tim/hermes-agent-upgrade-test
pwd
git status --short --branch
git log -1 --oneline --decorate
```

期望：

```text
/home/tim/hermes-agent-upgrade-test
## tim/upgrade-test-20260430...origin/main [ahead 1]
1749cb4c ... fix: port Tim local patches onto upstream Hermes
```

再检查生产仓库没有被动到：

```bash
cd /home/tim/.hermes/hermes-agent
git status --short --branch
git log -1 --oneline
```

期望仍类似：

```text
## main...origin/main [ahead 6, behind 842]
f419a103 fix: normalize tool messages during memory flush
```

---

## 6. 必做 smoke tests

### Test A — 基础 CLI 是否能启动

目的：确认新版入口、依赖、配置加载没有硬崩。

建议：

```bash
cd /home/tim/hermes-agent-upgrade-test
/home/tim/.hermes/hermes-agent/venv/bin/python -m compileall -q run_agent.py gateway/platforms/weixin.py gateway/run.py tools/vision_tools.py agent/auxiliary_client.py
```

如果有 Hermes CLI 启动命令，使用隔离目录启动一次基础 chat，但不要消耗 GPT-5.5 做长任务。Tim 明确要求：体力活用其他模型/子代理，GPT-5.5 只用于高价值判断。

记录：

- 能否启动
- 使用了哪个 provider/model
- 是否有 import/config 错误

### Test B — Gateway / Weixin 启动不抢生产

目的：确认隔离 gateway 可以启动或至少加载 Weixin adapter，但不破坏现有 production gateway。

检查现有进程和端口：

```bash
ps -ef | grep -E 'hermes|gateway|weixin' | grep -v grep || true
```

如果要启动隔离 gateway：

- 使用前台进程。
- 使用隔离配置或隔离端口。
- 不要 `systemctl restart` production 服务。
- 启动后观察日志，确认没有 session/cross-loop/aiohttp 错误。

重点看错误：

```text
attached to a different loop
Session is closed
TimeoutError
TLS timeout
RemoteDisconnected
ret=-2 stale session
```

### Test C — Weixin owner DM 收消息

目的：确认新版 gateway 能收到 Tim 手机微信 owner DM。

操作：

1. 启动隔离 gateway。
2. 从 Tim 手机给 bot 发一条短消息，例如：

```text
smoke test ping
```

3. 观察日志/回包。

通过条件：

- 能收到 owner DM。
- 能识别 from_user_id。
- 没有 iLink getupdates 超时。
- 没有 aiohttp loop/session 错误。

### Test D — Weixin send_message 直发

目的：验证这次最关键的移植：direct send 通过 live adapter owner loop 投递，避免跨 loop session 复用。

建议从隔离 Hermes 中调用 send_message 工具，给 Weixin home/owner 发短消息：

```text
Hermes upgrade smoke test: direct send OK
```

通过条件：

- 手机微信收到消息。
- 日志没有 `attached to a different loop`。
- 日志没有 `Session is closed`。
- 如果 live adapter 不可用，fallback 临时 session 能明确成功或给出可诊断错误。

### Test E — 长消息分片

目的：确认官方新版 Weixin 长消息 >2000 自动分片没有被本地补丁破坏。

操作：发送一段超过 2000 字的测试文本。

通过条件：

- 手机端收到多段消息。
- 顺序合理。
- 没有 rate-limit retry exhausted。
- 没有消息截断到不可读。

### Test F — iLink 代理 / no_proxy 策略

背景：当前 WSL 网络依赖 TUN 状态。历史结论是：

- 开 singbox_tun 时，WSL 默认路由走 `172.18.0.2`，直连 `ilinkai.weixin.qq.com` 会 TLS/getupdates 超时。
- 关 TUN 后，WSL 默认路由回 WLAN `192.168.31.1`，iLink 直连正常。
- 当前 systemd gateway 保留 `127.0.0.1:10808` 代理给外网模型/API，但 `no_proxy` 包含 `ilinkai.weixin.qq.com/*.weixin.qq.com/*.qq.com`，使 Weixin 直连。

测试要求：

- 检查隔离进程环境是否继承正确 proxy/no_proxy。
- 确认 Weixin/iLink 请求没有错误地走外网代理。
- 记录 route/proxy 关键输出，但不要泄露密钥。

可检查：

```bash
env | grep -iE 'proxy|no_proxy' || true
ip route | head
```

通过条件：

- `no_proxy` / `NO_PROXY` 覆盖 `ilinkai.weixin.qq.com`、`*.weixin.qq.com`、`*.qq.com` 或等效域名。
- Weixin getupdates/direct send 无 TLS timeout。

### Test G — Vision / multimodal 路径不回归

目的：确认修复后的 sanitizer 没破坏图片路径。

至少做代码级/单测级确认：

```bash
cd /home/tim/hermes-agent-upgrade-test
/home/tim/.hermes/hermes-agent/venv/bin/python -m pytest \
  tests/run_agent/test_vision_aware_preprocessing.py \
  tests/run_agent/test_run_agent.py::TestAnthropicImageFallback \
  tests/run_agent/test_agent_guardrails.py \
  -q
```

通过条件：

- 测试通过。
- `_sanitize_api_messages` 保留 list content 中的 `image_url` / `input_image`。
- non-vision fallback 仍能接管图片转文本。

### Test H — Cron / Agent Bus 不被误动

目的：确认这次隔离测试没有改生产 cron 和 Agent Bus。

只读检查：

```bash
systemctl --user status agent-bus-wechat.service --no-pager || true
```

如果不是 user service，再只读检查相关进程即可。不要 restart。

记录：

- 生产 Agent Bus 是否还在。
- 隔离测试是否影响它。

---

## 7. 报告格式

测试完成后，写报告到：

```bash
/home/tim/wiki/scratch/2026-04-30-hermes-upgrade-smoke-test-report.md
```

报告必须包含：

```markdown
# Hermes Upgrade Smoke Test Report — 2026-04-30

## Summary
- Verdict: PASS / FAIL / PARTIAL
- Can switch production now: YES / NO
- One-line reason:

## Environment
- Worktree:
- Branch:
- Commit:
- Python/venv:
- Existing production repo untouched: YES / NO

## Tests

| Test | Result | Evidence | Notes |
|---|---:|---|---|
| A CLI startup | PASS/FAIL | ... | ... |
| B Gateway/Weixin startup isolation | PASS/FAIL | ... | ... |
| C Weixin owner DM receive | PASS/FAIL | ... | ... |
| D Weixin send_message direct send | PASS/FAIL | ... | ... |
| E Long message splitting | PASS/FAIL | ... | ... |
| F Proxy/no_proxy/iLink route | PASS/FAIL | ... | ... |
| G Vision/multimodal path | PASS/FAIL | ... | ... |
| H Cron/Agent Bus untouched | PASS/FAIL | ... | ... |

## Errors / Warnings
- ...

## Fixes Made During Smoke Test

| Issue | Root Cause | Files Changed | Tests Added/Run | Commit | Status |
|---|---|---|---|---|---|
| ... | ... | ... | ... | ... | FIXED_IN_ISOLATION / BLOCKED_EXTERNAL |

## Decision
- Recommended next step:
- If PASS: propose controlled production cutover plan.
- If FAIL: list blocker root causes and exact files/logs to inspect.

## Do Not Leak
- Confirm no secrets/tokens were written in this report: YES / NO
```

---

## 8. 决策标准

### 可以建议切生产的条件

必须全部满足：

- CLI 基础启动 OK。
- Weixin owner DM 收消息 OK。
- Weixin send_message 直发 OK。
- 长消息分片 OK。
- iLink/proxy/no_proxy 没有回归。
- Vision/multimodal 单测 OK。
- 没有跨 loop/session closed 错误。
- 没有动生产仓库/生产 systemd 服务。
- 报告无密钥泄露。

### 不能建议切生产的情况

任何一个出现都不能切：

- Weixin 收不到 owner DM。
- send_message 失败或出现 cross-loop/session 错误。
- iLink getupdates TLS timeout。
- sanitizer 破坏图片路径。
- 生产服务被误改或状态不明。
- 需要 Tim 提供额外密钥/密码才能继续。

---

## 9. 如果通过，下一步怎么做

如果 smoke test PASS，不要自己切生产。只向 Tim 报告：

- PASS 证据
- 建议切生产
- 生产切换方案草案

切换方案应是受控流程，大致为：

1. 备份生产当前 HEAD 和配置。
2. 停 production gateway。
3. 将生产 repo 切到经过测试的新版补丁分支或等价 commit。
4. 安装/同步依赖。
5. 启动 production gateway。
6. 再做一次 Weixin 收发 smoke test。
7. 保留 rollback 指针：`tim/pre-update-safety-20260430-170244`。

不要裸跑：

```bash
hermes update
```

---

## 10. 如果失败，怎么处理

不要乱改，但也不要只把问题丢回给 Tim。按 systematic debugging + TDD 在隔离仓库内自驱处理：

1. 保存完整错误日志。
2. 判断失败点属于：CLI / gateway startup / Weixin receive / Weixin send / proxy / vision / cron。
3. 只针对一个失败点做根因分析。
4. 写清楚：现象、复现命令、错误日志、初步根因、涉及文件。
5. **先写失败测试并确认 RED。**
6. **做最小修复，只改 `/home/tim/hermes-agent-upgrade-test`。**
7. **跑新增测试、相关测试、compile/py_compile。**
8. **把修复 commit 到当前测试分支。**
9. 再重新跑对应 smoke test。

只有下面情况才允许不修、直接报告 BLOCKED：

- 必须修改生产配置/生产 systemd/生产 gateway 才能继续。
- 必须新增或泄露密钥/token 才能继续。
- 需要 Tim 手机端进行人工操作，但 Tim 不在场。
- 第三方服务不可用，隔离仓库代码无法规避。

最终报告里必须区分：

```text
FIXED_IN_ISOLATION: 已在隔离仓库修复并提交
BLOCKED_EXTERNAL: 外部依赖/需要 Tim 操作/需要生产配置授权
UNFIXED_ROOT_CAUSE_KNOWN: 根因清楚但超出隔离修复范围
UNINVESTIGATED: 不允许出现，除非时间/权限明确不足
```

---

## 11. 给 Tim 的汇报口径

Tim 不需要看太多实现细节。最后给他这三句话即可：

1. 隔离新版 smoke test 结果：PASS / FAIL / PARTIAL。
2. 是否建议切生产：YES / NO。
3. 如果不建议，阻塞点是什么；如果建议，下一步切换风险和回滚点是什么。
