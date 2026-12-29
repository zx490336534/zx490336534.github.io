"""Search discovery and editorial evidence for public blog routes."""
from datetime import datetime
from html import escape, unescape
import json
from pathlib import Path
import re
from urllib.parse import quote
import xml.etree.ElementTree as ET

from blog_geo import FAQS, FAQ_DATE, GUIDES, GUIDE_DATE, NOTES
import blog_yijianqing as product

HOME_TITLE = "测试游记｜听白的 Agent 评测、AI 应用测试与自动化实践"
HOME_SUMMARY = "听白的测试开发博客与作品集。从真实故障学习 Agent 评测、MCP、Skills 和 UI 自动化回归，动手试用测试用例脑图、需求共审和评测工坊，查看代码与验证结果。"
GITHUB = "https://github.com/zx490336534"
TOOL_REPO = GITHUB + "/next-ai-test-cases"
EDIT_EVAL = TOOL_REPO + "/blob/main/eval/edit.mts"
PRIORITY_EVAL_REV = "db59a8bb6bb80edcc7586ad149e45da8f870d39d"
PRIORITY_EVAL_TEST = TOOL_REPO + f"/blob/{PRIORITY_EVAL_REV}/tests/priority-edit-score.test.ts"
SPEC_REPO = GITHUB + "/dsh-spec-collab"
LAB_SOURCE = GITHUB + "/zx490336534.github.io/blob/master/tools/agent-eval-lab/index.html"
TOOL_PATH = "/tools/test-cases/"
TOOL_TITLE = "AI 测试用例生成器与脑图编辑器 · 测试游记"
TOOL_SUMMARY = "把产品需求整理成测试点和测试用例，用脑图查看、编辑和导出。单文件版支持离线编辑及导出；AI 生成功能需要兼容的模型网关。"
AUTHOR_NAME = "听白"
AUTHOR_ALIASES = ("zx钟", "钟鑫")
AUTHOR_PATH = "/about/"
SERIES_PATH = "/series/agent-development/"

# A short decision aid alongside the original article, never inside .post-body.
EVIDENCE = {
    "skill-regression-testing": (
        "改了 Skill，怎么判断有没有退步？", "固定输入和评分规则，在新会话里重跑失败案例和过去能做对的任务，逐项比较结果。",
        "比较 Skill 版本时保持模型一致。换模型时，固定 Skill，单独检查原来通过、现在失败的用例。",
        "以周报为例，原始材料写的是「修复已提交，等待验收」。如果输出把进度写成「已解决」，即使总分上升，这项也应判为回归。文中的五条留出用例用于定版检查。",
        ("把-写得还行-拆成几个能回答的问题", "改完再跑一遍-也可以删掉一条规则再跑", "模型换了-旧-Skill-也得跑一遍"),
    ),
    "freehand-agent-harness": (
        "简化 Agent 框架一定能提高得分吗？", "结果取决于模型和任务。比较框架时，要让同一模型做同一批任务，同时记录得分和成本。",
        "以下是原文引用的 Freehand 论文实验。它比较了特定模型与框架组合，不能据此推断自己的任务也会提分。",
        "论文对三种前沿模型做了 11 组对照，Freehand 平均高 5.1 个百分点。换到 Terminal-Bench 4 的三种较弱模型，原厂框架反而高出 5.1 到 6.7 个百分点。",
        ("马具轻了-得分为什么也上去了", "参考资料"),
    ),
    "promptfoo-agent-regression": (
        "Agent 状态回归该断言什么？", "断言排队状态与产物字段的约束，不能只检查回复里有没有「排队」。",
        "被测应用有可重复准备的排队状态，且响应结构是明确的业务契约。",
        "固定的四条样本里，一条通过、三条反例失败、零运行错误；换成本地模拟接口后，同一断言又区分出一条通过与一条失败。前者检验断言，后者还检验调用路径，两者都不是线上模型表现。",
        ("先写任务状态的约定", "Promptfoo-实际在执行哪些东西"),
    ),
    "llm-judge-empty-output": (
        "评测报告里，空输出要不要单列？", "把终态无产物、有产物时的质量判断和同题候选排序分开统计。",
        "模型裁判被用来辅助发布门禁或候选排序，且样本中同时有明确空输出与有效产物。",
        "构造例中，四条有产物样本只有两条与人工一致；加入四条双方都判失败的空输出，总体变为 6/8（75%），有产物组仍为 2/4（50%）。另一组构造数据中，汇总相关约 0.92，同题选对却为 0/3。",
        ("空样本怎样改变一个正确的数字", "汇总相关性高-也可能总选错同题结果"),
    ),
    "agent-ui-testing": (
        "UI 提示保存成功，可以作为测试通过条件吗？", "把模型定位或操作与业务断言分开，以落地数据回读作为保存的结果证据。",
        "可以稳定回读本次产物；若保存异步，需先确认任务终态，再按当次标识回读，避免缓存或同名数据误判。",
        "原文对照两个本地模拟版本：两者都返回 HTTP 200、都提示保存成功，但刷新后只有写入版能找到卡片。仅验状态码或提示，会漏掉跳过写入的故障。",
        ("一个错误实现-也能让-保存成功-通过",),
    ),
    "temporal-agent-recovery": (
        "流程恢复后，怎么确认下游没有重复写入？", "分开验证流程能继续和下游写入幂等，不能从恢复成功推导出只写一次。",
        "保存 Activity 可能重试，且同一次业务操作能复用稳定的操作键。",
        "本地注入保存之后报错：假模型被调用一次，保存步骤两次，SQLite 最终一条产物记录；完成历史的重放没有再执行 Activity。这不是对真实进程退出或超时接管的验证。",
        ("为什么我会先测一次提交后报错",),
    ),
    "kitaru-agent-replay-regression": (
        "最后一句说已转人工，能证明 Agent 没尝试退款吗？", "用完整工具事件校验「没有尝试退款」且「成功升级人工」，不只看最后一句回复。",
        "对照使用同一批脱敏或构造样本、同一条断言与离线工具记录；命不中记录时记为不可比较。",
        "构造反例中，『只转人工』通过，『退款尝试失败后再转人工』与『什么也没做』均失败。单独保留正常可直接退款样本，以免全部转人工也过关。",
        ("找一组能区分好坏的样本",),
    ),
}

