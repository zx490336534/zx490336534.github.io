# /// script
# requires-python = ">=3.11"
# dependencies = ["beautifulsoup4==4.15.0", "lxml==6.1.3", "nh3==0.3.8"]
# ///
"""Render the published HTML archive in place: uv run scripts/build_blog.py."""

import argparse
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from html import escape, unescape
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, quote, unquote, urlsplit
import xml.etree.ElementTree as ET

from bs4 import BeautifulSoup
import nh3

import blog_discovery as discovery
import blog_geo as geo
import blog_portfolio as portfolio
import blog_read_next as read_next
import blog_video_series as video_series
import blog_yijianqing as product
from blog_code import repair_python_spaces
from build_public_courses import build_courses, public_course_paths

from blog_series import article_navigation, cards as series_cards, catalog_page, chapter_title, load_series, position_link, series_page
from blog_topics import Topic, browser_page, links as taxonomy_links, read_catalog, topic_trail

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://www.zhongxin.website"
UMAMI_WEBSITE_ID = "1b24a540-f89e-43de-bf0f-d783133d4a28"
NAME = "测试游记"
GISCUS_REPO = "zx490336534/zx490336534.github.io"
GISCUS_REPO_ID = "MDEwOlJlcG9zaXRvcnkzNDQwOTE0MTc="
GISCUS_CATEGORY = "文章评论"
GISCUS_CATEGORY_ID = "DIC_kwDOFIJrGc4DL60Q"
DESCRIPTION = "听白的资深测试开发与 AI 应用质量作品集，记录 Agent 评测、自动化回归与质量工程实践。"
ALLOWED_TAGS = set("a abbr b blockquote br caption code col colgroup dd del details div dl dt em figcaption figure h1 h2 h3 h4 h5 h6 hr i img kbd li mark ol p pre s section small span strong sub summary sup table tbody td th thead tfoot tr u ul".split())
ALLOWED_ATTRIBUTES = {
    "*": {"id", "class"}, "a": {"href", "title"},
    "img": {"src", "alt", "width", "height", "loading", "decoding", "referrerpolicy"},
    "td": {"rowspan", "colspan"}, "th": {"rowspan", "colspan", "scope"},
    "ol": {"start", "reversed"}, "li": {"value"}, "details": {"open"},
}


def html(value):
    return escape(str(value), quote=True)


def normalized_path(value):
    path = unquote(urlsplit(value).path)
    return quote(path, safe="/!$&'()*+,-.;=:@_")


def compact(text):
    return " ".join(text.split())


def wechat_summary(description, body_text):
    # Page metadata can spell out line breaks. Preserve escapes used in the article itself.
    return re.sub(r"(?:\\x0[ad])+", lambda m: m[0] if m[0] in body_text else " ", description, flags=re.I)


@dataclass
class Post:
    path: str
    title: str
    published: str
    body: str
    description: str
    categories: list = field(default_factory=list)
    tags: list = field(default_factory=list)
    source: str = ""
    cover: str = ""
    toc: list = field(default_factory=list)
    search_text: str = ""
    legacy_comments: bool = False
    author: str = "听白"
    topic: Topic | None = None
    editorial_tags: list = field(default_factory=list)
    display_cover: str = ""
    numbered_title: str = ""
    video: dict | None = None
    series_link: dict | None = None

    @property
    def display_title(self):
        return self.numbered_title or self.title

    @property
    def day(self):
        return self.published[:10]


# These imported assets contain only the red, amber and green window chrome,
# not code or an explanatory diagram. Do not remove other media nested in pre.
IMPORTED_TERMINAL_CHROME = frozenset({
    "/images/blog-media/a8caa098c6013fad3359.svg",
    "/images/blog-media/6bee641bf5dd2e7dc46d.svg",
})


def prepare_body(body, title):
    # Imported WeChat lists sometimes include a printed marker next to the native one.
    for item in body.select("ul.list-paddingleft-1 > li"):
        first = item.find(string=lambda text: text.strip())
        if first and first.find_parent("li") is item and not first.find_parent(["pre", "code"]):
            content = re.sub(r"^\s*•(?:\s+|$)", "", first, count=1)
            if content != first:
                first.replace_with(content)
    for block in body.select("pre"):
        repair_python_spaces(block)
    for image in body.select("pre img[src]"):
        if urlsplit(image["src"]).path not in IMPORTED_TERMINAL_CHROME:
            continue
        parent = image.parent
        image.decompose()
        while parent.name == "span" and not parent.attrs and not parent.contents:
            empty = parent
            parent = empty.parent
            empty.decompose()
    first = body.find(re.compile(r"^h[1-6]$"))
    if (first and first is body.find(recursive=False)
            and compact(first.get_text(" ", strip=True)).casefold() == title.casefold()):
        if first.get("id"):
            first.name = "span"
            first.clear()
        else:
            first.decompose()
    # The article shell owns its H1; imported H1s remain as named body sections.
    for heading in body.find_all("h1"):
        heading.name = "h2"
    headings = []
    ids = {node['id'] for node in body.find_all(id=True)}
    for heading in body.find_all(re.compile(r"^h[1-6]$")):
        label = compact(heading.get_text(" ", strip=True))
        if not label:
            continue
        if not heading.get("id"):
            base = re.sub(r"[^\w-]+", "-", label).strip("-") or "section"
            anchor = base
            suffix = 2
            while anchor in ids:
                anchor = f"{base}-{suffix}"
                suffix += 1
            heading["id"] = anchor
            ids.add(anchor)
        if heading.name in {"h1", "h2", "h3"}:
            headings.append((heading["id"], label))
    for table in body.find_all("table"):
        if table.find_parent("figure", class_="highlight") or table.find_parent(class_="table-scroll"):
            continue
        wrapper = body.new_tag("div", attrs={"class": "table-scroll", "tabindex": "0", "role": "region", "aria-label": "数据表格"})
        table.wrap(wrapper)
    for image in body.find_all("img", src=True):
        gif = re.fullmatch(r"/images/blog-media/([a-f0-9]+)\.gif", image["src"])
        if gif:
            media = f"/videos/blog-media/{gif[1]}"
            if all((ROOT / (media[1:] + ext)).is_file() for ext in (".mp4", ".webp")):
                attrs = {key: image[key] for key in ("id", "width", "height") if key in image.attrs}
                attrs.update({"class": "inline-demo", "src": media + ".mp4", "poster": media + ".webp",
                              "aria-label": image.get("alt") or "正文操作演示", "controls": "", "playsinline": "",
                              "preload": "none", "loading": "lazy"})
                image.replace_with(body.new_tag("video", attrs=attrs))
                continue
        image["loading"] = "lazy"
        image["decoding"] = "async"
        image.attrs.setdefault("alt", "")
        if not image.has_attr("width") and (size := portfolio.dimensions(image["src"], ROOT)):
            image["width"], image["height"] = map(str, size)
        if (urlsplit(image["src"]).hostname or "").endswith(".sinaimg.cn"):
            image["referrerpolicy"] = "no-referrer"
    return headings



# Reviewed summaries for posts whose old excerpts were truncated or link-heavy.
ARTICLE_DESCRIPTIONS = {
    "agents-md-to-lint-and-tests": "AGENTS.md 规则越写越长怎么办？用近两千行写作规范拆解三类规则，把机械检查交给 Lint、类型和测试，保留需要判断的经验。附对照实验设计与误删风险。",
    "wechat-6f37e7e7fa04c4": "用 pytest fixture 管理浏览器和测试状态，用参数化和用例编号组织多组 Web 测试，再用 Allure 查看报告。包含 2018 年示例的 Selenium 版本提示。",
    "16c0776c": "用 awk 按测试人员统计日志中的用例通过数和失败数，再按 ERROR 和 CRITICAL 等级汇总。通过 BEGIN、条件规则和 END 生成表格报告。",
    "wechat-4810ecd375e281": "用 LangChain 按段落、中文标点、Token 或 Markdown 标题切分知识库文档，理解块大小和重叠怎么选，并用检索召回率检查切分效果。",
    "wechat-052d19ca6fdffa": "在 Django 接口管理平台里，用 JSON Schema 声明接口返回的数据结构，了解它和逐字段编写断言的区别，以及如何从样例生成结构初稿。",
    "wechat-1237d7e55a11d7": "用桌面应用小样对比 WebdriverIO、Selenium、Playwright 和 Puppeteer 的 Electron 测试方式。本文是当时的选型笔记，不是最新版本兼容表。",
    "wechat-34343e464a4913": "用 Python 例子理解选择排序、冒泡排序、插入排序和快速排序，比较各自的实现思路与时间复杂度。",
    "wechat-3ba898d5b50563": "用 concurrent.futures 的例子理解 Future、线程池和进程池，区分阻塞 I/O 与需要并行计算的任务。",
    "wechat-5e848e31670dac": "用 SQLAlchemy 把 Python 类映射为数据库表，练习连接数据库、创建表和使用会话增删改查。",
    "wechat-a26c4a10a2c674": "在接口自动化中，用 Pydantic 验证返回字段的类型、字段之间的规则以及嵌套数据，而不是只断言 HTTP 状态码。",
    "wechat-a3f20f2ac05894": "对照鸭子类型、抽象基类和虚拟子类，理解 Python 如何判断对象能否支持某类操作。",
    "wechat-aa4557bd7f5116": "从继承 dict 的例子看覆盖方法为何可能不生效，再理解 Python 多重继承中的方法解析顺序和混入类。",
    "wechat-b65b2b047c0169": "看 Spec Kit 如何把功能要求整理成规格、实现计划和任务，并了解这套规格驱动流程的取舍。",
    "wechat-cb23738a6398e5": "用 LangChain 输出解析器把模型响应解析为 JSON 测试用例，查看如何描述目标格式并检查运行结果。",
    "wechat-d84cc2817f5da3": "从简单函数装饰器学起，理解装饰器何时执行，再看缓存、单分派、叠放和带参数装饰器的例子。",
    "wechat-f5420f237f80dc": "用一个工作流区分提示词、Agent Skills 和 MCP：一次性说明、可重复使用的流程，以及与外部工具和数据的连接。",
    "promptfoo-agent-regression": "用 Promptfoo 把 Agent 假完成做成回归测试：排队时 status 须为 pending 且不带 assetId。四条固定样本 1 过 3 挂，同一断言再检查真实服务回复。",
    "mcp-gateway-name-collision": "两个 MCP 服务暴露同名工具 search 时，网关用 docs__search、catalog__search 这类公开名路由，列表精简后调用时仍要检查权限。",
    "kitaru-agent-replay-regression": "用 Kitaru 回放 Agent 失败轨迹做回归测试：280 美元退款请求越过 200 美元审批门槛时，检查完整工具事件，确认没有尝试退款且成功转人工。",
    "skill-regression-testing": "改完 Skill 怎么验证真的变好了：把失败案例和旧任务攒成固定用例，开新会话重跑，逐项判通过或失败，并留出用例做定版检查。",
    "agent-ui-testing": "UI 自动化保存判定：接口返回 200、页面提示保存成功仍可能没写入。用 Playwright 按保存 ID 回读数据，区分模型定位与业务断言。",
    "pi-agent-four-tools": "Pi Agent 默认只给 read、edit、write、bash 四个工具。看它怎样跑完一次单测修复，何时该加扩展，以及切换会话分支后文件改动还在不在。",
    "llm-judge-empty-output": "LLM 裁判一致率被空输出灌高：有产物样本 2/4，混入空输出后总体到 87.5%。评测报告应把交付失败、质量判断和同题排序分开统计。",
    "wechat-2499cfc9d36cbb": "给 AI Agent 做评测方案：代码规则为主、AI 判断为辅，检查路由、工具调用、内容与意图识别，样本用 JSONL 同步到 Langfuse 数据集。",
    "freehand-agent-harness": "Freehand 论文对照：固定 30 秒超时的框架一次任务查了 334 次进度；前沿模型用轻框架平均高 5.1 个百分点，弱模型结论反转。",
    "wechat-9bd0c980eeb7a6": "用 fastapi_mcp 把 FastAPI 路由发布为 MCP 工具：多组工具按路径分组挂载，参数说明自动生成，但分组不代替身份验证与访问控制。",
    "temporal-agent-recovery": "Temporal 让 Agent 任务崩溃后接着跑：按执行历史恢复流程，保存步骤重试两次靠操作键幂等，数据库最终只有一条记录。",
    "wechat-d41d5dcfd90fdd": "ELI5 是用没有背景知识的人也能懂的方式解释复杂主题。看五份中文交互 HTML 图解，了解怎样保留原文条件、设计有效操作并核对结果。",
    "wechat-66d4145e032f8d": "用 Claude Code 的 skill-creator 从需求编写 SKILL.md，设计测试用例检查实际输出，再根据评估结果调整触发描述。",
    "wechat-bb128e42936bb4": "一种 MCP 工具动态路由设计：先用语义检索发现相关工具，再按需读取参数定义、发起调用，避免把所有工具一次性塞进模型上下文。",
    "a0016df5": "用示例区分 JSON 对象、数组、字符串、数字、布尔值和 null，了解如何检查引号与转义，并用 JSON Schema 验证字段类型和必填项。",
    "2f8cb43e": "在 Jenkins 中配置 JDK、Maven 和 Allure，拉取项目代码、运行 Java 自动化测试，并发布 Allure 测试报告。",
    "wechat-cb4d246838b3d7": "以柠檬班 AITS 的公开演示为例，推测 AI 测试平台如何组织知识库、生成和人工复核用例，以及串联接口与 UI 自动化。",
}


