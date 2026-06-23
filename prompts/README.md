# 永劫无间 · YouTube 舆情周报自动化 — Agent 提示词套件

> 版本 v0.1 ｜ 状态:初稿(待项目组 review)
> 作用:把"YouTube 视频 + 评论 → 可决策舆情洞察"的链路拆成 4 个职责单一的 Agent。
> **与 Discord 版(`~/naraka-sentiment-weekly/prompts/`)独立**,仅在分类体系口径与周报基础结构上对齐。

---

## 一、默认假设(可改,改这里即可全局生效)

| 项 | 默认值 | 影响 |
|---|---|---|
| 大模型 | Claude(理解层用 Sonnet 4.6 走量,生成/研判层用 Opus 4.8) | 提示词用 XML 标签 + JSON 输出风格;换模型主要调输出格式约束 |
| 输入语种 | 英语为主,兼容西/葡/俄/东南亚多语字幕与评论,模型原生理解、不预翻译 | 各 Agent 内置多语言处理规则 |
| 周报输出语言 | **中文**(受众=国内运营/策划/管理层) | 玩家原声保留"原文 + 中文翻译" |
| 人在回路 | Agent 输出供人工审核,非全自动发布 | 各 Agent 强制输出 `confidence` 与 `needs_review` |
| 时间口径 | 自然周(周一 00:00 ~ 周日 23:59,UTC,可配置) | 影响环比与趋势;视频时间窗与评论时间窗分别统计 |
| 视频内容 | **视频当黑盒**:仅看标题/描述/标签/字幕/评论;不做画面解析 | 例外:无字幕视频工程侧 Whisper 转写 |

---

## 二、数据流与 Agent 分工

```
采集层(YouTube Data API v3)
   │  视频元数据 + 字幕 + 评论 + 频道信息
   ▼
清洗层(去 bot / 去广告 / 去刷量 / 楼中楼扁平化)  ← 工程实现,非本套提示词
   │
   ├─ 视频级数据 ──▶ [Agent#1-V 视频级打标] 每视频一行(主题/立场/相关)
   │
   └─ 评论级数据 ──▶ [Agent#1-C 评论级打标] 每评论一行(情感/分类/严重度)
                                  │
                                  ▼
                  embedding 粗聚类(视频级与评论级分别聚类,工程实现)
                                  │
                                  ▼
              [Agent#2 议题聚合] 跨视频 + 跨层(视频↔评论)归并为议题
                                  │
                                  ▼
              [Agent#3 周报生成] 议题集 + 上周数据 → YouTube 板块周报(Markdown)
                                  │
                                  ▼
              [Agent#4 危机预警] 双触发源(视频级 / 评论级 / KOL 表态)实时告警
```

---

## 三、四维度标签体系(权威定义,所有 Agent 共用)

> **与 Discord 版同源,便于跨平台合并周报**。一条视频/评论可命中多个标签(多标签),`primary_category` 取最主要的一个。

### 1. `gameplay_version` 版本/玩法反馈
- `balance` 平衡性(英雄/武器/魂玉强度、改动反馈)
- `new_content` 新内容(新英雄/武器/模式/赛季)
- `mechanics` 玩法机制(操作手感、匹配机制、地图、节奏)
- `progression` 经济养成(成长、解锁、肝度)

### 2. `bug_technical` Bug/技术问题
- `crash` 崩溃/闪退
- `network` 网络/延迟/掉线
- `cheating` 外挂/作弊
- `performance` 性能/优化/帧数
- `account` 账号/登录/数据丢失

### 3. `community_event` 社区情绪/热点
- `controversy` 突发争议/集体不满
- `monetization` 付费/商业化(皮肤定价、battle pass、抽卡概率)
- `event_esports` 活动/赛事/联动反响
- `influencer` KOL/主播相关
- `official_comm` 官方沟通/公告反馈

### 4. `competitor_churn` 竞品与流失
- `competitor_compare` 竞品对比(对比其他 BR/动作游戏)
- `churn` 弃游/流失表态
- `return` 回流/重新游玩意愿

---

## 四、YouTube 平台专属字段(权威定义)

以下字段仅适用于 YouTube 版,**不与 Discord 版共用**。视频级标注独有这些字段,评论级标注不强制使用。

### 4.1 `video_stance` 视频立场(枚举)

视频**创作者**对永劫无间这一主题的整体态度,不看评论区。

| 取值 | 含义 | 示例 |
|---|---|---|
| `promotional` | 推广/安利 | "新赛季必玩!这五个英雄最强" |
| `neutral` | 中立陈述/教学/资讯 | "S5 赛季更新日志解读" |
| `tutorial` | 教学/攻略 | "Tarka Ji 上分攻略" |
| `critical` | 批评/吐槽 | "官方这是在搞笑吗?$30 皮肤谁买" |
| `entertainment` | 纯娱乐/搞笑/Meme | "永劫无间搞笑集锦 #47" |

