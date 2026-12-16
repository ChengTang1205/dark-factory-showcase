"""Build the bilingual editorial quiz from the same original headlines as the lab."""

import json
import re
from html import escape
from pathlib import Path
from shutil import copyfile
from string import Template

if __package__:
    from .brief_lab import CASES, COPY, FIXTURE, GITHUB, LAB, group_titles, news_dedup_engine
else:
    from brief_lab import CASES, COPY, FIXTURE, GITHUB, LAB, group_titles, news_dedup_engine


# Indices within each complete lab example. Compute the replay on the full
# example, not on two headlines in isolation or on their translations.
PAIRS = {
    "markets": (3, 4, "日内", "24 小时", "on the day", "24 hours"),
    "revenue": (1, 5, "宏碁", "环球晶", "Acer", "GlobalWafers"),
    "merger": (6, 3, "合并计划", "合并谈判", "merger", "Merger Talks"),
    "models": (0, 10, "图像模型", "上手实测", "image model", "hands-on review"),
}


REASONS = {
    "markets": (
        "两条快讯说的是同一个价格关口。日内和过去 24 小时的起点不同，阅读时要保留两种涨幅。",
        "Both alerts describe the same price threshold. The gains use different time windows, so keep both figures when you read the reports.",
    ),
    "revenue": (
        "月份和句式一样，发布公告的公司却不同。原始归档把 14 家公司的营收挤成一条，回放将它们分成了 14 组。",
        "The month and wording match, but the companies differ. The archived reader put 14 reports together. The replay separates all 14.",
    ),
    "merger": (
        "估值分歧和比特币持仓是两种角度，背后却是同一场谈判。回放把七篇报道留在了一组。",
        "A valuation dispute and a question about bitcoin both lead back to the same talks. The replay keeps seven angles on that event together.",
    ),
    "models": (
        "一篇介绍产品发布，另一篇记录实际使用体验。两篇都提到了图层，但评测给了读者独立的判断依据。",
        "One article announces an image model. The other tests it. Both mention layers, but the review gives readers a second perspective on image quality.",
    ),
}


def _questions():
    snapshots = json.loads(FIXTURE.read_text(encoding="utf-8"))
    translations = json.loads((LAB / "title_translations.json").read_text(encoding="utf-8"))
    results = []
    for key, (a, b, zh_a, zh_b, en_a, en_b) in PAIRS.items():
        date, ranks = CASES[key]
        titles = [title for rank in ranks for title in snapshots[date]["ranks"][rank]["titles"]]
        groups = group_titles(news_dedup_engine, titles)
        together = any(titles[a] in group and titles[b] in group for group in groups)
        item = {"key": key, "date": date, "same": together}
        for lang, highlights in (("en", (en_a, en_b)), ("zh", (zh_a, zh_b))):
            def local(title):
                original = "zh" if re.search(r"[\u3400-\u9fff]", title) else "en"
                return title if lang == original else translations[title]

            item[lang] = dict(topic=COPY[key][lang][0], reason=REASONS[key][int(lang == "en")], highlights=highlights,
                              titles=[local(titles[a]), local(titles[b])])
        results.append(item)
    return results