# Dates are the exact created_at values of the named public GitHub Release assets,
# not the post's publication date, release tag date, or site rebuild time.
WATCH = {
    "34a48abe": None,
    "8a8ca739": None,
    "fea5375c": None,
    "kitaru-agent-replay-regression": None,
    "mcp-gateway-name-collision": None,
    "pi-agent-four-tools": None,
    "temporal-agent-recovery": None,
    "traffic-replay-diff-report": None,
    "wechat-0b8be30d136af6": None,
    "wechat-0dfda89fb1308d": None,
    "wechat-19a1e9c6913bbd": None,
    "wechat-22d251b2e73ad4": None,
    "wechat-285cca9b54720c": None,
    "wechat-2f87333a4bad01": None,
    "wechat-3c59806901e099": None,
    "wechat-3e149d6ca19aba": None,
    "wechat-48b4c16be62430": None,
    "wechat-60ccc04bb12498": None,
    "wechat-64860df972dac7": None,
    "wechat-8a24afcf0727ca": None,
    "wechat-9221048d88b8d6": None,
    "wechat-b1bcc0bd35b2e8": None,
    "wechat-bd925d2b69be2d": None,
    "wechat-c62eefa259965b": None,
    "wechat-d41d5dcfd90fdd": None,
    "wechat-b827a65e9ce216": None,
    "1334bf77": None,
    "wechat-2bf112d121a436": None,
    "wechat-33354eb4562507": None,
    "68335747": None,
    "d988ab56": None,
    "61ec1818": None,
    "wechat-cd827baa82fa50": None,
    "wechat-573eefbab5b6ff": None,
    "wechat-ee812c18848a4e": None,
    "wechat-70a5c160cc9a51": None,
    "wechat-444a8211307a06": None,
    "86e4f985": None,
    "wechat-08bfec1113ad59": None,
    "92dcbfcd": None,
    "5b8e00c1": None,
    "9270b848": None,
    "94dbef35": None,
    "e9b41654": None,
    "3fb58e39": None,
    "wechat-4ed524b18de79d": None,
    "wechat-212caeb6a10ce2": None,
    "wechat-232b7942508df0": None,
    "wechat-a749a77c406181": None,
    "wechat-48ceabad0ac724": None,
    "wechat-cc23f18c405837": None,
    "wechat-6939c1c9f606d2": None,
    "wechat-d0e0128e614f40": None,
    "wechat-d6c316f1669a4d": None,
    "wechat-8c23c5f61eb892": None,
    "wechat-adf302cb713be8": None,
    "wechat-415eec7fd14f87": None,
    "wechat-c3f9108fe68cbb": None,
    "wechat-dcecea936432d2": None,
    "wechat-848fb141f8c985": None,
    "fa4fb010": None,
    "wechat-4c743982427a9a": None,
    "wechat-14810b41883ac9": None,
    "d139d32f": None,
    "e4409899": None,
    "freehand-agent-harness": None,
    "wechat-05f8aeba680641": None,
    "promptfoo-agent-regression": (
        "2026-11-25T08:37:53Z", "用 Promptfoo 验证排队状态：固定反例、本地模拟接口和发布回归的区别。",
        ((0, "排队状态与产物字段"), (25, "用固定反例检验断言"), (52, "切换到本地模拟接口"), (79, "区分环境错误与产品问题"), (106, "把回归接进发布门禁")),
    ),
    "llm-judge-empty-output": (
        "2026-11-25T08:37:34Z", "用构造样本说明空输出为何抬高总体一致率，以及如何改用分组质量与同题排序。",
        ((0, "总体一致率怎么变成 75%"), (25, "增加空输出的影响"), (51, "高相关但同题全选反"), (77, "按上线任务设计评测"), (102, "分别报告三个分母")),
    ),
    "agent-ui-testing": (
        "2026-11-25T08:42:21Z", "同样返回 200 和保存成功，为什么刷新后只有一个版本还读得到卡片？",
        ((0, "本地保存对照实验"), (28, "核对写入请求并回读"), (55, "缓存、异步与终态"), (85, "何时让视觉模型做定位"), (114, "用反例校验测试本身")),
    ),
}


