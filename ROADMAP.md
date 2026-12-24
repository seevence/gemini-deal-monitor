# ROADMAP — gemini-deal-monitor

## 目标

监测 Google AI Pro（Gemini）相关优惠活动——官方降价/免费期、学生优惠资格、运营商合作（如 Jio 类）、美欧折扣站情报——发现新信息或官方页面文案变化时，通过邮件告知。

## 边界

- **做**：RSS/Atom 多源聚合（Google News 查询组 + 官方博客 + Reddit + 折扣站）、关键页面文本 diff
  （学生页、Google One 价格页）、邮件通知、GitHub Actions 定时。
- **不做**：自动抢购/注册、绕过地区限制的代理抓取、资格探测（SheerID 流程），不访问需要登录的页面。

## 阶段与验收

| 阶段 | 内容 | 验收标准 | 依赖 | 状态 |
|---|---|---|---|---|
| S0 | 项目骨架：ROADMAP / README / .gitignore / requirements / git init | 目录结构就绪，`git status` 干净 | - | 完成 |
| S1 | config 三件套 + 关键词过滤 + 状态存储 + 页面 diff 判定 | `python -m unittest discover -s tests` 全绿（离线可跑） | S0 | 完成（39 测试全绿） |
| S2 | RSS 抓取模块（多源、容错、摘要清洗） | 单测 + 本地实测各源 HTTP 状态与解析条数（需 VPN） | S1 | 完成（本地验证 3 源成功、1 源 403 容错） |
| S3 | 页面监控模块（Playwright + 文本快照） | 本地实测 `gemini.google/students` 能抓到正文并生成基线 | S1 | 完成（Actions 实跑 2/2 页面建基线） |
| S4 | 邮件通知 + main 编排 + dry-run | `python -m monitor.main --dry-run` 打印邮件；实发成功 | S2, S3 | 编排与 dry-run 完成，实发待 S7 |
| S5 | CI + 定时 monitor workflow（Actions cache 持久化 state） | YAML 解析通过；PR 上 CI 绿 | S1-S4 | 完成（PR #1 CI 绿，10s） |
| S6 | 本地验收：全量单测 + 网络实测 + 独立 review | 单测全绿；至少 8 个源抓取成功；review 无阻断项 | S2-S5 | 完成（39 测试；Actions 14/16 源、2/2 页面） |
| S7 | 建仓 → PR → CI → 合并 → 配 secrets → 实跑 | PR 合并；Actions run 成功；收到真实邮件 | S6 + 用户确认 | 完成（run 48531816284 发信成功，用户已收信） |
| S8 | 邮件质量：30 天窗口、去重聚类、每日全量、活动期标注、评测排除 | 单测全绿；Actions 实跑邮件可读 | S7 | 完成（70 测试；每日全量 4 条；Pixel 查询就绪待活动） |

## 关键决策（第一性原理）

1. **RSS/新闻聚合优先于页面抓取**：结构化、无 JS 依赖、带稳定 id 易去重；Google News RSS 搜索可按地区覆盖多语种媒体，是整个方案里覆盖面最大、成本最低的一层。
2. **页面 diff 只做三个高价值页面**：`gemini.google/students`（学生资格文案/国家列表）、
   `one.google.com/about/plans`（AI Pro 价格）与 Google Store 美区手机 Offers 页（仅当变化含
   Gemini/AI Pro 关键词时告警，过滤手机折扣价格噪音）。其余页面 JS 重、A/B 多，收益低。
3. **页面告警阈值**：变化行含价格符号（$ ₹ € £ ¥）或产品/优惠关键词，或结构性变化 ≥3 行才发信；否则静默更新基线，避免 A/B 噪声轰炸。
4. **状态用 Actions cache 而非提交回仓库**：避免污染 git 历史、避免 workflow 推送权限问题；代价是 cache 若过期丢失会重新建基线（最多漏报一次变化，可接受）。
5. **私有仓库 + 每天一次**：用户偏好每天一封；实测单次约 1.5 分钟，每天一次约 45 分钟/月，远低于
   2000 分钟额度。需要即时抓取时可手动 dispatch。
6. **邮件而非 Telegram**：无外部 Bot 依赖，Actions 境外网络直连 SMTP 无障碍；用户侧零安装。
7. **每日全量而非仅新增**：每封邮件包含窗口内全部有效活动，逐条标注「新增」或「已持续 N 天」，
   并尽量提取活动期；首次运行同样输出全量摘要。

## 风险与未覆盖

- **源风控**：Slickdeals / HotUKDeals 对数据中心 IP 可能 403/429。应对：每源独立容错；
  Reddit 因持续 403 已移除，社区情报由 Google News 与媒体 RSS 覆盖。
