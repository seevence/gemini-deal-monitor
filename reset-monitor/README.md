# reset-monitor（Codex / AGY 额度重置监测）

监测 **Codex** 与 **Google Antigravity（AGY）** 的全球额度重置公告，发现「实际重置」或「官方预告」后第一时间发邮件通知。
作为独立子项目运行在 `gemini-deal-monitor` 仓库中：workflow 为 `.github/workflows/reset-monitor.yml`，
与 Gemini 优惠日报使用独立缓存和独立邮件，共用仓库的 SMTP Secrets。

## 监测信号源

| 平台 | 主源（实时） | 兜底源 |
|---|---|---|
| Codex | `codex-reset.com/api/feed`（x-api 实时同步 Tibo 时间线） | `codexreset-news.com` 公开 API |
| AGY | `agyreset.com/api/status.json`（自动检查，09:04 UTC 仍在刷新） | `gemini-resets.com/api/v1/resets`、X 账号 [@_mohansolo](https://x.com/_mohansolo)（用于预告，可能 429） |

所有源并发抓取、单源失败容错；同一推文被多个源命中时按「平台 + 推文 ID」合并。
X 的公开时间线接口在 Actions 共享 IP 上容易返回 429，AGY 的实际重置由两个实时 API 覆盖，预告依赖 X 可用时抓到。
已禁用人工维护/内容站源（`antigravityreset.net`、`limitdigest.com`）和 xcancel 镜像（Actions 上返回 451）。

## 判定规则

`monitor/classify.py` 按顺序判定每条推文：

1. **否定句过滤**：`not resetting`、`no reset`、`did not reset`、`不会重置` 等直接忽略；
2. **官方预告**：`reset landing tomorrow`、`will reset`、`press the reset button`、`即将重置` 等；
3. **实际重置确认**：`Resetting Gemini quota for everyone`、`Reset landed`、`Back to 100%`、`额度已重置` 等；
4. **追踪站分类兜底**：追踪源标记的 `reported_completed`/`reset` → 确认，`planned`/`hint` → 预告。

**回复推文同样计入**：官方账号常在别人的评论区预告或确认重置（例如回复里的 “Reset lands before 1pm PST today.”、
“How about I reset every single day…”、“At 4pm PST today, something was pressed.”）。流水线不对 `is_reply`
做任何过滤，两个 Codex 源（codex-reset.com 实时 feed、codexreset-news 归档）都会带回回复，规则里也覆盖了
回复常见的口语化写法。

已知限制：脱离上下文的极短回复（例如 “Give it 15 mins, should be all set”、“Was stuck, got through”）本身
不含「重置」语义，纯文本无法判定，只能依赖追踪站给的 `planned`/`hint` 标签兜底。

首次运行不会把历史重置全部发一遍：超过 `baseline_grace_seconds`（默认 1 小时）的旧事件静默记入基线，只有最近 1 小时内的命中才会提醒。

## 工作流程

1. 由 Cloudflare Worker（Cron `*/15 * * * *`）每 15 分钟调用 `workflow_dispatch` 触发，并发抓取全部信号源；
   GitHub 原生 schedule 每小时兜底一次（免费 runner 的 schedule 排队延迟可达数十分钟到数小时）；
2. 去重、分类后，只保留 state 中未见过的事件；
3. 有「实际重置」或「官方预告」时发送邮件（一封信聚合多条），发送成功后才更新 state；
4. state 由 Actions cache 持久化（`state/state.json`，不入库），仅首次基线或出现新事件时写入缓存，
   无变化的轮次不写缓存；发信失败不保存 state，下次重试不丢报。

## 数据源安全与可信度

- 所有追踪站都是**第三方社区站点，非 OpenAI / Google 官方**，仅作为提前预警；邮件里始终附带原始 X 推文链接，请以原推文为准。
- 只做服务端 HTTPS GET 读取公开 JSON/HTML：不发送任何账号凭据、Cookie 或 Token，不执行站点脚本，不写入任何远端。
- **不信任源返回的链接**：统一按白名单账号（`@thsottiaux`、`@_mohansolo`、`@antigravity`）+ 纯数字推文 ID 重建 `https://x.com/<handle>/status/<id>`；未知账号、非法 ID 直接丢弃。
- 拒绝非 `https://` 数据源；推文文本统一截断与 HTML 转义，避免注入邮件。
- 已禁用人工维护（`antigravityreset.net` 心跳停在 12-09）和内容站（`limitdigest.com`）源，减少不可信面。

## 本地运行

```bash
cd reset-monitor
pip install -r requirements.txt
python -m monitor.main --dry-run   # 只抓取分类并打印，不发信、不保存状态
python -m unittest discover -s tests -v
```

本机网络若无法直连 X，X 源会失败并自动回退到追踪站源（日志会打印 `[source] ... failed`）。

## GitHub 运行

- 位于 `gemini-deal-monitor` 仓库的 `reset-monitor/` 目录，由 `.github/workflows/reset-monitor.yml` 调度；
- 复用仓库已有的 Secrets（`SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASS` / `MAIL_TO` / `MAIL_FROM`），无需另配；
- 仓库需保持 **Public**：15 分钟轮询约 96 次/天，私有仓库 2000 分钟/月免费额度仍会较快耗尽；
- state 缓存在 `reset-monitor/state`，缓存键前缀 `reset-monitor-state-`，与 Gemini 优惠监控互不影响；
- 手动验证：`Actions → Codex AGY Reset Monitor → Run workflow`，需要只抓取不发信时勾选 `dry_run`；
  默认（不勾选）是实跑：首次只建基线，不补发历史，之后有重置或预告才发信。

## 注意事项

- X 的 syndication 页面和 xcancel RSS 都是非官方公开通道，可能限流或改版；追踪站源作为兜底，
  但追踪站更新可能比 X 晚几分钟。
- GitHub schedule 本身可能有几分钟排队延迟，这是免费 Actions 的固有特性。
- 仓库 60 天无活动后 GitHub 会自动停用 schedule，手动 dispatch 或推送一次即可恢复。
- 公开仓库中代码与配置不含敏感信息；SMTP 凭据只存在加密 Secrets 中，日志不会输出密钥。

## 调优

- 增删信号源：`config/sources.json`（`enabled` 开关、`baseline_grace_seconds`、`state_limit`）
- 分类关键词：`monitor/classify.py` 中的确认/预告/否定正则
