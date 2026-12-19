"""Static, bilingual headline comparisons and a matching offline Python replay."""

import json
import os
import re
from html import escape
from pathlib import Path
from shutil import copyfile
from string import Template
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

if __package__:
    from . import news_dedup_engine
    from .lab.replay import group_titles
else:
    import news_dedup_engine
    from lab.replay import group_titles


LAB = Path(__file__).resolve().with_name("lab")
FIXTURE = LAB.parents[1] / "tests" / "fixtures" / "dedup_top10_2026_12.json"
GITHUB = "https://github.com/ChengTang1205/signal-brief"
CASES = {
    "revenue": ("2026-12-08", ("3",)),
    "models": ("2026-12-09", ("6", "7", "110", "240")),
    "markets": ("2026-12-09", ("8",)),
    "merger": ("2026-12-08", ("2",)),
}

# Navigation, headline, standfirst, what to look for in the replay.
COPY = {
    "revenue": {
        "zh": ("月营收公告", "14 家公司的 11 月营收，算一条新闻吗？",
               "同样的月份、相似的句式，让 14 条公告挤进了同一组。用 Python 重新分组，看看公司名如何改变结果。",
               "先找宏碁和环球晶。两条都写了 11 月营收，但发布公告的公司不同。切换到原始归档，看看它们曾经挤在哪一组。"),
        "en": ("Revenue reports", "One month, 14 companies. One story?",
               "Fourteen November revenue headlines landed in one cluster. Replay the Python rules to see why the company name matters.",
               "Find Acer and GlobalWafers. Both reported November revenue. Switch to the archive to see where the two companies ended up together."),
    },
    "models": {
        "zh": ("中英 AI 报道", "两款 AI 产品和一篇实测，怎么分组？",
               "11 条中英文标题里，谷歌的名字反复出现。对比 Nano Banana 3 和 Gemini Minis 的发布报道，再找出那篇上手实测。",
               "先看两个产品各自的中英文报道。最后那篇也提到了 Nano Banana 3，为什么单独成组？标题中的「上手实测」点出了另一种写作目的。"),
        "en": ("AI launches", "Two AI launches and a hands-on review",
               "Google appears throughout these 11 Chinese and English headlines. Can the replay separate Nano Banana 3, Gemini Minis and a review?",
               "Look at the two product clusters. The last headline also names Nano Banana 3, but the words “hands-on review” signal a different kind of story."),
    },
    "markets": {
        "zh": ("行情快讯", "1500 和 1,500，算两次价格突破吗？",
               "这组历史样本里，黄金、股票、BTC 和 ETH 的 9 条快讯曾被放在一起。对照回放，看标的名称和数字写法怎样影响去重。",
               "两条 ETH 快讯都写了突破 1500 美元，一条标日内涨幅，一条标 24 小时涨幅。相同的关口可以归到一起，两个统计区间仍要分开读。"),
        "en": ("Market alerts", "Do 1500 and 1,500 mark two price moves?",
               "Nine archived alerts about stocks, metals, BTC and ETH shared one group. See how asset names and number formatting affect the replay.",
               "Both ETH alerts describe a move above $1,500. One measures the gain for the day and the other over 24 hours. Even in one cluster, those windows differ."),
    },
    "merger": {
        "zh": ("并购报道", "七种标题写法，为什么仍是同一场谈判？",
               "这组 SpaceX 与特斯拉的英文标题，有的写估值分歧，有的写股价反应。用同一套 Python 规则，观察哪些线索让七篇报道留在一起。",
               "对照第四条和最后一条。一个谈股价和比特币，一个谈估值。两者都把同一对公司和谈判告终联系起来，回放保留了原来的一组。"),
        "en": ("Merger talks", "Seven headlines. Why keep them together?",
               "These archived SpaceX and Tesla headlines take different angles on valuation and share prices. Replay the same Python rules to see what connects them.",
               "Compare the fourth headline with the last. Share prices, bitcoin and valuation are different angles on the same pair of companies ending talks. This group stays intact."),
    },
}


def _groups_html(groups, language, translations):
    en = language == "en"
    rows = []
    for number, titles in enumerate(groups, 1):
        items = []
        for title in titles:
            original = "zh" if re.search(r"[\u3400-\u9fff]", title) else "en"
            text = escape(title)
            if language != original:
                label = "Original" if en else "原文"
                text = (f'{escape(translations[title])}<details class="original"><summary>{label}</summary>'
                        f'<span lang="{original}">{text}</span></details>')
            items.append(f"<li>{text}</li>")
        count = len(titles)
        unit = ("title" if count == 1 else "titles") if en else "篇"
        rows.append(
            f'<div class="group"><div class="count">{"Group" if en else "组"} {number:02d}'
            f'<span>{count} {unit}</span></div><ul>{"".join(items)}</ul></div>'
        )
    return "".join(rows)


