# gemini-deal-monitor

监测 Google AI Pro（Gemini）优惠活动的定时监控脚本：多源 RSS 聚合 + 官方页面文案 diff，发现新信息通过邮件通知。运行在 GitHub Actions，无需本机常开。

## 监控范围

- **Google News RSS 查询组**：`"Google AI Pro" / "Gemini Advanced" / "Google One AI Premium"` × 优惠词，
  按美/英/印/德/法/中分地区检索，含 Pixel × Gemini 专项查询
- **官方源**：Google 官方博客 RSS
- **媒体/折扣站**：9to5Google、Android Authority、Slickdeals、HotUKDeals、Doctor of Credit、DansDeals
- **页面监控**（Playwright 渲染后正文 diff）：`gemini.google/students`（学生优惠资格文案）、
  `one.google.com/about/plans`（AI Pro 价格）

## 工作原理

1. 每次运行拉取全部 feed，按「产品词 + 优惠词」组合过滤，并按 `published` 只保留最近 30 天、
   未见过（seen）的条目；
2. 候选按发布时间倒序，先按链接/标题精确去重，再按「实体 + 事件类型」聚类
   （多家媒体报道同一活动只保留 1 条，例如 6 条 Jio 新闻合并为 2 条），每封最多 30 条；
3. Playwright 抓取页面正文，规范化后与上次快照 diff；变化行含价格/优惠关键词或 ≥3 行结构性变化才告警，
   否则静默更新基线；
4. 邮件发送成功后才保存 state（失败则下次重试，幂等不丢报）；
5. state 由 Actions cache 在运行间持久化（`state/state.json`，不入库）；首次运行 feed 每源附 ≤5 条
   启动快照，页面只建基线不发信。

## 本地运行

```bash
pip install -r requirements.txt
playwright install chromium
python -m monitor.main --dry-run      # 只抓取并打印邮件内容，不发送、不保存状态
python -m monitor.main --skip-pages   # 跳过 Playwright 页面监控
python -m unittest discover -s tests -v
```

需要能访问 Google / Slickdeals / 9to5Google 等的网络（本机需开代理/VPN；Actions 联网无障碍）。

## GitHub 部署

1. 创建仓库并推送（建议私有）；
2. 在 `Settings → Secrets and variables → Actions` 添加：

| Secret | 说明 | 示例 |
|---|---|---|
| `SMTP_HOST` | SMTP 服务器 | `smtp.qq.com` / `smtp.163.com` / `smtp.gmail.com` |
| `SMTP_PORT` | 端口：465=SSL，587=STARTTLS | `465` |
| `SMTP_USER` | 发件账号 | `you@qq.com` |
| `SMTP_PASS` | 授权码/应用专用密码（不是登录密码） | — |
| `MAIL_TO` | 收件人，逗号分隔 | `you@qq.com` |
| `MAIL_FROM` | 可选，默认等于 `SMTP_USER` | — |

3. `Actions → Gemini Deal Monitor → Run workflow`，首次带 `dry_run=true` 检查抓取结果，去掉后实跑收信。

> 注意：私有仓库每月 2000 Actions 分钟免费额度，本 workflow 每天运行一次（UTC 01:17，北京时间 09:17），
> 约消耗 45 分钟/月；GitHub 会在仓库 60 天无活动后自动停用 schedule，手动 dispatch 或推送一次即可恢复。

## 调优

- 增删源：`config/sources.json`（`window_days` 控制时间窗，默认 30 天）
- 关键词：`config/keywords.json`（`product_terms` / `offer_terms` 需同时命中）
- 聚类去重：`config/clustering.json`（实体词、事件词、相似度阈值）
- 页面与等待时间：`config/pages.json`