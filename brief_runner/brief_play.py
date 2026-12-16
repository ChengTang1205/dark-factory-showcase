"""Build the local-only headline grouping playground and its two language pages."""

import json
from html import escape
from pathlib import Path
from shutil import copyfile
from string import Template

if __package__:
    from .brief_lab import CASES, FIXTURE, GITHUB, LAB
else:
    from brief_lab import CASES, FIXTURE, GITHUB, LAB


def write_play(app_dir: Path, site_base: str) -> list[str]:
    site = site_base.rstrip("/") + "/"
    assets = app_dir / "lab" / "play"
    assets.mkdir(parents=True, exist_ok=True)
    for filename in ("play.js", "play.css"):
        copyfile(LAB / filename, assets / filename)
    template = Template((LAB / "play.html").read_text(encoding="utf-8"))
    fixtures = json.loads(FIXTURE.read_text(encoding="utf-8"))
    samples = {key: "\n".join(title for rank in ranks for title in fixtures[date]["ranks"][rank]["titles"])
               for key, (date, ranks) in CASES.items()}
    sample_data = "".join(f'<template id="data-{key}">{escape(value)}</template>' for key, value in samples.items())
    urls = []
    for en in (False, True):
        def t(zh, english):
            return english if en else zh

        prefix = t("", "en/")
        path = prefix + "lab/play/"
        root = t("../../", "../../../")
        lang = t("zh-CN", "en")
        default = t("markets", "merger")
        labels = {
            "markets": t("行情快讯", "Prices · ZH"),
            "merger": t("并购谈判 · EN", "Merger talks"),
            "models": t("AI 发布 · 双语", "AI · bilingual"),
            "revenue": t("月营收", "Revenue · ZH"),
        }
        buttons = "".join(
            f'<button type="button" data-sample="{key}" aria-pressed="{str(key == default).lower()}">{labels[key]}</button>'
            for key in (default, *(k for k in labels if k != default))
        )
        brand = t("信号早报", "Signal Brief")
        name = t("在线新闻标题去重工具", "News headline deduplication tool")
        description = t(
            "粘贴 2 到 100 条中英文 RSS 新闻标题，在浏览器里找出报道同一事件的文章。核对匹配词和行号，导出 JSON，或用 Python 离线复现。",
            "Group 2 to 100 Chinese or English RSS headlines in your browser. Check matching terms and line numbers, export JSON or rerun the examples with Python.",
        )
        image = site + f"lab/dedup/cards/{default}-{lang[:2]}.png"
        schema = {
            "@context": "https://schema.org", "@type": "WebApplication",
            "name": name, "description": description, "url": site + path,
            "inLanguage": lang, "image": image, "isAccessibleForFree": True,
            "browserRequirements": "JavaScript", "applicationCategory": "UtilitiesApplication",
            "publisher": {"@type": "Organization", "name": brand, "url": site},
        }
        page = template.substitute(
            lang=lang, root=root, prefix=prefix, github=GITHUB, site=escape(site),
            home=root+t("?lang=zh", "en/live/"), canonical=escape(site + path),
            title=f"{name} · {brand}", description=escape(description), image=escape(image),
            image_alt=t("行情样例的九条快讯在 Python 回放中分成七组", "Python groups seven merger headlines into one story"),
            locale=t("zh_CN", "en_US"), schema=json.dumps(schema, ensure_ascii=False).replace("<", "\\u003c"),
            brand=brand, alternate=t("en/", ""), language=t("English", "中文"),
            about=t("开源项目", "Open source"), lab=t("去重实验室", "Deduplication lab"),
            heading=t("在线新闻标题去重", "Group duplicate news headlines"),
            intro=t("每行粘贴一条中英文标题，找出可能讲述同一事件的报道。标题只在当前浏览器内处理。",
                    "Paste one Chinese or English headline per line to find reports that may cover the same event. Your text stays in this browser."),
            input_label=t("新闻标题", "Headlines"), samples=t("试用归档样例", "Try archived headlines"),
            buttons=buttons, sample_data=sample_data, initial=escape(samples[default]),
            hint=t("2–100 条，每条最多 300 个字符。忽略空行。", "2–100 headlines, up to 300 characters each. Blank lines are ignored."),
            restore=t("恢复我的输入", "Restore my headlines"), clear=t("清空", "Clear"), run=t("开始分组", "Group headlines"),
            disabled=t("请启用 JavaScript 运行浏览器工具，或下载 Python 工具包。", "Enable JavaScript to group headlines here, or download the Python script."),
            local=t("用 Python 离线对照", "Compare with Python"),
            python=t("下载完整引擎和标题文本，放到同一目录，运行下方命令。只需 Python 3.10 或以上版本。",
                     "Save the full engine and your headlines in one folder. Run this command with Python 3.10 or later."),
            download=t("下载 Python 工具包", "Download Python ZIP"), save=t("保存 headlines.txt", "Save headlines.txt"),
            source=t("查看 Python 源码", "Python source"), script=t("浏览器版源码", "Browser source"),
            export=t("下载分组 JSON", "Download groups as JSON"), edit=t("修改标题", "Edit headlines"),
            star_note=t("想用自己的新闻源复现结果？在 GitHub 收藏分组代码和测试。", "Keep the grouping code and tests handy for your own news feeds."),
            star=t("在 GitHub 上点 Star", "Star on GitHub"),
            how=t("浏览器版如何分组？", "How does grouping work?"),
            method=t("浏览器用 JavaScript 提取英文词、相邻汉字和数字，用 TF-IDF 给少见的词更高权重，再比较两组之间的平均相似度。遇到可识别的公司、标的或产品版本冲突时会分开处理。",
                     "JavaScript extracts words, adjacent Chinese character pairs and numbers. TF-IDF gives uncommon terms more weight. Groups merge based on average similarity unless recognized issuers, assets or product versions conflict."),
            limits=t("这是轻量版，分组可能与完整 Python 引擎的结果不同。工具不翻译标题，跨语言分组依赖共同名称和数字。相似标题可能报道不同事件，请核对原文。",
                     "This lightweight version can differ from the full Python engine. It does not translate, so matching across languages relies on shared names and numbers. Similar headlines can describe different events. Check the original reports."),
            example=t("试试行情快讯里的两条 ETH 报道。1500 和 1,500 代表相同的价格关口，日内和过去 24 小时的涨幅却要分开读。",
                      "In the merger sample, one headline focuses on bitcoin and another on valuation. Both refer to the same two companies ending talks."),
            guide=t("用 Python 测试 RSS 去重", "Test RSS deduplication in Python"),
            quiz=t("挑战四组新闻标题", "Take the four-pair headline quiz"),
            view=t("对照 Python 归档回放", "See archived Python replays"),
        )
        folder = app_dir / path
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "index.html").write_text(page, encoding="utf-8")
        urls.append(site + path)
    return urls