def _copy(lang):
    en = lang == "en"

    def t(zh, english):
        return english if en else zh

    return dict(
        title=t("这两条新闻，该合并吗？", "Same story or two?"),
        brand=t("信号早报", "Signal Brief"),
        heading=t("这两条新闻，该合并吗？四题新闻去重挑战 · 信号早报",
                  "Same story or two? A news deduplication quiz · Signal Brief"),
        description=t("你来当早报编辑。判断四对新闻标题该合并还是分开，看看 Python 如何处理营收公告、并购、行情和 AI 报道。",
                      "Edit a morning brief in four decisions. Compare your choices with a Python replay of market alerts, earnings, merger talks and AI stories."),
        image_alt=t("两则 ETH 行情快讯，分别给出日内与 24 小时涨幅。要合为一条吗？",
                    "Two Ether headlines show different gains over different time windows. Would you group them?"),
        language=t("English", "中文"),
        intro=t("你来当早报编辑。判断四对标题该合并还是分开，再看看 Python 的分组结果。",
                "You edit the morning brief. Make four calls, then compare your choices with a Python news reader."),
        merge=t("合为一条", "Group together"), split=t("分开保留", "Keep separate"),
        replay=t("查看原始标题 ↗", "See the original headlines ↗"),
        next=t("下一题 →", "Next pair →"), reset=t("再来一次 ↻", "Play again ↻"),
        result=t("程序回放", "Python replay"),
        agree=t("与你一致", "You agreed"), differ=t("与你的判断不同", "You chose differently"),
        score=t("与你一致的题数", "Matching decisions"),
        share=t("复制挑战链接", "Copy quiz link"), copied=t("已复制", "Copied"),
        manual=t("请手动复制链接", "Copy the selected link"),
        source=t("在 GitHub 查看源码 ↗", "Explore the code on GitHub ↗"),
        play=t("试试自己的标题 ↗", "Try your own headlines ↗"),
        note=t("题目来自 2026 年 12 月 8–9 日的存档，含译文。回放用每组完整原文计算。编辑也可以有不同判断。",
               "From the Dec 8–9, 2026 archive, with translations. The replay uses each complete set of original headlines. Editorial choices can differ."),
        archive=t("对照全部案例", "See all cases"),
        disabled=t("请启用 JavaScript 答题，或直接查看归档案例。", "Enable JavaScript to play or browse the archived cases."),
    )


def write_quiz(app_dir: Path, site_base: str, *, space_dir: Path | None = None) -> list[str]:
    """Optionally export a self-contained Space alongside the two site routes."""
    site = site_base.rstrip("/") + "/"
    assets = app_dir / "lab/quiz"
    assets.mkdir(parents=True, exist_ok=True)
    for filename in ("quiz.css", "quiz.js", "quiz-zh.png", "quiz-en.png"):
        copyfile(LAB / filename, assets / filename)

    template = Template((LAB / "quiz.html").read_text(encoding="utf-8"))
    questions = _questions()
    labels = {lang: _copy(lang) for lang in ("zh", "en")}
    data = json.dumps(dict(questions=questions, labels=labels), ensure_ascii=False,
                      separators=(",", ":")).replace("<", r"\u003c")
    urls = [site + prefix + "lab/quiz/" for prefix in ("", "en/")]

    def render(lang, space=False):
        en = lang == "en"
        root = "../../../" if en else "../../"
        prefix = "en/" if en else ""
        base = site if space else root
        link = base + prefix
        params = "?utm_source=hf_quiz" if space else ""
        if space:
            styles = '<style>' + (LAB / "quiz.css").read_text(encoding="utf-8") + '</style>'
            script = '<script>' + (LAB / "quiz.js").read_text(encoding="utf-8") + '</script>'
        else:
            styles = (f'<link rel="icon" href="{root}icon.svg">\n'
                      f'<link rel="stylesheet" href="{root}lab/quiz/quiz.css">')
            script = f'<script src="{root}lab/quiz/quiz.js"></script>'
        first = questions[0][lang]
        return template.substitute(
            **{k: escape(v) for k, v in labels[lang].items()},
            lang="en" if en else "zh-CN", locale="en_US" if en else "zh_CN",
            canonical=escape(urls[int(en)]), zh=escape(urls[0]), en=escape(urls[1]),
            image=escape(site + f"lab/quiz/quiz-{lang}.png"), styles=styles, script=script,
            alternate=escape(("?lang=zh" if en else "?lang=en") if space else
                             root + ("" if en else "en/") + "lab/quiz/"),
            github=GITHUB, home=escape(link + ("live/" + params if en else "?lang=zh" + params.replace("?", "&"))),
            library=escape(link + "lab/dedup/" + params), tool=escape(link + "lab/play/" + params),
            topic=escape(first["topic"]), first=escape(first["titles"][0]), second=escape(first["titles"][1]),
            size=len(questions), data=data, space="true" if space else "false",
        )

    for lang, prefix in (("zh", ""), ("en", "en/")):
        folder = app_dir / prefix / "lab/quiz"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "index.html").write_text(render(lang), encoding="utf-8")

    if space_dir is not None:
        space_dir.mkdir(parents=True, exist_ok=True)
        (space_dir / "index.html").write_text(render("en", space=True), encoding="utf-8")
    return urls