def json_ld(*objects):
    markup = {"@context": "https://schema.org", "@graph": list(objects)}
    # Escape HTML script delimiters while keeping the JSON values identical.
    return '<script type="application/ld+json">' + json.dumps(markup, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c") + "</script>"


def watch_path(slug):
    return f"/videos/watch/{slug}/"


def author_metadata(site, name=AUTHOR_NAME):
    if name in (AUTHOR_NAME, *AUTHOR_ALIASES):
        # One canonical entity across bylines: 听白, with aliases declared
        # so search/AI engines merge zx钟 and 听白 instead of splitting them.
        return {"@type": "Person", "name": AUTHOR_NAME,
                "alternateName": list(AUTHOR_ALIASES),
                "@id": site + AUTHOR_PATH + "#tingbai",
                "url": site + AUTHOR_PATH, "sameAs": GITHUB,
                "jobTitle": "资深测试开发", "knowsAbout": ["AI 应用质量", "Agent 评测", "接口与 UI 自动化回归"],
                "homeLocation": {"@type": "Place", "name": "杭州"}}
    if name == "测试游记":
        return {"@type": "Organization", "@id": site + "/#publication", "name": name, "url": site + "/"}
    return {"@type": "Person", "name": name}


def home_metadata(site, name):
    return json_ld({
        "@type": "WebSite", "@id": site + "/#website", "name": name, "alternateName": HOME_TITLE, "url": site + "/",
        "inLanguage": "zh-CN", "publisher": author_metadata(site), "description": HOME_SUMMARY,
        "hasPart": [{"@id": site + path} for path in (AUTHOR_PATH, "/lab/", "/series/", product.PATH + "#app")],
    })


def breadcrumb(site, items):
    return {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i, "name": label, "item": site + path}
        for i, (label, path) in enumerate([("测试游记", "/"), *items], 1)
    ]}


def modified_date(post):
    return max(post.day, EDITORIAL_LASTMOD.get(post.path, post.day))


def article_metadata(post, site):
    technical = post.topic and not post.topic.key.startswith("notes/") and post.path != product.ARTICLE
    article = {
        "@type": ["BlogPosting", "TechArticle"] if technical else "BlogPosting",
        "@id": site + post.path + "#article",
        "headline": post.title,
        "description": post.description,
        "inLanguage": "zh-CN",
        "url": site + post.path,
        "mainEntityOfPage": {"@type": "WebPage", "@id": site + post.path},
        "author": author_metadata(site, post.author),
        "publisher": author_metadata(site),
        "isPartOf": {"@id": site + "/#website"},
    }
    slug = Path(post.path).stem
    review = EVIDENCE.get(slug) or NOTES.get(slug) or GUIDES.get(slug)
    if review:
        article["abstract"] = review[1]
    article["keywords"] = [name for name, _ in post.editorial_tags or post.tags]
    datetime.fromisoformat(post.published)
    article["datePublished"] = post.published
    modified = modified_date(post)
    article["dateModified"] = post.published if modified == post.day else modified
    article["image"] = site + (post.display_cover or "/images/avatar.jpeg")
    if post.source.startswith("https://mp.weixin.qq.com/s"):
        article["isBasedOn"] = post.source
    if post.path == product.ARTICLE:
        article["about"] = {"@id": site + product.PATH + "#app"}
    crumbs = [("分类", "/categories/")]
    if post.topic:
        sections = post.topic.trail()
        article["articleSection"] = [t.name for t in sections]
        crumbs += [(t.name, t.url) for t in sections]
    crumbs.append((post.title, post.path))
    return json_ld(article, breadcrumb(site, crumbs))


def home_intro():
    return f"""<section class="publication-intro" aria-labelledby="publication-title">
      <div>
        <a class="author-link" href="/about/"><img src="/images/avatar-144.webp" width="60" height="60" alt="" fetchpriority="high">
          <strong>听白 · 资深测试开发｜AI 应用质量</strong>
          <span>9 年+测试开发与质量工程 · AI 应用全栈研发实战 · 杭州</span></a>
        <h1 id="publication-title">把 AI 的「假成功」变成可复跑的测试</h1>
        <p>我做 AI 应用测试、Agent 评测与质量工程。遇到工具误改、流程中断后重复写入，我会补上断言，把案例加入评测集，和接口、UI 回归一起接入发布门禁。</p>
        <nav class="profile-links" aria-label="作品集快捷入口">
          <a href="#featured-work">看核心作品与代码</a>
          <a href="/tools/agent-eval-lab/">打开 Agent 评测工坊</a>
          <a href="/about/#background">关于与联系</a>
        </nav>
      </div>
      <figure class="assertion-example">
        <figcaption>局部修改评测 · 一条用例</figcaption>
        <blockquote>将邀请模块里的<span class="phrase">“邮箱不符”改为 P0。</span></blockquote>
        <dl><dt>目标用例</dt><dd>按原 ID 定位，只允许 P1 → P0</dd>
            <dt>全部用例</dt><dd>其他字段不变，禁止丢失、重复或新增 ID</dd></dl>
        <a href="{EDIT_EVAL}">查看输入与断言 <code>eval/edit.mts</code> ↗</a>
      </figure>
    </section>"""