def read_post(path):
    page = BeautifulSoup(path.read_text(), "lxml")
    body = page.select_one(".post-body")
    title = page.select_one(".post-title")
    published = page.select_one('time[itemprop~="datePublished"]')
    if body is None or title is None or published is None:
        raise ValueError(f"缺少正文、标题或日期 {path.name}")
    description = page.select_one('meta[name="description"]')
    source = page.select_one("a.source-link")
    cover = page.select_one('meta[name="blog-cover"]')
    author = page.select_one(".post-author")
    tag_metadata = page.select_one(".legacy-tags") or page.select_one(".post-tags")
    # Published articles are also build inputs. Read the topic before adding the series prefix again.
    title = title.get("data-topic-title") or title.get_text(strip=True)
    toc = prepare_body(body, title)
    body_text = compact(body.get_text(" ", strip=True))
    summary = description.get("content", "") if description else ""
    if source and urlsplit(source["href"]).hostname == "mp.weixin.qq.com":
        summary = wechat_summary(summary, body_text)
    summary = compact(summary)
    if summary.startswith(title + " "):
        summary = summary[len(title):].strip()
    return Post(
        "/" + path.relative_to(ROOT).as_posix(), title, published["datetime"],
        body.decode_contents().strip(),
        ARTICLE_DESCRIPTIONS.get(path.stem, summary or body_text[:150]),
        [(a.get_text(strip=True), normalized_path(a["href"])) for a in page.select(".post-category a[href]")],
        [(a.get_text(strip=True).removeprefix("#").strip(), normalized_path(a["href"])) for a in (tag_metadata.select("a[href]") if tag_metadata else [])],
        source["href"] if source else "", cover["content"] if cover else "", toc,
        body_text, bool(page.select_one("#disqus_thread")),
        author.get_text(strip=True) if author else "听白",
    )


def wechat_source_identity(url):
    source = urlsplit(url)
    if source.scheme != "https" or source.netloc != "mp.weixin.qq.com":
        return None
    if re.fullmatch(r"/s/[A-Za-z0-9_-]+/?", source.path):
        return ("short", source.path.rstrip("/"))
    if source.path.rstrip("/") != "/s" or not source.query:
        return None
    query = parse_qs(source.query, keep_blank_values=True)
    fields = (query.get("__biz", []), query.get("mid", []) + query.get("appmsgid", []),
              query.get("idx", []) + query.get("itemidx", []))
    if all(len(values) == 1 and values[0] for values in fields):
        return ("message", *(values[0] for values in fields))
    # Some shared links use an opaque query. Only the identical query proves a match.
    return ("opaque", source.query)


def import_posts(path, posts):
    existing = {post.path: post for post in posts}
    seen = set()
    for item in json.loads(path.read_text()):
        route = item['path']
        if not re.fullmatch(r"/article/[a-z0-9-]+\.html", route):
            raise ValueError(f"不支持的文章地址 {route}")
        if route in seen:
            raise ValueError(f"同一批导入中出现重复文章地址 {route}")
        seen.add(route)
        source = wechat_source_identity(item["source"])
        if source is None:
            raise ValueError(f"无效的公众号原文地址 {route}")
        published = item['published']
        date.fromisoformat(published[:10])
        previous = existing.get(route)
        if previous:
            if previous.source:
                if wechat_source_identity(previous.source) != source:
                    raise ValueError(f"无法确认与已有公众号原文相同，请核对原文地址 {route}")
            elif compact(previous.title) != compact(item['title']) or previous.day != published[:10]:
                raise ValueError(f"已有文章未绑定原文，首次关联需匹配原稿标题和发布日期 {route}")
        clean = nh3.clean(item["body"], tags=ALLOWED_TAGS, attributes=ALLOWED_ATTRIBUTES,
                          url_schemes={"https", "http", "mailto"}, clean_content_tags={"script", "style", "iframe", "object", "noscript"})
        document = BeautifulSoup(clean, "lxml")
        if not document.body or not document.body.get_text(strip=True):
            raise ValueError(f"公众号正文为空 {route}")
        body = document.body
        title = previous.title if previous else item['title']
        toc = prepare_body(body, title)
        search_text = compact(body.get_text(" ", strip=True))
        description = wechat_summary(item["description"], search_text) if item.get("description") else search_text
        cover = item.get("cover", "")
        if cover and not re.fullmatch(r"/images/blog-media/[a-f0-9]+\.(?:webp|gif|png|svg)", cover):
            raise ValueError(f"无效的本地封面 {route}")
        if previous:
            # Keep historical fragment links even if the restored edition used different headings.
            restored_ids = {node['id'] for node in body.find_all(id=True)}
            previous_body = BeautifulSoup(previous.body, "lxml")
            old_ids = [node['id'] for node in previous_body.find_all(id=True) if node['id'] not in restored_ids]
            for old_id in reversed(list(dict.fromkeys(old_ids))):
                label = next((label for anchor, label in previous.toc if anchor == old_id), None)
                target = next((body.find(id=anchor) for anchor, text in toc if text == label), None) if label else None
                alias = document.new_tag("span", id=old_id)
                if target:
                    target.insert_before(alias)
                else:
                    body.insert(0, alias)
        existing[route] = Post(
            route, title, previous.published if previous else published,
            body.decode_contents().strip(), description[:170],
            previous.categories if previous else [("公众号", "/categories/%E5%85%AC%E4%BC%97%E5%8F%B7/")],
            previous.tags if previous else [], item['source'], cover, toc, search_text,
            previous.legacy_comments if previous else False, item.get("author") or "听白",
        )
    return list(existing.values())


def analytics_script():
    return (f'<script id="site-analytics" src="/js/site-analytics.js" '
            f'data-website-id="{UMAMI_WEBSITE_ID}" defer></script>')


def update_resource_head_tags():
    readers = [ROOT / "tools/test-cases/index.html"]
    for file in readers:
        page = file.read_text()
        if 'id="site-analytics"' in page:
            updated = re.sub(r'<script id="site-analytics"[^>]*></script>', analytics_script(), page, count=1)
        else:
            updated, count = re.subn(r"</head>", "  " + analytics_script() + "\n</head>", page, count=1, flags=re.I)
            if count != 1:
                raise ValueError(f"缺少页面头部 {file.relative_to(ROOT)}")
        if updated != page:
            file.write_text(updated)


