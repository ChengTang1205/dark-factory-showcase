"""Bilingual, script-independent walkthroughs for the open-source Signal Brief."""

from __future__ import annotations

from html import escape
import json
from pathlib import Path

if __package__:
    from .brief_og import _FastCanvas
else:
    from brief_og import _FastCanvas


REPO = "https://github.com/ChengTang1205/signal-brief"
PAGES_DOC = "https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site"
RUN_DOC = "https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow"

# The first entry in each language is the collection. The rest are reading order.
GUIDES = {
    "zh-CN": {
        "": ("RSS 新闻去重与自建早报教程 · 信号早报", "用真实标题测试新闻去重，挑选 AI 论文信源，再用 GitHub Actions 把选好的内容发布成自己的双语早报。每篇都配有示例和检查方法。"),
        "dedup": ("如何用 Python 给 RSS 新闻标题去重？", "14 家公司的营收公告要拆开，7 篇并购报道要合并。用两个归档样本和自己的标题测试 Python 分组规则，找出误合并和漏合并。"),
        "research": ("用 arXiv 和 Hugging Face 定制 AI 论文早报", "从 AI 论文模板选信源，优先展示检索和评测论文，检查过滤词，导出可直接用于信号早报的 feeds.json。"),
        "actions": ("用 GitHub Actions 自动发布双语 RSS 早报", "从开源模板创建仓库，替换信源，在 GitHub Pages 发布第一份早报。核对手动运行、定时更新和推送预览的区别。"),
    },
    "en": {
        "": ("RSS deduplication and self-hosting guides · Signal Brief", "Test news grouping on archived headlines, choose AI paper feeds and publish a bilingual RSS briefing. Each guide includes a worked example and a way to check the result."),
        "dedup": ("How to deduplicate RSS headlines with Python", "Separate 14 revenue reports and keep seven accounts of one merger together. Replay both samples and check your own headlines for false merges and missed matches."),
        "research": ("Build an AI paper digest with arXiv and Hugging Face", "Select research feeds, give retrieval and evaluation papers a boost, check for unwanted exclusions and export a working feeds.json for Signal Brief."),
        "actions": ("Publish a bilingual RSS digest with GitHub Actions", "Create a repository from the template, replace the feeds and deploy to GitHub Pages. Check the first build, scheduled updates and delivery preview."),
    },
}

# Portable diagrams with the same dimensions and palette as the market cards.
CARDS = {
    "": ("SIGNAL BRIEF GUIDES", ("RSS", "PYTHON", "PAGES")),
    "dedup": ("RSS DEDUPLICATION", ("14 / 14", "7 / 1", "PYTHON")),
    "research": ("AI PAPER DIGEST", ("ARXIV", "HF PAPERS", "FEEDS.JSON")),
    "actions": ("GITHUB ACTIONS", ("TEMPLATE", "BUILD", "PAGES")),
}


def _card(path: Path, key: str) -> None:
    title, steps = CARDS[key]
    canvas = _FastCanvas()
    cyan, white, muted = (64, 205, 239), (241, 246, 255), (159, 183, 216)
    canvas.draw_text("SIGNAL BRIEF   /   GUIDES", 72, 74, 4, cyan)
    canvas.draw_text(title, 72, 184, 9, white)
    for i, step in enumerate(steps):
        x = 72 + i * 360
        canvas.fill_rect(x, 345, 332, 152, (28, 49, 84))
        canvas.fill_rect(x, 345, 332, 5, cyan)
        canvas.draw_text(f"0{i+1}", x + 24, 376, 3, muted)
        canvas.draw_text(step, x + 24, 432, 4, white)
    canvas.draw_text("GITHUB.COM/CHENGTANG1205/SIGNAL-BRIEF", 72, 552, 3, muted)
    canvas.save_png(path)


