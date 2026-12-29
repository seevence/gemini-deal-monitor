# ROADMAP — codex-agy-reset-monitor

## 目标

监测 Codex（@thsottiaux）与 Google Antigravity / AGY（@_mohansolo）的全球额度重置公告，
区分「实际重置确认」与「官方预告」，第一时间通过邮件通知。

## 边界

- **做**：X 公开时间线 + 第三方追踪站多源轮询、重置/预告分类、跨源去重、邮件通知、Cloudflare Worker Cron（每 15 分钟）触发 Actions + GitHub 原生 schedule 每小时兜底。
- **不做**：监测个人账号本地额度刷新时间、自动领取/使用额度、需要登录或付费 API 的抓取。

## 阶段与验收

| 阶段 | 内容 | 验收标准 | 状态 |
|---|---|---|---|
| S0 | 项目骨架：README / ROADMAP / config / monitor 包 | 目录结构就绪 | 完成 |
| S1 | 信号源抓取：X syndication、xcancel RSS、codexreset API、antigravityreset 页面 | 离线解析测试全绿；本地追踪站实抓成功 | 完成 |
| S2 | 分类与去重：确认/预告/否定判定、平台+推文 ID 去重、首次基线 | 单测覆盖历史真实推文，29 测试全绿 | 完成 |
| S3 | 邮件通知与编排：state、SMTP、失败重试、dry-run | 单测覆盖首次基线/新事件/发信失败/缺 SMTP | 完成 |
| S4 | 公开仓库 + Cloudflare Cron 每 15 分钟触发 + 每小时兜底 + Secrets | Actions 实跑成功；有新事件时收到邮件 | 完成 |

## 关键决策

1. **主源用 X 原推**：重置消息由负责人本人在 X 首发，追踪站和新闻都有分钟级延迟。
2. **追踪站兜底**：X 公开通道非官方且可能限流；codexreset-news API 与 antigravityreset 页面提供结构化事件，保证可用性。
3. **实际重置 + 官方预告都提醒**：预告能提前安排使用时间，邮件主题明确区分「已确认重置 / 官方预告」。
4. **公开仓库 + 每 15 分钟**：私有仓库 2000 分钟/月会较快耗尽（96 次/天），公开仓库分钟数不限量；
   高频触发由 Cloudflare Worker Cron 负责，GitHub 原生 schedule 只做每小时兜底（其排队延迟可达数小时）。
5. **首次静默基线 + 1 小时宽限**：避免部署时补发历史重置；若部署时刚发生重置仍会提醒。

## 进度记录

- 2026-12-24：S0-S3 完成。确认来源：Codex 负责人 @thsottiaux（12-19 预告 “Reset landing tomorrow by 4pm PST”
  与确认 “Back to 100%”），AGY 负责人 @_mohansolo（12-01、12-05 等 “Resetting Gemini quota for everyone”）。
  本地 dry-run：X 源被本机网络拦截，两个追踪源成功（120 条原始、22 条命中基线）；29 测试全绿。
- 2026-12-24：S4 进行中——已创建公开仓库并推送；Actions dry-run 验证：X syndication 首次成功（Tibo 121、
  Mohansolo 123、官方 25 条），但连续请求会 429；xcancel 返回 451 已默认关闭；补充 limitdigest 作为
  AGY 新鲜兜底（页面当天更新，列出 8 次重置）。本地 dry-run 3/6 源成功、22 条命中基线，30 测试全绿。
  下一步：配置 SMTP Secrets 并实跑验证收信。
- 2026-12-24：数据源时效与安全加固——确认 X 直连在 Actions 持续 429；改用两个实时 JSON API 作为主源
  （`codex-reset.com/api/feed` 09:03 UTC 刷新、`agyreset.com/api/status.json` 09:04 UTC 检查成功），
  `gemini-resets.com/api/v1/resets` 作 AGY 兜底；禁用人工/内容站源（antigravityreset、limitdigest）
  和 xcancel。所有追踪源链接改为白名单账号 + 纯数字推文 ID 重建 x.com 链接，拒绝非 HTTPS 源与非法 ID，
  防止被投毒/钓鱼链接。36 测试全绿。
- 2026-12-24：迁入 `gemini-deal-monitor` 仓库 `reset-monitor/` 子目录，新增独立 workflow
  `.github/workflows/reset-monitor.yml`，复用现有 SMTP Secrets，仓库公开以免费使用 5 分钟轮询；
  CI 增加 reset-monitor 编译与单测。独立仓库 workflow 停用。
- 2026-12-24：触发架构调整——GitHub 原生 schedule 实测排队延迟数小时，改为 Cloudflare Worker Cron
  每 15 分钟调用 `workflow_dispatch`（Worker 只持有仓库级 Actions 读写 PAT，无公网入口），
  workflow 自带 schedule 降为每小时兜底（`17 * * * *`）。
- 2026-12-24：修复空跑缺陷——`workflow_dispatch` 的 `dry_run` 默认值为 `true`，而 Worker 未传
  `inputs`，导致云端触发的每次运行都是 `--dry-run`（抓取分类但不发信、不存 state，日志出现
  `[matched]` 与 `dry run` 特征）。已将默认值改为 `false`，Worker 显式传 `dry_run=false`，
  并在运行日志打印 `monitor mode: live|--dry-run` 便于核对。
- 2026-12-26：用 171 条历史推文回放校准文本规则——补 `reset lands`（第三人称）、
  `reset every single day`（重复重置）、`landing within/in/over`、`should land`、
  `reset button pressed`、`reseting` 拼写、`have now been reset`、`reset its own limits`、
  `full reset`、`another reset`、`reset for all` 等写法。文本规则漏判从 6 条降到 3 条
  （剩余 3 条为追踪站自撰摘要，带 kind 兜底不影响），分类错判从 5 条降到 2 条
  （双事件推文，归类为已确认可接受），`kind=other` 闲聊零命中。
- 2026-12-29：邮件格式升级——每条告警显示作者当地（太平洋时间，自动 PST/PDT）、北京时间（带星期）
  与 UTC；卡片式排版、状态色条、生成说明；新增 `tzdata` 依赖与夏令时/缺失时间测试。
- 2026-12-29：补齐回复场景——确认流水线对 `is_reply` 无过滤，两个 Codex 源都包含回复推文；
  文本规则新增 `reset all propagated`、`completed the reset`、`ship a reset by…`、`reset by/before…`、
  `something was pressed` 等回复常见说法；新增「回复触发告警」回归测试，README 记录
  极短上下文回复（“Was stuck, got through”）只能靠追踪站标签兜底。
