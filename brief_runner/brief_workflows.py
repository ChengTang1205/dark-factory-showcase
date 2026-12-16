"""Static bilingual catalog and byte-for-byte downloads of the n8n imports."""
from html import escape
from pathlib import Path
from shutil import copyfile

if __package__:
    from .brief_guides import REPO, STYLE
    from .brief_og import _FastCanvas
else:
    from brief_guides import REPO, STYLE
    from brief_og import _FastCanvas

SOURCE = Path(__file__).resolve().parents[1] / 'integrations' / 'n8n'
TEMPLATES = (
    ('ai-news', '08:00',
     ('AI 新闻晨报', '在过去 24 小时的 AI 新闻中匹配主题，排除不感兴趣的词，按信源顺序最多保留 5 条。'),
     ('AI morning digest', 'Match topics in the last 24 hours of AI news. Exclude unwanted terms and keep up to five headlines in feed order.')),
    ('stock-watch', '30 min',
     ('自选股新闻提醒', '每半小时扫描 4 个频道。给同一家公司填上中英文别名，例如 NVDA、英伟达和 NVIDIA，合并重复报道后最多选 6 条。'),
     ('Company watchlist', 'Scan four feeds every 30 minutes. Match a ticker and its aliases, such as NVDA and NVIDIA. Keep up to six recent, deduplicated news items.')),
    ('arxiv-digest', '15:00',
     ('arXiv 论文速览', '从 cs.AI 最近 30 小时的新论文和跨类投稿里选出最多 4 篇，按关键词相关度排序，保留原文摘要摘录与链接。'),
     ('arXiv reading list', 'Rank new and cross-listed cs.AI papers from the past 30 hours by keyword relevance. Get up to four papers with abstract excerpts and links.')),
)


def write_workflows(app: Path, site_base: str) -> list[str]:
    folder = app / 'n8n'
    folder.mkdir(exist_ok=True, parents=True)
    base = site_base.rstrip('/') + '/'
    for slug, *_ in TEMPLATES:
        name = slug + '.json'
        copyfile(SOURCE / name, folder / name)
    image = _FastCanvas()
    image.draw_text('SIGNAL BRIEF   /   N8N', 74, 86, 5, (95, 219, 240))
    image.draw_text('NEWS TO TELEGRAM', 74, 213, 9, (243, 247, 255))
    for i, caption in enumerate(('AI NEWS', 'STOCKS', 'ARXIV')):
        x = 74 + i * 360
        image.fill_rect(x, 392, 328, 113, (28, 49, 84))
        image.draw_text(caption, x + 27, 430, 5, (243, 247, 255))
    image.save_png(folder / 'preview.png')
    for en in (False, True):
        def t(zh, english):
            return english if en else zh
        path = t('n8n/', 'en/n8n/')
        root = t('../', '../../')
        local = root + t('', 'en/')
        lang = t('zh-CN', 'en')
        title = t('用 n8n 把新闻和论文发到 Telegram', 'Send news and papers to Telegram with n8n')
        desc = t('下载 3 个可自托管的 n8n 工作流，按主题筛选 AI 新闻、跟踪公司动态或整理 arXiv 论文。先预览，再决定是否定时发送。',
                 'Download three self-hostable workflows for AI news, company alerts and arXiv papers. Preview results in n8n before you schedule delivery.')
        cards = []
        for i, (slug, when, zh, english) in enumerate(TEMPLATES, 1):
            name, summary = t(zh, english)
            schedule = t('每 30 分钟', 'Every 30 min') if slug == 'stock-watch' else when
            cards.append(f"""<article id="{slug}"><span class="num">0{i} / {schedule}</span>
<h2>{name}</h2><p>{summary}</p>
<a class="action" href="{root}n8n/{slug}.json" data-flow="{slug}" download="{slug}.json"
aria-label="{t('下载', 'Download')} {name} JSON">{t('下载 JSON','Download JSON')} ↓</a></article>""")
        dest = app / path
        dest.mkdir(exist_ok=True, parents=True)
        html = f"""<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} · Signal Brief</title><meta name="description" content="{desc}">
<link rel="canonical" href="{escape(base + path)}">
<link rel="alternate" hreflang="zh-CN" href="{escape(base)}n8n/">
<link rel="alternate" hreflang="en" href="{escape(base)}en/n8n/">
<link rel="alternate" hreflang="x-default" href="{escape(base)}n8n/">
<meta property="og:url" content="{escape(base + path)}"><meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}"><meta property="og:type" content="website">
<meta property="og:image" content="{escape(base)}n8n/preview.png"><meta name="twitter:card" content="summary_large_image">
<style>{STYLE}
.flows{{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(min(100%,245px),1fr))}}
.flows article{{padding:22px;display:flex;flex-direction:column;align-items:start}}
.flows h2{{margin:12px 0 0}}.flows .action{{margin-top:auto}}li{{margin-bottom:12px}}.num{{font-size:13px}}
</style></head><body><header><nav>
<a class="brand" href="{root}{t('?lang=zh','en/live/')}">{t('信号早报','Signal Brief')}</a>
<a href="{local}guides/">{t('实用教程','Guides')}</a>
<a href="{root}{t('en/n8n/','n8n/')}" lang="{t('en','zh-CN')}">{t('English','中文')}</a></nav></header>
<main><div class="label">N8N / TELEGRAM</div><h1>{title}</h1><p class="lead">{desc}</p>
<section class="flows">{''.join(cards)}</section>
<aside>{t('时间均为香港时间。新闻模板默认从信号早报读取中文优先的 RSS，论文模板直接读取 arXiv 英文原文。','Times use Hong Kong time. The first two templates use Chinese-first feeds from Signal Brief. The third reads English abstracts directly from arXiv.')}</aside>
<h2>{t('先预览一条消息','Preview your first message')}</h2>
<ol><li>{t('在 n8n 新建工作流，选择','Create a workflow in n8n. Select')} <b>Import from File</b> {t('并导入 JSON。','and open your JSON file.')}</li>
<li>{t('打开','Open')} <b>Choose briefing rules</b>{t('，调整主题或公司名称，保持',' and edit the topics or companies. Leave')} <code>deliver</code> {t('为','set to')} <code>false</code>{t('。','.')}</li>
<li>{t('选中','Select')} <b>Compose one digest</b> {t('并点击','and click')} <b>Execute step</b>{t('。检查输出的 text，手动预览不会发送消息。','. Inspect the text output. Manual previews send no messages.')}</li>
<li>{t('需要推送时，在 Telegram 节点选择自己的凭据并设置测试聊天 ID。确认接收方后，将 deliver 改为 true 再发布。不要把密钥写入可分享的文件。','To enable delivery, select your own credentials in the Telegram node and set a test chat ID. Confirm the recipient before setting deliver to true and publishing. Keep secrets out of shared files.')}</li></ol>
<div class="support"><a href="{REPO}/tree/main/integrations/n8n" data-github-target="github_n8n_source">{t('查看配置与源码','Setup and source on GitHub')} ↗</a>
<a href="{local}guides/research/">{t('调整论文关键词','Choose research keywords')} →</a></div></main>
<script>document.querySelectorAll('[data-flow]').forEach(a=>a.addEventListener('click',()=>window.sbPulse?.('tool_use','n8n_'+a.dataset.flow.replaceAll('-','_'))));</script>
</body></html>"""
        (dest / 'index.html').write_text(html, encoding='utf-8')
    return ['n8n/', 'en/n8n/']
