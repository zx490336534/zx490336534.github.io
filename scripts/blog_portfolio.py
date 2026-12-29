"""Public discovery of article provenance, tested media, and related material."""
from functools import lru_cache
from html import escape
from pathlib import Path
from urllib.parse import quote, urlsplit

from blog_discovery import (
    AUTHOR_PATH, EDIT_EVAL, GITHUB, LAB_SOURCE, PRIORITY_EVAL_REV, PRIORITY_EVAL_TEST, SPEC_REPO, TOOL_PATH, TOOL_REPO, author_metadata, breadcrumb, json_ld,
)


PROFILE_FOCUS = "资深测试开发｜AI 应用质量 · 9 年+质量工程与 AI 应用实战 · 杭州"
PROFILE_SUMMARY = "听白（钟鑫 / zx钟）的测试开发与 AI 应用质量作品集。查看 Agent 回归与恢复实验、测试用例脑图和需求共审源码，体验独立开发的家居布局小程序一间晴。"
CODEX_RELEASE = TOOL_REPO + "/releases/latest"
CODEX_INSTALL = TOOL_REPO + "#%E5%AE%89%E8%A3%85"
CODEX_SELECTION_TEST = TOOL_REPO + "/blob/v0.4.0/tests/codex-plugin.test.ts#L38-L62"
CODEX_EVIDENCE_TEST = TOOL_REPO + "/blob/v0.4.0/tests/codex-plugin.test.ts#L94-L124"
REGRESSION_CASES = (
    ("Promptfoo", "promptfoo-agent-regression", "排队时状态必须为 pending，不能带 assetId。"),
    ("Kitaru", "kitaru-agent-replay-regression", "超额退款应转人工，轨迹里连失败的退款尝试也不能有。"),
    ("Temporal", "temporal-agent-recovery", "保存后注入异常，两次写入尝试共用一个操作键，最终只留一条记录。"),
)
SELECTED_WORK = (
    ("ai-test-cases", "源码公开的应用", "AI 测试用例脑图",
     "在线脑图生成用例，本地 Codex 插件记录执行证据。只改一条，怎么防止误改其他用例？",
     "按原 ID 核对目标用例，仅允许优先级变化；其余字段以及其他用例必须保持不变。",
     "我开发了公开项目 next-ai-test-cases 的脑图编辑、Codex 插件和局部修改评测。",
     "用 Next.js 和 TypeScript 实现对话式增删改、CSV 与 XMind 导出。编辑和导出可离线完成，AI 生成需要配置模型。",
     (("在线脑图", TOOL_PATH), ("eval/edit.mts", EDIT_EVAL), ("GitHub", TOOL_REPO))),
    ("spec-collab", "需求共审工具", "Spec Collab 需求共审",
     "把验收证据绑定到同一版规格。需求改版后，产品和研发之前的确认还算数吗？",
     "把保留期从 24 改成 48 小时，旧确认失效，重新确认前无法导出。",
     "我开发了 dsh-spec-collab 插件和单页互动演示。演示使用虚构需求、预设评审意见和模拟确认。",
     "把验收标准和确认记录绑定到同一版规格。正式改动写入 Git，导出的 Ready Spec 保留验收依据。",
     (("互动演示", "/tools/spec-collab/"), ("GitHub 源码", SPEC_REPO))),
    ("agent-eval-lab", "零依赖互动实验", "Agent 评测实战工坊",
     "多试几次总能成功，算稳定吗？用 6 关实验对比 pass@k 和 pass^k，在 Trace 里抓死循环。",
     "可拆解 80 题题库，做 20 题验真，查看 3 套代码骨架。",
     "我设计了六关练习、答题反馈和可在浏览器里离线运行的交互页面。",
     "固定单次成功率，拖动尝试次数，对比至少成功一次和每次都成功的概率。再逐步核对工具轨迹，定位重复调用。",
     (("打开工坊", "/tools/agent-eval-lab/"), ("实验源码", LAB_SOURCE))),
    ("agent-regression", "回归实验与架构设计", "Agent 回归与故障恢复案例集",
     "回复说成功，任务还在排队。保存已完成，回执却丢了。重试会写两份吗？",
     "用 Promptfoo 断言状态、Kitaru 回放轨迹、Temporal 验证幂等恢复。",
     "我构造失败输入、编写断言并复现实验。Temporal 部分是恢复架构设计与本地故障注入，未验证生产故障接管。",
     "固定输入后分别核对任务状态、工具调用和最终产物。区分回放样本、本地模拟服务与线上模型的验证范围。",
     (("Promptfoo", "/article/promptfoo-agent-regression.html"),
      ("Kitaru", "/article/kitaru-agent-replay-regression.html"),
      ("Temporal 文字稿", "/videos/watch/temporal-agent-recovery/#transcript-title"))),
)


