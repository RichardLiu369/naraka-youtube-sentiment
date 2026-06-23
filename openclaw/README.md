# OpenClaw 复用说明 · YouTube 版

本目录把永劫无间 YouTube 舆情流水线的 4 个 Agent 打包成 **OpenClaw SOUL.md**,项目组任何负责人都能直接在自己的 OpenClaw 环境中加载、复用、重跑——**无需懂 Python、无需懂 YouTube API**。

> **与 Discord 版(`~/naraka-sentiment-weekly/openclaw/`)完全独立**,不共享代码、不共享目录、不共享 SOUL.md;仅在四维度分类体系口径、severity 标准、危机分级标准上保持一致(便于跨平台周报合并)。

---

## 目录结构

```
openclaw/
├── agents/
│   ├── 01-content-understanding.SOUL.md   # Agent#1 内容理解(视频级 + 评论级双模式)
│   ├── 02-topic-aggregation.SOUL.md       # Agent#2 议题聚合(跨视频 + 跨层)
│   ├── 03-weekly-report.SOUL.md           # Agent#3 周报生成(YouTube 专属板块)
│   └── 04-crisis-detection.SOUL.md        # Agent#4 危机预警(双触发源)
├── skills/
│   └── naraka-youtube-taxonomy.md         # 四维度分类 + YouTube 专属字段(权威定义)
└── manifest.json                          # 机器可读契约(18 个 tool + 4 个 agent)
```

每个 SOUL.md 自带 YAML frontmatter:`name` / `description` / `model` / `temperature` / `tools` / `skills`,正文按 OpenClaw 结构化格式(Core Identity / Default Behavior / Schema / Rules / Few-shot)组织,**已内嵌完整输出 schema 与示例**,加载即可用。

---

## 如何复用(给负责人)

### 步骤 1:加载 Agent

把以下文件放进你的 OpenClaw agents/skills 目录(或按你们 OpenClaw 部署的约定路径放置):

- `agents/*.SOUL.md` → OpenClaw `agents/` 目录
- `skills/naraka-youtube-taxonomy.md` → OpenClaw `skills/` 目录

### 步骤 2:绑定工具

SOUL.md 里声明的 18 个 `tools` **已全部声明**在 `manifest.json` 中,具体 Python 实现位于工程代码的 `src/naraka_youtube_sentiment/openclaw_bridge.py::OpenClawBridge` + `TOOL_REGISTRY`(待开发,见 §四)。OpenClaw 运行时按名调用即可,机器可读契约见 `manifest.json` 的 `tools` 段。

> ⚠️ **OpenClaw 契约说明**:由于未拿到 OpenClaw 官方文档,manifest 当前按"通用 OpenClaw 风格"声明;同事接入时若你们的 OpenClaw 加载格式不同(如 frontmatter 字段名差异),改 `manifest.json` 的 `tools[].binding` 即可,SOUL.md 无需改。

### 步骤 3:单独重跑某个环节

例如只想重跑本周周报:

1. 加载 `03-weekly-report` Agent
2. 它会自动调 `fetch_week_data(week_label)` 取本周议题 + 顶部视频 + KOL 动态
3. 调 `fetch_last_week_snapshot(week_label)` 取上周快照
4. 生成 Markdown 后调 `write_report(markdown, week_label)` 落盘

其它环节同理。

### 步骤 4:改阈值/标签

改 `skills/naraka-youtube-taxonomy.md` 与对应 SOUL.md 即可;**务必同步** `prompts/README.md` 第三节(四维度标签)+ 第四节(YouTube 专属字段)(详见 §五"单一事实源")。

---

## 可用性自检(交付前必跑)

```bash
python scripts/youtube_selfcheck.py
```

**无需任何 YouTube/Anthropic 凭证**,用 fake LLM 端到端验证:

- ✅ 4 个 SOUL.md 完整性(frontmatter 字段齐备)
- ✅ 分类体系三处同步(taxonomy skill == SOUL 内引 == prompts README)
- ✅ manifest.json 有效(agents/tools/skills 互引一致)
- ✅ SOUL.md 声明的 tools 全部在 manifest 注册(18/18)
- ✅ Agent#1 双模式 Schema 覆盖(视频级 + 评论级字段)
- ✅ Agent#2/3/4 Schema 与 Few-shot 完整性
- ✅ 占位符 `{{}}` 全部有定义、代码块围栏全部正确闭合
- ✅ 端到端 dry-run:每个 Agent 的"输入 → 渲染 → 输出 schema"用 fake 样本走一遍

**所有项 ✅ = OpenClaw 可用性已验证**。

---

## 工具(Tool)→ Python 函数 映射(待工程实现)

OpenClaw Agent 声明的 18 个 tool **已声明契约**于 `manifest.json`。工程实现位于 `src/naraka_youtube_sentiment/openclaw_bridge.py`(待开发),按 Discord 版的实现模式:`OpenClawBridge` 类 + `TOOL_REGISTRY` 字典。同事接入时:`from naraka_youtube_sentiment.openclaw_bridge import OpenClawBridge, call_tool`。