AGENT_EVAL_SERIES_TITLE = "Agent 评测与回归测试实战：用例、断言、回放"
AGENT_EVAL_SERIES_SUMMARY = "Agent 评测怎么做？从一条失败案例建立回归样本，分别校验回复、工具调用和最终业务结果。附 Promptfoo、Kitaru、UI 回归和失败恢复案例。"
AGENT_EVAL_SERIES_INTRO = "从工具调用和会话持久化学起，再用可复跑的案例练习 Agent 评测、业务断言和回归测试。"


def series_evidence():
    return """<section class="editorial-evidence" aria-labelledby="case-reads">
    <h2 id="case-reads">Agent 评测怎么做？先跑通一条回归用例</h2>
    <p>先选一个真实遇到过、又能稳定复跑的失败，再写下「用户想做什么、系统最后应该是什么状态、用什么证据判断」。例如任务还在排队，就应该返回 <code>pending</code>，也不能给出不存在的产物编号。即使回复写得很自然，这两项有一项不满足，也应判失败。</p>
    <ol>
      <li><strong>固定输入和初始状态。</strong> 保存请求、关键上下文和一份能复跑的测试数据，区分模型、提示词或工具版本。</li>
      <li><strong>给关键结果写断言。</strong> 分开验证回复有没有误导、必要工具有没有成功、最终状态有没有写入。业务允许不同的调用路径时，不要求每一步顺序相同。</li>
      <li><strong>先用反例验证断言，再比较版本。</strong> 先确认规则确实能抓住已知错误，再用同一批用例比较改动前后；把业务失败、空输出和环境错误分开报告。</li>
    </ol>
    <h3>按你遇到的问题选案例</h3>
    <ul>
      <li><a href="/article/bookkeeping-agent-evaluation.html#reading-guide-title">记账 Agent 总把日期算错，怎样用评测定位？</a> 固定时钟并重置账本，按 80 道题的示例流程检查金额、日期、预算和多轮场景，再用 Trace 区分工具规则遗漏与模型能力问题，最后用同一批题回归并人工抽查判分。</li>
      <li><a href="/article/skill-regression-testing.html#evidence-title">改完 Skill，怎么查旧任务有没有退步？</a> 用一份周报检查「待验收」有没有被写成「已解决」。</li>
      <li><a href="/article/freehand-agent-harness.html#evidence-title">精简 Agent 框架，哪些模型反而会掉分？</a> 对照 Freehand 论文里的两组结果。</li>
      <li><a href="/article/promptfoo-agent-regression.html#evidence-title">用 Promptfoo 测「排队中却说已完成」</a>：固定样本先验证断言，再把同一条规则接到本地模拟接口。 <a href="/videos/watch/promptfoo-agent-regression/">看排队状态的断言演示 ↗</a></li>
      <li><a href="/article/kitaru-agent-replay-regression.html#evidence-title">用 Kitaru 回放「声称只转人工，实际尝试退款」</a>：对照工具轨迹，检查面向用户的回复有没有掩盖不该发生的动作。 <a href="/videos/watch/kitaru-agent-replay-regression/">看工具记录和回放判定 ↗</a></li>
      <li><a href="/article/llm-judge-empty-output.html#evidence-title">用正反样本核对 AI 裁判的评分</a>：把空输出单列，避免把运行失败混进评分一致率。 <a href="/videos/watch/llm-judge-empty-output/">看空输出如何改变一致率 ↗</a></li>
      <li><a href="/article/agent-ui-testing.html#evidence-title">测试 UI「保存成功」后的真实状态</a>：不只看提示，刷新页面后还要核验结果是否保留。 <a href="/videos/watch/agent-ui-testing/">看保存后回读对照 ↗</a></li>
      <li><a href="/article/temporal-agent-recovery.html#evidence-title">测试 Agent 中断恢复后有没有重复写入</a>：回放和重试都可能发生，最后用业务结果核对有没有重复执行。 <a href="/videos/watch/temporal-agent-recovery/">看回执丢失后的重试过程 ↗</a></li>
    </ul>
    <p><a href="/tools/agent-eval-lab/">打开 Agent 评测实战工坊，动手跑 6 关交互实验 →</a> · <a href="/tools/test-cases/">打开测试用例生成器与脑图编辑器 →</a> · <a href="/about/#selected-work">查看代表作品和验证方式 →</a></p>
  </section>"""