def link_list(links):
    items = "".join(f'<li><a href="{escape(url)}">{escape(label)}</a></li>' for label, url in links)
    return f'<ul class="work-links">{items}</ul>'


def home_work():
    cards = "".join(
        f'<article class="work-card"><p class="work-kind">{kind}</p>'
        f'<h3><a href="/about/#{slug}">{title}</a></h3><p>{problem}</p>'
        f'<p class="work-proof">{proof}</p>{link_list(links)}</article>'
        for slug, kind, title, problem, proof, _, _, links in SELECTED_WORK)
    return ('<section class="home-work section" id="featured-work" aria-labelledby="home-work-title">'
            '<header class="section-title"><h2 id="home-work-title">核心公开作品</h2>'
            '<a href="/about/#selected-work">作品详解与演示 ↗</a></header>'
            f'<div class="work-cards">{cards}</div></section>')


DEMO_PREFIX = "/videos/portfolio/ai-test-cases-demo-v6"
DEMO_SRC = ("https://github.com/zx490336534/zx490336534.github.io/releases/download/"
            "article-videos-remaster-20261209-0008/ai-test-cases-demo-v6-xiaoxiao.mp4")
DEMO_PATHS = tuple(DEMO_PREFIX + suffix for suffix in (".webp", ".zh-CN.vtt"))
DEMO_EDITABLE = "/video-sources/remaster/ai-test-cases-demo-v6-source.tgz"


def work_demo(root):
    if not all((root / path.lstrip("/")).is_file() and (root / path.lstrip("/")).stat().st_size > 0
               for path in DEMO_PATHS):
        return ""
    poster, track = DEMO_PATHS
    links = [(DEMO_PREFIX + "-sample.csv", "下载演示 CSV"),
             (DEMO_PREFIX + "-sample.xmind", "下载演示 XMind"),
             (DEMO_EDITABLE, "下载可编辑素材")]
    local_links = "".join(f' · <a href="{path}" download>{label}</a>'
                          for path, label in links if (root / path.lstrip("/")).is_file())
    return (
        '<figure class="work-demo" aria-labelledby="ai-test-cases-demo-caption">'
        '<figcaption id="ai-test-cases-demo-caption">完整演示｜从需求到执行证据</figcaption>'
        f'<video controls playsinline preload="none" width="1920" height="1080" poster="{poster}" '
        'aria-labelledby="ai-test-cases-demo-caption">'
        f'<source src="{DEMO_SRC}" type="video/mp4">'
        f'<track kind="captions" src="{track}" srclang="zh-CN" label="简体中文">'
        '</video><p><strong>0:23｜需求和规范。</strong> 通过 MCP 读取文档，启用 Skill。'
        '<br><strong>1:12｜对话增删改。</strong> 在同一个聊天框新增、修改和删除用例。'
        '<br><strong>1:51｜核对导出。</strong> 检查 CSV 和 XMind；2:18 从历史重开，确认脑图和对话还在。'
        '<br><strong>2:32｜Codex 插件。</strong> 左侧是历史对话摘录，右侧是插件工作区快照。'
        '收藏示例的浏览器启动受阻；另一次模拟 DOM 复测通过。'
        '<br><strong>3:37｜实际执行。</strong> 切到团队邀请示例，只选一条在浏览器实跑；4:04 保存结果和执行时版本。</p>'
        '<p class="work-demo-note">演示使用虚构需求。网页工作台使用本地固定模型响应，MCP 读取和导出实际运行。'
        'Codex 章节不是桌面录屏；浏览器实跑与模拟 DOM 复测是两次独立演示。</p>'
        f'<p><a href="{DEMO_SRC}">打开 MP4</a>{local_links}</p></figure>'
    )


