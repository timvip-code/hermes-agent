# Hermes 隔离新版：受控 Weixin 接管测试 Brief

更新时间：2026-04-30 19:55 CST

你现在是隔离新版 Hermes，运行目录应为：

```bash
/home/tim/hermes-agent-upgrade-test
```

当前分支/状态应类似：

```text
tim/upgrade-test-20260430...origin/main [ahead 3, behind 36]
HEAD 3409b58e docs: let smoke test agent fix isolated failures
```

这份文档是上一轮 smoke test 之后的续跑指导。你不需要重新做全部背景研究，先读本文件，再按步骤继续。

---

## 1. 当前结论

上一轮 smoke test 报告在：

```bash
/home/tim/wiki/scratch/2026-04-30-hermes-upgrade-smoke-test-report.md
```

报告结论是：

```text
Verdict: PARTIAL
Can switch production now: NO
```

不是因为隔离新版代码已失败，而是因为真实 Weixin gateway 接管测试没有完成：

- 生产 gateway 正在占用 Weixin bot token。
- 隔离 gateway 被新版 token-lock 正确拦截。
- 因此无法并发验证：owner DM receive、live-adapter owner-loop send、长消息真实分片。

已通过的项目：

- CLI 启动：PASS
- DeepSeek one-shot chat：PASS
- compileall：PASS
- Vision/multimodal 单测：PASS，`43 passed`
- direct Weixin fallback 临时 session 直发：PARTIAL PASS
- proxy/no_proxy 检查：PASS
- 生产 gateway / Agent Bus 未被改动：PASS

未完成/阻塞项目：

- C: Weixin owner DM receive
- D-live: live adapter owner-loop direct send
- E: >2000 字长消息真实分片

本轮任务只补这三个运行态测试。

---

## 2. 最高优先级规则

1. 不要运行：

```bash
hermes update
```

2. 不要修改生产仓库源码：

```bash
/home/tim/.hermes/hermes-agent
```

3. 不要切换生产 repo 分支，不要 rebase/pull 生产 repo。

4. 不要泄露 token、密钥、连接串。报告中如需提及，用 `[REDACTED]`。

5. 你可以在 Tim 明确授权的短窗口内停止/启动生产 gateway 服务，仅用于释放 Weixin token 做接管测试。除此之外，不要动其他生产服务。

6. 不要 stop/restart Agent Bus，除非 Tim 明确要求。只读检查可以。

7. 如任何命令需要危险确认或会影响生产服务，先把命令、影响、回滚方式说清楚；如果当前环境已有 Tim 明确授权“继续 controlled Weixin test”，则按本文限定范围执行。

---

## 3. 本轮测试目标

本轮只验证三个 previously blocked 的真实运行态路径：

| Test | 目标 | 通过条件 |
|---|---|---|
| C Weixin owner DM receive | 隔离 gateway 真正接管 token 后能收到 Tim 手机消息 | 收到 `smoke test ping`，能识别 owner/from_user_id，无 TLS/getupdates/cross-loop 错误 |
| D-live Weixin direct send | 在 live adapter 运行期间调用 send_message，验证 owner-loop 投递 | 手机收到短消息；日志无 `attached to a different loop`、`Session is closed` |
| E Long message splitting | 发送 >2000 字消息验证官方新版分片 | 手机收到多段、有顺序、无 rate-limit exhausted、无截断到不可读 |

如果这三项都 PASS，才可以建议进入生产切换计划。

---

## 4. 测试前读现状

先执行只读检查：

```bash
cd /home/tim/hermes-agent-upgrade-test
pwd
git status --short --branch
git log -3 --oneline --decorate

cd /home/tim/.hermes/hermes-agent
git status --short --branch
git log -1 --oneline

systemctl --user is-active hermes-gateway.service agent-bus-wechat.service || true
systemctl --user status hermes-gateway.service --no-pager | sed -n '1,25p' || true
systemctl --user status agent-bus-wechat.service --no-pager | sed -n '1,20p' || true
```

记录到报告：

- 隔离 worktree HEAD
- 生产 repo HEAD
- 生产 gateway 当前状态
- Agent Bus 当前状态

---