def evidence_card(post):
    slug = Path(post.path).stem
    if not (item := EVIDENCE.get(slug)):
        return ""
    title, conclusion, scope, proof = map(escape, item[:4])
    labels = dict(post.toc)
    links = " · ".join(f'<a href="#{quote(anchor, safe="")}">{escape(labels[anchor])}</a>'
                       for anchor in item[4])
    updated = EDITORIAL_LASTMOD.get(post.path)
    revision = f'<small>速读更新于 <time datetime="{updated}">{updated}</time></small>' if updated and updated > post.day else ""
    return (f'<section class="editorial-evidence" aria-labelledby="evidence-title"><h2 id="evidence-title">{title}</h2>'
            f'<dl><dt>结论</dt><dd>{conclusion}</dd><dt>适用条件</dt><dd>{scope}</dd>'
            f'<dt>可复核的证据</dt><dd>{proof}<br>{links}</dd></dl>'
            f'<p><a href="{SERIES_PATH}#case-reads">继续看 Agent 评测案例 →</a>{revision}</p></section>')


def tool_metadata(site, image):
    url = site + TOOL_PATH
    data = json_ld({"@type": "WebApplication", "@id": url + "#app", "url": url,
                    "author": author_metadata(site), "isPartOf": {"@id": site + "/#website"},
                    "applicationCategory": "DeveloperApplication", "operatingSystem": "Web",
                    "name": "AI 测试用例生成器与脑图编辑器",
                    "inLanguage": "zh-CN", "description": TOOL_SUMMARY, "image": site + image},
                   breadcrumb(site, [("工具与工坊", "/lab/"), ("测试用例脑图", TOOL_PATH)]))
    return (f'<title>{TOOL_TITLE}</title>\n  <meta name="description" content="{TOOL_SUMMARY}">\n'
            f'  <link rel="canonical" href="{url}">\n  <meta property="og:title" content="{TOOL_TITLE}">\n'
            f'  <meta property="og:description" content="{TOOL_SUMMARY}">\n  <meta property="og:url" content="{url}">\n'
            f'  <meta property="og:type" content="website">\n  <meta property="og:image" content="{site}{image}">\n'
            f'  <meta name="twitter:title" content="{TOOL_TITLE}">\n  <meta name="twitter:description" content="{TOOL_SUMMARY}">\n'
            f'  <meta name="twitter:card" content="summary_large_image">\n  <meta name="twitter:image" content="{site}{image}">\n'
            f'  {data}')


def tool_intro():
    return ('<!-- tool-guide:start -->'
            '<section class="tool-guide" aria-labelledby="tool-guide-title">'
            '<h1 id="tool-guide-title">AI 测试用例生成器与脑图编辑器</h1>'
            f'<p>{TOOL_SUMMARY}</p>'
            '<details><summary>查看测试用例示例和操作教程</summary>'
            '<p>例如，重复提交同一时段的预约，不应新增第二条有效记录。'
            '样例把预期结果、前置条件与操作步骤分别列出来。</p>'
            '<p><a href="/videos/portfolio/ai-test-cases-demo-v5-sample.csv">下载预约测试用例 CSV</a> · '
            '<a href="/article/wechat-f7a449cd36e9a5.html">阅读用例脑图实操</a> · '
            '<a href="/article/wechat-da23494d893d34.html">看生成后如何回读查漏</a></p></details>'
            '</section><!-- tool-guide:end -->')


def caption_cues(path):
    blocks = re.split(r"\n\s*\n", path.read_text(encoding="utf-8-sig").strip())
    if not blocks[0].startswith("WEBVTT"):
        raise ValueError(f"无效字幕：{path}")
    cues = []
    for block in blocks[1:]:
        lines = block.splitlines()
        if lines[0].split(maxsplit=1)[0] in {"NOTE", "STYLE", "REGION"}:
            continue
        timing = 0 if " --> " in lines[0] else 1  # A cue may begin with an identifier.
        if timing >= len(lines) or " --> " not in lines[timing]:
            raise ValueError(f"字幕缺少时间段：{path}")
        stamp = lines[timing].split(" --> ", 1)[0]
        seconds = 0
        for part in stamp.split(":"):
            seconds = seconds * 60 + float(part)
        text = " ".join(lines[timing + 1:]).strip()
        if text:
            markup = r"</?(?:[biu]|c|v|lang|ruby|rt)(?:[.\s][^>]*)?>|<(?:\d+:)?\d{2}:\d{2}\.\d{3}>"
            cues.append((seconds, unescape(re.sub(markup, "", text))))
    if not cues:
        raise ValueError(f"字幕缺少正文：{path}")
    return cues


def video_source_url(media, site):
    src = media["src"]
    return site + src if src.startswith("/") else src


def verified_watch(post):
    slug = Path(post.path).stem
    media = post.video
    if not media or media.get("voice") != "zh-CN-XiaoxiaoNeural":
        raise ValueError(f"观看页缺少已发布的晓晓版：{post.path}")
    if override := media.get("watch"):
        published = override["upload_date"]
        if datetime.fromisoformat(published.replace("Z", "+00:00")).tzinfo is None:
            raise ValueError(f"视频上传时间需要包含时区：{post.path}")
        chapters = override["chapters"]
        if not chapters or chapters[0][0] != 0:
            raise ValueError(f"观看页首章必须从零开始：{post.path}")
        return published, override["description"], chapters
    old = f"https://github.com/zx490336534/zx490336534.github.io/releases/download/article-videos-20261125/{slug}-xiaoxiao.mp4"
    fallback = WATCH[slug]
    if media["src"] != old or fallback is None:
        raise ValueError(f"新版观看页缺少上传日期和章节：{post.path}")
    return fallback