def work_cards(root):
    cards = []
    demo = work_demo(root)
    for slug, kind, title, problem, proof, role, method, links in SELECTED_WORK:
        feature = demo if slug == "ai-test-cases" else ""
        if slug == "ai-test-cases":
            proof += ("在 eval/edit.mts 的 priority 样本里，「邮箱不符」应改成 P0。"
                      "success 记录目标用例是否达到完整预期，collateral 单独计入越界修改、缺失、重复或新增的记录。只有前者为真、后者为 0 才算通过。")
            links += (("评测目录", TOOL_REPO + "/tree/main/eval"), ("测试代码", TOOL_REPO + "/tree/main/tests"))
        body = (f'<p class="work-kind">{kind}</p><h3 id="{slug}-title">{title}</h3><p>{problem}</p>'
                f'{link_list(links) if feature else ""}'
                f'<dl><dt>我负责什么</dt><dd>{role}</dd><dt>怎么做</dt><dd>{method}</dd>'
                f'<dt>怎么核对</dt><dd>{proof}</dd></dl>')
        if slug == "agent-regression":
            body += '<ul class="case-links" id="agent-recovery">' + "".join(
                f'<li><a href="/article/{case}.html">{name} 实验</a><span>{check}</span>'
                f'<a href="/videos/watch/{case}/#transcript-title">{name} 视频文字稿</a></li>'
                for name, case, check in REGRESSION_CASES) + '</ul>'
        elif not feature:
            body += link_list(links)
        if slug == "ai-test-cases":
            body += (f'<p class="plugin-note" id="priority-edit-evidence"><strong>评测断言复盘 · 2026-12-29</strong> · '
                     '把「邮箱不符」改为 P0 的同时，将预期从「拒绝加入」改成「成为团队成员」，或替换目标 ID。'
                     '两条构造的脑图反例在旧断言下均为 success=true、collateral=0；'
                     '新断言分别为 false/1、false/2。正确修改仍为 true/0。'
                     '修复只放行目标的 priority 字段，按 ID 比对其余字段；8 个离线对照、61 个项目单测全部通过。'
                     '这是本地构造数据复测，不代表重新运行了历史模型实验。'
                     f' <a href="{TOOL_REPO}/blob/{PRIORITY_EVAL_REV}/eval/priority-edit-score.ts">修复代码</a> · '
                     f'<a href="{PRIORITY_EVAL_TEST}">8 个回归用例</a></p>'
                     '<p class="plugin-note"><strong>本地 Codex 插件</strong> · 从看板选中要测的用例，记录执行结果和依据。'
                     '修改一条用例的步骤和预期，只取消那一条的勾选。更新执行上下文（例如换验收环境），已选用例都要重新确认。'
                     '之后即使用例被编辑，仍可查到当时执行的版本。</p>'
                     f'<p><a href="{CODEX_RELEASE}">下载最新安装包</a> · '
                     f'<a href="{CODEX_INSTALL}">看本地安装说明</a> · '
                     f'<a href="{CODEX_SELECTION_TEST}">看勾选重确认测试（v0.4.0）</a> · '
                     f'<a href="{CODEX_EVIDENCE_TEST}">看历史批次和证据测试（v0.4.0）</a></p>')
        layout = ' work-card-featured' if feature else ''
        contents = f'<div class="work-card-copy">{body}</div>{feature}' if feature else body
        cards.append(f'<article class="work-card{layout}" id="{slug}" aria-labelledby="{slug}-title">'
                     f'{contents}</article>')
    return ('<section class="selected-work" id="selected-work" aria-labelledby="work-title">'
            '<h2 id="work-title">公开作品与可核验代码</h2>'
            '<div class="work-cards">' + "".join(cards) + '</div>'
            '<p class="work-video">视频系列《Agent 翻车实录》 · '
            '<a href="https://www.douyin.com/collection/7718994793396701225">抖音合集 ↗</a> · '
            '<a href="https://www.youtube.com/playlist?list=PLfnVQbLB4ar8">YouTube 播放列表 ↗</a></p></section>')


PROFILE_SHARE_IMAGE = "/videos/portfolio/ai-test-cases-demo-v3-share.jpg"
PROFILE_SHARE_ALT = "一份需求文档连接三张测试用例卡片"


def profile_metadata(site, root):
    path = site + AUTHOR_PATH
    profile_json = json_ld({"@type": "ProfilePage", "@id": path, "name": "听白的作品集", "url": path,
                            "isPartOf": {"@id": site + "/#website"},
                            "inLanguage": "zh-CN", "description": PROFILE_SUMMARY,
                            "mainEntity": author_metadata(site)}, breadcrumb(site, [("听白的作品集", AUTHOR_PATH)]))
    meta = {}
    if (root / PROFILE_SHARE_IMAGE.lstrip("/")).is_file():
        meta.update({"og:image:type": "image/jpeg",
                     "og:image:width": "1586", "og:image:height": "992",
                     "og:image:alt": PROFILE_SHARE_ALT})
    return "\n".join([*(f'<meta property="{prop}" content="{escape(value)}">'
                         for prop, value in meta.items()), profile_json])

