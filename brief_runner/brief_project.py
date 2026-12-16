"""Bilingual entry points for readers who want to run or adapt Signal Brief."""
from __future__ import annotations

import json
from html import escape
from pathlib import Path
from string import Template

if __package__:
    from .brief_og import _FastCanvas
else:
    from brief_og import _FastCanvas

REPO = "https://github.com/ChengTang1205/signal-brief"


def _card(app: Path, live: bool) -> None:
    canvas = _FastCanvas()
    paper, mint, muted = (244, 248, 255), (74, 221, 192), (168, 195, 221)
    ink, rule = (13, 34, 60), (53, 82, 112)
    canvas.fill_rect(0, 0, 1200, 630, ink)
    canvas.fill_rect(68, 62, 9, 39, mint)
    canvas.draw_text("SIGNAL BRIEF", 100, 65, 5, paper)
    canvas.draw_text("EN / ZH" if live else "MIT / PYTHON", 843, 67, 4, mint)
    canvas.fill_rect(69, 145, 1061, 2, rule)
    canvas.draw_text("ONE STORY." if live else "BUILD YOUR", 68, 217, 10, paper)
    canvas.draw_text("MANY SOURCES." if live else "OWN BRIEF.", 68, 321, 10, mint)
    for side, color in [(0, muted), (1, mint)]:
        for row in range(6 if not side else 2):
            y = 198 + row * 46 if not side else 246 + row * 134
            canvas.fill_rect(886 + side * 166, y, 72, 15, color)
            if not side:
                canvas.draw_line(958, y + 7, 1052, 253 + 134 * (row // 3), rule, 3)
    canvas.fill_rect(69, 497, 1061, 2, rule)
    canvas.draw_text("WORLD NEWS / AI / MARKETS" if live else "RSS / GITHUB ACTIONS / MCP", 68, 539, 5, muted)
    canvas.save_png(app / "og" / ("live-en.png" if live else "open-source.png"))


def english_reader(source: str, site: str) -> str:
    """Keep a single reader implementation and a shareable static English head."""
    site = site.rstrip("/")
    url = escape(site + "/en/live/")
    image = escape(site + "/og/live-en.png")
    title = "Signal Brief | Compare global news in English"
    desc = ("Compare Chinese and English coverage of the same story, follow global markets "
            "and open original reports. Read the live edition without signing up.")
    zh_title = escape(source.split("<title>", 1)[1].split("</title>", 1)[0])
    schema = json.dumps({"@context": "https://schema.org", "@type": "WebApplication",
                         "name": "Signal Brief", "url": site + "/en/live/", "image": site + "/og/live-en.png",
                         "inLanguage": "en", "isAccessibleForFree": True, "description": desc,
                         "applicationCategory": "NewsApplication", "sameAs": [REPO]}).replace("<", "\\u003c")
    # A relative base also works in a GitHub Pages project subdirectory.
    head = f'''<base href="../../">
<title>{title}</title>
<meta name="description" content="{desc}">
<meta name="theme-color" content="#0F4C81">
<link rel="canonical" href="{url}">
<link rel="alternate" hreflang="en" href="{url}">
<link rel="alternate" hreflang="zh-CN" href="{escape(site)}/">
<link rel="alternate" hreflang="x-default" href="{escape(site)}/">
<link rel="manifest" href="./manifest.json">
<link rel="icon" href="./icon.svg" type="image/svg+xml">
<meta property="og:type" content="website">
<meta property="og:locale" content="en_US">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:image" content="{image}">
<meta property="og:url" content="{url}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{title}">
<meta name="twitter:description" content="{desc}">
<meta name="twitter:image" content="{image}">
<script type="application/ld+json">{schema}</script>'''
    prefix, remaining = source.split("<title>", 1)
    _, rest = remaining.split("</script>", 1)
    prefix = prefix.replace('lang="zh-CN"', f'lang="en" data-edition="en" data-zh-title="{zh_title}"')
    return prefix + head + rest


def write_project(app: Path, site: str, feeds: int) -> list[str]:
    site = site.rstrip("/")
    for live in (True, False):
        _card(app, live)
    template = Template(Path(__file__).with_name("project.html").read_text(encoding="utf-8"))
    paths = []
    for en in (False, True):
        def t(zh, english):
            return english if en else zh
        path = t("open-source/", "en/open-source/")
        root = t("../", "../../")
        localized = root + t("", "en/")
        folder = app / path
        folder.mkdir(exist_ok=True, parents=True)
        title = t("自建一份双语早报", "Build your own bilingual brief")
        desc = t(f"从 {feeds} 个预设信源中挑选，或添加自己的 RSS。用 Python 合并重复报道，通过 GitHub Actions 发布网站和订阅源。",
                 f"Choose from {feeds} feeds or add your own RSS sources. Group related articles in Python and publish a site and feed with GitHub Actions.")
        schema = {"@context": "https://schema.org", "@type": "SoftwareSourceCode", "name": "Signal Brief",
                  "url": site + "/" + path, "description": desc, "inLanguage": t("zh-CN", "en"),
                  "codeRepository": REPO, "programmingLanguage": "Python", "license": REPO + "/blob/main/LICENSE"}
        page = template.substitute(
            lang=t("zh-CN", "en"), url=escape(site + "/" + path), site=escape(site),
            title=title, desc=desc, edition=t("zh", "en"), schema=json.dumps(schema, ensure_ascii=False).replace("<", "\\u003c"),
            brand=t("信号早报", "Signal Brief"), home=root+t("", "en/live/"), root=root, local=localized,
            other=root+t("en/open-source/", "open-source/"), language=t("English", "中文"),
            guides=t("教程", "Guides"), github=REPO, feeds=feeds,
            start=t("选择我的信源", "Choose my feeds"), code=t("查看源码", "View source"),
            in_label=t("输入", "Input"), out_label=t("输出", "Output"), outlets=t("家公司的营收公告", "companies reporting revenue"),
            merger=t("篇并购报道", "merger reports"), groups=t("组", "groups"), one=t("组", "group"),
            archive=t("归档样本 · 仅对标题进行 Python 回放", "Archived samples · Python replay on titles only"),
            lab=t("对照两组案例", "Compare both cases"), test=t("试试自己的标题", "Try your own headlines"),
            how=t("从一条标题到一份早报", "From headline to briefing"),
            collect=t("选择信源", "Pick sources"), pick=t("从 AI 论文模板开始，修改优先词和过滤词，再下载 feeds.json。", "Start with the AI research preset, adjust keywords and download feeds.json."),
            group=t("对照分组", "Inspect the groups"), compare=t("同一天的营收公告可能来自不同公司。用案例检查分组，再查看 Python 测试。", "Similar headlines can name different companies. Replay an example and inspect the Python tests."),
            publish=t("发布站点", "Publish a site"), deploy=t("用模板建仓，启用 Pages，替换配置，然后手动运行第一次构建。", "Use the template, enable Pages, replace the configuration and run the first build."),
            offline=t("先在本地跑一次", "Run a sample locally"),
            zip=t("下载 Python 示例", "Download Python examples"),
            explain=t("在下载目录中运行。需要 Python 3.10 或更高版本，只用标准库，无需 API 密钥。", "Run in your downloads folder with Python 3.10 or newer. The replay uses the standard library and needs no API key."),
            tools=t("已有自己的 AI 助手？", "Already using an AI assistant?"),
            mcp=t("用 MCP 接入信号早报", "Connect via MCP"), template=t("从模板建仓", "Use the template"),
            invitation=t("收藏这套分组规则、信源模板和测试，下次直接从 GitHub 找回。", "Keep the grouping rules, feed templates and tests in your GitHub stars."),
            star=t("在 GitHub 点 Star", "Star on GitHub"),
            terms=t("MIT 许可适用于项目代码。新闻版权归各原媒体。部署前请检查仓库公开范围和 Actions 用量，第三方 AI 服务可选。", "The MIT license covers the code. Publishers retain rights to their articles. Check repository visibility and Actions usage before publishing. Third-party AI services are optional."))
        (folder / "index.html").write_text(page, encoding="utf-8")
        paths.append(path)
    return paths