def shell(title, path, content, description=DESCRIPTION, extra_head="", *, canonical_path=None, noindex=False, image=""):
    is_article = path.startswith("/article/")
    title_tag = discovery.HOME_TITLE if path == "/" else f"{title} · {NAME}"
    nav = [
        ("首页", "/"), ("作品集", "/about/"), ("工具与工坊", "/lab/"),
        ("系列", "/series/"), ("视频", "/videos/"), ("归档", "/archives/"),
    ]
    links = []
    for label, url in nav:
        current = ' aria-current="page"' if url == path else ""
        if not current and url != "/" and (path.startswith(url)
                or (path.startswith(("/article/", "/categories/", "/tags/", "/page/")) and url == "/archives/")
                or (path.startswith(("/teaching-aihom/", "/teaching-kuai/")) and url == "/lab/")):
            current = ' aria-current="location"'
        links.append(f'<a href="{url}"{current}>{label}</a>')
    links_html = "".join(links)
    canonical = html(SITE + (canonical_path or path))
    robots = '\n  <meta name="robots" content="noindex,follow">' if noindex else ""
    summary = excerpt(description, 180)
    main_class = "" if is_article else ' class="wrap"'
    og_type = "article" if is_article else "video.other" if path.startswith("/videos/watch/") else "website"
    # Use the author's portrait for pages without their own illustration.
    card = "summary_large_image" if image else "summary"
    picture = html(SITE + (image or "/images/avatar.jpeg"))
    if not noindex and 'application/ld+json' not in extra_head:
        kind = "LearningResource" if path.startswith("/teaching-") and not path.endswith("index.html") else "CollectionPage"
        url = SITE + (canonical_path or path)
        extra_head += discovery.json_ld({
            "@type": kind, "@id": url, "name": title, "url": url,
            "description": description, "inLanguage": "zh-CN", "isPartOf": {"@id": SITE + "/#website"},
        })
    if path in ("/", "/about/", product.PATH):
        extra_head += '<link rel="stylesheet" href="/css/yijianqing.css">'
    return f'''<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light dark">
  <title>{html(title_tag)}</title>
  <meta name="description" content="{summary}">
  <meta property="og:title" content="{html(title_tag)}">
  <meta property="og:description" content="{summary}">
  <meta property="og:type" content="{og_type}">
  <meta property="og:site_name" content="{NAME}">
  <meta property="og:locale" content="zh_CN">
  <meta property="og:url" content="{canonical}">
  <meta property="og:image" content="{picture}">
  <meta name="twitter:card" content="{card}">
  <meta name="twitter:title" content="{html(title_tag)}">
  <meta name="twitter:description" content="{summary}">
  <meta name="twitter:image" content="{picture}">
  <link rel="canonical" href="{canonical}">{robots}
  <link rel="alternate" href="/atom.xml" type="application/atom+xml" title="测试游记">
  <link rel="icon" href="/images/trail.svg" type="image/svg+xml">
  <script src="/js/appearance.js"></script>
  <link rel="stylesheet" href="/css/blog.css?v=20261222">
  <script src="/js/blog.js?v=20261222" defer></script>
  {analytics_script()}
  {extra_head}
</head>
<body>
  <a class="skip-link" href="#main">跳到正文</a>
  <header class="masthead">
    <div class="wrap masthead-inner">
      <a class="wordmark" href="/">测试游记</a>
      <nav aria-label="主导航">{links_html}</nav>
      <div class="masthead-actions">
        <label class="visually-hidden" for="site-appearance">外观</label>
        <select id="site-appearance" class="site-appearance" hidden>
          <option value="system">外观 · 系统</option>
          <option value="light">外观 · 浅色</option>
          <option value="dark">外观 · 深色</option>
        </select>
        <button type="button" data-open-search class="search-trigger" hidden>搜索 <kbd>⌘/Ctrl K</kbd></button>
      </div>
    </div>
  </header>
  <main id="main"{main_class}>{content}</main>
  <footer class="wrap footer">
    <a class="footer-brand" href="/">测试游记<span>听白的技术博客</span></a>
    <nav aria-label="页脚导航">
      <a href="/about/">作品集</a><a href="/lab/">工具与工坊</a><a href="/series/">系列阅读</a><a href="/archives/">文章归档</a><a href="/categories/">分类</a><a href="/tags/">标签</a><a href="/atom.xml">RSS</a>
    </nav>
    <nav class="footer-contact" aria-label="联系方式">
      <a href="mailto:490336534@qq.com">490336534@qq.com</a><a href="https://github.com/zx490336534">GitHub</a>
    </nav>
  </footer>
  <dialog id="search-dialog" aria-labelledby="search-title">
    <div class="search-heading"><h2 id="search-title">搜索文章</h2><form method="dialog"><button>关闭</button></form></div>
    <label class="visually-hidden" for="article-search">搜索标题、分类、标签或小节</label>
    <input id="article-search" type="search" placeholder="搜标题、分类、标签或小节…" autocomplete="off" maxlength="100" autofocus>
    <p id="search-status" role="status"></p>
    <ol id="search-results"></ol>
  </dialog>
</body>
</html>
'''


def date_label(post):
    return f'<time datetime="{html(post.published)}">{html(post.day)}</time>'


def public_counter(metric, label, article_path=None):
    path = f' data-article-path="{html(article_path)}"' if article_path else ""
    return (f'<span class="public-counter" data-public-count="{metric}"{path} hidden>'
            f'<span>{label}</span> <strong></strong></span>')


def category_links(post):
    if post.topic:
        return taxonomy_links([(post.topic.name, post.topic.url)])
    return taxonomy_links(post.categories)


def excerpt(description, limit):
    # WeChat descriptions can carry escaped HTML entities from their page metadata.
    text = unescape(re.sub(r"\\x26(?=(?:[a-zA-Z]+|#[xX]?[0-9a-fA-F]+);)", "&", description))
    return html(text[:limit])


def public_search_text(post):
    # Publish an outline, not a second copy of imported examples and code.
    # These headings are enough for topical lookups; examples stay on the article.
    headings = []
    for _, title in post.toc:
        label = compact(title)
        if not label or len(label) > 110:
            continue
        if re.search(r'https?://|\b(?:\d{1,3}\.){3}\d{1,3}\b|[\w.+-]+@[\w.-]+\.[a-z]{2,}|(?<![a-z0-9])[a-z0-9_-]{24,}(?![a-z0-9])|\d{7,}|[=<>{}\\]|(?:口令|密码|令牌|密钥|账号|账户|手机号|身份证|凭据|password|passwd|secret|(?:api|access)[ _-]?key|bearer|token)\s*[:：]', label, re.I):
            continue
        if label not in headings:
            headings.append(label)
    return " · ".join(headings)


def thumbnail(post, context="row"):
    if not post.display_cover:
        return ""
    sizes = "(max-width: 760px) 104px, (max-width: 1080px) 34vw, 370px" if context == "series" else "136px"
    attrs = portfolio.cover_attributes(post.display_cover, ROOT, sizes)
    if not attrs:
        attrs = ' width="180" height="90"'
    return (f'<img class="post-thumbnail" src="{html(post.display_cover)}" alt=""'
            f'{attrs} loading="lazy" decoding="async">')


def post_rows(posts, *, show_category=True):
    css = "post-list" if show_category else "post-list without-category"
    rows = []
    for post in posts:
        cover = thumbnail(post)
        marker = ' class="has-cover"' if cover else ""
        category = f'<span class="categories">{category_links(post)}</span>' if show_category else ""
        rows.append(
            f'<li{marker}>{date_label(post)}<div>'
            f'<a class="row-title post-row-link" href="{html(post.path)}">{cover}'
            f'<span>{html(post.display_title)}<span class="row-excerpt">{excerpt(post.description, 110)}</span></span></a>'
            f'</div>{category}</li>'
        )
    return f'<ul class="{css}">' + "".join(rows) + "</ul>"


def set_display_covers(posts):
    for post in posts:
        stem = Path(post.path).stem
        editorial = f"/images/article-covers/{stem}.webp"
        curated = f"/images/blog-covers/{stem}.webp"
        for image in (editorial, curated, post.cover):
            if image.startswith("/images/") and (ROOT / image.lstrip("/")).is_file():
                post.display_cover = image
                break

        if post.display_cover:
            continue
        body = BeautifulSoup(post.body, "lxml")
        for img in body.select("img[src][width][height]"):
            width, height = str(img["width"]), str(img["height"])
            path = img["src"]
            if (width.isdigit() and height.isdigit() and int(width) >= 320 and int(height) >= 160
                    and path.startswith("/images/blog-media/") and Path(path).suffix in {".webp", ".jpg", ".png"}
                    and (ROOT / path.lstrip("/")).is_file()):
                post.display_cover = path
                break


TOOLS = [
    ("在线工具", "AI 测试用例脑图", "从需求提取测试点，按用例编辑和导出。", discovery.TOOL_PATH,
     (("GitHub 源码", discovery.TOOL_REPO), ("局部修改评测 eval/edit.mts", discovery.EDIT_EVAL))),
    ("互动演示", "Spec Collab 需求共审", "采纳候选修改，体验改版后确认失效，再导出 Ready Spec。", "/tools/spec-collab/",
     (("GitHub 源码", discovery.SPEC_REPO), ("共审案例", "/article/wechat-8c84f5ed0590a0.html"))),
    ("互动工坊", "Agent 评测实战工坊", "对比 pass@k 与 pass^k，在 Trace 里抓死循环，再用 20 道题验真。", "/tools/agent-eval-lab/",
     (("实验源码", discovery.LAB_SOURCE), ("评测案例", discovery.SERIES_PATH + "#case-reads"))),
]
COURSES = [
    ("24 讲学习地图", "AI 测试平台与评测实战", "从调度执行到 Agent 生成用例、工具轨迹评测与回归。", "/teaching-kuai/lessons/index.html", ()),
    ("24 讲学习地图", "AI 应用全栈实战", "用虚构布局项目串起前后端、Agent、流式状态与故障恢复。", "/teaching-aihom/lessons/index.html", ()),
]


def resource_cards(resources, *, evidence=False):
    cards = []
    for kind, title, summary, url, links in resources:
        card = (f'<a class="resource-card" href="{html(url)}"><span>{html(kind)}</span>'
                f'<strong>{html(title)}</strong><p>{html(summary)}</p></a>')
        if evidence and links:
            card = f'<article>{card}{portfolio.link_list(links)}</article>'
        cards.append(card)
    return '<div class="resource-grid">' + "".join(cards) + "</div>"


def headline(title):
    # Keep short Chinese clauses together without changing the searchable title.
    parts = re.split(r"(?<=[，：])(?=\S)", title)
    if len(parts) == 1:
        return html(title)
    return "".join(f'<span class="phrase">{html(part)}</span>' if len(part) <= 12 else html(part)
                   for part in parts)