- **区域化内容**：学生资格与价格按 IP 地区不同。本方案从境外（Actions）抓全球版本，但无法判定"你所在地区的具体资格"，需人工点链接确认。
- **页面 A/B 与 Cookie 弹层**：可能造成无关 diff；阈值规则可减少误报，仍可能偶发。
- **GitHub schedule 60 天无活动自动禁用**：需偶尔手动 dispatch 或推送一次保活。
- **每天一次粒度**：对"限时数小时"的秒杀型活动可能滞后；Jio/学生类长期活动不受影响，
  需要时可手动触发 workflow。
- **邮件发送失败**：fail 的 run 不保存 state，下次重试同批条目（幂等，不会丢报）。

## 进度记录

（每阶段 review 通过后在此追加：状态、验收命令与输出、commit hash、偏差说明。历史结论保留不删除。）
- 2026-12-10：S0-S5 代码完成；`py -m unittest discover -s tests` 39 测试全绿；独立 review
  **PASS（0 阻断 / 16 minor）**。已修复高/中优先级 7 项：页面 `networkidle` 等待、SMTP 未配置改为
  exit 3、链接 scheme 白名单、Playwright cache key 带 requirements hash、README 首跑描述、
  编排层 10 个新测试、英文词边界匹配。未修项作为已知取舍：依赖精确 pin、lint/type 门禁、
  state 损坏后重建基线会补发启动快照。
- 2026-12-10：真实抓取验证——blog.google RSS 20 条解析正常；Slickdeals `"google ai pro"` /
  `"gemini advanced"` 两查询均 200，10 条结果全部为真实优惠（Verizon/Coursera/学生 1 年/Chromebook Plus）；
  HotUKDeals 返回 403（WAF），单源容错生效；关键词规则重构消除跑鞋/Pixel/CarPlay 误报。
- 2026-12-10：Google News（多地区）、Reddit、Playwright 页面抓取在本机直连不可达（需 VPN），
  留待 Actions 实跑验证（S7）。
- 2026-12-10：PR #1 合并（main `92b80da`，CI test 10s 通过）。Actions dry-run
  run 48526951181 成功（1m28s）：feeds_ok=14/16（Reddit 两源被风控，其余全部成功）、
  pages_ok=2/2（学生页 131 行 / 价格页 67 行基线）、启动快照 41 条；HotUKDeals 在
  Actions IP 上抓取成功。快照内容抽查均为真实情报（Jio 停发、学生 1 年免费、Verizon 6 个月等）。
- 2026-12-10：S7 进行中——待仓库 Secrets（QQ 邮箱 SMTP）配置后 `dry_run=false` 实跑并确认收信。
- 已知偏差：Reddit 2 源在 Actions 403（已于 S8 移除）；
  HotUKDeals 本地 403、Actions 正常。
- 2026-12-10：S7 实跑成功（run 48531816284，1m15s，14/16 源、2/2 页面、41 条），用户已收到邮件。
  用户反馈：部分信息过期、来源重复混乱、排版混乱。
- 2026-12-10：S8 修复——feed 条目按 `published` 过滤 30 天窗口（配置 `window_days`）；
  跨源按链接/标题去重；按发布时间倒序；邮件平铺展示「时间 · 媒体 · 标题」，每封上限 30 条；
  主题改为「近 30 天 N 条优惠情报」。51 测试全绿。本地冒烟：Slickdeals 25 条中仅 1 条
  在 30 天内，过期帖被正确过滤。待 Actions 实跑验证新排版。- 2026-12-10：S8 增强（用户第二轮反馈）——新增「实体 + 事件」聚类（`config/clustering.json`），
  同一事件多家媒体改写标题合并为 1 条（实测 6 条 Jio 新闻 → 停发 1 条 + 新套餐 1 条）；
  移除持续 403 的 Reddit 2 源，新增 Pixel × Gemini 查询（美/印）与 9to5Google、Android Authority，
  共 18 源；调度改为每天一次（UTC 01:17 = 北京 09:17）。58 测试全绿。
- 2026-12-10：S8 第三轮修正（用户反馈）——改为「每日全量」推送现有活动并标注「新增/已持续 N 天」
  与活动期（正则从文本提取，实测 `6 months` / `through finals 2026`）；新增评测/对比类排除词，
  过滤「值不值得买/对比 Ultra」类文章；Pixel 不再参与实体聚类（此前被过度合并导致看不到），
  恢复 Pixel 专项查询覆盖；移除 relevant=0 的 9to5Google、Android Authority。69 测试全绿。
