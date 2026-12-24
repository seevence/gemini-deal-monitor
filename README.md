# gemini-deal-monitor

监测 Google AI Pro（Gemini）优惠活动的定时监控脚本：多源 RSS 聚合 + 官方页面文案 diff，发现新信息通过邮件通知。运行在 GitHub Actions，无需本机常开。

本仓库包含两个独立监测任务，各自使用独立 workflow、独立 state 缓存和独立邮件：

| 任务 | 目录 | Workflow | 频率 | 说明 |
|---|---|---|---|---|
| Gemini 优惠监控 | 根目录 | `Gemini Deal Monitor` | 每日 UTC 01:17 | 优惠活动日报 |
| Codex / AGY 额度重置提醒 | `reset-monitor/` | `Codex AGY Reset Monitor` | 每 15 分钟（云端触发）+ 每小时兜底 | 重置/预告即时邮件，详见 [reset-monitor/README.md](reset-monitor/README.md) |

## 监控范围

- **Google News RSS 查询组**：`"Google AI Pro" / "Gemini Advanced" / "Google One AI Premium"` × 优惠词，
  按美/英/印/德/法/中/西/日分地区检索，含 Pixel 购机赠 Gemini/AI Pro 专项查询
- **官方源**：Google 官方博客 RSS
- **媒体/折扣站**：Slickdeals、HotUKDeals、Doctor of Credit、DansDeals
- **页面监控**（Playwright 渲染后正文 diff）：`gemini.google/students`（学生优惠资格文案）、
  `one.google.com/about/plans`（AI Pro 价格）、Google Store 美区手机 Offers 页（仅 Gemini/AI Pro 相关变化告警）

## 工作原理

1. 每次运行拉取全部 feed，按「产品词 + 优惠词」组合过滤，再做分层内容判定：
   评测/对比/请愿/免费版讨论直接排除；科普说明类排除，但命中开通/领取/省钱等可操作信号时保留；
   按 `published` 只保留最近 30 天；
2. 候选按发布时间倒序，先按链接/标题精确去重，再按「实体 + 事件类型」聚类
   （多家媒体报道同一活动只保留 1 条，支持「谷歌→google」等跨语言别名，例如 6 条 Jio 新闻合并为 2 条），
   每封最多 40 条；
3. 每日邮件是「当前有效活动全量摘要」，每条标注发布时间、媒体、活动期（文本可提取时）、
   新增或已持续天数；
4. Playwright 抓取页面正文，规范化后与上次快照 diff；变化行含价格/优惠关键词或 ≥3 行结构性变化才告警，
   否则静默更新基线；
5. 邮件发送成功后才保存 state（失败则下次重试，幂等不丢报）；state 由 Actions cache 在运行间持久化
   （`state/state.json`，不入库）。

## 本地运行

```bash
pip install -r requirements.txt
playwright install chromium
python -m monitor.main --dry-run      # 只抓取并打印邮件内容，不发送、不保存状态
python -m monitor.main --skip-pages   # 跳过 Playwright 页面监控
python -m unittest discover -s tests -v
```

需要能访问 Google / Slickdeals 等的网络（本机需开代理/VPN；Actions 联网无障碍）。

## GitHub 部署

1. 仓库需设为 **Public**：15 分钟一次的重置监测在私有仓库会较快耗尽 2000 分钟/月免费额度，公开仓库标准 runner 免费不限量；代码与配置不含敏感信息，SMTP 凭据仅存在 Secrets 中；
2. 在 `Settings → Secrets and variables → Actions` 添加（两个 workflow 共用）：

| Secret | 说明 | 示例 |
|---|---|---|
| `SMTP_HOST` | SMTP 服务器 | `smtp.qq.com` / `smtp.163.com` / `smtp.gmail.com` |
| `SMTP_PORT` | 端口：465=SSL，587=STARTTLS | `465` |
| `SMTP_USER` | 发件账号 | `you@qq.com` |
| `SMTP_PASS` | 授权码/应用专用密码（不是登录密码） | — |
| `MAIL_TO` | 收件人，逗号分隔 | `you@qq.com` |
| `MAIL_FROM` | 可选，默认等于 `SMTP_USER` | — |

3. `Actions → Gemini Deal Monitor → Run workflow`，首次带 `dry_run=true` 检查抓取结果，去掉后实跑收信。

> 注意：本 workflow 每天运行一次（UTC 01:17，北京时间 09:17），约消耗 45 分钟/月；重置监测由外部 Cloudflare Worker Cron 每 15 分钟调用 `workflow_dispatch` 触发，GitHub 原生 schedule 每小时兜底一次。GitHub 会在仓库 60 天无活动后自动停用 schedule，手动 dispatch 或推送一次即可恢复。

## 调优

- 增删源：`config/sources.json`（`window_days` 控制时间窗，默认 30 天）
- 关键词：`config/keywords.json`（`product_terms` / `offer_terms` 需同时命中；`exclude_terms` 硬排除评测/请愿/免费版，
  `explainer_terms` 科普说明类可被 `activation_terms` 开通教程信号覆盖）
- 聚类去重：`config/clustering.json`（实体词、事件词、跨语言别名、相似度阈值与忽略品牌词）
- 页面与等待时间：`config/pages.json`