def home_story(post, picture, lead=False):
    heading = "h2" if lead else "h3"
    sizes = ("(max-width: 760px) calc(100vw - 2rem), (max-width: 1256px) 38vw, 460px" if lead
             else "(max-width: 760px) 46vw, (max-width: 1050px) 30vw, 285px")
    attrs = portfolio.cover_attributes(picture, ROOT, sizes) if picture else ""
    image = (
        f'<div class="front-media"><img src="{html(picture)}" alt=""{attrs} decoding="async" loading="lazy"></div>'
        if picture else ""
    )
    meta = post.topic.trail()[0].name if post.topic and post.topic.trail() else ""
    label = f'<span>{html(meta)}</span>' if meta else ""
    if lead:
        label = '<strong class="front-latest">最新文章</strong>' + label
    action = '<span class="front-read">阅读全文 <span aria-hidden="true">→</span></span>' if lead else ""
    layout = "front-lead" if lead else "front-card"
    with_picture = " with-picture" if picture else ""
    return f'''<article class="{layout}">
      <a href="{html(post.path)}" class="front-story{with_picture}">
        {image}
        <div class="front-copy">
          <div class="front-meta">{label}{date_label(post)}</div>
          <{heading}>{headline(post.display_title)}</{heading}>
          <p>{excerpt(post.description, 150)}</p>
          {action}
        </div>
      </a>
    </article>'''


def featured_reading(posts):
    groups = (
        ("AI 专项质量与 Agent 评测", "/series/agent-development/#case-reads", "Agent 评测系列",
         ("skill-regression-testing", "promptfoo-agent-regression", "llm-judge-empty-output", "agents-md-to-lint-and-tests")),
        ("测开基本功与测试平台工程", "/series/ui-automation/", "UI 自动化系列",
         ("agent-ui-testing", "traffic-replay-diff-report", "wechat-aa502c8ddb12db", "wechat-48b4c16be62430")),
    )
    titles = {post.path: post.display_title for post in posts}
    columns = []
    for name, url, label, slugs in groups:
        paths = [f"/article/{slug}.html" for slug in slugs]
        rows = "".join(f'<li><a href="{path}">{html(titles[path])}</a></li>' for path in paths)
        columns.append(f'<div><h3>{name}</h3><ul>{rows}</ul><a href="{url}">{label} ↗</a></div>')
    return f'''<section class="section" id="featured-reading" aria-labelledby="featured-reading-title">
    <header class="section-title"><h2 id="featured-reading-title">精选阅读</h2></header>
    <div class="reading-columns">{"".join(columns)}</div>
  </section>'''


def home(posts, catalog, series):
    feature = posts[0]
    photos = []
    for post in posts[1:40]:
        picture = post.display_cover
        if picture:
            photos.append((post, picture))
        if len(photos) == 4:
            break

    gallery = "".join(home_story(post, picture) for post, picture in photos)
    illustrated = f'''
  <section class="section" aria-labelledby="illustrated-title">
    <header class="section-title"><h2 id="illustrated-title">图文选读</h2><a href="/archives/">文章归档 ↗</a></header>
    <div class="front-gallery">{gallery}</div>
  </section>''' if gallery else ""
    paths = "".join(
        f'<a href="{child.url}"><strong>{html(child.name)}</strong><small>{len(child.members)} 篇</small></a>'
        for child in catalog.children
    )
    featured_series = [item for item in series if item.featured]
    routes = (
        '<section class="section" id="start" aria-labelledby="start-title">'
        '<header class="section-title"><h2 id="start-title">从这里开始</h2><a href="/series/">全部系列 ↗</a></header>'
        + series_cards(featured_series, lambda post: thumbnail(post, "series")) + '</section>'
    ) if featured_series else ""
    featured = {post.path for post, _ in photos}
    recent = [post for post in posts[1:] if post.path not in featured][:7]
    content = f'''
  {discovery.home_intro()}
  {portfolio.home_work()}
  {product.card()}
  {portfolio.enterprise_cases()}
  {featured_reading(posts)}
  <nav class="publication-topics" aria-label="主要分类">{paths}<a class="topics-index" href="/categories/">全部分类</a><a href="/tags/">标签</a></nav>
  <section class="publication-feature section" aria-label="最新文章">
    {home_story(feature, feature.display_cover, lead=True)}
  </section>
  {illustrated}
  <section class="section" id="courses" aria-labelledby="tools-title">
    <header class="section-title"><h2 id="tools-title">工具与工程体系沉淀</h2><a href="/lab/">全部工具与工坊 ↗</a></header>
    {resource_cards(TOOLS + COURSES)}
  </section>
  {routes}
  <section class="section" aria-labelledby="recent-title">
    <header class="section-title"><h2 id="recent-title">近期文章</h2><a href="/archives/">全部文章 ↗</a></header>
    {post_rows(recent)}
  </section>'''
    return shell(NAME, "/", content, discovery.HOME_SUMMARY, discovery.home_metadata(SITE, NAME), image=portfolio.PROFILE_SHARE_IMAGE)


def reading_time(post):
    words = len(re.findall(r"[A-Za-z0-9]+", post.search_text))
    characters = len(re.findall(r"[\u3400-\u9fff]", post.search_text))
    minutes = max(1, round(words / 220 + characters / 450))
    return f"约 {minutes} 分钟"


def read_article_videos(posts):
    manifest = json.loads((ROOT / "scripts/article_videos.json").read_text())
    assert isinstance(manifest, dict)
    by_path = {post.path: post for post in posts}
    owner = re.escape(GISCUS_REPO)
    for path, entry in manifest.items():
        if path not in by_path or not isinstance(entry, dict):
            raise ValueError(f"无效视频文章：{path}")
        stem = Path(path).stem
        file = re.escape(stem) + r"(?:-[a-z0-9]+)?\.mp4"
        src = entry.get("src", "")
        remote = re.fullmatch(rf"https://github\.com/{owner}/releases/download/article-videos-[a-z0-9-]+/{file}", src)
        local = re.fullmatch(rf"/videos/article-media/{file}", src)
        if not remote and not (local and (ROOT / src.lstrip("/")).is_file()):
            raise ValueError(f"无效视频源：{path}")
        duration = entry.get("duration")
        if type(duration) is not int or duration < 1:
            raise ValueError(f"无效视频长度：{path}")
        for dimension in ("width", "height"):
            if dimension in entry and (type(entry[dimension]) is not int or entry[dimension] < 1):
                raise ValueError(f"无效视频尺寸：{path}")
        voice = entry.get("voice")
        if voice is not None and (voice != "zh-CN-XiaoxiaoNeural"
                                  or not src.endswith(f"/{stem}-xiaoxiao.mp4")
                                  or entry.get("captions") != f"/videos/article-captions/{stem}-xiaoxiao.vtt"):
            raise ValueError(f"无效晓晓音轨或字幕版本：{path}")
        for kind, suffix, folder in (("captions", "vtt", "article-captions"),
                                      ("poster", "webp", "article-posters")):
            value = entry.get(kind)
            asset_stem = f"{stem}-xiaoxiao" if kind == "captions" and voice else stem
            if value is not None and (value != f"/videos/{folder}/{asset_stem}.{suffix}"
                                      or not (ROOT / value.lstrip("/")).is_file()):
                raise ValueError(f"缺少视频{kind}资源：{path}")
        discovery.editorial_source_url(entry, stem)
        by_path[path].video = entry


def article_video(post):
    if not post.video:
        return ""
    entry = post.video
    src = html(entry["src"])
    poster = html(entry.get("poster", post.display_cover))
    track = transcript = ""
    if entry.get("captions"):
        track = f'<track kind="captions" srclang="zh" label="简体中文" src="{html(entry["captions"])}">'
        cues = discovery.caption_cues(ROOT / entry["captions"].lstrip("/"))
        paragraphs = "".join(f"<p>{html(text)}</p>" for _, text in cues)
        transcript = f'<details class="video-transcript"><summary>阅读视频文字稿</summary>{paragraphs}</details>'
    return f"""<section class="article-video" aria-labelledby="article-video-title">
          <header class="article-video-header">
            <h2 id="article-video-title">本文视频讲解</h2>
          </header>
          <video controls playsinline preload="none" width="{entry.get("width", 1920)}" height="{entry.get("height", 1080)}" poster="{poster}" aria-label="本文视频讲解">
            <source src="{src}" type="video/mp4">
            {track}
            此浏览器无法内嵌播放，可以打开下方链接。
          </video>
          <p class="article-video-download"><a href="{src}">打开或下载 MP4 ↗</a></p>{transcript}
        </section>"""


class StandaloneVideo:
    """A video-first entry: watch page and playlist membership without an article body."""
    standalone = True

    def __init__(self, entry, series_path):
        self.slug = entry["slug"]
        self.episode = entry["episode"]
        self.title = entry["title"]
        self.path = discovery.watch_path(self.slug)
        self.article_path = entry.get("article", "")
        self.display_cover = entry["poster"]
        self.video = {
            "src": entry["src"], "duration": entry["duration"],
            "width": entry["width"], "height": entry["height"],
            "captions": entry["captions"], "poster": entry["poster"],
            "voice": entry["voice"],
            "watch": {"description": entry["description"], "chapters": entry["chapters"],
                      "upload_date": entry["upload_date"]},
            "series_path": series_path,
        }
        if self.article_path:
            self.video["article"] = self.article_path


def read_standalone_videos(posts):
    manifest = json.loads((ROOT / "scripts/standalone_videos.json").read_text())
    by_path = {post.path: post for post in posts}
    owner = re.escape(GISCUS_REPO)
    seen = set()
    result = []
    for item in manifest["series"]:
        series_path = f"/videos/series/{item['slug']}/"
        episodes = []
        for entry in item["episodes"]:
            slug = entry["slug"]
            if slug in seen or not re.fullmatch(r"[a-z0-9-]+", slug):
                raise ValueError(f"无效独立视频标识：{slug}")
            seen.add(slug)
            file = re.escape(slug) + r"-xiaoxiao\.mp4"
            if not re.fullmatch(rf"https://github\.com/{owner}/releases/download/article-videos-[a-z0-9-]+/{file}", entry.get("src", "")):
                raise ValueError(f"无效独立视频源：{slug}")
            if type(entry.get("duration")) is not int or entry["duration"] < 1:
                raise ValueError(f"无效独立视频长度：{slug}")
            for dimension in ("width", "height"):
                if type(entry.get(dimension)) is not int or entry[dimension] < 1:
                    raise ValueError(f"无效独立视频尺寸：{slug}")
            if entry.get("voice") != "zh-CN-XiaoxiaoNeural":
                raise ValueError(f"无效独立视频音轨：{slug}")
            if entry.get("captions") != f"/videos/article-captions/{slug}-xiaoxiao.vtt" or not (ROOT / entry["captions"].lstrip("/")).is_file():
                raise ValueError(f"缺少独立视频字幕：{slug}")
            if entry.get("poster") != f"/videos/article-posters/{slug}.webp" or not (ROOT / entry["poster"].lstrip("/")).is_file():
                raise ValueError(f"缺少独立视频海报：{slug}")
            article = entry.get("article")
            if article is not None and article not in by_path:
                raise ValueError(f"独立视频关联文章不存在：{slug}")
            episodes.append(StandaloneVideo(entry, series_path))
        result.append({**item, "episodes": episodes})
    return result