def _panel(key, groups, lang, translations, permalink, dedicated):
    original, replay = groups
    en = lang == "en"
    _, headline, _, hint = COPY[key][lang]
    date = CASES[key][0]
    count = sum(map(len, original))
    caption = f"{date} archive · {count} headlines" if en else f"{date} 归档 · {count} 条标题"
    heading = ("What to look for" if en else "对照看点") if dedicated else headline
    action = "Copy case link" if en else "复制案例链接"
    tests = "View Python tests" if en else "查看 Python 测试"
    more = "Open case" if en else "进入案例"
    details = "" if dedicated else f'<a href="{permalink}">{more} →</a>'
    controls = []
    for mode, name, data in (("original", "Archive" if en else "原始归档", original),
                             ("replay", "Replay" if en else "引擎回放", replay)):
        unit = ("group" if len(data) == 1 else "groups") if en else "组"
        controls.append(f'<button type="button" data-mode="{mode}" aria-pressed="{str(mode == "replay").lower()}">'
                        f'{name} <b>{len(data)}</b> {unit}</button>')
    return f"""
        <article id="{key}" class="case" data-permalink="{permalink}">
          <div class="caption">{caption} {details}</div>
          <h2>{escape(heading)}</h2>
          <p class="note">{escape(hint)}</p>
          <div class="modes" role="group" aria-label="{'Group by' if en else '选择分组方式'}">{"".join(controls)}</div>
          <div class="actions">
            <button type="button" class="share">{action}</button>
            <a href="{GITHUB}/blob/main/tests/test_news_dedup_engine.py" data-github-target="github_lab_tests"
               target="_blank" rel="noopener">{tests} ↗</a>
          </div>
          <div class="feedback" role="status"></div>
          <input class="manual" readonly hidden aria-label="{action}">
          <div data-result="original" hidden>{_groups_html(original, lang, translations)}</div>
          <div data-result="replay">{_groups_html(replay, lang, translations)}</div>
        </article>"""


def _download(folder: Path, examples: dict) -> None:
    license_text = (LAB / "LICENSE").read_text(encoding="utf-8")
    notice = "".join(f"# {line}\n" for line in license_text.splitlines())
    source = Path(news_dedup_engine.__file__).read_text(encoding="utf-8")
    engine = notice + "\n" + source
    (folder / "news_dedup_engine.py").write_text(engine, encoding="utf-8")
    files = {
        "news_dedup_engine.py": engine,
        "LICENSE": license_text,
        "__main__.py": (LAB / "replay.py").read_text(encoding="utf-8"),
        "examples.json": json.dumps(examples, ensure_ascii=False, indent=2),
    }
    with ZipFile(folder / "signal-brief-dedup.zip", "w") as archive:
        for name, contents in files.items():
            # Stable metadata lets readers compare downloads across scheduled builds.
            archive.writestr(ZipInfo(name), contents.encode("utf-8"), compress_type=ZIP_DEFLATED)