def _dedup(root: str, en: bool) -> str:
    lab = root + ("en/" if en else "") + "lab/"
    download = root + "lab/dedup/signal-brief-dedup.zip"
    tests = REPO + "/blob/main/tests/test_news_dedup_engine.py"
    commands = """<pre><code>python3 signal-brief-dedup.zip --example revenue
python3 signal-brief-dedup.zip --example merger</code></pre>"""
    package = f"""<pre><code>python -m pip install {REPO}/releases/download/dedup-v0.1.0/signal_brief_dedup-0.1.0-py3-none-any.whl
signal-brief-dedup headlines.txt</code></pre>"""
    check = """<pre><code>from signal_brief_dedup import group_headlines

titles = ["Google launches Pixel 10",
          "Google unveils Pixel 10",
          "Google unveils Pixel 11"]
assert group_headlines(titles) == [titles[:2], titles[2:]]</code></pre>"""
    verify = REPO + "/blob/dedup-v0.1.0/examples/verify_groups.py"
    api = REPO + "/blob/dedup-v0.1.0/docs/dedup-python.md"
    custom = "<pre><code>python3 signal-brief-dedup.zip --file headlines.txt</code></pre>"
    if en:
        return f"""
<h2>01 / Decide what belongs together</h2>
<p>Would you group a product announcement with a hands-on review? Try the <a href="{lab}quiz/">four-pair headline quiz</a> before you check the Python results.</p>
<p>Start with the <a href="{lab}dedup/revenue/">14 revenue announcements</a>. Mask the company names and they read like copies of one release. Put the names back. Each issuer reports its own numbers, so one cluster would hide 13 companies.</p>
<p>Now open the <a href="{lab}dedup/merger/">seven merger headlines</a>. One headline discusses a valuation gap, another a share price. Both describe the same pair of companies ending talks. Splitting whenever the wording changes would repeat the story.</p>
<h2>02 / Run both checks offline</h2>
<p>Download the <a href="{download}" download>Python replay ZIP</a>. Keep it zipped. Open a terminal in the download folder and use Python 3.10 or later. The replay uses the standard library.</p>
{commands}
<p>Check the first line of each run. Expect 14 groups for the 14 revenue headlines and one group for the seven merger headlines. Read the titles below each group number. Two mistakes can cancel out in a count.</p>
<h2>03 / Add one hard pair of your own</h2>
<p>Choose two headlines about one announcement and a third with a similar phrase about a different company. Write down which pair should stay together. Save all three as UTF-8 plain text in <code>headlines.txt</code>, one per line, next to the ZIP.</p>
{custom}
<p>If all three merge, compare the issuer names. If every title stands alone, look for abbreviations or translations. Keep the example and your expected grouping as a <a href="{tests}">regression test</a> before adjusting a rule.</p>
<h2>04 / Test the membership of each group</h2>
<p>Two groups can still be wrong. Try three headlines about two phone models. A rule that groups by verb would put the two “unveils” headlines together. That would hide a model change. Install the standalone package in a Python 3.10+ environment, then run it on the same file as above.</p>
{package}
<p>Run this Python check. The first two lines belong together even though the verbs differ. The third changes just one digit.</p>
{check}
<p>For bilingual feeds with existing translations, pass one <code>match_titles</code> entry per original. The <a href="{api}" data-github-target="github_guide_package">Python example</a> shows how to compare a shared language and keep the originals. The package does no translation.</p>
<h2>05 / Look at a missed match</h2>
<p>The <a href="{verify}" data-github-target="github_guide_check">replay script</a> checks 41 headlines in four small batches. Try the fifth batch too. Three reports name Minis, but a fourth describes a workplace AI agent without naming the product. The engine leaves that headline on its own. Inspect the original before merging it. A lower similarity threshold can also merge unrelated announcements from the same company.</p>
<aside>This replay uses titles alone. The live reader can also use snippets and a later cross-language pass. These two samples check specific errors. They cannot establish the accuracy of a whole feed.</aside>
<a class="action" href="{lab}play/">Try your headlines in the browser →</a>"""
    return f"""
<h2>01 / 先写下哪些报道应该放在一起</h2>
<p>同一款产品的发布消息和上手实测，该合并吗？先做一次<a href="{lab}quiz/">新闻标题分组小测</a>，再把你的判断与 Python 的分组结果对照。</p>
<p>打开<a href="{lab}dedup/revenue/">14 家公司的营收公告</a>。如果遮住公司名，月份和句式几乎一样。再看公司名，每家都在披露自己的数字。合成一组会让读者错过另外 13 家公司。</p>
<p>接着看<a href="{lab}dedup/merger/">七篇并购报道</a>。有的写估值分歧，有的写股价变化，但它们都提到了同一对公司结束谈判。若仅凭措辞不同就拆组，读者会反复读到同一件事。</p>
<h2>02 / 在本地运行两组对照</h2>
<p>下载 <a href="{download}" download>Python 回放压缩包</a>，保留 ZIP 格式。在下载目录打开终端，用 Python 3.10 或更新版本执行下面两行命令。回放只用到标准库。</p>
{commands}
<p>第一条命令应输出 14 条标题、14 个事件，第二条应输出 7 条标题、1 个事件。接着逐组核对成员。一次误合并和一次误拆分可能刚好抵消，组数对了，分组仍有可能出错。</p>
<h2>03 / 用自己的三条标题检查边界</h2>
<p>找两条描述同一次公告的标题，再加一条句式相似但公司不同的标题。先记下哪两条应当同组。把标题逐行存入 UTF-8 纯文本文件 <code>headlines.txt</code>，放在 ZIP 旁边。</p>
{custom}
<p>三条都合并时，检查公司名是否被忽略。三条都拆开时，检查简称和译名。把出错标题和预期分法写成<a href="{tests}">回归测试</a>，再修改规则，就能及时发现旧问题是否重现。</p>
<h2>04 / 组数对了，成员也对吗？</h2>
<p>假设三条标题描述两款手机。后两条用了相同的发布动词，型号只差一位数字。如果按动词分组，仍会得到两组，却把不同型号放在了一起。在 Python 3.10 或更新版本的环境中安装独立包，先试一下刚才保存的文件。</p>
{package}
<p>再用下面这段代码检查每组的成员。前两条的动词不同，却都在报道同一个型号。</p>
{check}
<p>如果中英文信源已经提供译文，按原顺序传入同一语言的 <code>match_titles</code>，即可用译文匹配并保留原始标题。独立包本身不翻译，详见<a href="{api}" data-github-target="github_guide_package">双语调用示例</a>。</p>
<h2>05 / 再看一次漏合并</h2>
<p><a href="{verify}" data-github-target="github_guide_check">复现实验脚本</a>分四批检查 41 条标题。再看第五批里的一个难点。三篇报道都提到 Minis，另一篇只写谷歌的办公助手，省略了产品名，程序将它单独列出。遇到这种情况，先打开原文核实。如果直接调低相似度门槛，很容易把同一公司的不同产品合并。</p>
<aside>回放只用标题。线上早报还可能用到摘要和后续跨语言匹配。两个样本只能检验这些具体错误，无法推断全部信源的准确率。</aside>
<a class="action" href="{lab}play/">在浏览器里试试自己的标题 →</a>"""