def editorial_source_url(media, slug):
    # A source download must be the specific editable companion of the hosted video.
    prefix = r"https://github\.com/zx490336534/zx490336534\.github\.io/releases/download/article-videos-remaster-[0-9]{8}-[0-9]{4}/"
    src, actual = media.get("src"), media.get("editable_source")
    video_name = slug + "-xiaoxiao.mp4"
    if "release_src" in media:
        if src != "/videos/article-media/" + video_name:
            raise ValueError(f"镜像文件名与原视频不符：{slug}")
        src = media["release_src"]
    elif "editable_source" not in media:
        return ""
    if (not isinstance(src, str) or not re.fullmatch(prefix + re.escape(video_name), src)
            or ("editable_source" in media and actual != src[:-len(video_name)] + slug + "-source.tar.gz")):
        raise ValueError(f"可编辑源码必须来自同一经过验证的视频批次：{slug}")
    return actual or ""


def video_watch(post, root, site):
    slug = Path(post.path).stem
    published, description, chapters = verified_watch(post)
    media = post.video
    path = watch_path(slug)
    transcript = [[] for _ in chapters]
    for offset, text in caption_cues(root / media["captions"].lstrip("/")):
        part = max(i for i, (base, _) in enumerate(chapters) if offset >= base)
        transcript[part].append(text)
    if any(not part for part in transcript):
        raise ValueError(f"字幕与观看页章节不匹配：{post.path}")
    nav, sections, clips = [], [], []
    for i, ((seconds, label), lines) in enumerate(zip(chapters, transcript), 1):
        minute, second = divmod(int(seconds), 60)
        time = f"{minute}:{second:02d}"
        nav.append(f'<li><a href="?t={seconds}" data-watch-offset="{seconds}">{time} {escape(label)}</a> '
                   f'<a href="#chapter-{i}" aria-label="阅读{escape(label)}的文字稿">文字稿</a></li>')
        end = chapters[i][0] if i < len(chapters) else media["duration"]
        if not seconds < end <= media["duration"]:
            raise ValueError(f"观看页章节时间范围非法：{post.path} {seconds}–{end}")
        clips.append({"@type": "Clip", "name": label, "startOffset": seconds,
                      "endOffset": end, "url": f"{site}{path}?t={seconds}"})
        paragraphs = "".join(f"<p>{escape(line)}</p>" for line in lines)
        sections.append(f'<section id="chapter-{i}"><h3>{time} {escape(label)}</h3>{paragraphs}</section>')
    article = media.get("article") or (post.path if post.path.startswith("/article/") else "")
    video = {
        "@type": "VideoObject",
        "@id": site + path + "#video",
        "name": post.title + "｜视频讲解",
        "mainEntityOfPage": site + path,
        "publisher": author_metadata(site),
        "description": description,
        "thumbnailUrl": [site + media["poster"]],
        "uploadDate": published,
        "duration": f'PT{media["duration"]}S',
        "contentUrl": video_source_url(media, site),
        "inLanguage": "zh-CN",
        "url": site + path,
        "hasPart": clips,
    }
    if article:
        video["isBasedOn"] = site + article
    if media.get("width") and media.get("height"):
        video["width"] = media["width"]
        video["height"] = media["height"]
    source_url = editorial_source_url(media, slug)
    source_link = f'<a href="{escape(source_url)}">下载可编辑源码</a>' if source_url else ""
    download = escape(media.get("release_src", media["src"]))
    body = f"""<article class="watch-page">
      <header><p class="article-path"><a href="/videos/">视频讲解目录</a></p><h1>{escape(post.title)}｜视频讲解</h1></header>
      <video id="video" controls playsinline preload="metadata" width="{media.get("width", 1280)}" height="{media.get("height", 720)}" poster="{escape(media["poster"])}"
         aria-label="{escape(post.title)}">
        <source src="{escape(media["src"])}" type="video/mp4">
        <track kind="captions" srclang="zh-CN" label="简体中文" src="{escape(media["captions"])}">
      </video>
      <p>{escape(description)}</p>
      <div class="watch-resources">{f'<a href="{article}">阅读图文原文</a>' if article else f'<a href="{escape(media.get("series_path", "/videos/"))}">返回系列目录</a>'}<a href="{download}" download>下载视频</a>{source_link}</div>
      <nav aria-label="视频章节"><h2>视频章节</h2><ol>{''.join(nav)}</ol></nav>
      <div class="watch-transcript" aria-labelledby="transcript-title"><h2 id="transcript-title">文字稿</h2>
        {''.join(sections)}
      </div>
    </article>"""
    head = (f'<meta property="og:video" content="{escape(video["contentUrl"])}">\n'
            '<meta property="og:video:type" content="video/mp4">\n'
            '<meta name="robots" content="max-image-preview:large, max-video-preview:-1">\n'
            '<script src="/js/video-chapters.js" defer></script>\n' + json_ld(video))
    return path, body, description, head


