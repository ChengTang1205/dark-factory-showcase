"""Offline title clustering for the standalone Signal Brief download."""

import argparse
import json
from pathlib import Path
from zipfile import ZipFile


def group_titles(engine, titles):
    items = [engine.NewsItem(str(i), title, title) for i, title in enumerate(titles)]
    clusters = engine.NewsDeduplicator().cluster(items)
    groups = [sorted(int(member) for member in cluster.member_ids) for cluster in clusters]
    return [[titles[i] for i in group] for group in sorted(groups)]


def load_examples():
    folder = Path(__file__).parent
    if folder.is_file():
        with ZipFile(folder) as archive:
            return json.loads(archive.read("examples.json"))
    return json.loads((folder / "examples.json").read_text(encoding="utf-8"))


def main():
    import news_dedup_engine

    examples = load_examples()
    parser = argparse.ArgumentParser(description="Group a list of headlines into news events.")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--example", choices=examples, default="revenue", help="Replay archived titles")
    source.add_argument("--file", type=Path, help="UTF-8 text file with one headline per line")
    args = parser.parse_args()
    if args.file:
        lines = args.file.read_text(encoding="utf-8-sig").splitlines()
        titles = [line.strip() for line in lines if line.strip()]
        if not titles:
            parser.error("The file contains no headlines.")
    else:
        titles = examples[args.example]
    groups = group_titles(news_dedup_engine, titles)
    print(f"{len(titles)} headlines / {len(groups)} events")
    for i, group in enumerate(groups, 1):
        print(f"\n[{i:02}]")
        for title in group:
            print("  " + title)


if __name__ == "__main__":
    main()
