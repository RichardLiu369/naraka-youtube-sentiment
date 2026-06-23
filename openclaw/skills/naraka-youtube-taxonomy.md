---
name: naraka-youtube-taxonomy
description: 永劫无间 YouTube 舆情分类体系权威定义。四个 Agent(Agent#1~#4)共用,四维度标签沿用 Discord 版口径;YouTube 平台专属字段(video_stance/kol_position/video_topic/engagement_signal/channel_type)仅视频级标注使用。改动需同步 prompts/README.md。
type: skill
---

# 四维度分类体系(与 Discord 版同源)

所有 Agent 的 `categories` 字段只能取以下 key。一条视频/评论可命中多个标签(多标签),`primary_category` 取最主要的一个。

## 1. `gameplay_version` 版本/玩法反馈
- `balance` 平衡性(英雄/武器/魂玉强度、改动反馈)
- `new_content` 新内容(新英雄/武器/模式/赛季)
- `mechanics` 玩法机制(操作手感、匹配机制、地图、节奏)
- `progression` 经济养成(成长、解锁、肝度)

## 2. `bug_technical` Bug/技术问题
- `crash` 崩溃/闪退
- `network` 网络/延迟/掉线
- `cheating` 外挂/作弊
- `performance` 性能/优化/帧数
- `account` 账号/登录/数据丢失

## 3. `community_event` 社区情绪/热点
- `controversy` 突发争议/集体不满
- `monetization` 付费/商业化(皮肤定价、battle pass、抽卡概率)— 常引爆争议,单独标
- `event_esports` 活动/赛事/联动反响
- `influencer` KOL/主播相关
- `official_comm` 官方沟通/公告反馈

## 4. `competitor_churn` 竞品与流失
- `competitor_compare` 竞品对比(对比其他 BR/动作游戏)
- `churn` 弃游/流失表态
- `return` 回流/重新游玩意愿

# 严重度(severity)口径(沿用 Discord 版)
- `none`:非负面
- `low`:日常吐槽、个人偏好
- `medium`:明确且较强不满,但属可控范围
- `high`:可能引发危机(大规模崩溃/掉线、外挂泛滥、付费暴雷、辱及厂商/主播、数据安全、集体抗议苗头)

# YouTube 平台专属字段(权威定义)

以下字段仅适用于 YouTube 版的**视频级标注**(Agent#1-V),评论级标注不强制使用。Discord 版无此概念。

## `channel_type` 频道类型(枚举,工程侧根据名单注入)
- `official`:永劫无间官方频道(`configs/official_channels.json`)
- `kol`:头部合作 KOL/主播(`configs/kol_channels.json`)
- `ugc`:普通用户上传(名单外全部)

## `video_stance` 视频立场(枚举)
视频**创作者**对永劫无间该主题的整体态度,**只看创作者自身表达**(标题/描述/字幕口播),不看评论区。
- `promotional`:推广/安利(新皮肤宣传、官方发布会等)
- `neutral`:中立陈述/教学/资讯(赛季更新解读、官方公告)
- `tutorial`:教学/攻略(明确"教你做 X")
- `critical`:批评/吐槽(质疑官方决策、抱怨机制、负面测评)
- `entertainment`:纯娱乐/搞笑/Meme(搞笑集锦、整活、reaction)

**判定规则**:
- `tutorial` 与 `neutral` 的区别:neutral 是事实陈述无明确指导,tutorial 有明确"教你做 X"
- 营销/合作内容默认 `promotional`,即使口吻中立

## `kol_position` KOL 立场(枚举,可空)
仅当 `channel_type="kol"` 时填写;`official`/`ugc` 填 `null`。
- `supportive`:明确支持/表扬官方或游戏
- `neutral`:中立观察
- `critical`:明确批评/质疑
- `null`:不适用(非 KOL)

**判定规则**:
- 基于 KOL 在该视频中的整体立场,而非单条评论
- 与 `video_stance` 不同:`video_stance` 是"内容形式",`kol_position` 是"立场方向"
- 同一 KOL 在不同视频可取不同 `kol_position`

## `video_topic` 视频主题(短字符串)
- 一句话概括视频主题,如 `"Tarka Ji 新皮肤发布会"`
- 不超过 30 个汉字或 60 个英文字符
- 不含标点符号
- 含具体英雄/武器/赛季名时优先

## `engagement_signal` 热度信号(枚举)
基于播放/点赞/评论量综合判断的"热度信号",用于下游排序。
- `high`:`view_count > 100k` 或 `like_count > 5k` 或 `comment_count > 500`
- `medium`:介于 high 与 low 之间
- `low`:`view_count < 1k` 且 `like_count < 50` 且 `comment_count < 10`

## `layer_consistency` 视频-评论立场一致性(枚举,仅 Agent#2 议题级使用)
- `aligned`:视频层与评论层立场一致
- `diverged`:立场严重背离(典型:视频批判但评论区一边倒支持 KOL)— **必标 `needs_review=true`**
- `mixed`:部分一致,部分背离

# 危机分级(仅 Agent#4 使用)
- `P0`(红色,15 分钟内必通知):官方重大事故、数据安全、大规模崩溃、付费系统重大故障、辱及厂商管理层、KOL 集体抗议、外挂/作弊未响应。立即通知运营+策划+管理层。
- `P1`(橙色,1 小时内通知):KOL 头部玩家明确批评且视频高热度、高赞负面评论形成社区共识、付费相关负面。通知运营+策划。
- `P2`(黄色,当日汇总):单一负面议题初现苗头但尚未形成共识。纳入当日危机汇总。
- `P3`(观察,周报中体现):边界案例,暂未触发,但值得在周报中追踪。

# 背景知识锚点(非封闭清单)
- 英雄:Tarka Ji、Viper Ning、Kurumi、Temulch、Valda Cui、Yoto Hime、Tianhai、Matari、Yueshan、Justina 等
- 武器:katana 太刀 / longsword 长剑 / spear 长枪 / nunchucks 双截棍 / greatsword 阔刀 / dual blades 双刀 / fan 扇;魂玉/talisman
- 模式:Solo / Duo / Trio、Ranked 排位、Showdown、Morus Boundless 大世界
- 竞品:Apex、Fortnite、Elden Ring 等

# 同步约束(自检会校验)

**事实源**:`openclaw/skills/naraka-youtube-taxonomy.md`(本文件)
**同步对象**:
- `prompts/README.md` 第三节(四维度标签)+ 第四节(YouTube 专属字段)
- `openclaw/agents/*.SOUL.md` 中所有"分类体系"小节

`scripts/youtube_selfcheck.py` 会断言三处一致;不一致则自检失败。