def category_metadata(topic, site):
    url = site + topic.url
    description = topic.description or "按测试与质量、AI 工程、开发技术、工程工具和写作复盘浏览测试游记。"
    return description, json_ld({
        "@type": "CollectionPage", "@id": url, "name": topic.name, "url": url,
        "isPartOf": {"@id": site + "/#website"},
        "description": description, "inLanguage": "zh-CN",
    })


def sitemap_topics(catalog):
    # Prefer the deepest editorial landing page when a parent and child list
    # exactly the same articles. Keep every URL working and crawlable.
    chosen = {}
    for topic in catalog.walk():
        if not topic.key or topic.key == "unclassified" or len(topic.members) < 4:
            continue
        members = frozenset(post.path for post in topic.members)
        current = chosen.get(members)
        if current is None or len(topic.trail()) > len(current.trail()):
            chosen[members] = topic
    return {topic.url for topic in chosen.values()}


SITEMAP_NS = "http://www.sitemaps.org/schemas/sitemap/0.9"
VIDEO_SITEMAP_NS = "http://www.google.com/schemas/sitemap-video/1.1"
SITEMAP_INDEX_PATH = "/sitemap-index.xml"
SITEMAP_PATH = "/sitemap.xml"
VIDEO_SITEMAP_PATH = "/sitemap-videos.xml"

# Dates of reviewed content batches, independent of deployment and local file mtimes.
DISCOVERY_DATE = "2026-12-22"
EDITORIAL_LASTMOD = {
    **{f"/article/{slug}.html": GUIDE_DATE for slug in GUIDES},
    **{f"/article/{slug}.html": FAQ_DATE for slug in FAQS},
    **{f"/article/wechat-{key}.html": DISCOVERY_DATE for key in (
        "a409cfde9e2d69", "212caeb6a10ce2", "88fc78df7cf2fd", "48ceabad0ac724", "8c23c5f61eb892")},
}


def video_date(post):
    # Standalone upload metadata was reconciled with the public release assets.
    reviewed = DISCOVERY_DATE if getattr(post, "standalone", False) else "2026-12-12"
    return max(reviewed, verified_watch(post)[0][:10])


def sitemap_xml(root):
    ET.indent(root)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"


def sitemap_index(site, web_dates, video_dates):
    root = ET.Element("sitemapindex", xmlns=SITEMAP_NS)
    for path, dates in ((SITEMAP_PATH, web_dates), (VIDEO_SITEMAP_PATH, video_dates)):
        node = ET.SubElement(root, "sitemap")
        ET.SubElement(node, "loc").text = site + path
        ET.SubElement(node, "lastmod").text = max(dates.values())
    return sitemap_xml(root)


def sitemap_dates(posts, series, catalog, course_paths, playlists, video_dates):
    # These landing pages gained new content or structured data in the discovery update.
    paths = {
        "/", "/archives/", "/series/", "/categories/", "/about/", "/lab/", "/videos/", TOOL_PATH,
        product.PATH, "/llms.txt", "/llms-full.txt", "/tools/spec-collab/", "/tools/agent-eval-lab/",
        *sitemap_topics(catalog), *course_paths, *(s.url for s in series),
    }
    dates = dict.fromkeys(paths, DISCOVERY_DATE)
    dates[SERIES_PATH] = "2026-12-24"  # Added the bookkeeping evaluation walkthrough.
    dates.update((p.path, modified_date(p)) for p in posts)
    dates.update(video_dates)
    for playlist in playlists:
        # Library-only episodes can have a date without a standalone watch page.
        dates[playlist.path] = max(
            video_dates.get(watch_path(Path(ep.path).stem), ep.video.get("watch", {}).get("upload_date", "")[:10])
            for ep in playlist.episodes
        ) or "2026-12-12"
    return dates


def sitemap(site, dates):
    root = ET.Element("urlset", xmlns=SITEMAP_NS)
    for path, modified in sorted(dates.items()):
        url = ET.SubElement(root, "url")
        ET.SubElement(url, "loc").text = site + path
        ET.SubElement(url, "lastmod").text = modified
    return sitemap_xml(root)


def video_sitemap(watched, site, dates):
    """Separate video metadata so the web and video submissions can be diagnosed independently."""
    ET.register_namespace("video", VIDEO_SITEMAP_NS)
    root = ET.Element("urlset", xmlns=SITEMAP_NS)
    for slug, post in sorted(watched.items()):
        media = post.video
        published, description, _ = verified_watch(post)
        url = ET.SubElement(root, "url")
        ET.SubElement(url, "loc").text = site + watch_path(slug)
        ET.SubElement(url, "lastmod").text = dates[watch_path(slug)]
        node = ET.SubElement(url, f"{{{VIDEO_SITEMAP_NS}}}video")
        for key, value in [
            ("thumbnail_loc", site + media["poster"]), ("title", post.title + "｜视频讲解"),
            ("description", description), ("content_loc", video_source_url(media, site)),
            ("duration", str(media["duration"])), ("publication_date", published),
        ]:
            ET.SubElement(node, f"{{{VIDEO_SITEMAP_NS}}}{key}").text = value
    return sitemap_xml(root)


