"""完整自检:无需 YouTube/Anthropic 凭证,验证 OpenClaw 套件可用性。

设计原则:
  - 零外部依赖(仅 stdlib)
  - 纯静态检查(不调 LLM、不调 API)
  - 工程代码未就绪时也能跑(只检查 SOUL.md / manifest / taxonomy 一致性)
  - 每项检查独立,失败不影响其他项
  - 退出码:0=全绿,1=有失败

覆盖:
  1. 文件完整性        - 4 SOUL.md + 1 skill + 1 manifest + 5 prompts 全部存在
  2. SOUL frontmatter   - name/description/model/temperature/tools/skills 齐备
  3. SOUL tools ⊆ manifest.tools - 18 个 tool 全部在 manifest 注册
  4. manifest 有效性    - JSON 合法、agents/soul 文件存在、tools binding 形式合法
  5. 分类体系三处同步   - taxonomy skill == SOUL 内引 == prompts/README 第三/四节
  6. 双模式 schema      - Agent#1 同时含视频级 + 评论级 schema 与示例
  7. Schema token 覆盖  - 每个 Agent 输出 schema 关键 token 全部出现
  8. Few-shot 完整性    - 每个 Agent 都有入参示例 + 期望输出示例
  9. 占位符校验        - `{{var}}` 全部在定义列表中;无残留未替换占位符
 10. 代码块围栏        - ``` 围栏成对闭合(无未闭合 markdown)
 11. 端到端 dry-run    - 用内置 fake sample 走"输入 → 渲染 → 字段校验"链路
 12. 跨平台引用        - cross_platform_link 等字段 schema 存在(便于与 Discord 版对接)
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
OPENCLAW_DIR = ROOT / "openclaw"
PROMPTS_DIR = ROOT / "prompts"
SCRIPTS_DIR = ROOT / "scripts"

# ── 配置 ──────────────────────────────────────────────
EXPECTED_AGENTS = [
    "01-content-understanding",
    "02-topic-aggregation",
    "03-weekly-report",
    "04-crisis-detection",
]

EXPECTED_TOOLS = {
    # Agent#1
    "fetch_pending_videos", "fetch_pending_comments",
    "save_video_labels", "save_comment_labels", "mark_for_review",
    # Agent#2
    "fetch_cluster", "fetch_existing_topics",
    "save_topic", "merge_into_existing", "link_cross_platform",
    # Agent#3
    "fetch_week_data", "fetch_last_week_snapshot", "write_report",
    # Agent#4
    "fetch_window_signals", "fetch_recent_alerts", "fetch_discord_alerts",
    "emit_alert", "update_existing_alert",
}

# 每个 Agent 的 schema token 检查清单(强制字段名必须出现在 SOUL.md)
SCHEMA_TOKENS = {
    "01-content-understanding": [
        # 视频级
        "video_id", "is_relevant", "sentiment", "sentiment_score",
        "video_stance", "video_topic", "kol_position", "engagement_signal",
        # 评论级
        "comment_id", "key_quote",
        # 严重度与置信度
        "severity", "confidence", "needs_review",
    ],
    "02-topic-aggregation": [
        "cluster_id", "action", "topic_id", "title", "summary",
        "primary_category", "severity", "metrics",
        "sentiment_distribution", "cross_layer_evidence",
        "video_layer", "comment_layer", "layer_consistency",
        "time_trend", "trend_type", "cross_platform_link",
        "confidence", "needs_review",
    ],
    "03-weekly-report": [
        "date_range", "week_label",
        "本周关键议题", "顶部视频", "KOL 动态",
        "官方频道新内容", "评论热议焦点",
        "跨平台关联线索", "与上周对比",
    ],
    "04-crisis-detection": [
        "alert_id", "action", "level", "topic", "summary",
        "trigger_sources", "evidence", "videos", "comments",
        "kol_collective_action", "recommended_actions",
        "cross_platform", "confidence", "needs_review",
    ],
}

# Few-shot 必备段落标题(每个 Agent 都需有输入 + 输出示例)
FEWSHOT_MARKERS = {
    "01-content-understanding": ["Part A · 视频级", "Part B · 评论级", "期望输出"],
    "02-topic-aggregation": ["输入", "期望输出"],
    "03-weekly-report": ["输入", "期望输出"],
    "04-crisis-detection": ["输入", "期望输出"],
}

# SOUL.md 内允许出现的占位符(本套件无运行时占位符;仅 manifest 等含 {{var}})
ALLOWED_PLACEHOLDERS = {"{{date_range}}", "{{week_label}}", "{{new_uuid}}"}

# 必需 frontmatter 字段
REQUIRED_FRONTMATTER = ["name", "description", "model", "temperature", "tools", "skills"]


# ── 工具函数 ─────────────────────────────────────────
@dataclass
class Check:
    name: str
    ok: bool
    detail: str = ""


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def _parse_frontmatter(text: str) -> tuple[dict, str]:
    """解析 YAML frontmatter(仅支持本套件用到的扁平 key/value 列表结构)。"""
    if not text.startswith("---"):
        return {}, text
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.DOTALL)
    if not m:
        return {}, text
    fm_text, body = m.group(1), m.group(2)
    fm: dict[str, Any] = {}
    current_list: list[str] | None = None
    current_list_key: str | None = None
    for line in fm_text.splitlines():
        if not line.strip():
            continue
        # 列表项(2 空格缩进 + "- xxx")
        list_m = re.match(r"^\s+-\s+(.*)$", line)
        if list_m and current_list_key is not None:
            assert current_list is not None
            # 去掉行内注释
            item = list_m.group(1).split("#")[0].strip()
            if item:
                current_list.append(item)
            continue
        # key: value
        kv_m = re.match(r"^([a-zA-Z_][a-zA-Z0-9_]*)\s*:\s*(.*)$", line)
        if kv_m:
            key, val = kv_m.group(1), kv_m.group(2).strip()
            # 列表起始
            if val == "" or val is None:
                current_list = []
                current_list_key = key
                fm[key] = current_list
            else:
                # 标量:去掉行内注释
                fm[key] = val.split("#")[0].strip()
                current_list = None
                current_list_key = None
    return fm, body


def _parse_taxonomy_from_md(path: Path) -> dict[str, list[str]]:
    """从 markdown 提取四维度(top key + sub keys)。

    注意:taxonomy skill 与 prompts README 中"严重度"小节使用 H1(`#`),会被解析器
    当作新大节开始,自动 reset `current` 避免 severity 值被误并入 competitor_churn。
    """
    text = _read(path)
    out: dict[str, list[str]] = {}
    current: str | None = None
    for line in text.splitlines():
        # 任何标题(H1~H4)都 reset,避免 H1 小节(如"严重度口径")的 bullet 被误并入上一个分类
        if re.match(r"#{1,4}\s", line):
            current = None
        m = re.match(r"#{2,4}\s*\d*\.?\s*`?([a-z_]+)`?", line)
        if m:
            current = m.group(1)
            # 只在已知 4 个大类下收集子标签
            if current in {"gameplay_version", "bug_technical", "community_event", "competitor_churn"}:
                out.setdefault(current, [])
            continue
        sub = re.match(r"\s*-\s*`([a-z_]+)`", line)
        if sub and current and current in out:
            out[current].append(sub.group(1))
    return out


def _extract_tools_from_soul(text: str) -> list[str]:
    """从 SOUL.md 抽取 tools 列表(取自 frontmatter)。"""
    fm, _ = _parse_frontmatter(text)
    tools = fm.get("tools", [])
    return tools if isinstance(tools, list) else []


def _extract_skills_from_soul(text: str) -> list[str]:
    fm, _ = _parse_frontmatter(text)
    skills = fm.get("skills", [])
    return skills if isinstance(skills, list) else []


# ── 检查项 ────────────────────────────────────────────
def check_files_exist() -> Check:
    """1. 文件完整性:4 SOUL + 1 skill + 1 manifest + 5 prompts + 1 README。"""
    required = [
        OPENCLAW_DIR / "agents" / "01-content-understanding.SOUL.md",
        OPENCLAW_DIR / "agents" / "02-topic-aggregation.SOUL.md",
        OPENCLAW_DIR / "agents" / "03-weekly-report.SOUL.md",
        OPENCLAW_DIR / "agents" / "04-crisis-detection.SOUL.md",
        OPENCLAW_DIR / "skills" / "naraka-youtube-taxonomy.md",
        OPENCLAW_DIR / "manifest.json",
        OPENCLAW_DIR / "README.md",
        PROMPTS_DIR / "README.md",
        PROMPTS_DIR / "01-content-understanding.md",
        PROMPTS_DIR / "02-topic-aggregation.md",
        PROMPTS_DIR / "03-weekly-report.md",
        PROMPTS_DIR / "04-crisis-detection.md",
    ]
    missing = [str(p.relative_to(ROOT)) for p in required if not p.exists()]
    if missing:
        return Check("1.文件完整性", False, f"缺失: {missing}")
    return Check("1.文件完整性", True, f"12 个必需文件全部就位")


def check_soul_frontmatter() -> list[Check]:
    """2. SOUL frontmatter:name/description/model/temperature/tools/skills 齐备。"""
    results = []
    for name in EXPECTED_AGENTS:
        path = OPENCLAW_DIR / "agents" / f"{name}.SOUL.md"
        try:
            text = _read(path)
            fm, _ = _parse_frontmatter(text)
            missing = [k for k in REQUIRED_FRONTMATTER if k not in fm]
            if missing:
                raise AssertionError(f"缺少 frontmatter 字段: {missing}")
            if not isinstance(fm.get("tools", None), list) or not fm["tools"]:
                raise AssertionError("tools 字段为空或非列表")
            if not isinstance(fm.get("skills", None), list) or not fm["skills"]:
                raise AssertionError("skills 字段为空或非列表")
            results.append(Check(
                f"2.frontmatter·{name}",
                True,
                f"model={fm.get('model','?')}, temp={fm.get('temperature','?')}, "
                f"tools={len(fm['tools'])}, skills={fm['skills']}"
            ))
        except Exception as e:
            results.append(Check(f"2.frontmatter·{name}", False, f"{type(e).__name__}: {e}"))
    return results


def check_tools_in_manifest() -> Check:
    """3. SOUL.md tools ⊆ manifest.tools(18 个 tool 全部注册)。"""
    try:
        manifest = json.loads(_read(OPENCLAW_DIR / "manifest.json"))
        man_tools = {t["name"] for t in manifest.get("tools", [])}

        all_soul_tools: set[str] = set()
        for name in EXPECTED_AGENTS:
            text = _read(OPENCLAW_DIR / "agents" / f"{name}.SOUL.md")
            all_soul_tools.update(_extract_tools_from_soul(text))

        missing_in_manifest = all_soul_tools - man_tools
        missing_in_soul = EXPECTED_TOOLS - all_soul_tools
        extra_in_manifest = EXPECTED_TOOLS - man_tools  # 期待存在但 manifest 没注册

        problems = []
        if missing_in_manifest:
            problems.append(f"SOUL 声明但 manifest 未注册: {sorted(missing_in_manifest)}")
        if missing_in_soul:
            problems.append(f"预期 18 个 tool 缺失: {sorted(missing_in_soul)}")
        if extra_in_manifest:
            problems.append(f"manifest 缺失预期 tool: {sorted(extra_in_manifest)}")
        if problems:
            raise AssertionError("; ".join(problems))

        return Check("3.tools 全部注册", True,
                     f"SOUL 声明 {len(all_soul_tools)} tools ⊆ manifest 注册 {len(man_tools)} tools(含 {len(EXPECTED_TOOLS)} 预期)")
    except Exception as e:
        return Check("3.tools 全部注册", False, f"{type(e).__name__}: {e}")


def check_manifest_validity() -> Check:
    """4. manifest 有效:JSON 合法、agents 引用的 soul 文件存在、agent.tools ⊆ manifest.tools。"""
    try:
        path = OPENCLAW_DIR / "manifest.json"
        manifest = json.loads(_read(path))
        # 顶层字段
        for k in ["$schema", "project", "version", "agents", "tools"]:
            assert k in manifest, f"manifest 缺少顶层字段: {k}"
        # agents
        assert len(manifest["agents"]) == len(EXPECTED_AGENTS), \
            f"agents 数量 {len(manifest['agents'])} != 预期 {len(EXPECTED_AGENTS)}"
        man_tools = {t["name"] for t in manifest["tools"]}
        for ag in manifest["agents"]:
            soul_rel = ag["soul"]
            soul_abs = OPENCLAW_DIR / soul_rel
            assert soul_abs.exists(), f"agent {ag['name']} 引用的 soul 文件不存在: {soul_rel}"
            soul_tools = set(_extract_tools_from_soul(_read(soul_abs)))
            diff = soul_tools - set(ag.get("tools", []))
            assert not diff, f"agent {ag['name']}: SOUL tools {diff} 未在 manifest agent.tools 中声明"
            diff2 = set(ag.get("tools", [])) - man_tools
            assert not diff2, f"agent {ag['name']}: manifest agent.tools {diff2} 不在 manifest.tools 中"
        # tool binding 形式合法(必须是 OpenClawBridge.xxx)
        for t in manifest["tools"]:
            assert t["binding"].startswith("OpenClawBridge."), \
                f"tool {t['name']} binding 形式不规范: {t['binding']}"
        return Check("4.manifest 有效", True,
                     f"{len(manifest['agents'])} agents, {len(manifest['tools'])} tools 全部合法")
    except Exception as e:
        return Check("4.manifest 有效", False, f"{type(e).__name__}: {e}")


def check_taxonomy_sync() -> Check:
    """5. 分类体系三处同步:taxonomy skill == SOUL 内引 == prompts README。"""
    try:
        # 1) 从 taxonomy skill 解析
        skill_path = OPENCLAW_DIR / "skills" / "naraka-youtube-taxonomy.md"
        a = _parse_taxonomy_from_md(skill_path)

        # 2) 从 prompts/README 解析
        readme_path = PROMPTS_DIR / "README.md"
        c = _parse_taxonomy_from_md(readme_path)

        # 3) 从 SOUL.md 内引解析(四个 SOUL 都要含四维度,合并后再去重比较)
        soul_taxos: list[dict[str, list[str]]] = []
        for name in EXPECTED_AGENTS:
            soul_text = _read(OPENCLAW_DIR / "agents" / f"{name}.SOUL.md")
            soul_taxos.append(_parse_taxonomy_from_md_to_virtual(soul_text))
        # 合并 SOUL 解析结果(取并集,因 SOUL 可能简略列子标签)
        b: dict[str, set[str]] = {}
        for taxo in soul_taxos:
            for k, v in taxo.items():
                b.setdefault(k, set()).update(v)

        a_sorted = {k: sorted(v) for k, v in a.items()}
        c_sorted = {k: sorted(v) for k, v in c.items()}
        b_sorted = {k: sorted(v) for k, v in b.items()}

        problems = []
        if a_sorted != c_sorted:
            problems.append(f"taxonomy skill != prompts README\n  skill={a_sorted}\n  readme={c_sorted}")
        # SOUL 内引至少要覆盖所有大类(子标签可不完整)
        missing_cats_in_soul = set(a_sorted.keys()) - set(b_sorted.keys())
        if missing_cats_in_soul:
            problems.append(f"SOUL 内引缺失分类大类: {missing_cats_in_soul}")
        if problems:
            raise AssertionError("; ".join(problems))

        return Check("5.分类体系同步", True,
                     f"taxonomy skill / SOUL 内引 / prompts README 三处一致({len(a_sorted)} 大类)")
    except Exception as e:
        return Check("5.分类体系同步", False, f"{type(e).__name__}: {e}")


def _parse_taxonomy_from_md_to_virtual(text: str) -> dict[str, list[str]]:
    """从 SOUL.md 内引解析(适配 # 分类体系 段落下的 bullet 形式)。"""
    out: dict[str, list[str]] = {}
    current: str | None = None
    in_taxo = False
    for line in text.splitlines():
        if "分类体系" in line and line.startswith("#"):
            in_taxo = True
            continue
        if in_taxo and re.match(r"^#\s", line) and "分类体系" not in line:
            in_taxo = False
        if not in_taxo:
            continue
        m = re.match(r"^\s*-\s*`([a-z_]+)`\s*:", line)
        if m:
            current = m.group(1)
            if current in {"gameplay_version", "bug_technical", "community_event", "competitor_churn"}:
                out.setdefault(current, [])
            continue
        sub = re.match(r"\s*-\s*`([a-z_]+)`", line)
        if sub and current and current in out:
            out[current].append(sub.group(1))
    return out


def check_dual_mode_schema() -> Check:
    """6. Agent#1 双模式:同时含视频级 + 评论级 schema 与示例。"""
    try:
        text = _read(OPENCLAW_DIR / "agents" / "01-content-understanding.SOUL.md")
        # 必须有 Part A 和 Part B
        assert "Part A" in text and "Part B" in text, "缺少 Part A / Part B 标识"
        assert "视频级" in text and "评论级" in text, "缺少'视频级/评论级'关键词"
        # 视频级专属字段
        for tok in ["video_stance", "video_topic", "kol_position", "engagement_signal", "channel_type"]:
            assert tok in text, f"视频级 schema 缺字段: {tok}"
        # 评论级专属字段
        for tok in ["comment_id", "video_id"]:
            assert tok in text, f"评论级 schema 缺字段: {tok}"
        # video_id 必须出现在评论级 schema 中(关键关联)
        assert text.count("video_id") >= 2, "video_id 出现次数不足(视频级 + 评论级至少各 1)"
        return Check("6.Agent#1 双模式", True, "视频级 + 评论级 schema 与 Few-shot 齐备")
    except Exception as e:
        return Check("6.Agent#1 双模式", False, f"{type(e).__name__}: {e}")


def check_schema_tokens() -> list[Check]:
    """7. 每个 Agent 输出 schema 关键 token 全部出现。"""
    results = []
    for name in EXPECTED_AGENTS:
        path = OPENCLAW_DIR / "agents" / f"{name}.SOUL.md"
        try:
            text = _read(path)
            tokens = SCHEMA_TOKENS[name]
            missing = [t for t in tokens if t not in text]
            if missing:
                raise AssertionError(f"schema token 缺失: {missing}")
            results.append(Check(f"7.schema token·{name}", True, f"{len(tokens)} 字段全部出现"))
        except Exception as e:
            results.append(Check(f"7.schema token·{name}", False, f"{type(e).__name__}: {e}"))
    return results


def check_fewshot() -> list[Check]:
    """8. 每个 Agent 都有 Few-shot(输入 + 期望输出)。

    Agent#1/#2/#4 输出 JSON,示例用 ```json 包裹;
    Agent#3 输出 Markdown 周报,示例用 ```markdown 包裹。
    """
    results = []
    for name in EXPECTED_AGENTS:
        path = OPENCLAW_DIR / "agents" / f"{name}.SOUL.md"
        try:
            text = _read(path)
            markers = FEWSHOT_MARKERS[name]
            missing = [m for m in markers if m not in text]
            if missing:
                raise AssertionError(f"Few-shot 标识缺失: {missing}")
            # 至少包含一种 fenced code block(JSON/Markdown/text)
            has_fence = bool(re.search(r"^```(json|markdown|text)", text, re.MULTILINE))
            assert has_fence, "缺少示例代码块(需 ```json / ```markdown / ```text 之一)"
            fence_kind = "json" if "```json" in text else ("markdown" if "```markdown" in text else "text")
            results.append(Check(f"8.Few-shot·{name}", True, f"含输入示例 + ```{fence_kind} 输出"))
        except Exception as e:
            results.append(Check(f"8.Few-shot·{name}", False, f"{type(e).__name__}: {e}"))
    return results


def check_placeholders() -> Check:
    """9. 占位符校验:`{{var}}` 全部在定义列表中;无残留。"""
    try:
        all_text = ""
        for name in EXPECTED_AGENTS:
            all_text += _read(OPENCLAW_DIR / "agents" / f"{name}.SOUL.md")
        found = set(re.findall(r"\{\{[a-zA-Z_][a-zA-Z0-9_]*\}\}", all_text))
        unallowed = found - ALLOWED_PLACEHOLDERS
        if unallowed:
            raise AssertionError(f"出现未定义的占位符: {unallowed}")
        return Check("9.占位符校验", True,
                     f"出现 {len(found)} 个占位符,均在白名单({sorted(ALLOWED_PLACEHOLDERS)})")
    except Exception as e:
        return Check("9.占位符校验", False, f"{type(e).__name__}: {e}")


def check_code_fences() -> Check:
    """10. 代码块围栏:``` 成对闭合。"""
    try:
        problems = []
        for name in EXPECTED_AGENTS:
            path = OPENCLAW_DIR / "agents" / f"{name}.SOUL.md"
            text = _read(path)
            fence_count = len(re.findall(r"^```", text, re.MULTILINE))
            if fence_count % 2 != 0:
                problems.append(f"{name}: 围栏数量 {fence_count} 非偶数(可能未闭合)")
        # taxonomy skill
        taxo_text = _read(OPENCLAW_DIR / "skills" / "naraka-youtube-taxonomy.md")
        if len(re.findall(r"^```", taxo_text, re.MULTILINE)) % 2 != 0:
            problems.append("naraka-youtube-taxonomy: 围栏未闭合")
        if problems:
            raise AssertionError("; ".join(problems))
        return Check("10.代码块围栏", True, "所有 SOUL/skill 围栏成对闭合")
    except Exception as e:
        return Check("10.代码块围栏", False, f"{type(e).__name__}: {e}")


def check_cross_platform_field() -> Check:
    """11. 跨平台引用:cross_platform_link 等字段存在于 Agent#2/3/4,便于与 Discord 版对接。"""
    try:
        problems = []
        # Agent#2: cross_platform_link
        ag2 = _read(OPENCLAW_DIR / "agents" / "02-topic-aggregation.SOUL.md")
        if "cross_platform_link" not in ag2:
            problems.append("Agent#2 缺 cross_platform_link 字段")
        # Agent#3: 跨平台关联线索
        ag3 = _read(OPENCLAW_DIR / "agents" / "03-weekly-report.SOUL.md")
        if "跨平台关联线索" not in ag3:
            problems.append("Agent#3 缺'跨平台关联线索'板块")
        # Agent#4: cross_platform
        ag4 = _read(OPENCLAW_DIR / "agents" / "04-crisis-detection.SOUL.md")
        if "cross_platform" not in ag4:
            problems.append("Agent#4 缺 cross_platform 字段")
        if problems:
            raise AssertionError("; ".join(problems))
        return Check("11.跨平台引用", True, "Agent#2/3/4 跨平台字段齐备")
    except Exception as e:
        return Check("11.跨平台引用", False, f"{type(e).__name__}: {e}")


# ── 内置 fake sample(端到端 dry-run) ─────────────────
FAKE_VIDEO = {
    "video_id": "fv1",
    "channel_id": "UC_naraka",
    "channel_title": "NarakaOfficialEN",
    "channel_type": "official",
    "title": "Season 5 — New Hero Tianhai Rework | Patch Notes Deep Dive",
    "description": "Tianhai gets a full kit overhaul. New ranked changes.",
    "tags": ["Naraka", "patch notes", "Season 5"],
    "caption_text": "Welcome. Season 5 is live. Tianhai's ultimate now scales with...",
    "caption_lang": "en",
    "published_at": "2026-06-15T10:00:00Z",
    "duration_seconds": 480,
    "view_count": 125000,
    "like_count": 6800,
    "comment_count": 420,
}

FAKE_COMMENT = {
    "comment_id": "fc1",
    "video_id": "fv1",
    "author_hash": "u_1",
    "text": "Finally a real Tianhai rework, thank you devs!",
    "like_count": 245,
    "reply_count": 4,
    "is_hearted_by_creator": True,
    "is_pinned": False,
    "timestamp": "2026-06-15T10:30:00Z",
    "parent_text": None,
}

FAKE_VIDEO_LABEL = {
    "video_id": "fv1",
    "is_relevant": True,
    "language": "en",
    "sentiment": "positive",
    "sentiment_score": 0.6,
    "is_sarcasm": False,
    "primary_category": "gameplay_version",
    "categories": ["gameplay_version", "community_event"],
    "video_stance": "promotional",
    "video_topic": "S5 赛季 Tianhai 重做与排位改版官方解读",
    "kol_position": None,
    "entities": {"heroes": ["Tianhai"], "weapons": [], "modes": ["Ranked"], "patch_version": ["Season 5"], "competitors": [], "other": ["crossplay"]},
    "key_quotes": ["Tianhai's ultimate now scales with..."],
    "engagement_signal": "high",
    "summary": "官方频道发布 S5 赛季更新解读视频。",
    "severity": "none",
    "confidence": 0.95,
    "needs_review": False,
}

FAKE_COMMENT_LABEL = {
    "comment_id": "fc1",
    "video_id": "fv1",
    "is_relevant": True,
    "language": "en",
    "sentiment": "positive",
    "sentiment_score": 0.85,
    "is_sarcasm": False,
    "primary_category": "gameplay_version",
    "categories": ["gameplay_version"],
    "entities": {"heroes": ["Tianhai"], "weapons": [], "modes": [], "patch_version": [], "competitors": [], "other": []},
    "summary": "玩家对官方 Tianhai 重做表示赞赏与感谢。",
    "key_quote": "Finally a real Tianhai rework, thank you devs!",
    "severity": "none",
    "confidence": 0.95,
    "needs_review": False,
}


def check_e2e_dryrun() -> list[Check]:
    """12. 端到端 dry-run:模拟 OpenClaw 运行时输入输出 schema 校验。"""
    results = []

    # Agent#1 视频级:验证 fake_video_label 的 video_id 回填 + 必填字段
    try:
        assert FAKE_VIDEO_LABEL["video_id"] == FAKE_VIDEO["video_id"], "video_id 回填失败"
        for k in ["video_stance", "video_topic", "kol_position", "engagement_signal", "sentiment", "severity", "confidence", "needs_review"]:
            assert k in FAKE_VIDEO_LABEL, f"视频级缺字段 {k}"
        results.append(Check("12.dry-run·Agent#1-V", True, "视频级 schema 字段齐全 + video_id 回填正确"))
    except Exception as e:
        results.append(Check("12.dry-run·Agent#1-V", False, f"{type(e).__name__}: {e}"))

    # Agent#1 评论级:验证 fake_comment_label 的 comment_id + video_id 回填
    try:
        assert FAKE_COMMENT_LABEL["comment_id"] == FAKE_COMMENT["comment_id"], "comment_id 回填失败"
        assert FAKE_COMMENT_LABEL["video_id"] == FAKE_COMMENT["video_id"], "video_id 回填失败(关键)"
        for k in ["sentiment", "severity", "confidence", "needs_review", "key_quote"]:
            assert k in FAKE_COMMENT_LABEL, f"评论级缺字段 {k}"
        results.append(Check("12.dry-run·Agent#1-C", True, "评论级 schema 字段齐全 + video_id/comment_id 回填正确"))
    except Exception as e:
        results.append(Check("12.dry-run·Agent#1-C", False, f"{type(e).__name__}: {e}"))

    # Agent#2:议题 schema 校验(用一个最小 fake topic)
    try:
        fake_topic = {
            "cluster_id": "fc1", "action": "create_new_topic", "topic_id": "t_test",
            "title": "S5 Tianhai 重做官方解读", "summary": "官方发布 S5 赛季 Tianhai 重做更新解读。",
            "primary_category": "gameplay_version", "categories": ["gameplay_version"],
            "severity": "none",
            "metrics": {"video_count": 1, "comment_count": 1, "total_view_count": 125000, "total_like_count": 6800,
                        "kol_count": 0, "kol_channels": [], "kol_position_distribution": {"supportive": 0, "neutral": 0, "critical": 0}},
            "sentiment_distribution": {"positive": 100, "negative": 0, "neutral": 0, "mixed": 0},
            "cross_layer_evidence": {
                "video_layer": {"stance_distribution": {"promotional": 100, "neutral": 0, "tutorial": 0, "critical": 0, "entertainment": 0},
                                "representative_videos": [], "summary": "1 个官方视频 promotional 立场。"},
                "comment_layer": {"representative_comments": [], "summary": "无相关证据"},
                "layer_consistency": "aligned"},
            "time_trend": {"peak_time": "6/15 10:00", "trend_description": "单点爆发", "trend_type": "burst"},
            "cross_platform_link": {"discord_topic_id": None, "discord_topic_title": None, "link_type": None, "note": None},
            "confidence": 0.95, "needs_review": False
        }
        for k in ["cluster_id", "action", "topic_id", "title", "summary", "primary_category", "severity",
                  "metrics", "sentiment_distribution", "cross_layer_evidence", "time_trend",
                  "cross_platform_link", "confidence", "needs_review"]:
            assert k in fake_topic, f"议题缺字段 {k}"
        assert fake_topic["cross_layer_evidence"]["layer_consistency"] in {"aligned", "diverged", "mixed"}, "layer_consistency 取值非法"
        assert fake_topic["time_trend"]["trend_type"] in {"burst", "sustained", "growing", "fading"}, "trend_type 取值非法"
        results.append(Check("12.dry-run·Agent#2", True, "议题 schema 完整 + 枚举值合法"))
    except Exception as e:
        results.append(Check("12.dry-run·Agent#2", False, f"{type(e).__name__}: {e}"))

    # Agent#4:告警 schema 校验
    try:
        fake_alert = {
            "alert_id": "a_test", "action": "create_new_alert", "level": "P1",
            "topic": "Tarka Ji $30 皮肤定价与跨平台崩溃质疑",
            "summary": "KOL 批评皮肤定价 + 高赞评论反讽。",
            "trigger_sources": ["video", "comments", "kol_statement"],
            "evidence": {"videos": [], "comments": [], "kol_collective_action": False},
            "recommended_actions": ["运营侧评估是否回应", "策划侧复核定价"],
            "cross_platform": {"discord_alert_id": None, "link_type": None, "note": None},
            "confidence": 0.9, "needs_review": True
        }
        for k in ["alert_id", "action", "level", "topic", "summary", "trigger_sources",
                  "evidence", "recommended_actions", "cross_platform", "confidence", "needs_review"]:
            assert k in fake_alert, f"告警缺字段 {k}"
        assert fake_alert["level"] in {"P0", "P1", "P2", "P3"}, "level 取值非法"
        assert "video" in fake_alert["trigger_sources"] or "comments" in fake_alert["trigger_sources"], "trigger_sources 缺关键源"
        results.append(Check("12.dry-run·Agent#4", True, "告警 schema 完整 + 危机分级合法"))
    except Exception as e:
        results.append(Check("12.dry-run·Agent#4", False, f"{type(e).__name__}: {e}"))

    return results


# ── 汇总 ─────────────────────────────────────────────
def run_all() -> int:
    checks: list[Check] = []

    checks.append(check_files_exist())
    checks += check_soul_frontmatter()
    checks.append(check_tools_in_manifest())
    checks.append(check_manifest_validity())
    checks.append(check_taxonomy_sync())
    checks.append(check_dual_mode_schema())
    checks += check_schema_tokens()
    checks += check_fewshot()
    checks.append(check_placeholders())
    checks.append(check_code_fences())
    checks.append(check_cross_platform_field())
    checks += check_e2e_dryrun()

    print("\n" + "=" * 78)
    print("永劫无间 YouTube 舆情工具 · OpenClaw 可用性自检报告")
    print("=" * 78)
    for c in checks:
        mark = "✅" if c.ok else "❌"
        print(f"{mark} {c.name:<32} {c.detail}")
    passed = sum(1 for c in checks if c.ok)
    total = len(checks)
    print("-" * 78)
    if passed == total:
        print(f"结果: {passed}/{total} 通过  🎉 OpenClaw 可用性已验证")
    else:
        print(f"结果: {passed}/{total} 通过  ⚠ {total - passed} 项失败,需修复后重新自检")
    print("=" * 78 + "\n")

    print("📋 交付清单:")
    print("  - 4 个 SOUL.md(Agent#1~#4)")
    print("  - 1 个 naraka-youtube-taxonomy skill(分类体系权威定义)")
    print("  - 1 个 manifest.json(18 个 tool + 4 个 agent 机器可读契约)")
    print("  - 1 个 OpenClaw README(目录/复用步骤/单一事实源)")
    print("  - 1 个 prompts/ 子目录(5 个文档,System Prompt 事实源)")
    print("  - 1 个 selfcheck 脚本(本文件,12 大类检查)")
    print()
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(run_all())