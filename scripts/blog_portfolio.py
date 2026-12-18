"""Public discovery of article provenance, tested media, and related material."""
from functools import lru_cache
from html import escape
from pathlib import Path
from urllib.parse import quote, urlsplit

from blog_discovery import AUTHOR_ALIASES, AUTHOR_PATH, author_metadata, json_ld



PROFILE_FOCUS = "AI 应用开发、Agent 评测与研发效能"
PROFILE_SUMMARY = "听白的公开作品：TypeScript 测试用例脑图工具、Promptfoo Agent 回归案例，以及 Temporal Agent 恢复设计。可直接查看源码、演示和验证依据。"
TOOL_REPO = "https://github.com/zx490336534/next-ai-test-cases"
CODEX_RELEASE = TOOL_REPO + "/releases/latest"
CODEX_INSTALL = TOOL_REPO + "#%E5%AE%89%E8%A3%85"
CODEX_SELECTION_TEST = TOOL_REPO + "/blob/v0.4.0/tests/codex-plugin.test.ts#L38-L62"
CODEX_EVIDENCE_TEST = TOOL_REPO + "/blob/v0.4.0/tests/codex-plugin.test.ts#L94-L124"
SELECTED_WORK = (
    ("ai-test-cases", "源码公开的应用", "AI 测试用例脑图",
     "把需求变成可编辑的用例节点，支持对话式修改，再从当前脑图导出 CSV 或 XMind。",
     "用 Next.js 和 TypeScript 实现对话式增删改、脑图编辑与文件导出。两版均可导入文字 Skill；完整版还支持 MCP 读取已配置的文档。",
     "仓库公开了界面示例、运行说明和测试代码。编辑和导出不需要模型；AI 生成需要配置模型。",
     (("打开工具", "/tools/test-cases/"), ("查看 GitHub 源码", TOOL_REPO), ("查看测试代码", TOOL_REPO + "/tree/main/tests"))),
    ("agent-regression", "可复跑案例", "把 Agent 失败变成回归测试",
     "Agent 回复看似正确，任务状态却不对。案例把这类失败拆成可执行断言。",
     "先固定输入和预期状态，再用 Promptfoo 分别验证回放样本和当前 Agent，区分两类结果能证明什么。",
     "文章给出状态约定、样本和运行方法；视频页附文字稿，便于对照。",
     (("看复跑步骤", "/article/promptfoo-agent-regression.html"), ("看视频与文字稿", "/videos/watch/promptfoo-agent-regression/"),
      ("更多 Agent 评测", "/series/agent-development/#case-reads"))),
    ("agent-recovery", "架构案例", "让 Agent 任务中断后能恢复",
     "外部写入已经成功，完成回执却丢了。直接重试可能重复写入，不重试又可能丢结果。",
     "用 Temporal 的 Workflow、Activity 和业务幂等拆分恢复责任，说明何时可以重试，何时需要查回已有结果。",
     "公开文章给出故障时序和验收思路；这是设计案例，不是线上部署或性能报告。",
     (("看恢复设计", "/article/temporal-agent-recovery.html"), ("看原文里的视频", "/article/temporal-agent-recovery.html#article-video-title"))),
)