| # | SOUL tool 名 | OpenClawBridge 方法 | Agent |
|---|---|---|---|
| 1 | `fetch_pending_videos` | `fetch_pending_videos(batch_size=15)` | #1 |
| 2 | `fetch_pending_comments` | `fetch_pending_comments(batch_size=40, video_id=None)` | #1 |
| 3 | `save_video_labels` | `save_video_labels(labels)` | #1 |
| 4 | `save_comment_labels` | `save_comment_labels(labels)` | #1 |
| 5 | `mark_for_review` | `mark_for_review(record_type, record_id)` | #1 |
| 6 | `fetch_cluster` | `fetch_cluster(index)` | #2 |
| 7 | `fetch_existing_topics` | `fetch_existing_topics(weeks_back=4)` | #2 |
| 8 | `save_topic` | `save_topic(topic, week_label)` | #2 |
| 9 | `merge_into_existing` | `merge_into_existing(topic_id, source)` | #2 |
| 10 | `link_cross_platform` | `link_cross_platform(youtube_topic_id, discord_topic_id, link_type, note)` | #2 |
| 11 | `fetch_week_data` | `fetch_week_data(week_label)` | #3 |
| 12 | `fetch_last_week_snapshot` | `fetch_last_week_snapshot(week_label)` | #3 |
| 13 | `write_report` | `write_report(markdown, week_label)` | #3 |
| 14 | `fetch_window_signals` | `fetch_window_signals(window_end, window_minutes=30)` | #4 |
| 15 | `fetch_recent_alerts` | `fetch_recent_alerts(hours_back=24)` | #4 |
| 16 | `fetch_discord_alerts` | `fetch_discord_alerts(hours_back=24)` | #4 |
| 17 | `emit_alert` | `emit_alert(alert)` | #4 |
| 18 | `update_existing_alert` | `update_existing_alert(alert_id, new_evidence, note)` | #4 |

> **简易接法**:无需逐个调 tool,直接用 CLI(待开发:`naraka-youtube understand` / `aggregate` / `report` / `crisis`)即可驱动对应 Agent;OpenClaw 适合"交互式复用 / 单点重跑 / 给非工程同事用"。

---

## 单一事实源(Sync 注意,自检会校验)

为避免双份漂移,约定(`scripts/youtube_selfcheck.py` 会断言三处一致):

| 内容 | 事实源 |
|---|---|
| **四维度分类体系 + severity 标准** | `skills/naraka-youtube-taxonomy.md` |
| **YouTube 专属字段定义** | `skills/naraka-youtube-taxonomy.md` |
| **Python 流水线**的 System Prompt | `prompts/*.md` |
| **OpenClaw 复用**的 System Prompt | `agents/*.SOUL.md` |
| **机器可读契约** | `manifest.json` |

改分类体系/规则时,**四处都要改**;`python scripts/youtube_selfcheck.py` 会立刻发现遗漏。

---

## 模型与温度默认

| Agent | 模型 | 温度 | 理由 |
|---|---|---|---|
| #1 内容理解 | claude-sonnet-4-6 | 0.2 | 走量,稳定可复现 |
| #2 议题聚合 | claude-sonnet-4-6 | 0.3 | 允许少量创造性(议题命名润色) |
| #3 周报生成 | claude-opus-4-8 | 0.4 | 成稿质量优先 |
| #4 危机预警 | claude-opus-4-8 | 0.2 | 危机分级要稳定可复现 |

换模型改 frontmatter `model` 即可,无需改 SOUL.md 正文。

---

## 与 Discord 版(`~/naraka-sentiment-weekly/openclaw/`)的差异

### 共享(便于跨平台合并)

- 四维度分类体系(`gameplay_version` / `bug_technical` / `community_event` / `competitor_churn`)及子标签
- `severity` 取值含义(`none` / `low` / `medium` / `high`)
- 危机分级标准(`P0` / `P1` / `P2` / `P3`)
- 周报基础结构(议题 + 情感分布 + 代表原声 + 趋势)
- 人在回路 + `needs_review` 机制

### YouTube 独有

- **Agent#1 双模式**:同一 Agent 支持视频级 + 评论级,共用 System Prompt 文件但 schema 拆分
- **YouTube 专属字段**:`channel_type` / `video_stance` / `kol_position` / `video_topic` / `engagement_signal`
- **跨层证据**:`layer_consistency` 字段 + `cross_layer_evidence.{video_layer, comment_layer}` 双视角
- **Agent#4 双触发源**:`trigger_sources` 数组显式标注 `video` / `comments` / `kol_statement` / `official_statement`
- **跨平台关联**:`cross_platform_link` / `link_cross_platform` 工具,与 Discord 已知议题/告警联动

### 流水线差异

- **采集**:YouTube Data API v3(双层:权威源 + 发现层);Discord 用 discord.py(单层官方 Bot + 授权只读 Bot)
- **批大小**:视频级 15 条/批(字幕长)、评论级 40 条/批;Discord 消息级 30 条/批
- **运行频率**:Agent#4 每 30 分钟扫一次(YouTube 视频/评论量大);Discord 版 30 分钟

---

## OpenClaw 接入前同事必读

1. **先跑自检**:`python scripts/youtube_selfcheck.py` 必须全绿
2. **核对 manifest 契约**:如果你们的 OpenClaw 加载格式与本 manifest 假设不同(如 frontmatter 字段名、tool 注册机制),改 `manifest.json` 即可,**SOUL.md 无需改**
3. **提供凭证**:首次真实跑需要 `YOUTUBE_API_KEY`(GCP 项目 + Data API v3 启用)+ `ANTHROPIC_API_KEY` 到 `.env`
4. **建 KOL 名单**:`configs/kol_channels.json` 首批头部 KOL + 官方频道 ID 清单
5. **评估集**:人工标注 100~200 条 ground truth(覆盖视频级 + 评论级 + 反讽 + 多语言 + 跨层关联)

---

## 下一步

1. ✅ 当前阶段:Agent 提示词 + SOUL.md + manifest + taxonomy skill + selfcheck 脚本(本次交付)
2. ⏳ 待开发:Python 流水线 `src/naraka_youtube_sentiment/`(沿用 Discord 版模块拆分模式)
3. ⏳ 待提供:OpenClaw 版本/文档(用以微调 manifest 契约)
4. ⏳ 待评估:真实 LLM 跑分 + 人工标注评估集