def _research(root: str, en: bool) -> str:
    n8n = root + ("en/" if en else "") + "n8n/"
    preset = root + "builder/?preset=research&amp;lang=" + ("en" if en else "zh")
    sample = "<pre><code>retrieval, reranking, benchmark</code></pre>"
    validate = "<pre><code>python3 -m json.tool feeds.json</code></pre>"
    if en:
        return f"""
<h2>01 / Choose a reading question</h2>
<p>Suppose you want to know which retrieval methods beat an existing baseline. Open the <a href="{preset}">AI research preset</a>. Start with <b>arXiv cs.AI</b> and <b>HuggingFace Daily Papers</b>. Uncheck MIT News Research and OpenAI News for a narrower first pass. Add them back if you want lab announcements too.</p>
<p>Check the selected feeds and the current headlines. The preview shows up to five matches from this edition. A new custom feed will only be fetched in the next build.</p>
<h2>02 / Rank before you exclude</h2>
<p>Paste these terms into <b>Extra keywords to boost</b>. They add to the existing list. A matching title can rise in the ranking, while papers with unfamiliar terms can still appear.</p>
{sample}
<p>Leave exclusions blank at first. For example, excluding <code>survey</code> can also remove a useful benchmark whose snippet discusses an earlier survey. The build checks exclusions in both titles and snippets. It also considers freshness and source weight when ranking.</p>
<h2>03 / Check the file you will publish</h2>
<p>Choose <b>Preview JSON</b>. Look for both sources under <code>feeds</code> and your three terms under <code>boost_keywords</code>. Download <code>feeds.json</code>. If you edited it by hand, check the syntax in the download folder.</p>
{validate}
<p>Check the feed format too. The arXiv source uses RSS. Hugging Face Daily Papers uses a JSON feed, so keep <code>"format": "hf_papers"</code> on that entry when editing by hand.</p>
<p>Replace <code>brief_runner/feeds.json</code> in your own copy and <a href="../actions/">publish the digest</a>. After one edition, open the most relevant paper and record its dataset, baseline and metric. If none answer your question, try adding the dataset name before broadening your sources.</p>
<aside>Copy preset link shares the starting selection. Custom feeds and keywords stay out of that link. The exported file contains your choices, so use only public feed addresses and terms you are willing to publish.</aside>
<p>Prefer a daily message? Use the <a href="{n8n}">arXiv workflow for self-hosted n8n</a> to send excerpts from paper abstracts to your Telegram bot.</p>
<a class="action" href="{preset}">Build my research digest →</a>"""
    return f"""
<h2>01 / 先确定一个阅读问题</h2>
<p>假设你想知道哪些检索方法能超过现有基准。打开<a href="{preset}">AI 论文模板</a>，先保留 <b>arXiv cs.AI</b> 和 <b>HuggingFace Daily Papers</b>，取消勾选 MIT News Research 和 OpenAI News。想同时了解实验室动态时，再把后两项加回来。</p>
<p>核对信源数量和当期预览。预览最多列出本期五条匹配标题，新增的自定义信源要等到下一次构建才会抓取。</p>
<h2>02 / 先调排序，再决定过滤什么</h2>
<p>把下面三个词填入「额外优先显示」。它们会追加到原有词表。标题命中时可以获得更高的排序权重，使用新术语的论文仍有机会出现。</p>
{sample}
<p>先把「额外过滤词」留空。例如，过滤 <code>survey</code> 会漏掉一篇在摘要里引用旧综述的基准测试论文。构建时过滤词会同时检查标题和摘要，排序还要考虑时效和信源权重。</p>
<h2>03 / 检查真正要发布的配置</h2>
<p>展开「预览 JSON」，在 <code>feeds</code> 中确认两家信源，在 <code>boost_keywords</code> 中确认刚才加的三个词。下载 <code>feeds.json</code>。如果手动修改过文件，可以在下载目录运行下面的命令检查语法。</p>
{validate}
<p>还要核对信源格式。arXiv 使用 RSS，Hugging Face Daily Papers 返回 JSON。手动编辑时，记得为后者保留 <code>"format": "hf_papers"</code>。</p>
<p>在自己的仓库替换 <code>brief_runner/feeds.json</code>，然后<a href="../actions/">发布早报</a>。第一期出来后，挑一篇最相关的论文，记下数据集、比较基线和评测指标。如果没有一篇回答你的问题，先试试加入具体的数据集名称。</p>
<aside>「复制模板链接」只分享起始方案，不含自定义信源或关键词。导出的文件会保留你的设置，请只填写可公开的订阅地址和词条。</aside>
<p>想直接收到每日推送？用<a href="{n8n}">自托管 n8n 的 arXiv 工作流</a>通过自己的 Telegram 机器人接收论文摘要摘录。</p>
<a class="action" href="{preset}">定制我的论文早报 →</a>"""