def home_work():
    links = "".join(f'<li><a href="/about/#{slug}"><strong>{escape(title)}</strong><span>{escape(kind)}</span></a></li>'
                    for slug, kind, title, *_ in SELECTED_WORK)
    return ('<section class="home-work" aria-labelledby="home-work-title">'
            '<header><h2 id="home-work-title">代表作品</h2><a href="/about/#selected-work">查看全部作品</a></header>'
            f'<ul>{links}</ul>'
            '<p class="home-work-video">视频系列《Agent 翻车实录》：'
            '<a href="https://www.douyin.com/collection/7718994793396701225">抖音合集 <span aria-hidden="true">↗</span></a> · '
            '<a href="https://www.youtube.com/playlist?list=PLfnVQbLB4ar8">YouTube 播放列表 <span aria-hidden="true">↗</span></a></p></section>')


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
    for slug, kind, title, problem, method, proof, links in SELECTED_WORK:
        actions = "".join(f'<li><a href="{escape(url)}">{escape(label)} <span aria-hidden="true">↗</span></a></li>' for label, url in links)
        feature = demo if slug == "ai-test-cases" else ""
        body = (f'<p class="work-kind">{escape(kind)}</p><h3 id="{slug}-title">{escape(title)}</h3>'
                f'<p>{escape(problem)}</p><dl><dt>怎么做</dt><dd>{escape(method)}</dd>'
                f'<dt>怎么核对</dt><dd>{escape(proof)}</dd></dl><ul>{actions}</ul>')
        if slug == "ai-test-cases":
            body += ('<p><strong>本地 Codex 插件：</strong>从看板选中要测的用例，记录执行结果和依据。'
                     '修改一条用例的步骤和预期，只取消那一条的勾选；更新执行上下文（例如换验收环境），已选用例都要重新确认。'
                     '之后即使用例被编辑，仍可查到当时执行的版本。'
                     f' <a href="{CODEX_RELEASE}">下载最新安装包</a> · '
                     f'<a href="{CODEX_INSTALL}">看本地安装说明</a> · '
                     f'<a href="{CODEX_SELECTION_TEST}">看勾选重确认测试（v0.4.0）</a> · '
                     f'<a href="{CODEX_EVIDENCE_TEST}">看历史批次和证据测试（v0.4.0）</a></p>')
        layout = ' work-card-featured' if feature else ''
        contents = f'<div class="work-card-copy">{body}</div>{feature}' if feature else body
        cards.append(f'<article class="work-card{layout}" id="{slug}" aria-labelledby="{slug}-title">'
                     f'{contents}</article>')
    return ('<section class="selected-work" id="selected-work" aria-labelledby="work-title"><h2 id="work-title">代表作品</h2>'
            '<p>从能直接打开的工具，到可按步骤复跑的评测，再到故障恢复的设计。</p>'
            '<div class="work-cards' + (' with-demo' if demo else "") + '">' + "".join(cards) + '</div>'
            '<p class="work-video">视频系列《Agent 翻车实录》：把 Agent 的真实失败案例做成视频讲解，抖音与 YouTube 同步更新。'
            '<a href="https://www.douyin.com/collection/7718994793396701225">抖音合集 <span aria-hidden="true">↗</span></a> · '
            '<a href="https://www.youtube.com/playlist?list=PLfnVQbLB4ar8">YouTube 播放列表 <span aria-hidden="true">↗</span></a></p></section>')


PROFILE_SHARE_IMAGE = "/videos/portfolio/ai-test-cases-demo-v3-share.jpg"
PROFILE_SHARE_ALT = "一份需求文档连接三张测试用例卡片"


def profile_metadata(site, root):
    path = site + AUTHOR_PATH
    profile_json = json_ld({"@type": "ProfilePage", "url": path, "inLanguage": "zh-CN",
                    "description": PROFILE_SUMMARY, "mainEntity": {**author_metadata(site),
                    "alternateName": list(AUTHOR_ALIASES),
                    "sameAs": "https://github.com/zx490336534"}})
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
         "url": site + path, "inLanguage": "zh-CN",
         "mainEntity": {"@type": "ItemList", "numberOfItems": len(series.chapters),
                        "itemListElement": [{"@type": "ListItem", "position": i, "name": post.title,
                                             "url": site + post.path}
                                            for i, post in enumerate(series.chapters, 1)]}},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "首页", "item": site + "/"},
            {"@type": "ListItem", "position": 2, "name": "系列阅读", "item": site + "/series/"},
            {"@type": "ListItem", "position": 3, "name": series.title, "item": site + path},
        ]},
    )
    return summary, data


SKILL_GROUPS = (
    ("Agent 评测与回归", ("Promptfoo", "Kitaru 回放", "LLM 裁判评测", "工具轨迹断言", "MCP")),
    ("测试开发", ("Python", "UI 自动化", "接口测试", "性能测试", "流量回放")),
    ("AI 应用开发", ("TypeScript", "Next.js", "Temporal", "Codex 工作流")),
)


def skills_section():
    groups = "".join(
        f'<li><strong>{escape(name)}</strong><span>{" · ".join(escape(s) for s in skills)}</span></li>'
        for name, skills in SKILL_GROUPS)
    return ('<section class="profile-skills" aria-labelledby="skills-title">'
            '<h2 id="skills-title">技能与工具</h2>'
            f'<ul>{groups}</ul></section>')