def read_series_links(posts):
    manifest = json.loads((ROOT / "scripts/series_links.json").read_text())
    assert isinstance(manifest, dict)
    by_path = {post.path: post for post in posts}
    for path, entry in manifest["episodes"].items():
        if path not in by_path or not isinstance(entry, dict):
            raise ValueError(f"无效系列视频文章：{path}")
        if not re.fullmatch(r"https://youtu\.be/[A-Za-z0-9_-]{6,}", entry.get("youtube", "")):
            raise ValueError(f"无效 YouTube 链接：{path}")
        douyin = entry.get("douyin")
        if douyin is not None and not re.fullmatch(r"https://www\.douyin\.com/video/\d+", douyin):
            raise ValueError(f"无效抖音链接：{path}")
        entry = {**entry, "series": manifest["series"],
                 "douyin_collection": manifest["douyin_collection"],
                 "youtube_playlist": manifest["youtube_playlist"]}
        by_path[path].series_link = entry


def series_card(post):
    entry = post.series_link
    if not entry:
        return ""
    episode = entry["episode"]
    if entry.get("live") and entry.get("douyin"):
        douyin = f'<a href="{html(entry["douyin"])}">在抖音看这一集 ↗</a>'
        note = "把本文的案例完整复跑了一遍，约 5 分钟。"
    else:
        douyin = f'<a href="{html(entry["douyin_collection"])}">抖音合集 ↗</a>'
        note = f'把本文的案例完整复跑了一遍，约 5 分钟。本集 {html(entry.get("publish_at", ""))} 上线。'
    return f"""<section class="series-video-card" aria-labelledby="series-video-title">
          <header class="article-video-header">
            <h2 id="series-video-title">本文的 5 分钟完整版</h2>
          </header>
          <p>《{html(entry["series"])}》第 {episode} 集「{html(entry["title"])}」：{note}</p>
          <p class="series-video-links"><a href="/videos/watch/agent-fanche-ep{episode:02d}/">在博客看完整版 ↗</a><a href="{html(entry["youtube"])}">在 YouTube 看这一集 ↗</a>{douyin}<a href="{html(entry["youtube_playlist"])}">全季播放列表 ↗</a></p>
        </section>"""


# Keep the published headline and historical links when clarifying older search titles.
SEARCH_TITLES = {
    "agents-md-to-lint-and-tests": "AGENTS.md 规则怎么精简？用 Lint、类型和测试拦住重复错误",
    "bookkeeping-agent-evaluation": "怎么修好总犯错的 AI 助手？用 80 道题和 Trace 排查记账 Agent",
    "yijianqing-furniture-layout": "一间晴家具摆放教程｜导入户型图、试摆沙发与查看 3D 布局",
    "ai-coding-thinking": "用 AI 写代码，为什么越来越不想思考？从交差到真正弄懂改动",
    "agent-ui-testing": "AI 做 UI 自动化测试：为什么提示保存成功，刷新后数据却丢了？",
    "pi-agent-four-tools": "Pi Agent 的四个默认工具怎么用？从失败单测到回归验证",
    "freehand-agent-harness": "Freehand 论文对照实验：精简 Agent Harness 对得分和成本的影响",
    "skill-regression-testing": "Skill 回归测试：改完 SKILL.md 或更换模型后怎么验证",
    "temporal-agent-recovery": "Temporal 如何恢复中断的 Agent 任务并避免重复写入",
    "llm-judge-empty-output": "LLM 裁判评测：空输出如何抬高一致率，同题排序怎么验",
    "traffic-replay-diff-report": "流量回放差异报告：用 Allure、Flask 和 SQLite 核对字段",
    "wechat-285cca9b54720c": "如何记录测试提前发现的风险和实际贡献",
    "wechat-d6c316f1669a4d": "Qwen3-Coder 安装、配置与 MCP 接入实践",
    "wechat-d0e0128e614f40": "用 uv 和 Python REPL 验证 MCP 计算结果",
    "wechat-a84143254a28b8": "uv 管理 Python 环境与项目依赖：从 pip 工作流入门",
    "wechat-8ac957ab2e7916": "LangServe 入门：安装、创建应用与运行接口",
    "wechat-aca1f8899f2c7a": "FastAPI 入门：请求参数、路由与返回数据",
    "wechat-ddf5980c864e88": "DeepSeek Janus Pro 的图像理解与图像生成",
    "wechat-55e872dc3f34ae": "用 Agent 组织 Python 代码生成与执行流程",
    "wechat-0c5228473aad24": "CrewAI 多智能体协作：角色、任务与分工",
    "wechat-4797282d80581d": "用 Python 制作 AI 资讯日报并自动推送",
    "wechat-14810b41883ac9": "用 Ollama 在本地运行 DeepSeek-R1：模型选择与环境准备",
    "wechat-adf302cb713be8": "browser-use 实践：观察 AI 如何操作浏览器",
    "wechat-212caeb6a10ce2": "从一则高薪招聘谈测试工程师的职业转型",
    "wechat-48ceabad0ac724": "测试岗位薪资怎么读：招聘背景与个人观察",
    "wechat-dcecea936432d2": "用 Java 把 Confluence 页面和图片转换为 Markdown",
    "wechat-9deb09367494c2": "FastGPT 二次开发：将代码审查接入应用库",
    "wechat-c2d88a44f52130": "用 MutationObserver 验证页面提示的显示时长",
    "wechat-1237d7e55a11d7": "Electron 自动化测试选型：四种框架的桌面应用实验",
    "wechat-25e2a41533a6aa": "旧版 Chrome 播放 HEVC 视频只有声音的排查过程",
    "wechat-3e149d6ca19aba": "用 Python 3 改造 Alfred Faker 中文测试数据工作流",
    "wechat-28b85caf78264a": "Debookee 局域网调试旧文：设备范围与授权边界",
    "wechat-788ac6924272e0": "Chrome 更新后如何匹配 ChromeDriver 版本",
    "wechat-5e22737c73366b": "自动化测试为什么会拖累团队：脚本维护与失败排查成本",
    "wechat-2bf112d121a436": "macOS Alfred 入门：自定义网页搜索与默认查找",
    "wechat-33354eb4562507": "Android 截图为空与 FLAG_SECURE 的关系",
    "wechat-bd925d2b69be2d": "iOS 时间格式解析异常：模拟器复现与格式转换",
    "wechat-16421ce31797cd": "用 Python ORM 映射已有数据库表",
    "wechat-5aee92bf5095d0": "XMind2TestCase：把脑图转换为可管理的测试用例",
    "wechat-b1bcc0bd35b2e8": "用 Git 同步桌面和 iOS 端的 Obsidian 笔记",
    "wechat-34343e464a4913": "Python 排序算法：选择、冒泡、插入与快速排序",
    "wechat-a538bc6a4a9799": "Python 查找算法笔记：顺序查找与查找条件",
    "wechat-379ef5c1805ec9": "Selenium 页面对象设计：用 YAML 管理元素定位",
    "wechat-31ba26f18379f7": "Java 基础笔记：变量、运算符和常用语法",
    "f4dd79f5": "pytest 与 Allure 实践：叠加装饰器简化报告配置",
    "fea5375c": "在 macOS 上安装和启动 Tomcat",
    "edff8f63": "Excel 多工作表合并：为数据透视整理源数据",
    "bc052415": "Windows 自动化：识别控件类型、文本和子元素",
    "wechat-e0ab4d3f54e678": "Django REST framework 学习思维导图",
    "wechat-415eec7fd14f87": "PyCon China 2019 杭州站会议笔记",
    "wechat-282f12278e5def": "REST API 设计思维导图",
    "wechat-fd61a26139b851": "c2py 试用：在 Python 中调用 C++ 库",
    "wechat-9ef35f4a981b24": "Django 基础知识图解与学习笔记",
    "wechat-f91068c37e08c7": "用 Python 装饰器自动保存页面异常截图",
    "wechat-c3f9108fe68cbb": "PyCon China 2019 上海站会议笔记",
    "wechat-71a289bcb49dd8": "Python 高阶编程学习思维导图",
    "wechat-e07aac85b1f0dd": "用 Pipenv 创建和激活 Python 虚拟环境",
    "8a8ca739": "测试开发常用 Chrome 插件：元素定位、JSON 与代码浏览",
    "wechat-b827a65e9ce216": "iOS 开发第一天：Xcode 工程与控件布局",
    "b88e3cf": "2019 年自动化测试实践回顾：适用场景与收益",
    "wechat-232b7942508df0": "微信漫画小程序：接口数据与页面图片展示",
    "wechat-89772e050c48c4": "Sweetest 自动化测试框架源码阅读：初始化与用例执行",
    "61ec1818": "早期抖音回复数据的页面结构与使用边界",
    "wechat-d84cc2817f5da3": "Python 装饰器笔记：包装函数和公共逻辑",
    "wechat-adf68034b20a43": "Python 与早期微博登录流程的学习记录",
    "wechat-5e848e31670dac": "SQLAlchemy 入门：理解 ORM 与数据表映射",
    "wechat-29907cd688a63e": "用 Python 和 pymediainfo 读取音频元数据",
    "b44aa9e7": "Python 文本处理：转换 HTTP 响应头字段",
    "44218b5c": "早期淘宝商品页面的数据结构学习笔记",
    "782d6fd3": "Python 数据整理练习：斗鱼频道页面样例",
}


