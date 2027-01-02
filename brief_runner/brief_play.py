"""Build the local-only headline grouping playground and its two language pages."""

import json
import re
from html import escape
from pathlib import Path
from shutil import copyfile
from string import Template

if __package__:
    from .brief_lab import CASES, FIXTURE, GITHUB, LAB, group_titles, news_dedup_engine
    from .en_labels import SOURCES
    from .publisher_stats import publisher_key
else:
    from brief_lab import CASES, FIXTURE, GITHUB, LAB, group_titles, news_dedup_engine
    from en_labels import SOURCES
    from publisher_stats import publisher_key


def _edition_sample(payload: dict) -> list[tuple[str, str]]:
    """Interleave two pairs of public originals, never feed URLs or excerpts."""
    pairs, seen = [], set()
    for event in payload.get("events") or []:
        pair = {}
        for article in [event, *(event.get("others") or [])]:
            source = publisher_key(article.get("source") or "")
            title = " ".join((article.get("title") or "").split())
            if not source or source in pair or title in seen or not 0 < len(title.encode("utf-16-le")) <= 600:
                continue
            if title in pair.values():
                continue
            pair[source] = title
            if len(pair) == 2:
                pairs.append(list(pair.items()))
                seen.update(pair.values())
                break
        if len(pairs) == 12:
            break
    if len(pairs) < 2:
        return []
    # Prefer a demonstrable merge, but always report the actual four-title run.
    match = next((pair for pair in pairs if len(group_titles(
        news_dedup_engine, [title for _, title in pair])) == 1), pairs[0])
    other = next(pair for pair in pairs if pair is not match)
    return [row for column in zip(match, other) for row in column]