def _render(template, site, lang, case, groups, translations):
    en = lang == "en"

    def t(zh, english):
        return english if en else zh

    hub = t("lab/dedup/", "en/lab/dedup/")
    suffix = f"{case}/" if case else ""
    page = hub + suffix

    def relative(target):
        return Path(os.path.relpath(target, page)).as_posix() + "/"

    root = relative(".")
    brand = t("信号早报", "Signal Brief")
    lab = t("新闻去重实验室", "News deduplication lab")
    if case:
        _, heading, description, _ = COPY[case][lang]
    else:
        heading = t("相似的标题，讲的是同一件事吗？", "When do similar headlines tell different stories?")
        description = t("从月营收到并购谈判，对照四组新闻的原始归档与 Python 去重结果。可下载代码，用自己的标题离线复现。",
                        "Compare four archived news clusters with a Python replay. Download the code to try your own headlines offline.")
    links = []
    for n, key in enumerate(CASES, 1):
        selected = ' aria-current="page"' if key == case else ""
        links.append(f'<a data-case="{key}" href="{relative(hub + key)}"{selected}>'
                     f'<span>{n:02d}</span>{escape(COPY[key][lang][0])}</a>')
    panels = "".join(_panel(key, groups[key], lang, translations, relative(hub + key), bool(case))
                     for key in CASES if not case or key == case)
    example = case or "revenue"
    old, new = groups[example]
    image_alt = t(f"{COPY[example][lang][0]}，原始归档 {len(old)} 组，引擎回放 {len(new)} 组",
                  f"{COPY[example][lang][0]} · Archive {len(old)} → Replay {len(new)}")
    return template.substitute(
        lang=t("zh-CN", "en"), locale=t("zh_CN", "en_US"),
        canonical=escape(site + page), zh_url=escape(site + "lab/dedup/" + suffix),
        en_url=escape(site + "en/lab/dedup/" + suffix),
        alternate=relative(t("en/lab/dedup/", "lab/dedup/") + suffix),
        image=escape(site + f"lab/dedup/cards/{example}-{lang}.png"), image_alt=escape(image_alt),
        assets=relative("lab/dedup/"), home=root + t("", "en/live/"),
        play=relative(t("lab/play/", "en/lab/play/")) + "?sample=" + example,
        guide=relative(t("guides/dedup/", "en/guides/dedup/")),
        play_label=t("用这组原题试跑，或换成自己的标题", "Try this sample or paste your own headlines"),
        guide_label=t("分组规则详解", "How the rules work"),
        blog=root + t("blog/", "blog/zero-cost-serverless-finance-terminal-en.html"), hub=relative(hub), brand=brand, github=GITHUB,
        language=t("English", "中文"), title=escape(f"{heading} | {lab} · {brand}"),
        headline=escape(heading), description=escape(description), lab_name=lab,
        series=t("案例", "Case") + f" {list(CASES).index(case) + 1:02d} / 04" if case else "Python · MIT",
        examples=t("案例", "Examples"), links="".join(links), panels=panels, example=example,
        try_it=t("在本地复现", "Try it offline"), stdlib=t("仅需标准库", "Standard library only"),
        download_label=t("下载引擎", "Get Python code"),
        download=t("下载引擎与样本", "Download code and examples"),
        run=t("在下载目录打开终端，直接运行压缩包。", "Run the ZIP directly from your downloads folder."),
        copy=t("复制命令", "Copy command"), own_titles=t("换成自己的标题", "Use your own headlines"),
        instructions=t("在同一目录保存 UTF-8 格式的 headlines.txt，每行写一条标题，再运行以下命令。",
                       "Save one headline per line in headlines.txt (UTF-8) in the same folder, then run this command."),
        module=t("单独下载 Python 源码", "Download Python module"),
        source=t("在 GitHub 查看源码", "View source on GitHub"),
        star=t("在 GitHub 点 Star，收藏分组规则和测试", "Star Signal Brief on GitHub to revisit these examples"),
        method=t("回放用什么数据？", "What does the replay use?"),
        how=t("引擎只使用本案例的原始标题。它会比较词语、名称和数字，检查两个分组之间有多少对标题相互支持，再检查公司名和产品版本是否冲突。译文仅供阅读，展开「原文」可核对输入。",
              "The engine compares words, names and numbers in the original headlines, checks how many pairs support a merge and looks for conflicting issuers or versions. Translations are for reading only. Expand Original to check the input."),
        limits=t("原始分组取自 2026 年 12 月 8 日至 9 日的归档。回放省略导语和当日其他新闻，分组数不能衡量全站准确率。另一次固定样本审计中，14 条营收标题组成 91 对，误合并从 56 对降至 0 对。",
                 "The archive covers December 8–9, 2026. Replays exclude article leads and other stories from the day. Group counts do not measure overall accuracy. In a separate fixed-sample audit, incorrect pairings fell from 56 of 91 to 0 of 91 for revenue reports."),
        audit=t("审计方法和局限", "Audit and limitations"), samples=t("归档数据", "Archived samples"),
        read=t("阅读今日早报", "Read today’s edition"), blog_name=t("技术博客", "Engineering blog"),
    )