**判定规则**:
- 仅看视频创作者自身表达(标题 + 描述 + 字幕创作者口播),不看评论
- `tutorial` 与 `neutral` 的区别:neutral 是事实陈述无明确指导,tutorial 有明确"教你做 X"
- 营销/合作内容默认 `promotional`,即使口吻中立

### 4.2 `kol_position` KOL 立场(枚举,可空)

仅当 `channel_type = "kol"` 时填写;`official` / `ugc` 填 `null`。

| 取值 | 含义 |
|---|---|
| `supportive` | 明确支持/表扬官方或游戏 |
| `neutral` | 中立观察 |
| `critical` | 明确批评/质疑 |
| `null` | 不适用(非 KOL) |

**判定规则**:
- 基于 KOL 在该视频中的整体立场,而非单条评论
- 与 `video_stance` 不同:`video_stance` 是"内容形式",`kol_position` 是"立场方向"
- 同一 KOL 在不同视频可取不同 `kol_position`,要分别评估

### 4.3 `video_topic` 视频主题(短字符串)

一句话概括视频主题,如 `"Tarka Ji 新皮肤发布会"`、`"S5 排位匹配机制吐槽"`、`"Tianhai 上分攻略"`。

- 不超过 30 个汉字或 60 个英文字符
- 不含标点符号
- 含具体英雄/武器/赛季名时优先

### 4.4 `channel_type` 频道类型(枚举,工程侧根据名单注入)

| 取值 | 含义 | 来源 |
|---|---|---|
| `official` | 永劫无间官方频道 | `configs/official_channels.json` |
| `kol` | 头部合作 KOL/主播 | `configs/kol_channels.json` |
| `ugc` | 普通用户上传 | 名单外全部 |

---

## 五、串联与使用说明

1. **Agent#1-V** 视频级打标:批量跑(建议 10~20 条/批,字幕长易超 token 上限),输出逐视频 JSON,写入数据库。
2. **Agent#1-C** 评论级打标:批量跑(建议 30~50 条/批,评论通常较短),输出逐评论 JSON,写入数据库。**每条评论必须带回 `video_id` 字段**,供 Agent#2 跨层关联。
3. 工程侧对视频级与评论级分别做 embedding 聚类,把候选簇喂给 **Agent#2**;Agent#2 也可传入"已有议题标题列表"做跨周去重。
4. **Agent#3** 在周末拉取本周全部议题 + 上周快照,一键成稿,人工 review 后发布。后端再与 Discord 周报合并。
5. **Agent#4** 与 #1 并行,按时间窗口(如每 15~30 分钟)扫描视频/评论增量,独立告警。**视频级与评论级分别触发,可能同一事件双触发,需去重**。

每个文件结构统一:`角色定位 → 输入格式 → 任务与规则 → 输出 Schema → Few-shot 示例 → 调参建议`。提示词中 `{{双花括号}}` 为工程需注入的变量。

---

## 六、评估与调参建议(把"提升准确性"做实)

### 6.1 评估集分层

YouTube 版评估集需覆盖:
- **视频级**(约 50~80 条):覆盖 5 种 `video_stance` × 4 大分类,含纯娱乐/教学/争议视频
- **评论级**(约 100~150 条):覆盖 4 大分类 × 多语言 × 反讽 × 短评/长评
- **跨层关联**(约 20~30 组):同一视频下评论与视频立场的吻合/背离(典型:视频批判但评论区支持)

### 6.2 关键指标

| Agent | 关键指标 |
|---|---|
| Agent#1-V | 视频 `is_relevant` 准确率、`video_stance` 准确率、`primary_category` 准确率 |
| Agent#1-C | 评论分类 P/R/F1、情感准确率、严重度准确率 |
| Agent#2 | 议题去重"误并率/漏并率"、跨层证据完整性 |
| Agent#4 | 危机召回率(优先)与误报率;视频级触发召回尤其重要(争议视频本身就是舆情) |

### 6.3 置信度阈值

- `confidence < 0.6` 一律 `needs_review=true`,先保准确再谈自动化比例
- `severity = "high"` 一律 `needs_review=true`,人工必须看
- 反讽难辨时(`is_sarcasm=true`)即使 confidence 高也置 `needs_review=true`

### 6.4 回流校准

- 人工 review 时记录"模型判错"的样本,定期作为新 few-shot 补进提示词
- 每赛季新英雄/武器上线,更新 `<背景知识>` 实体清单
- 每发现一个新的高频 KOL,补充进 `configs/kol_channels.json`(不影响提示词)

---

## 七、文件清单

- `01-content-understanding.md` — Agent#1 内容理解(视频级 + 评论级双模式)
- `02-topic-aggregation.md` — Agent#2 议题聚合(跨视频 + 跨层)
- `03-weekly-report.md` — Agent#3 周报生成(YouTube 专属板块)
- `04-crisis-detection.md` — Agent#4 危机预警(双触发源)