def article(post, older, newer, series_position=None, follow_up=None):
    toc = "".join(f'<li><a href="#{quote(anchor, safe="")}">{html(label)}</a></li>' for anchor, label in post.toc)
    outline = (
        '<aside class="outline"><details open><summary>'
        '<span class="outline-label">本文目录</span>'
        '<span class="outline-rail-icon" aria-hidden="true"></span><span class="outline-rail-label">目录</span>'
        f'</summary><ol>{toc}</ol></details></aside>'
    ) if toc else ''
    tags = taxonomy_links(post.editorial_tags or post.tags)
    original_tags = taxonomy_links(post.tags)
    original_categories = taxonomy_links(post.categories)
    trail = topic_trail(post.topic) if post.topic else original_categories
    source = portfolio.source_panel(post)
    if post.source and 'class="source-link"' not in source:
        source += f'<p class="source"><a class="source-link" href="{html(post.source)}">查看原文 ↗</a></p>'
    author = html(post.author)
    if post.author in (discovery.AUTHOR_NAME, *discovery.AUTHOR_ALIASES):
        author = f'<a href="{discovery.AUTHOR_PATH}" rel="author">{author}</a>'
    if series_position:
        related = article_navigation(series_position)
    else:
        links = "".join(f'<a href="{html(link.path)}"><small>{direction}</small>{html(link.display_title)}</a>'
                        for link, direction in [(newer, "较新文章"), (older, "较早文章")] if link)
        related = f'<nav class="related" aria-label="相邻文章">{links}</nav>'
    legacy_anchor = (
        f'<div id="disqus_thread" data-identifier="{html(post.path.lstrip("/"))}" hidden></div>'
        if post.legacy_comments else ""
    )
    comments = f'''<section class="article-comments" id="comments" aria-labelledby="comments-title"
          data-repo="{GISCUS_REPO}" data-repo-id="{GISCUS_REPO_ID}"
          data-category="{GISCUS_CATEGORY}" data-category-id="{GISCUS_CATEGORY_ID}" data-article-path="{html(post.path)}">
          {legacy_anchor}
          <h2 id="comments-title">评论与讨论</h2>
          <p>使用 GitHub 账号留言，评论公开显示。</p>
          <p data-comment-guide hidden>点评论时间可定位到原评论，在 GitHub 用评论旁的「…」修改或删除自己的留言。</p>
          <p role="status"></p>
          <button type="button" class="comment-retry" data-retry-comments hidden>重新加载评论</button>
          <div class="giscus" id="article-discussion"></div>
        </section>'''
    cover_meta = f'<meta name="blog-cover" content="{html(post.cover)}">' if post.cover else ""
    cover_image = ""
    if post.display_cover:
        cover_meta += '\n<meta name="robots" content="max-image-preview:large">'
        cover_attrs = portfolio.cover_attributes(post.display_cover, ROOT, "(max-width: 760px) clamp(4.8rem, 24vw, 8rem), min(30vw, 22rem)")
        cover_image = (
            f'<figure class="article-cover"><img src="{html(post.display_cover)}" alt=""{cover_attrs} decoding="async" fetchpriority="high"></figure>'
        )
    stem = Path(post.path).stem
    watch_link = (f'<span class="watch-link"><a href="{discovery.watch_path(stem)}">'
                  f'看视频与文字稿（{video_series.clock(post.video["duration"])}）</a></span>'
                  if stem in discovery.WATCH else "")
    # Keep the public demo outside the source article body and before the video.
    tool_link = ('<p class="watch-link"><a href="/tools/test-cases/">打开测试用例脑图工作台（当前单文件版） →</a><br>上文介绍的是早期架构方案。当前工具把会话保存在此浏览器中；手动编辑脑图、导出 CSV 或 XMind 不需要模型网关，只有 AI 生成和修改需要配置网关。</p>'
                 if post.path == "/article/wechat-f7a449cd36e9a5.html" else "")

    correction = ('''<aside class="source-panel" aria-labelledby="jenkins-exit-status-correction">
          <h2 id="jenkins-exit-status-correction">勘误：生成报告，不要把失败改成成功</h2>
          <p>下文旧示例中的 <code>exit 0</code> 会让 Jenkins 的这一步返回成功，可能掩盖测试失败。请保留测试命令的退出状态，不要用 <code>exit 0</code> 覆盖，也不要忽略 <code>sh(returnStatus: true, …)</code> 返回的非零状态。</p>
          <p>在 Declarative Pipeline 中，可把生成 Allure 报告、归档截图等操作放在 <code>post { always { … } }</code> 中。这样测试失败时，只要产物已生成，流水线仍会尝试收集证据，而测试步骤仍标记为失败。参见 <a href="https://www.jenkins.io/doc/book/pipeline/syntax/#post">Jenkins 官方文档：post</a>。</p>
        </aside>'''
                  if post.path == "/article/wechat-e0b694fb8f1340.html" else "")
    if post.path == "/article/a0016df5.html":
        correction = '''<aside class="source-panel" aria-labelledby="json-syntax-correction">
          <h2 id="json-syntax-correction">勘误：JSON 能解析，不代表符合接口约定</h2>
          <p>下文旧示例有几处把弯引号当作 JSON 分隔符。对象的键和字符串值应使用英文半角双引号 <code>"</code>；字符串内容里的英文双引号，要写成 <code>\\"</code>。下面是一行可以直接解析的 JSON：</p>
          <p><code>{"quantity":2,"note":"备注：\\"已确认\\"","coupon":null}</code></p>
          <p><code>null</code> 不是数字 <code>0</code>，也不等于字段没传。<code>{"coupon":null}</code> 有 <code>coupon</code> 这个键，<code>{}</code> 没有。若 Schema 把 <code>coupon</code> 设为必填并允许 <code>null</code>，前者通过，后者失败。</p>
          <p>顶层数组或 <code>null</code> 本身也可以是合法 JSON；如果接口对顶层规定 <code>"type":"object"</code>，它们能通过语法解析，但过不了接口校验。参考 <a href="https://www.rfc-editor.org/rfc/rfc8259#section-2">RFC 8259</a> 和 <a href="https://json-schema.org/understanding-json-schema/reference/object#required">JSON Schema 的必填字段说明</a>。</p>
        </aside>'''
    if post.path == "/article/wechat-cb4d246838b3d7.html":
        correction = '''<aside class="source-panel" aria-labelledby="aits-official-reference">
          <h2 id="aits-official-reference">官方资料与本文分析范围</h2>
          <p><a href="https://www.lemonban.com/curriculum/">柠檬班官方课程大纲</a>把 AITS 列为综合实战项目，并与 AIES 智能体测评平台分开列出。下文对向量知识库、人工复核及执行链路的介绍，是基于公开演示的实现推测，不代表厂商公布的内部架构。</p>
        </aside>'''
    topic_title = f' data-topic-title="{html(post.title)}"' if post.numbered_title else ""
    faq = geo.faq_items(post)
    content = f'''
  <article class="article">
    <header class="article-header">
      {cover_image}
      <div class="wrap article-heading">
        <h1 class="post-title"{topic_title}>{headline(post.title)}</h1>
        <div class="entry-meta"><span class="post-author">{author}</span><time itemprop="datePublished" datetime="{html(post.published)}">{html(post.day)}</time>
          <span class="post-category" hidden>{original_categories}</span>
          <span class="read-time">{reading_time(post)}</span>
          <a href="#comments" data-jump-comments>评论</a>{watch_link}{position_link(series_position)}</div>
        <nav class="article-path" aria-label="文章分类"><a href="/categories/">分类</a> <span aria-hidden="true">/</span> {trail}</nav>
      </div>
    </header>
    <div class="wrap article-layout{' with-outline' if outline else ''}">
      {outline}
      <div class="article-main">
        {correction}{discovery.evidence_card(post) or geo.card(post)}
        <div class="post-body" id="article-text">{post.body}</div>{tool_link}{article_video(post)}{series_card(post)}
        {source}
        <div class="post-tags" aria-label="文章标签">{tags}</div>
        <div class="legacy-tags" hidden>{original_tags}</div>
        {related}
        {read_next.render(follow_up, post)}
        {geo.faq_section(faq)}
        {comments}
      </div>
    </div>
  </article>'''
    head = (
        f'{cover_meta}\n<meta name="author" content="{html(post.author)}">\n'
        f'<meta property="article:published_time" content="{html(post.published)}">\n'
        f'<meta name="giscus:backlink" content="{html(SITE + post.path)}">\n'
        '<script src="/js/comments.js?v=4" defer></script>\n'
        + discovery.article_metadata(post, SITE)
        + geo.faq_jsonld(faq, SITE + post.path)
    )
    return shell(SEARCH_TITLES.get(stem, post.title), post.path, content, post.description, head, image=post.display_cover)


def listing(title, path, posts, pagination="", intro="", *, canonical_path=None, noindex=False):
    label = title
    if path.startswith(("/tags/", "/categories/")):
        label = ("标签" if path.startswith("/tags/") else "专栏") + "「" + title + "」"
        if "/page/" in path:
            label += f" · 第 {path.rstrip('/').split('/')[-1]} 页"
    sample = "、".join(f"《{post.title}》" for post in posts[:2])
    summary = f"{label}，本页收录 {len(posts)} 篇文章。" + (f"可从{sample}读起。" if sample else "")
    return shell(label, path, f'<section class="listing"><h1>{html(title)}</h1>{intro}{post_rows(posts)}{pagination}</section>',
                 summary, canonical_path=canonical_path, noindex=noindex or not posts,
                 image=posts[0].display_cover if posts else "")


def path_for(file):
    relative = file.relative_to(ROOT).as_posix()
    return normalized_path("/" + relative.removesuffix("index.html"))


def write(path, content):
    target = ROOT / unquote(path).lstrip("/")
    if path.endswith("/"):
        target /= "index.html"
    if target.suffix == ".html":
        content = re.sub(r"(?m)^[ \t]+$", "", content)
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists() or target.read_text() != content:
        target.write_text(content)


# The pre-2026 site lived under /blog/*; search engines still hold those URLs.
# Stub pages point each retired path at its current home so the old records
# resolve instead of returning 404.
REDIRECTS = {
    "/blog/": "/",
    "/blog/eli5-meaning/": "/article/wechat-d41d5dcfd90fdd.html",
    "/blog/category/ai/": "/categories/ai/",
    "/blog/category/ai-advanced/": "/categories/ai/",
    "/blog/category/tools/": "/categories/engineering/",
    "/blog/page/2/": "/archives/",
    "/blog/page/3/": "/archives/",
    "/blog/page/4/": "/archives/",
    "/blog/tag/": "/archives/",
    "/blog/tag/page/3/": "/archives/",
    "/blog/hello-world/": "/archives/",
    "/blog/rss.xml": "/atom.xml",
    "/blog/atom.xml": "/atom.xml",
    "/blog/feed/": "/atom.xml",
    "/blog/videos.json": "/videos/",
    "/sitemap2.xml": "/sitemap.xml",
}
# Daily AI-digest posts ran under /blog/ai-trending-<date>; cover the whole
# window search engines recorded, with margin on both ends.
REDIRECTS.update({
    f"/blog/ai-trending-{day}/": "/archives/"
    for day in (date(2026, 11, 9) + timedelta(days=offset) for offset in range(36))
})