def write_play(app_dir: Path, site_base: str, payload: dict | None = None) -> list[str]:
    site = site_base.rstrip("/") + "/"
    assets = app_dir / "lab" / "play"
    assets.mkdir(parents=True, exist_ok=True)
    for filename in ("play.js", "play.css"):
        copyfile(LAB / filename, assets / filename)
    template = Template((LAB / "play.html").read_text(encoding="utf-8"))
    fixtures = json.loads(FIXTURE.read_text(encoding="utf-8"))
    samples = {key: "\n".join(title for rank in ranks for title in fixtures[date]["ranks"][rank]["titles"])
               for key, (date, ranks) in CASES.items()}
    # Interleave two Google products from the archived model headlines. This
    # is a short preview of the existing case, not an extra replay archive.
    model_titles = samples["models"].splitlines()
    samples["quick"] = "\n".join(model_titles[n - 1] for n in (2, 6, 1, 7, 4, 8))
    # Keep the same fictional Chinese inputs in both languages.
    samples["contrast"] = "星屿科技本周没有发布新一代激光雷达\n星屿科技本周发布新一代激光雷达"
    edition = _edition_sample(payload or {})
    if edition:
        originals = [title for _, title in edition]
        samples["edition"] = "\n".join(originals)
        python_groups = group_titles(news_dedup_engine, originals)
        lines = json.dumps([[originals.index(title) + 1 for title in group] for group in python_groups])
        stamp = str(payload.get("generated_at") or payload.get("date") or "")
        if not re.fullmatch(r"\d{4}-\d\d-\d\d( \d\d:\d\d)?", stamp):
            stamp = ""
    urls = []
    for en in (False, True):
        def t(zh, english):
            return english if en else zh

        prefix = t("", "en/")
        path = prefix + "lab/play/"
        root = t("../../", "../../../")
        lang = t("zh-CN", "en")
        default = t("markets", "merger")
        samples["issuer"] = t("星屿科技2026年第三季度营收增长20%\n远海科技2026年第三季度营收增长20%",
                              "LumenBay reports Q3 2026 revenue up 20%\nOrbitCo reports Q3 2026 revenue up 20%")
        sample_data = "".join(f'<template id="data-{key}">{escape(value)}</template>' for key, value in samples.items())
        labels = {
            "issuer": t("换家公司", "Change company"),
            "contrast": t("只差两个字", "Negation · ZH"),
            "quick": t("6 条双语快览", "6-title preview"),
            "markets": t("行情快讯", "Prices · ZH"),
            "merger": t("并购谈判 · EN", "Merger talks"),
            "models": t("AI 发布 · 双语", "AI · bilingual"),
            "revenue": t("月营收", "Revenue · ZH"),
        }
        edition_result = ""
        if edition:
            labels = {"edition": t("当期实测", "Latest edition"), **labels}
            sources = " · ".join(f"{n} {escape(SOURCES.get(source, source) if en else source)}"
                                 for n, (source, _) in enumerate(edition, 1))
            note = t("括号内是同组行号。早报分组可参考译文，这里仅用原标题。示例优先选取 Python 能合并的标题对，不能代表整体准确率。",
                     "Brackets group input lines. The brief can use translations. Both replays use only the originals. "
                     "Examples favor a pair Python can merge and do not measure overall accuracy.")
            edition_result = (
                '<div id="edition-result" hidden>'
                f'<strong>{t("原始标题分组对照", "Original headline replay")} · {stamp}</strong>'
                f'<p>{sources}</p>'
                f'<p>{t("本期早报", "Published brief")} <code>[[1, 3], [2, 4]]</code></p>'
                f'<p>{t("浏览器", "Browser")} <code id="browser-lines"></code>　'
                f'Python <code>{lines}</code></p>'
                f'<p>{note}</p>'
                '<div class="actions">'
                f'<button type="button" id="edition-save">{t("保存当期四条标题", "Save these four headlines")} ↓</button>'
                f'<a href="{root}lab/dedup/signal-brief-dedup.zip" id="edition-zip" download>{t("下载配套引擎", "Download engine")} ↓</a>'
                '</div>'
                f'<p>{t("两个文件放在同一目录，使用 Python 3.10+ 运行", "Use Python 3.10+ in the folder with both files")}</p>'
                '<code class="command" translate="no">python3 signal-brief-dedup.zip --file headlines.txt</code>'
                '</div>'
            )
        buttons = "".join(
            f'<button type="button" data-sample="{key}" aria-pressed="{str(key == default).lower()}">{labels[key]}</button>'
            for key in (default, *(k for k in labels if k != default))
        )
        brand = t("信号早报", "Signal Brief")
        name = t("在线新闻标题去重工具", "News headline deduplication tool")
        description = t(
            "粘贴 2 到 100 条中英文 RSS 新闻标题，在浏览器里找出报道同一事件的文章。核对匹配词和行号，导出 JSON，或用 Python 离线复现。",
            "Group 2 to 100 Chinese or English RSS headlines in your browser. Check matching terms and line numbers, export JSON or run the full Python engine offline.",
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
            heading=t("RSS 新闻标题去重", "Deduplicate your RSS headlines"),
            intro=t("粘贴自己的中英文标题，每行一条。分组只在浏览器内完成，标题不会上传。",
                    "Paste one Chinese or English headline per line. Your headlines stay in your browser."),
            input_label=t("新闻标题", "Headlines"), samples=t("样例", "Samples"),
            own=t("粘贴自己的标题", "Use my headlines"),
            placeholder=t("在这里粘贴标题，每行一条", "Paste one headline per line here"),
            buttons=buttons, sample_data=sample_data, initial=escape(samples[default]), edition_result=edition_result,
            hint=t("2–100 条，每条最多 300 个字符。忽略空行。", "2–100 headlines, up to 300 characters each. Blank lines are ignored."),
            restore=t("恢复我的输入", "Restore my headlines"), clear=t("清空", "Clear"), run=t("开始分组", "Group headlines"),
            disabled=t("请启用 JavaScript 运行浏览器工具，或下载 Python 工具包。", "Enable JavaScript to group headlines here, or download the Python ZIP."),
            local=t("用 Python 离线分组", "Run offline with Python"),
            python=t("保存标题，在文件所在目录用 Python 3.10+ 运行以下命令。安装后可离线使用，完整引擎与网页版的分组可能不同。",
                     "Run both commands in the file’s folder with Python 3.10+. Once installed, the full engine works offline. Its groups may differ from this preview."),
            copy=t("复制命令", "Copy commands"),
            package=t("Python 接口与命令行示例", "Python API and CLI examples"),
            standalone=t("免安装 ZIP 版", "Run a ZIP without installing"),
            zip_help=t("将 ZIP 与标题文件放在同一目录，运行以下命令。", "Save the ZIP next to the headlines file and run this command."),
            download=t("下载 Python 工具包", "Download Python ZIP"), save=t("保存 headlines.txt", "Save headlines.txt"),
            source=t("查看 Python 源码", "Python source"), script=t("浏览器版源码", "Browser source"),
            export=t("下载分组 JSON", "Download groups as JSON"), edit=t("修改标题", "Edit headlines"),
            quick_edit=t("查看原始 6 条", "View all 6 inputs"),
            contrast_zip=t("用本页配套 ZIP 复现这个例子。v1.5.0 的安装包尚未包含这条否定规则。",
                           "Use this page’s ZIP for the example. The v1.5.0 wheel predates this negation rule."),
            contrast_example=t("虚构标题实验", "Fictional Chinese headlines"),
            contrast_offline=t("用配套 ZIP 复现", "Replay with the ZIP"),
            quick_note=t("同一家公司发布了两款产品。对照左侧行号，看看哪些中英文标题讲的是同一件事。",
                         "One company launched two products. Use the line numbers to compare Chinese and English reports about each launch."),
            compare=t("用 Python 对照这批标题", "Try these headlines in Python"),
            feedback=t("分错了？用脱敏示例反馈", "Wrong group? Report a redacted example"),
            report_help=t("查看本次分组行号", "View group line numbers"),
            report_note=t("每个方括号代表一组。GitHub 反馈公开可见，请用改写的两三条标题说明实际与预期分组。不会自动附上任何输入。",
                          "Each bracket contains one group. GitHub issues are public. Use two or three redacted examples and describe the expected groups. No input is attached automatically."),
            star_note=t("想留着分组代码和测试供下次参考？", "Save the grouping code and tests for your next feed."),
            star=t("在 GitHub 上点 Star", "Star on GitHub"),
            how=t("浏览器版如何分组？", "How does grouping work?"),
            method=t("浏览器提取英文词、相邻汉字和数字，用 TF-IDF 给少见的词更高权重，再比较组间相似度。识别出「发布」与「没有发布」等相反表述时会阻止合并。财报主体、报告期、标的和产品版本也会参与判断。",
                     "The browser weights uncommon terms using TF-IDF, then compares groups by average similarity. It checks for conflicting claims such as a launch and a denial. Issuers, reporting periods, assets and product versions also matter."),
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