def _flow(titles, partition, indices):
    """Draw the actual membership of each headline in the archived or replayed set."""
    def y(index, size):
        return 93 if size == 1 else 9 + round(index * 168 / (size - 1))

    rows = {title: i for i, group in enumerate(partition) for title in group}
    paths, nodes = [], []
    for i, title in enumerate(titles):
        start, end = y(i, len(titles)), y(rows[title], len(partition))
        colour = ("a", "b")[indices.index(i)] if i in indices else "other"
        paths.append((colour, f'<path class="{colour}" d="M10 {start} C153 {start} 145 {end} 288 {end}"/>'))
        nodes.append(f'<circle class="{colour}" cx="10" cy="{start}" r="4"/>')
    for group in range(len(partition)):
        nodes.append(f'<rect x="284" y="{y(group, len(partition))-4}" width="8" height="8" rx="1"/>')
    # Keep the two highlighted headlines visible where the tracks converge.
    return ('<svg viewBox="0 0 298 186" aria-hidden="true">' +
            ''.join(p for _, p in sorted(paths, reverse=True)) + ''.join(nodes) + '</svg>')


def _tour_example(key, groups, translations):
    archive, replay = groups[key]
    titles = [title for group in archive for title in group]
    if key == "revenue":
        indices = (1, 5)
        notes = ("The archive grouped November sales together. Look at the company names.",
                 "Acer and GlobalWafers reported for the same month. Different issuers keep these reports apart.")
    else:
        indices = (3, 6)
        notes = ("Both headlines describe the same talks ending. One focuses on share prices, the other on valuation.",
                 "The wording changes, but both companies and the end of their talks connect the reports.")
    quotes = []
    for i in indices:
        title = titles[i]
        if key == "revenue":
            title = translations[title]
        quotes.append(f'<li><span>#{i+1:02d}</span> {escape(title)}</li>')
    figures = []
    for mode, partition, note in zip(("Archive", "Replay"), (archive, replay), notes):
        count = len(partition)
        unit = "group" if count == 1 else "groups"
        figures.append(
            f'<figure data-view="{mode.lower()}"><div class="axis"><span>{len(titles)} headlines</span>'
            f'<strong>{mode} · {count} {unit}</strong></div>{_flow(titles, partition, indices)}'
            f'<figcaption>{note}</figcaption></figure>')
    label = "English translations" if key == "revenue" else "Original headlines"
    return (f'<article data-example="{key}"><div class="clips"><h3>{escape(COPY[key]["en"][0])}</h3>'
            f'<small>{label} · {CASES[key][0]}</small><ul>{"".join(quotes)}</ul>'
            f'<a href="../lab/dedup/{key}/">Inspect all {len(titles)} headlines →</a></div>'
            f'<div class="chart" aria-live="polite">{"".join(figures)}</div></article>')


def _write_tour(app_dir, site, groups, translations):
    folder = app_dir / "en" / "tour"
    folder.mkdir(parents=True, exist_ok=True)
    url = site + "en/tour/"
    template = Template((LAB / "tour.html").read_text(encoding="utf-8"))
    page = template.substitute(
        canonical=escape(url), github=GITHUB, card=escape(site + "lab/dedup/cards/revenue-en.png"),
        examples="".join(_tour_example(key, groups, translations) for key in ("revenue", "merger")),
        headline=escape(groups["merger"][0][0][-1]),
    )
    (folder / "index.html").write_text(page, encoding="utf-8")
    return url


def write_lab(app_dir: Path, site_base: str) -> list[str]:
    """Compute each replay once. Both editions and the ZIP share its exact inputs."""
    folder = app_dir / "lab" / "dedup"
    (folder / "cards").mkdir(parents=True, exist_ok=True)
    site = site_base.rstrip("/") + "/"
    template = Template((LAB / "index.html").read_text(encoding="utf-8"))
    translations = json.loads((LAB / "title_translations.json").read_text(encoding="utf-8"))
    snapshots = json.loads(FIXTURE.read_text(encoding="utf-8"))
    examples, groups = {}, {}
    for key, (date, ranks) in CASES.items():
        original = [snapshots[date]["ranks"][rank]["titles"] for rank in ranks]
        titles = [title for group in original for title in group]
        examples[key] = titles
        groups[key] = (original, group_titles(news_dedup_engine, titles))
    _download(folder, examples)
    for filename in ("lab.js", "lab.css"):
        copyfile(LAB / filename, folder / filename)
    urls = []
    for lang, hub in (("zh", "lab/dedup/"), ("en", "en/lab/dedup/")):
        for case in ("", *CASES):
            path = hub + (f"{case}/" if case else "")
            (app_dir / path).mkdir(parents=True, exist_ok=True)
            page = _render(template, site, lang, case, groups, translations)
            (app_dir / path / "index.html").write_text(page, encoding="utf-8")
            if case:
                card = f"cards/{case}-{lang}.png"
                copyfile(LAB / card, folder / card)
            urls.append(site + path)
    urls.append(_write_tour(app_dir, site, groups, translations))
    return urls