## 5. 推荐执行方案：短窗口接管

### Step 1 — 通知 Tim 即将短暂停生产 gateway

给 Tim 发一句明确状态：

```text
准备开始 Weixin 受控接管测试：会短暂停 production hermes-gateway.service，预计 3-5 分钟；不改生产源码，不动 Agent Bus。测试结束会恢复 production gateway。
```

如果当前 CLI 不能发微信，就在终端里输出这句话，让 Tim 看见。

### Step 2 — 停 production gateway，释放 Weixin token

只停 gateway，不停 Agent Bus：

```bash
systemctl --user stop hermes-gateway.service
systemctl --user is-active hermes-gateway.service || true
```

期望：`inactive` 或非 active。

如果 stop 失败：不要硬杀；先记录错误，询问 Tim。

### Step 3 — 启动隔离 gateway 前台进程

在隔离 worktree 启动新版 gateway。不要使用 `hermes` wrapper；用生产 venv 的 Python 从隔离目录启动模块。

先设置 proxy/no_proxy，保持 Weixin 直连，模型/API 可走代理：

```bash
cd /home/tim/hermes-agent-upgrade-test

export http_proxy=http://127.0.0.1:10808
export https_proxy=http://127.0.0.1:10808
export all_proxy=socks5://127.0.0.1:10808
export no_proxy="localhost,127.0.0.1,ilinkai.weixin.qq.com,*.weixin.qq.com,*.qq.com"
export NO_PROXY="$no_proxy"

/home/tim/.hermes/hermes-agent/venv/bin/python -m hermes_cli.main gateway run
```

建议用 tmux 或后台进程管理。如果你自己启动后台进程，务必记录 PID，测试完 kill 它。

例如：

```bash
cd /home/tim/hermes-agent-upgrade-test
mkdir -p /tmp/hermes-upgrade-live-test

export http_proxy=http://127.0.0.1:10808
export https_proxy=http://127.0.0.1:10808
export all_proxy=socks5://127.0.0.1:10808
export no_proxy="localhost,127.0.0.1,ilinkai.weixin.qq.com,*.weixin.qq.com,*.qq.com"
export NO_PROXY="$no_proxy"

/home/tim/.hermes/hermes-agent/venv/bin/python -m hermes_cli.main gateway run \
  > /tmp/hermes-upgrade-live-test/gateway.out 2>&1 &
GW_PID=$!
echo "isolated gateway pid=$GW_PID"
sleep 8
tail -80 /tmp/hermes-upgrade-live-test/gateway.out
```

注意：不要加 `--replace`，不要安装 systemd service。

### Step 4 — Test C：owner DM receive

让 Tim 手机给 Weixin bot 发：

```text
smoke test ping
```

观察隔离 gateway 日志：

```bash
tail -120 /tmp/hermes-upgrade-live-test/gateway.out
```

PASS 条件：

- 日志显示收到 Weixin message。
- 能识别 owner/from_user_id。
- 没有以下错误：
  - `Weixin bot token already in use`
  - `TLS timeout`
  - `getupdates timeout`
  - `RemoteDisconnected`
  - `attached to a different loop`
  - `Session is closed`
  - `ret=-2 stale session`

### Step 5 — Test D-live：live adapter direct send

从隔离 Hermes 或工具路径调用 send_message 到 Weixin home/owner，发送短消息：

```text
Hermes upgrade live-adapter direct send OK
```

优先让隔离 Hermes 自己用 `send_message` 工具发。不要用生产 Hermes 发，因为这项要验证隔离新版的 live adapter owner-loop 路径。

PASS 条件：

- Tim 手机收到该短消息。
- 日志无：
  - `attached to a different loop`
  - `Session is closed`
  - coroutine/event loop 相关异常
- 如果报告里能看到 `context_token_used: true` 或等价 live context，更好；没有也不强制，但要说明证据。

### Step 6 — Test E：长消息分片

发送一段 >2000 字消息到 Tim 微信。建议文本开头和结尾带明确标记，例如：

```text
[Hermes upgrade long-message test START]
...重复填充 2500-3000 字...
[Hermes upgrade long-message test END]
```

PASS 条件：