def redirect_stub(target):
    url = SITE + target
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>页面已迁移 · 测试游记</title>
<link rel="canonical" href="{url}">
<meta http-equiv="refresh" content="0; url={url}">
<meta name="robots" content="noindex">
</head>
<body>
<p>这个页面已经迁移，正在前往 <a href="{url}">{url}</a>。</p>
</body>
</html>
"""


def write_redirects():
    for old, new in sorted(REDIRECTS.items()):
        write(old, redirect_stub(new))


def pagination(path, total, current):
    if total <= 1:
        return ""
    numbers = sorted({1, total, *range(max(1, current - 2), min(total, current + 2) + 1)})
    items = []
    previous = 0
    for page in numbers:
        if previous and page - previous > 1:
            items.append('<span aria-hidden="true">…</span>')
        url = path if page == 1 else f"{path}page/{page}/"
        state = ' aria-current="page"' if page == current else ""
        items.append(f'<a href="{html(url)}"{state}>{page}</a>')
        previous = page
    return '<nav class="pagination" aria-label="文章分页">' + "".join(items) + "</nav>"


def taxonomy_groups(posts, attribute):
    groups = {}
    for post in posts:
        for name, url in getattr(post, attribute):
            if url not in groups:
                groups[url] = (name, [])
            groups[url][1].append(post)
    return groups


def taxonomy_listings(groups, historical=None):
    for url, (name, members) in groups.items():
        write(url, listing(name, url, members))
        for file in (ROOT / unquote(url).lstrip("/")).glob("page/*/index.html"):
            page = int(file.parent.name)
            path = path_for(file)
            if historical is None:
                paged_members = members
                intro = f'<p><a href="{html(url)}">查看此主题的全部文章</a></p>'
            else:
                paged_members = historical.get(url, (name, members))[1]
                intro = (f'<p>历史标签归档 · 第 {page} 页 · <a href="{html(url)}">'
                         f'查看「{html(name)}」标签当前收录的 {len(members)} 篇文章</a></p>')
            write(path, listing(name, path, paged_members[10 * (page - 1):10 * page],
                                intro=intro))


def category_indexes(posts, catalog):
    old = taxonomy_groups(posts, "categories")
    taxonomy_listings(old)
    history = sorted(
        ((name, url, len(members)) for url, (name, members) in old.items()),
        key=lambda item: (-item[2], item[0]),
    )
    for node in catalog.walk():
        summary, metadata = discovery.category_metadata(node, SITE)
        write(node.url, shell(node.name, node.url, browser_page(catalog, node, post_rows, history),
                              summary, metadata, noindex=not node.members or node.key == "unclassified",
                              image=node.members[0].display_cover if node.members else ""))


def tag_indexes(posts):
    old = taxonomy_groups(posts, "tags")
    edited = taxonomy_groups(posts, "editorial_tags")
    taxonomy_listings({**old, **edited}, historical=old)
    current = sorted(edited.items(), key=lambda row: (-len(row[1][1]), row[1][0].casefold()))
    common, rest = [], []
    for url, (name, members) in current:
        item = f'<li><a href="{html(url)}">{html(name)} <span>{len(members)}</span></a></li>'
        (common if len(members) >= 2 else rest).append(item)
    more = ('<details class="catalog-history"><summary>更多标签</summary>'
            f'<ul class="taxonomy">{"".join(rest)}</ul></details>') if rest else ""
    body = ('<section class="listing tag-library" data-tag-library>'
            '<header class="page-heading"><h1>文章标签</h1><a href="/categories/">按分类浏览 ↗</a></header>'
            '<label class="tag-search" hidden>筛选标签<input type="search" data-tag-filter placeholder="例如 Python 或 MCP"></label>'
            '<p data-tag-status role="status"></p>'
            f'<ul class="taxonomy">{"".join(common)}</ul>{more}</section>')
    write("/tags/", shell("文章标签", "/tags/", body, f"按 {len(current)} 个标签筛选技术文章，查找 Python、Playwright、MCP 等主题的实践记录。"))


def archive_period(path, title, members, intro):
    write(path, listing(title, path, members, intro=intro, noindex=not members))
    # Keep previously published paginated addresses and their ten-article slices.
    for file in (ROOT / path.lstrip("/")).glob("page/*/index.html"):
        number = int(file.parent.name)
        start = 10 * (number - 1)
        back = f'<p><a href="{path}">查看{title}</a></p>'
        page = path_for(file)
        write(page, listing(f"{title} · 第 {number} 页", page, members[start:start + 10], intro=back))


def archive(posts):
    by_year = defaultdict(list)
    for post in posts:
        by_year[post.day[:4]].append(post)
    entries = "".join(
        f'<section class="archive-year" id="y{year}"><h2><a href="/archives/{year}/">{year} 年</a>'
        f'<small>{len(members)} 篇</small></h2>{post_rows(members)}</section>'
        for year, members in by_year.items()
    )
    years = "".join(f'<a href="#y{year}">{year}<small>{len(members)} 篇</small></a>' for year, members in by_year.items())
    content = (f'<section class="listing archive"><header class="page-heading"><div><h1>文章归档</h1>'
               f'<p>{len(posts)} 篇文章</p></div><div><a href="/categories/">按分类浏览 ↗</a> · <a href="/tags/">按标签浏览 ↗</a></div></header>'
               f'<nav class="archive-nav" aria-label="按年份浏览">{years}</nav>{entries}</section>')
    write("/archives/", shell("文章归档", "/archives/", content,
                             "按年份和月份查看测试游记的技术文章，回看自动化测试、AI 工程和开发实践。", image=posts[0].display_cover))
    archives_dir = ROOT / "archives"
    for file in archives_dir.glob("[0-9][0-9][0-9][0-9]/index.html"):
        by_year.setdefault(file.parent.name, [])
    for year, members in by_year.items():
        path = f"/archives/{year}/"
        by_month = defaultdict(list)
        for post in members:
            by_month[post.day[5:7]].append(post)
        links = "".join(f'<a href="{path}{month}/">{int(month)} 月<small>{len(month_posts)} 篇</small></a>'
                        for month, month_posts in by_month.items())
        month_nav = (f'<nav class="archive-nav" aria-label="按月份浏览">{links}</nav>' if links else
                     '<p>此年份暂无文章。<a href="/archives/">查看文章归档</a></p>')
        archive_period(path, f"{year} 年文章", members, month_nav)
        # Keep old bookmarks usable even after the last post moves to another month.
        for file in (archives_dir / year).glob("[0-9][0-9]/index.html"):
            by_month.setdefault(file.parent.name, [])
        for month, month_posts in by_month.items():
            back = f'<a href="{path}">查看 {year} 年全部文章</a>'
            intro = f'<p>{back}</p>' if month_posts else f'<p>此月份暂无文章。{back}</p>'
            archive_period(f"{path}{month}/", f"{year} 年 {int(month)} 月文章", month_posts, intro)


def indexes(posts, catalog):
    count = (len(posts) + 9) // 10
    for base in ("/", "/archives/"):
        for page in range(2, count + 1):
            path = f"{base}page/{page}/"
            main_path = f"/archives/page/{page}/"
            write(path, listing(f"全部文章 · 第 {page} 页", path, posts[(page - 1) * 10:page * 10],
                                pagination("/archives/", count, page), canonical_path=main_path))
    for file in (ROOT / "archives/page").glob("*/index.html"):
        if file.parent.name == "1":
            write(path_for(file), listing("文章归档", path_for(file), posts[:10], pagination("/archives/", count, 1), noindex=True))
    archive(posts)
    category_indexes(posts, catalog)
    tag_indexes(posts)
    outlines = {post.path: public_search_text(post) for post in posts}
    search = [{"path": post.path, "title": post.display_title, "date": post.day,
               "text": outlines[post.path], "summary": outlines[post.path][:180] or post.display_title,
               "cover": post.display_cover, "topics": list(dict.fromkeys(
                   [topic.name for topic in post.topic.trail()] + [name for name, _ in post.editorial_tags or post.tags]
               ))} for post in posts]
    write("/search.json", json.dumps(search, ensure_ascii=False, separators=(",", ":")) + "\n")
    search_xml = ET.Element("search")
    for post in posts:
        entry = ET.SubElement(search_xml, "entry")
        for name, value in [("title", post.display_title), ("link", post.path.lstrip("/")), ("url", post.path.lstrip("/")), ("content", outlines[post.path])]:
            ET.SubElement(entry, name).text = value
        categories = [(topic.name, topic.url) for topic in post.topic.trail()]
        for collection, tag in [(categories, "category"), (post.editorial_tags or post.tags, "tag")]:
            if collection:
                parent = ET.SubElement(entry, f"{tag[:-1]}ies" if tag == "category" else "tags")
                for label, _ in collection:
                    ET.SubElement(parent, tag).text = label
    write("/search.xml", '<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(search_xml, encoding="unicode"))
    atom_ns = "http://www.w3.org/2005/Atom"
    feed = ET.Element("feed", xmlns=atom_ns)
    ET.SubElement(feed, "title").text = NAME
    ET.SubElement(feed, "id").text = SITE + "/"
    ET.SubElement(feed, "link", href=SITE + "/")
    ET.SubElement(feed, "link", href=SITE + "/atom.xml", rel="self")
    ET.SubElement(feed, "updated").text = max(updated_timestamp(p) for p in posts[:20])
    ET.SubElement(ET.SubElement(feed, "author"), "name").text = "听白"
    for post in posts[:20]:
        entry = ET.SubElement(feed, "entry")
        ET.SubElement(entry, "id").text = SITE + post.path
        ET.SubElement(entry, "title").text = post.display_title
        ET.SubElement(entry, "link", href=SITE + post.path)
        ET.SubElement(entry, "updated").text = updated_timestamp(post)
        ET.SubElement(entry, "published").text = timestamp(post)
        ET.SubElement(entry, "summary").text = post.description
        ET.SubElement(entry, "content", type="html").text = atom_entry_html(post.body, SITE + post.path)
    write("/atom.xml", '<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(feed, encoding="unicode"))


def atom_entry_html(body, article_url):
    # A reader might resolve a bare fragment against atom.xml, not the entry.
    anchor_fragment = r'''(<a\b(?:"[^"]*"|'[^']*'|[^<>"'])*?\s+href\s*=\s*)(["'])(#[^"'<>\s]+)\2'''
    return re.sub(anchor_fragment, lambda m: m[1] + m[2] + article_url + m[3] + m[2], body)


def updated_timestamp(post):
    day = discovery.modified_date(post)
    return timestamp(post) if day == post.day else day + "T00:00:00+08:00"


def timestamp(post):
    return post.published if "T" in post.published else post.published + "T00:00:00+08:00"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--import-posts", type=Path, help="已核验的公众号文章 JSON")
    args = parser.parse_args()
    posts = [read_post(path) for path in sorted((ROOT / "article").glob("*.html"))]
    assert posts and len({post.path for post in posts}) == len(posts)
    if args.import_posts:
        posts = import_posts(args.import_posts, posts)
    posts.sort(key=lambda post: (post.published, post.path), reverse=True)
    catalog = read_catalog(posts, ROOT / "scripts/topic_catalog.json")
    set_display_covers(posts)
    read_article_videos(posts)
    read_series_links(posts)
    series, positions = load_series(posts, ROOT / "scripts/series_catalog.json")
    for post in posts:
        if position := positions.get(post.path):
            record, number = position
            post.numbered_title = f"{record.title} · {chapter_title(post, number)}"
    write("/", home(posts, catalog, series))
    product_head = discovery.json_ld(
        product.application(SITE, discovery.author_metadata(SITE)),
        discovery.breadcrumb(SITE, [("一间晴", product.PATH)]),
    ) + geo.faq_jsonld(product.QUESTIONS, SITE + product.PATH)
    write(product.PATH, shell(product.TITLE, product.PATH, product.page(), product.SUMMARY,
                              product_head, image=product.COVER))
    write("/series/", shell("系列教程｜Agent 评测、MCP、Skills、RAG 与自动化测试", "/series/", catalog_page(series, lambda post: thumbnail(post, "series")),
                           "按学习顺序阅读 Agent 开发与评测、MCP 工具接入、Skills 制作、RAG 知识库和 UI 自动化系列，配有实例、代码和视频讲解。", image=series[0].chapters[0].display_cover))
    for record in series:
        is_eval_hub = record.url == discovery.SERIES_PATH
        case_guide = discovery.series_evidence() if is_eval_hub else ""
        series_content = series_page(
            record, thumbnail, series, case_guide=case_guide,
            intro=discovery.AGENT_EVAL_SERIES_INTRO if is_eval_hub else None,
        )
        summary, markup = portfolio.series_metadata(
            record, SITE, summary=discovery.AGENT_EVAL_SERIES_SUMMARY if is_eval_hub else None,
        )
        title = discovery.AGENT_EVAL_SERIES_TITLE if is_eval_hub else record.title
        write(record.url, shell(title, record.url, series_content, summary, markup, image=record.chapters[0].display_cover))
    follow_ups = read_next.build(posts, positions)
    for i, post in enumerate(posts):
        older = posts[i + 1] if i + 1 < len(posts) else None
        newer = posts[i - 1] if i else None
        write(post.path, article(post, older, newer, positions.get(post.path), follow_ups.get(post.path)))
    indexes(posts, catalog)
    for post in posts:
        if Path(post.path).stem in discovery.WATCH:
            path, content, description, head = discovery.video_watch(post, ROOT, SITE)
            write(path, shell(post.title + "｜视频讲解", path, content, description, head, image=post.video["poster"]))
    standalone_series = read_standalone_videos(posts)
    standalone_videos = [ep for item in standalone_series for ep in item["episodes"]]
    for ep in standalone_videos:
        path, content, description, head = discovery.video_watch(ep, ROOT, SITE)
        write(path, shell(ep.title + "｜视频讲解", path, content, description, head, image=ep.video["poster"]))
    playlists, memberships = video_series.make_playlists(posts, series, positions, standalone_series)
    content, description, markup, cover = video_series.library(posts + standalone_videos, playlists, memberships, SITE)
    write("/videos/", shell("视频系列", "/videos/", content, description, markup, image=cover))
    for playlist in playlists:
        content, description, markup = video_series.player(playlist, SITE)
        write(playlist.path, shell(playlist.title + "｜视频系列", playlist.path, content, description, markup, image=playlist.episodes[0].video["poster"]))
    watched = {Path(p.path).stem: p for p in posts if Path(p.path).stem in discovery.WATCH}
    if watched.keys() != discovery.WATCH.keys():
        raise ValueError("独立视频观看页与视频站点地图不一致")
    watched.update((ep.slug, ep) for ep in standalone_videos)
    video_dates = {discovery.watch_path(slug): discovery.video_date(ep) for slug, ep in watched.items()}
    web_dates = discovery.sitemap_dates(posts, series, catalog, public_course_paths(), playlists, video_dates)
    write(discovery.SITEMAP_INDEX_PATH, discovery.sitemap_index(SITE, web_dates, video_dates))
    write(discovery.SITEMAP_PATH, discovery.sitemap(SITE, web_dates))
    write(discovery.VIDEO_SITEMAP_PATH, discovery.video_sitemap(watched, SITE, video_dates))
    lab_title = "AI 测试用例脑图、需求共审与 Agent 评测工坊"
    lab = (
        '<section class="listing resource-library"><header class="page-heading">'
        f'<div><h1>{lab_title}</h1><p>用一份需求试跑共审与用例设计，跟着失败案例练习 Agent 评测。</p></div>'
        '</header><h2>在线工具与互动工坊（3 项）</h2>' + resource_cards(TOOLS, evidence=True)
        + '<h2>体系化工程沉淀 · 24 讲学习地图（2 套）</h2>' + resource_cards(COURSES) + '</section>'
    )
    write("/lab/", shell(lab_title, "/lab/", lab,
                         "试用 AI 测试用例脑图、Spec Collab 需求共审和 Agent 评测实战工坊，核对源码与评测，阅读两套各 24 讲的工程课程。", image=portfolio.PROFILE_SHARE_IMAGE))
    about = BeautifulSoup((ROOT / "about/index.html").read_text(), "lxml").select_one(".post-body")
    assert about is not None
    about_body = about.decode_contents().strip()
    if about.get_text(strip=True) == "施工中⚠️":
        about_body = (
            "<p>我是听白。在测试游记，我记录测试开发、自动化测试和 AI 工程的实战经验。</p>"
            "<p>可以按分类找一个主题，按年份回看文章，或从工具与课程开始上手。</p>"
        )
    focus, experience = portfolio.PROFILE_FOCUS.split(" · ", 1)
    profile = (
        '<section class="listing profile" id="tingbai"><header class="page-heading"><div><h1>听白的作品集</h1>'
        f'<p>{focus} · <span class="phrase">{experience}</span></p></div>'
        '<img class="profile-avatar" src="/images/avatar-144.webp" alt="" width="72" height="72" fetchpriority="high"></header>'
        '<nav class="profile-links work-profile-links" aria-label="作品集目录">'
        '<a href="#selected-work">公开作品与代码</a><a href="#enterprise-cases">脱敏业务案例</a>'
        '<a href="#background">背景与技术栈</a><a href="#qa-foundation">传统测开开源</a><a href="#contact">联系我</a></nav>'
        + portfolio.work_cards(ROOT)
        + product.card()
        + portfolio.enterprise_cases(detailed=True)
        + portfolio.skills_section()
        + portfolio.foundation(len(posts), about_body)
        + '<section class="profile-contact" id="contact" aria-labelledby="contact-title"><h2 id="contact-title">联系我</h2>'
        '<p>欢迎技术交流或合作，直接发邮件即可。</p>'
        '<div class="profile-links"><a href="mailto:490336534@qq.com">490336534@qq.com</a>'
        '<button type="button" hidden data-copy-email>复制邮箱</button><a href="https://github.com/zx490336534">GitHub ↗</a></div>'
        '<p role="status" class="copy-status"></p></section>'
        '<p class="analytics-notice">本站使用 Umami 统计公开页面访问和常用入口点击。统计字段为页面路径、标题、来源站点和入口。'
        '浏览器的不跟踪或全局隐私信号会关闭统计。</p></section>'
    )
    write("/about/", shell("听白的作品集｜AI 应用质量、测试开发与独立产品", "/about/", profile, portfolio.PROFILE_SUMMARY, portfolio.profile_metadata(SITE, ROOT), image=portfolio.PROFILE_SHARE_IMAGE))
    missing = ('<section class="listing missing-page"><header class="page-heading"><h1>找不到页面</h1></header>'
               '<div class="profile-links"><a href="/archives/">浏览文章归档 ↗</a><a href="/lab/">工具与新版课程 ↗</a><a href="/">返回首页 ↗</a>'
               '<button type="button" data-open-search hidden>搜索文章</button></div></section>')
    write("/404.html", shell("找不到页面", "/404.html", missing, noindex=True))
    build_courses(shell)
    update_resource_head_tags()
    tool = ROOT / "tools/test-cases/index.html"
    original_tool = tool.read_text()
    # Replace only our own metadata block when the standalone tool is rebuilt.
    stripped_tool = re.sub(r'<!-- seo-meta:start -->.*?<!-- seo-meta:end -->', '<title></title>',
                           original_tool, count=1, flags=re.S)
    tool_page, title_count = re.subn(r'<title>[^<]*</title>',
                                   lambda _: '<!-- seo-meta:start -->\n  ' + discovery.tool_metadata(SITE, portfolio.PROFILE_SHARE_IMAGE) + '\n  <!-- seo-meta:end -->',
                                   stripped_tool, count=1, flags=re.I)
    assert title_count == 1 and '<div id="root"></div>' in tool_page, "工具入口结构变更，需复核 SEO 页面"
    tool_page = re.sub(r'<!-- tool-guide:start -->.*?<!-- tool-guide:end -->\s*|'
                       r'<details class="tool-guide">.*?</details>\s*', "", tool_page, flags=re.S)
    tool_page = tool_page.replace('<div id="root"></div>', discovery.tool_intro() + '\n  <div id="root"></div>', 1)
    if tool_page != original_tool:
        tool.write_text(tool_page)
    write("/llms.txt", discovery.llms_txt(posts, SITE))
    write("/llms-full.txt", discovery.llms_txt(posts, SITE, full=True))
    write_redirects()
    print(f"已生成 {len(posts)} 篇文章及首页、归档、分类、搜索和 RSS。")


if __name__ == "__main__":
    main()