@lru_cache(maxsize=None)
def dimensions(path, root):
    if not path.startswith(("/images/article-covers/", "/images/blog-media/")) or not path.endswith(".webp"):
        return None
    with (root / path.lstrip("/")).open("rb") as handle:
        b = handle.read(32)
    if b[:4] != b"RIFF" or b[8:12] != b"WEBP":
        return None
    encoding = b[12:16]
    if encoding == b"VP8X":
        return 1 + int.from_bytes(b[24:27], "little"), 1 + int.from_bytes(b[27:30], "little")
    if encoding == b"VP8L" and b[20] == 0x2f:
        data = int.from_bytes(b[21:25], "little")
        return 1 + (data & 0x3fff), 1 + ((data >> 14) & 0x3fff)
    if encoding == b"VP8 " and b[23:26] == b"\x9d\x01\x2a":
        return int.from_bytes(b[26:28], "little") & 0x3fff, int.from_bytes(b[28:30], "little") & 0x3fff
    return None


def cover_dimensions(path, root):
    return f' width="{size[0]}" height="{size[1]}"' if (size := dimensions(path, root)) else ""


def cover_attributes(path, root, sizes):
    if not (size := dimensions(path, root)):
        return ""
    sources = []
    for width in (384, 768):
        alternate = f"/images/cover-variants/{width}/{Path(path).name}"
        if (root / alternate.lstrip("/")).is_file():
            sources.append(f"{alternate} {width}w")
    sources.append(f"{path} {size[0]}w")
    alt_attrs = (' srcset="' + escape(", ".join(sources)) + '" sizes="' + escape(sizes) + '"') if len(sources) > 1 else ""
    return cover_dimensions(path, root) + alt_attrs


def source_panel(post):
    """Point to real on-page reference sections and keep original WeChat sources."""
    is_wechat = post.source and urlsplit(post.source).hostname == "mp.weixin.qq.com"
    references = [(anchor, title) for anchor, title in post.toc if title.strip(" ：:") in {
        "参考", "参考资料", "参考链接", "参考文献", "参考文档", "相关资料", "相关链接", "扩展阅读", "References",
    }]
    if not is_wechat and not references:
        return ""
    links = "".join(f'<li><a href="#{quote(anchor, safe="")}">{escape(title)}（本文）</a></li>' for anchor, title in references)
    if is_wechat:
        links += f'<li><a class="source-link" href="{escape(post.source)}">查看微信公众号原文 ↗</a></li>'
    return ('<aside class="source-panel" aria-labelledby="article-sources-title">'
            '<h2 id="article-sources-title">来源与参考</h2><ul>' + links + '</ul></aside>')


def series_metadata(series, site, *, summary=None):
    path = series.url
    summary = summary if summary is not None else f"{series.description} {len(series.chapters)} 篇，适合{series.audience}。"
    data = json_ld(
        {"@type": "CollectionPage", "name": series.title, "description": summary,
         "@id": site + path, "url": site + path, "inLanguage": "zh-CN", "isPartOf": {"@id": site + "/#website"},
         "mainEntity": {"@type": "ItemList", "numberOfItems": len(series.chapters),
                        "itemListElement": [{"@type": "ListItem", "position": i, "name": post.title,
                                             "url": site + post.path}
                                            for i, post in enumerate(series.chapters, 1)]}},
        breadcrumb(site, [("系列阅读", "/series/"), (series.title, path)]),
    )
    return summary, data


ENTERPRISE_CASES = (
    ("Coohom AIHome · Agent 端到端质量工程",
     "工具返回成功后，我按本次任务回读设计产物，用硬断言确认落盘。接口回归接入 CI，配合 200 条预发 UI 回归。线上 Bad Case 回流后，分层做确定性断言、算法评分和人工复核。",
     "我负责 Agent 端到端质量验证和自动化回归。设计链路跨越工具调用、异步处理和保存，任一步中断都可能让用户拿不到结果。",
     "产物缺失直接判失败。可量化的布局效果交给算法评分，边界样本再由人工复核。把线上 Bad Case 转成固定输入和预期结果，补进回归集。",
     (("复现保存假成功", "/article/agent-ui-testing.html"), ("任务状态断言", "/article/promptfoo-agent-regression.html"))),
    ("KuAI · 企业 AI 测试平台",
     "我参与搭建基于 LangChain.js / LangGraph 的共享 Agent 底座，管理提示词与 MCP 工具。用 Langfuse Trace 追踪失败，把案例补进评测集。脑图测试用例助手由我和团队共同开发。",
     "平台为不同测试任务提供共用的模型与工具调用能力。我的部分包括 Agent 接入、提示词和 MCP 管理、链路追踪及评测集回流。",
     "沿 Trace 对照输入、工具调用和结果，挑出可复现的失败补入评测集。脑图开源项目是独立的公开延伸，演示数据与企业环境分开。",
     (("公开脑图项目", TOOL_REPO), ("局部修改评测", EDIT_EVAL), ("评测平台课程", "/teaching-kuai/lessons/index.html"))),
)


