"""Render the archived-headline replay and package the same engine for offline use."""

import json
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
CASES = {
    "revenue": (
        "月营收公告", "2026-12-08", ("3",),
        "同一个月，14 家公司的营收公告",
        "这些标题都写着“11 月营收”。引擎先提取公司名和月份，发行人不同的公告各自保留。",
    ),
    "models": (
        "中英 AI 报道", "2026-12-09", ("6", "7", "110", "240"),
        "同一家公司的两款产品，还有一篇实测",
        "先找出报道 Nano Banana 3 和 Gemini Minis 的中英文标题，再看上手实测是否与产品发布分开。",
    ),
    "markets": (
        "行情快讯", "2026-12-09", ("8",),
        "多个标的同时突破价格关口",
        "同一价格可以写作 1,500 或 1500。对照以太坊与比特币的快讯，观察同一标的的两种写法如何归组。",
    ),
    "merger": (
        "并购报道", "2026-12-08", ("2",),
        "七种英文写法，报道同一次并购谈判",
        "有的标题强调估值分歧，有的强调股价反应。共同出现的公司名和交易措辞帮助引擎识别同一件事。",
    ),
}


def _groups_html(groups: list[list[str]]) -> str:
    rows = []
    for number, titles in enumerate(groups, 1):
        articles = "".join(f"<li>{escape(title)}</li>" for title in titles)
        rows.append(
            f'<div class="group"><div class="count">组 {number:02d}<span>{len(titles)} 篇</span></div>'
            f'<ul>{articles}</ul></div>'
        )
    return "".join(rows)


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


def write_lab(app_dir: Path, site_base: str) -> list[str]:
    """Package the engine and publish a no-JS-readable replay of each selected case."""
    folder = app_dir / "lab" / "dedup"
    folder.mkdir(parents=True, exist_ok=True)
    url = site_base.rstrip("/") + "/lab/dedup/"
    snapshots = json.loads(FIXTURE.read_text(encoding="utf-8"))
    examples = {}
    links = []
    panels = []
    for key, (label, date, ranks, headline, note) in CASES.items():
        records = snapshots[date]["ranks"]
        original = [records[rank]["titles"] for rank in ranks]
        titles = [title for group in original for title in group]
        examples[key] = titles
        replay = group_titles(news_dedup_engine, titles)
        links.append(f'<a href="#{key}" data-case="{key}">{label}</a>')
        panels.append(f"""
        <article id="{key}" class="case">
          <div class="caption">{date} 归档 · {len(titles)} 条标题</div>
          <h2>{headline}</h2>
          <p class="note">{note}</p>
          <div class="modes" role="group" aria-label="选择分组方式">
            <button type="button" data-mode="original" aria-pressed="false">原始归档 <b>{len(original)}</b> 组</button>
            <button type="button" data-mode="replay" aria-pressed="true">引擎回放 <b>{len(replay)}</b> 组</button>
          </div>
          <div data-result="original" hidden>{_groups_html(original)}</div>
          <div data-result="replay">{_groups_html(replay)}</div>
        </article>""")
    page = Template((LAB / "index.html").read_text(encoding="utf-8")).substitute(
        canonical=escape(url), links="".join(links), panels="".join(panels)
    )
    (folder / "index.html").write_text(page, encoding="utf-8")
    for filename in ("lab.js", "lab.css"):
        copyfile(LAB / filename, folder / filename)
    _download(folder, examples)
    return [url]