- Tim 手机收到多段消息。
- START/END 都能看到。
- 分片顺序正确。
- 日志无 rate-limit retry exhausted。
- 日志无截断/异常。

如果工具审批阻止真实发送：不要绕过安全机制；记录为 BLOCKED_APPROVAL，并停止，不要反复 retry。

### Step 7 — 关闭隔离 gateway，恢复 production gateway

无论测试 PASS/FAIL，都必须恢复生产 gateway。

如果是后台 PID：

```bash
kill "$GW_PID" || true
sleep 3
ps -p "$GW_PID" || true
```

然后启动 production gateway：

```bash
systemctl --user start hermes-gateway.service
sleep 8
systemctl --user is-active hermes-gateway.service agent-bus-wechat.service || true
systemctl --user status hermes-gateway.service --no-pager | sed -n '1,30p' || true
```

恢复后做一个生产 sanity check：

- production gateway active
- agent-bus-wechat active
- 没有明显 crash loop

如生产 gateway 启动失败：立即向 Tim 报告，优先恢复旧 production gateway，不继续升级讨论。

---

## 6. 报告输出

把本轮结果写到：

```bash
/home/tim/wiki/scratch/2026-04-30-hermes-upgrade-controlled-weixin-test-report.md
```

报告格式：

```markdown
# Hermes Controlled Weixin Takeover Test Report — 2026-04-30

## Summary
- Verdict: PASS / FAIL / PARTIAL
- Can switch production now: YES / NO
- One-line reason:

## Environment
- Isolated worktree:
- Isolated branch/commit:
- Production repo branch/commit before test:
- Production gateway stopped for test: YES / NO
- Production gateway restored after test: YES / NO
- Agent Bus untouched: YES / NO

## Timeline
| Time | Action | Result |
|---|---|---|
| ... | stopped production gateway | ... |
| ... | started isolated gateway | ... |
| ... | owner DM receive | ... |
| ... | live direct send | ... |
| ... | long message splitting | ... |
| ... | restored production gateway | ... |

## Tests
| Test | Result | Evidence | Notes |
|---|---:|---|---|
| C Owner DM receive | PASS/FAIL/BLOCKED | ... | ... |
| D-live Direct send via live adapter | PASS/FAIL/BLOCKED | ... | ... |
| E Long message splitting | PASS/FAIL/BLOCKED | ... | ... |
| Production gateway restored | PASS/FAIL | ... | ... |
| Agent Bus untouched | PASS/FAIL | ... | ... |

## Errors / Warnings
- ...

## Decision
- Recommended next step:
- If PASS: propose controlled production cutover.
- If FAIL/PARTIAL: list blockers and exact logs/files to inspect.

## Secret Hygiene
- No secrets/tokens written: YES / NO
```

---

## 7. 决策标准

### PASS，可以建议切生产

必须全部满足：

- Test C PASS：owner DM receive。
- Test D-live PASS：live adapter direct send。
- Test E PASS：长消息分片。
- 生产 gateway 已恢复 active。
- Agent Bus 仍 active，未被停止/重启。
- 无 cross-loop/session closed/TLS timeout/ret=-2 stale-session 等错误。
- 报告无 secrets/tokens。

### PARTIAL / FAIL，不能切生产

任一情况出现就不能建议切：

- 隔离 gateway 启动失败。
- owner DM 收不到。
- live direct send 失败。
- 长消息分片失败或未验证。
- 生产 gateway 未恢复。
- 出现 event loop/session/TLS 关键错误。
- 安全审批阻止真实发送且没有 Tim 明确继续授权。

---

## 8. 如果 PASS，给 Tim 的一句话

```text
受控 Weixin 接管测试 PASS：隔离新版已验证 owner DM 收、live-adapter direct send、长消息分片，生产 gateway 已恢复，Agent Bus 未动。可以进入受控生产切换计划；仍不要裸跑 hermes update。
```

## 9. 如果 FAIL/PARTIAL，给 Tim 的一句话

```text
受控 Weixin 接管测试未通过/未完成：不能切生产。阻塞点是 <具体项>，生产 gateway 已恢复/未恢复，下一步应先修 <具体文件或配置>。
```