- 2026-12-10：Pixel 覆盖修正——两组 Pixel 查询收紧为优惠短语（`Gemini Advanced / Google AI Pro /
  AI Premium` + `free/bundle/gift/comes with`），关键词增加 bundle/comes with/gift/赠送 语义；
  样本 4/4 命中（含中文「购买 Pixel 10 赠送一年 Google AI Pro」）。待 Actions dry-run 验证。70 测试全绿。
- 2026-12-10：Pixel 覆盖验证（Actions dry-run run 48539876678）：16/16 源成功；两组 Pixel 查询
  各抓 58 条，但 30 天窗口内 relevant=0，说明当前没有 Pixel 购机赠 Gemini/AI Pro 的新闻
  （非过滤错误；规则对 4 个典型标题全部命中）。查询与 bundle 语义已就绪，活动出现即捕获。
- 2026-12-10：新增 Google Store 美区手机 Offers 页监控（Playwright），配置 `interest_terms`
  使页面仅在变化含 Gemini/AI Pro/AI Premium/Google One 时告警，避免手机折扣价格噪音；
  页面 diff 支持按页配置关注词。72 测试全绿。Actions 实跑验证 3/3 页面基线
  （Offers 页 144 行，run 48542309942）。
- 2026-12-20：漏报修复——真实 feed 审计发现德语/法语源因优惠词只有英/中文近 30 天 0 条通过
  （漏掉 50% 黑五折扣、Chromebook Plus 送 12 个月等）；补齐德语/法语/西语/日语/繁体中文优惠词、
  英文 `bonus`/`steal`/`half price` 等表达、Google News 查询词，并新增西班牙/日本两地区源（共 18 源）。
  `lohnt`/`comparatif` 加入排除词避免“值不值得”类文章混入。本地 dry-run 18/18 源，邮件条目 9→16，
  新增均为真实优惠。74 测试全绿。
- 2026-12-24：质量修正——邮件仍出现重复与科普类内容：① 黑五退款新闻被中英文 3 家媒体重复推送、
  德国 5 折被 2 家重复推送；② Digital Boom 价格科普、Change.org 请愿、Fello AI/GamsGo 等 SEO 站混入。
  聚类新增跨语言别名（谷歌→google）、实体 `google`/`student`、事件 `revoked`/`half_price`/`black_friday`；
  过滤新增科普/指南/免费版类中英德法西日排除词，并增加 `blocked_media` 媒体黑名单
  （Fello AI/GamsGo/Digital Boom/Change.org/Pasquale Pillitteri）。80 测试全绿。
- 2026-12-24：采集策略修正（用户反馈）—— 移除按信源的 `blocked_media` 黑名单（会误伤科普站里
  “怎么开通/领取会员”这类有用教程），改为纯内容层过滤：保留 how-to/开通/领取/省钱类指南，
  仅按内容排除纯科普、对比评测、价格总览、请愿与免费版讨论；聚类去重保持跨语言 + 实体事件方案。
  80 测试全绿。
- 2026-12-24：规则分层优化——关键词过滤拆为三层：硬排除（评测/对比/请愿/免费版）→ 科普说明类
  （`explainer_terms`）→ 可操作信号（`activation_terms`，命中时覆盖科普排除，保留开通/领取/省钱教程）；
  聚类相似度计算忽略 `google/gemini/ai/pro` 等品牌词，避免不同事件仅因品牌词相同被误合并。
  81 测试全绿。
- 2026-12-24：合并 Codex / AGY 额度重置监测为 `reset-monitor/` 子项目，新增独立 workflow
  `.github/workflows/reset-monitor.yml`（每 5 分钟，复用现有 SMTP Secrets 与独立 state 缓存），
  仓库改为 Public 以免费使用 Actions 分钟数；CI 同时运行两套测试。
- 2026-12-24：稳定性排查与修复——Gemini workflow 保存 state 增加 `success()` 条件，避免失败运行覆盖缓存；
  reset-monitor 补齐 `reset_completed` 追踪类型兜底、state 仅在首次基线或有新事件时写入缓存
  （减少每 5 分钟缓存写入）；Gemini 新代码 Actions dry-run 验证 18/18 源、3/3 页面、6 条邮件正常。
- 2026-12-24：触发链路改为 Cloudflare Worker Cron 每 15 分钟调用 `workflow_dispatch`（原生 schedule
  排队延迟数小时不可用），workflow 自带 schedule 降为每小时兜底；修复 `dry_run` 默认 `true` 导致
  云端触发全部空跑的缺陷（不发信、不存 state），改为默认 `false` 且 Worker 显式传参。