def _actions(root: str, en: bool) -> str:
    n8n = root + ("en/" if en else "") + "n8n/"
    workflow = REPO + "/blob/main/.github/workflows/update-brief.yml"
    builder = root + "builder/?lang=" + ("en" if en else "zh")
    if en:
        return f"""
<h2>01 / Make a copy you control</h2>
<p>Sign in to GitHub and <a href="{REPO}/generate">create a repository from the Signal Brief template</a>. Choose an owner and a name such as <code>my-brief</code>. Use a public repository if you are happy to publish the configuration. Never put a private RSS URL, access token or webhook in a feed file.</p>
<p>For the first build, keep the default feeds or replace <code>brief_runner/feeds.json</code> with the <a href="{builder}">builder download</a>. Commit the file to your default branch. The base reader and local translation can run without a paid AI key.</p>
<h2>02 / Choose GitHub Actions as the publishing source</h2>
<p>In your copy, open <b>Settings → Pages</b>. Under <b>Build and deployment → Source</b>, choose <b>GitHub Actions</b>. The template already includes a <a href="{workflow}">publishing workflow</a>. Skip the suggested starters. See <a href="{PAGES_DOC}">GitHub’s Pages settings</a> if your options differ.</p>
<p>Open <b>Actions → Build &amp; Deploy Signal Brief → Run workflow</b>. Choose the default branch and start the run. The build runs tests, fetches feeds and writes the site to <code>dist</code>. The manual run previews messages in the log and can publish the site. It skips delivery to chat apps.</p>
<h2>03 / Verify the site and the next update</h2>
<p>Open the URL shown by the <code>deploy</code> job. Check a headline against its original, then open <code>rss.xml</code> under that same site URL. For a project site, keep the repository name in the path.</p>
<pre><code>https://YOUR-ACCOUNT.github.io/my-brief/
https://YOUR-ACCOUNT.github.io/my-brief/rss.xml</code></pre>
<p>The template requests a scheduled run every 30 minutes. Check the next scheduled run and the timestamp on the home page. If the build succeeds but deployment is skipped, check the Pages source and start a fresh run. If the button is missing, check your write access and the workflow on the default branch against <a href="{RUN_DOC}">GitHub’s manual-run guide</a>.</p>
<aside>Start with the site and RSS. Add optional delivery credentials only in your own repository under Settings → Secrets and variables → Actions. Scheduled runs can send messages once delivery is configured.</aside>
<p>Already run n8n on your own server? Browse the <a href="{n8n}">self-hosted workflows for AI news, stock alerts and arXiv papers</a> and choose a delivery schedule.</p>
<a class="action" href="{REPO}/generate">Create my repository →</a>"""
    return f"""
<h2>01 / 在自己的仓库保留一份配置</h2>
<p>登录 GitHub，<a href="{REPO}/generate">从信号早报模板创建仓库</a>。选择所有者，仓库名可以用 <code>my-brief</code>。如果愿意公开配置，可以选公开仓库。请勿把私人订阅链接、访问令牌或推送密钥写入信源文件。</p>
<p>第一次可以保留默认信源，也可以用<a href="{builder}">配置器下载的文件</a>替换 <code>brief_runner/feeds.json</code>，提交到默认分支。基础阅读器和本地翻译无需付费 AI 密钥。</p>
<h2>02 / 设置发布来源并运行一次</h2>
<p>在你的仓库打开 <b>Settings → Pages</b>，在 <b>Build and deployment → Source</b> 下选择 <b>GitHub Actions</b>。模板已经包含<a href="{workflow}">发布工作流</a>，可以跳过推荐模板。如果选项不同，参阅 <a href="{PAGES_DOC}">GitHub Pages 配置说明</a>。</p>
<p>打开 <b>Actions → Build &amp; Deploy Signal Brief → Run workflow</b>，选择默认分支并启动。构建任务会先跑测试，再抓取信源，并把站点写入 <code>dist</code>。手动运行可以发布网站，同时只在日志预览推送内容，跳过聊天应用的消息发送。</p>
<h2>03 / 检查网站和下一次更新</h2>
<p>打开 <code>deploy</code> 任务给出的地址。选一条新闻核对原文，再打开同一站点下的 <code>rss.xml</code>。如果是项目站点，保留网址中的仓库名。</p>
<pre><code>https://YOUR-ACCOUNT.github.io/my-brief/
https://YOUR-ACCOUNT.github.io/my-brief/rss.xml</code></pre>
<p>模板设置了每 30 分钟一次的定时任务。检查下一次定时运行记录和首页时间戳。如果构建成功但部署被跳过，请核对 Pages 发布来源，再启动一次。如果没有手动运行按钮，按 <a href="{RUN_DOC}">GitHub 手动运行说明</a>检查写入权限和默认分支上的工作流。</p>
<aside>建议先验证网页和 RSS。需要推送时，把凭据放入自己仓库的 Settings → Secrets and variables → Actions 下的 Secrets。完成配置后，定时任务可以真正发送消息。</aside>
<p>如果你已自托管 n8n，还可以从<a href="{n8n}">AI 新闻、自选股和 arXiv 论文工作流</a>中选一个，单独设置推送时间。</p>
<a class="action" href="{REPO}/generate">用模板创建我的仓库 →</a>"""