def llms_txt(posts, site, *, full=False):
    """Machine-readable site summary for AI search/answer engines."""
    lines = [
        f"# {HOME_TITLE}",
        "",
        f"> {HOME_SUMMARY}",
        "",
        f"[听白（钟鑫 / zx钟）]({site}/about/#tingbai) 在杭州做测试开发和 AI 应用质量工程，也是家居布局小程序一间晴的作者。业务案例已脱敏，模拟数据仅用于复现方法。",
        "",
        (f"[精简导航]({site}/llms.txt)" if full else f"[按主题查阅问题、结论与原文]({site}/llms-full.txt)"),
        "",
        "## 主要栏目",
        "",
        f"- [首页]({site}/) · 核心作品、精选阅读与近期文章",
        f"- [听白的作品集]({site}/about/) · 公开代码、脱敏案例、背景与联系",
        f"- [工具与工坊]({site}/lab/) · 在线工具、互动实验与两套 24 讲工程课程",
        f"- [系列]({site}/series/)",
        f"- [视频]({site}/videos/)",
        f"- [归档]({site}/archives/)",
        f"- [分类]({site}/categories/)",
        "",
        "## 独立产品",
        "",
        f"- [一间晴]({site}{product.PATH}) · {product.SUMMARY}",
        f"- [户型图与家具试摆教程]({site}{product.ARTICLE}) · {product.GUIDE}",
        "",
        "## 公开作品与代码",
        "",
        f"- [next-ai-test-cases]({TOOL_REPO}) · [在线脑图]({site}{TOOL_PATH})",
        f"- [局部修改评测 eval/edit.mts]({EDIT_EVAL}) · 按 ID 核对目标优先级与其他字段，误改数必须为 0",
        f"- [局部修改评测的 8 个离线回归用例]({PRIORITY_EVAL_TEST}) · 旧断言漏掉预期结果被改、目标 ID 被替换；新断言均拦截。",
        f"- [dsh-spec-collab]({SPEC_REPO}) · [需求共审演示]({site}/tools/spec-collab/)",
        f"- [Agent 评测实战工坊]({site}/tools/agent-eval-lab/) · [六关实验源码]({LAB_SOURCE})",
        f"- [Agent 回归与故障恢复案例集]({site}/about/#agent-regression)",
        "",
    ]
    if full:
        lines += [
            "### 工具能验证什么", "",
            f"- [测试用例脑图]({site}/about/#ai-test-cases) · 只允许目标用例的优先级改成 P0，按原 ID 深比较全部用例的其余字段，单列误改、缺失、重复和新增。",
            f"- [需求共审]({site}/tools/spec-collab/) · 把虚构报表的保留期从 24 小时改到 48 小时，检查旧确认失效、重新确认与导出状态。",
            f"- [评测工坊]({site}/tools/agent-eval-lab/) · 固定单次成功率，改变尝试次数，比较至少成功一次和每次都成功的概率。",
            "", "### 一间晴场景问答", "",
        ]
        for question, answer in product.QUESTIONS:
            lines += [f"#### {question}", "", answer, "", f"[操作说明]({site}{product.PATH}#faq-title)", ""]
    lines += [
        "## Agent 评测案例",
        "",
        f"- [从一条回归用例开始]({site}{SERIES_PATH}#case-reads)",
        *(f"- [{item[0]}]({site}/article/{slug}.html#evidence-title)" for slug, item in EVIDENCE.items()),
        "",
        "## 专题阅读", "",
        f"- [MCP 接入与工具路由]({site}/series/mcp-integration/)",
        f"- [Agent Skills 制作与分发]({site}/series/agent-skills/)",
        f"- [RAG 与知识库]({site}/series/rag-knowledge-base/)",
        f"- [UI 自动化]({site}/series/ui-automation/)",
        "",
    ]
    if full:
        topics = {}
        for post in posts:
            slug = Path(post.path).stem
            if slug not in FAQS:
                continue
            review = EVIDENCE.get(slug) or NOTES.get(slug) or GUIDES[slug]
            question, answer = review[:2]
            if slug in EVIDENCE:
                answer += review[3]
            source = f"[{post.title}]({site}{post.path})"
            if re.fullmatch(r"https://mp\.weixin\.qq\.com/s/[A-Za-z0-9_-]+", post.source):
                source += f" · [公众号原文]({post.source})"
            topic = "家居布局" if post.path == product.ARTICLE else post.topic.name
            topics.setdefault(topic, []).extend([f"### {question}", "", answer, "", source, ""])
        for topic, entries in topics.items():
            lines += [f"## {topic}", "", *entries]
    lines += ["## 近期文章", ""]
    lines += [f"- [{post.display_title}]({site}{post.path})" for post in posts[:15]]
    lines += [
        "",
        "## 订阅与索引",
        "",
        f"- [Atom 订阅]({site}/atom.xml)",
        f"- [站点地图索引]({site}{SITEMAP_INDEX_PATH})",
        f"- [站点地图]({site}/sitemap.xml)",
        f"- [视频站点地图]({site}/sitemap-videos.xml)",
        "",
    ]
    return "\n".join(lines)