def enterprise_cases(*, detailed=False):
    cards = []
    for title, summary, role, method, links in ENTERPRISE_CASES:
        detail = (f'<dl><dt>业务背景与我的职责</dt><dd>{role}</dd><dt>验证方法</dt><dd>{method}</dd></dl>'
                  f'{link_list(links)}') if detailed else ""
        cards.append(f'<article class="work-card"><h3>{title}</h3><p>{summary}</p>{detail}</article>')
    heading = "脱敏业务质量工程案例" if detailed else "脱敏业务质量工程"
    note = ('业务已脱敏。仅说明我的职责和验证方法，公开复现实验不代表企业代码、生产数据或线上效果。'
            if detailed else '业务已脱敏')
    more = '' if detailed else '<a href="/about/#enterprise-cases">职责边界与公开证据 ↗</a>'
    return ('<section id="enterprise-cases" class="section enterprise-cases" aria-labelledby="cases-title">'
            f'<header class="section-title"><h2 id="cases-title">{heading}</h2>{more}</header>'
            f'<p class="case-note">{note}</p><div class="work-cards">{"".join(cards)}</div></section>')


SKILL_GROUPS = (
    ("AI 应用质量与 Agent 评测", ("Promptfoo", "Kitaru 回放", "Langfuse Trace", "产物硬断言", "局部修改防误改评测", "LLM 裁判偏差校准", "MCP")),
    ("测试开发与质量基本功", ("Python", "pytest", "Playwright", "接口/UI 自动化回归", "流量回放与精准测试", "性能测试", "CI/CD")),
    ("AI 应用全栈与工程协作", ("TypeScript", "Next.js", "React", "LangChain.js / LangGraph", "Temporal", "Spec 驱动与 Codex 工作流")),
)


def skills_section():
    groups = "".join(
        f'<li><strong>{escape(name)}</strong><span>{" · ".join(escape(s) for s in skills)}</span></li>'
        for name, skills in SKILL_GROUPS)
    return f"""<section class="section" id="background" aria-labelledby="background-title">
      <h2 id="background-title">背景与技术栈</h2>
      <p>听白（钟鑫 / zx钟） · 现居杭州</p>
      <p>九年多测试开发与质量工程实践，近半年参与 AI 应用全栈研发。日常聚焦 AI 应用测试、Agent 评测、自动化回归与研发效能。</p>
      <ol class="timeline" aria-label="工作经历">
        <li><span>2022.09–2026.12</span>群核科技</li>
        <li><span>2021.06–2022.08</span>微医集团</li>
        <li><span>2018.05–2021.06</span>浙江宇视科技</li>
        <li><span>2016.11–2018.03</span>浙江远望信科</li>
      </ol>
      <ul class="profile-skills">{groups}</ul>
      <a href="#contact">邮件联系听白 ↓</a>
    </section>"""


def foundation(count, about_body):
    return f"""<section class="section" id="qa-foundation" aria-labelledby="foundation-title">
      <h2 id="foundation-title">传统测开开源与长期沉淀</h2>
      <h3>小程序与 Web 自动化</h3>
      <ul class="qa-projects">
        <li><a href="{GITHUB}/pytest-mini">pytest-mini</a> · 基于 MiniTest 的微信小程序自动化测试插件</li>
        <li><a href="{GITHUB}/selenium-po">selenium-po</a> · 封装 Selenium Page Object，用 YAML 管理元素定位</li>
      </ul>
      <h3>两套公开课程 · 每套 24 讲</h3>
      <p><a href="/teaching-kuai/lessons/index.html">AI 测试平台与评测实战</a> ·
        <a href="/teaching-aihom/lessons/index.html">AI 应用全栈实战</a></p>
      <h3>《测试游记》 · <a href="/archives/">{count} 篇技术文章</a></h3>
      <div class="post-body">{about_body}</div>
      <nav class="profile-links" aria-label="继续浏览"><a href="/categories/">浏览分类</a>
        <a href="/lab/">工具与工坊</a><a href="/videos/">视频讲解目录</a><a href="/atom.xml">订阅 RSS</a></nav>
    </section>"""