BODIES = {"dedup": _dedup, "research": _research, "actions": _actions}
STYLE = """
*{box-sizing:border-box}
body{margin:0;background:#f7f8fb;color:#182335;font:17px/1.75 system-ui,-apple-system,"PingFang SC",sans-serif;overflow-wrap:anywhere}
header{background:#fff;border-bottom:1px solid #d6dee8}
nav,main{max-width:960px;margin:auto;padding:0 clamp(16px,4vw,48px)}
nav{display:flex;align-items:center;flex-wrap:wrap;gap:8px 18px;min-height:72px;padding-block:12px}
a{color:#164e89;text-underline-offset:4px;text-decoration-thickness:1px}
a:hover{text-decoration-thickness:2px}
a:focus-visible{outline:3px solid #047d78;outline-offset:4px}
nav a,.related a,.action,.support a{text-decoration:none;font-weight:650}
nav a:hover,.related a:hover{text-decoration:underline}
nav a{font-size:15px}
.brand{font-size:21px;letter-spacing:-.04em;color:#132f52;margin-right:auto}
.brand:before{content:'';display:inline-block;width:4px;height:1em;background:#245189;vertical-align:-.08em;margin-right:8px}
main{padding-block:clamp(30px,6vw,64px)}
.label,.num{font:650 14px/1.4 ui-monospace,monospace;letter-spacing:.06em;color:#00675e}
h1{font-size:clamp(29px,5vw,48px);letter-spacing:-.035em;line-height:1.24;margin:12px 0 16px;text-wrap:balance}
.lead{font-size:clamp(17px,2vw,20px);color:#44556d;margin:0 0 30px;max-width:70ch}
article{border:1px solid #d7e0eb;background:white;border-radius:12px;padding:clamp(16px,4vw,42px)}
h2{font-size:clamp(21px,3vw,25px);line-height:1.4;margin:36px 0 12px;letter-spacing:-.02em}
article h2:first-child{margin-top:0}
p{margin:10px 0 16px}
code{font-size:.9em;background:#edf3fa;color:#153e71;border-radius:4px;padding:.1em .23em}
pre{background:#132d4f;padding:16px;border-radius:7px;white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.65}
pre code{padding:0;color:#ecf6ff;background:none}
aside{border-left:3px solid #12776c;background:#eff9f7;padding:15px 18px;margin:24px 0;color:#214746;font-size:16px}
.action,.support a{display:inline-block;padding:11px 18px;background:#1e487c;color:white;border-radius:6px;text-align:center}
.action:hover,.support a:hover{background:#11355e}
.related{border-top:2px solid #213f64}
.related a{display:grid;grid-template-columns:2em 1fr auto;gap:10px;padding:21px 4px;border-bottom:1px solid #cbd6e4;align-items:baseline;font-size:clamp(18px,2.5vw,22px);line-height:1.45}
.related span{min-width:0}
.related small{display:block;color:#46576b;font-size:16px;font-weight:400;line-height:1.6;margin-top:6px}
.support{margin-top:30px;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:16px;font-size:15px}
@media(max-width:540px){nav{gap:6px 12px}.brand{width:100%}.related a{grid-template-columns:1.55em 1fr auto;gap:6px}body{font-size:16px}pre{padding:11px}}
"""


def _page(base: str, key: str, lang: str) -> str:
    en = lang == "en"
    brand = "Signal Brief" if en else "信号早报"
    content = GUIDES[lang]
    title, description = content[key]
    trail = "guides/" + (key + "/" if key else "")
    root = "../" * (trail.count("/") + int(en))
    prefix = "en/" if en else ""
    local = root + prefix
    canonical = base + prefix + trail
    alternate = root + ("" if en else "en/") + trail
    image = base + "guides/" + (key or "index") + ".png"
    full_title = f"{title} · {brand}" if key else title
    schema = {
        "@context": "https://schema.org",
        "@type": "TechArticle" if key else "CollectionPage",
        "name": title, "headline": title, "description": description,
        "inLanguage": lang, "url": canonical, "image": image,
        "author": {"@type": "Organization", "name": "Signal Brief", "url": base},
    }
    if not key:
        schema["hasPart"] = [
            {"@type": "TechArticle", "name": content[k][0], "url": canonical + k + "/"}
            for k in BODIES
        ]
    ld = json.dumps(schema, ensure_ascii=False).replace("<", "\\u003c")
    cards = []
    for n, slug in enumerate(BODIES, 1):
        if slug == key:
            continue
        heading, intro = content[slug]
        sub = "" if key else f"<small>{escape(intro)}</small>"
        cards.append(f'<a href="{local}guides/{slug}/"><span class="num">0{n}</span>'
                     f'<span>{escape(heading)}{sub}</span><span aria-hidden="true">→</span></a>')
    links_title = ("More guides" if en else "继续阅读") if key else ("Choose a guide" if en else "选择一篇教程")
    context = ("Save the examples and tests on GitHub." if en else "在 GitHub 收藏示例和测试，方便下次取用。")
    body = f"<article>{BODIES[key](root, en)}</article>" if key else ""
    label = "SIGNAL BRIEF / GUIDES" if en else "信号早报 / 实用教程"
    if key:
        label += f" / 0{list(BODIES).index(key) + 1}"
    return f"""<!doctype html>
<html lang="{lang}"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(full_title)}</title>
<meta name="description" content="{escape(description)}">
<link rel="canonical" href="{escape(canonical)}">
<link rel="alternate" hreflang="zh-CN" href="{escape(base + trail)}">
<link rel="alternate" hreflang="en" href="{escape(base + 'en/' + trail)}">
<link rel="alternate" hreflang="x-default" href="{escape(base + trail)}">
<meta property="og:type" content="{'article' if key else 'website'}">
<meta property="og:locale" content="{'en_US' if en else 'zh_CN'}">
<meta property="og:url" content="{escape(canonical)}">
<meta property="og:title" content="{escape(full_title)}">
<meta property="og:description" content="{escape(description)}">
<meta property="og:image" content="{escape(image)}">
<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{escape(title)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image:alt" content="{escape(title)}">
<meta name="twitter:title" content="{escape(full_title)}">
<meta name="twitter:description" content="{escape(description)}">
<meta name="twitter:image" content="{escape(image)}">
<script type="application/ld+json">{ld}</script>
<style>{STYLE}</style></head>
<body><header><nav>
<a class="brand" href="{root}{'en/live/' if en else '?lang=zh'}">{brand}</a>
<a href="{local}guides/">{'Guides' if en else '实用教程'}</a>
<a href="{local}open-source/">{'Open source' if en else '开源项目'}</a>
<a href="{alternate}" hreflang="{'zh-CN' if en else 'en'}" lang="{'zh-CN' if en else 'en'}">{'中文' if en else 'English'}</a>
</nav></header>
<main><div class="label">{label}</div><h1>{escape(title)}</h1>
<p class="lead">{escape(description)}</p>
{body}
<h2>{links_title}</h2><div class="related">{''.join(cards)}</div>
<footer class="support">{context}
<a href="{REPO}" data-star-context="guide_star" data-github-target="github_guide_star">{'☆ Star on GitHub' if en else '☆ 在 GitHub 点 Star'}</a>
</footer></main></body></html>"""


def write_guides(app_dir: Path, site_base: str) -> list[str]:
    """Return site-relative directory paths for the sitemap, including trailing slashes."""
    base = site_base.rstrip("/") + "/"
    for key in CARDS:
        _card(app_dir / "guides" / ((key or "index") + ".png"), key)
    paths = []
    for lang, content in GUIDES.items():
        for key in content:
            path = ("en/" if lang == "en" else "") + "guides/" + (key + "/" if key else "")
            folder = app_dir / path
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "index.html").write_text(_page(base, key, lang), encoding="utf-8")
            paths.append(path)
    return paths
