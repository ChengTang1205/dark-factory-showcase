"""Generate the static, browser-only feed configuration editor."""

import html
import json
from pathlib import Path

if __package__:
    from .en_labels import SOURCES
else:
    from en_labels import SOURCES


def _preview_rows(payload: dict) -> list[dict]:
    """Public headlines only, no user input, delivery settings or raw feed URLs."""
    import re
    rows = []
    for ev in payload.get("events") or []:
        title = str(ev.get("title") or "")
        translated = str(ev.get("title_en") or "")
        zh = ev.get("title_zh") or title
        en = translated if re.search("[一-鿿]", title) else title
        if not re.search("[一-鿿]", str(zh)):
            zh = ""
        if re.search("[一-鿿]", en):
            en = ""
        if ev.get("id") and (zh or en):
            rows.append(dict(id=ev["id"], source=ev.get("source"), zh=zh, en=en))
    return rows


def write_builder(app_dir: Path, site_base: str, payload: dict | None = None) -> None:
    config = json.loads(Path(__file__).with_name("feeds.json").read_text(encoding="utf-8"))
    # A feed title or URL can contain HTML. Keep it inside the JSON script.
    encoded = json.dumps(config, ensure_ascii=False).replace("<", r"\u003c")
    page = _PAGE.replace("__BASE__", html.escape(site_base.rstrip("/"))).replace("__CONFIG__", encoded)
    page = page.replace("__HEADLINES__", json.dumps(_preview_rows(payload or {}), ensure_ascii=True).replace("<", r"\u003c"))
    page = page.replace("__SOURCE_LABELS__", json.dumps(SOURCES, ensure_ascii=True))
    folder = app_dir / "builder"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "index.html").write_text(page, encoding="utf-8")


_PAGE = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>自建早报配置器 · 信号早报 | Signal Brief Builder</title>
<meta name="description" content="预览当期新闻，从早报模板开始，选择中英文 RSS 信源、关键词与推送渠道，下载可用于 GitHub Actions 的 feeds.json。">
<link rel="canonical" href="__BASE__/builder/">
<link rel="icon" href="../icon.svg">
<style>
*{box-sizing:border-box}
body{margin:0;background:#f4f5f7;color:#111827;font:15px/1.65 system-ui,"PingFang SC",sans-serif}
header{background:white;border-bottom:1px solid #d8dee6}
nav,main{max-width:1100px;margin:auto;padding:0 22px}
nav{display:flex;align-items:center;justify-content:space-between;min-height:60px}
nav a{font-size:19px;font-weight:750;text-decoration:none}
a{color:#0f4c81;text-underline-offset:3px}
h1,h2{font-family:Georgia,"Songti SC",serif;line-height:1.25}
h1{margin:32px 0 12px;font-size:clamp(30px,4vw,44px)}
h2{font-size:21px;margin:0 0 14px}
p{margin:8px 0;color:#475569}
.layout{display:grid;grid-template-columns:minmax(0,1.9fr) minmax(300px,1fr);gap:24px;margin:24px 0 58px;align-items:start}
section,aside{background:white;border:1px solid #dee3ea;border-top:3px solid #0f4c81;padding:22px;min-width:0}
section+section{margin-top:18px}
button,input,select,textarea{font:inherit;color:inherit;background:white;border:1px solid #bcc7d4;border-radius:5px;padding:7px 10px;max-width:100%}
button,summary,select,label:has(input[type=checkbox]){cursor:pointer}
button:disabled{opacity:.55;cursor:not-allowed}
button:hover,button[aria-pressed=true]{color:#0f4c81;background:#eef5fc;border-color:#0f4c81}
button[aria-pressed=true]{box-shadow:inset 0 0 0 1px #0f4c81;font-weight:650}
:focus-visible{outline:3px solid #ce7918;outline-offset:2px}
label{display:block}
input[type=checkbox]{width:17px;height:17px;accent-color:#0f4c81;vertical-align:middle;margin:0 7px 0 0}
#presets,.grid,#sources{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
#presets{grid-template-columns:repeat(3,minmax(0,1fr))}
#sources{max-height:278px;overflow:auto;border-block:1px solid #d8dee6;padding:10px 0;overflow-wrap:anywhere}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:12px 0}
.row input{flex:1;min-width:120px}
textarea,input[type=text],input[type=url]{display:block;width:100%;margin:5px 0 12px}
select{display:inline-block;width:100%;height:38px;line-height:1.4;margin:5px 0 12px;overflow-wrap:normal;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;appearance:none;-webkit-appearance:none;background-color:white;background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 12 12'%3E%3Cpath fill='%23475569' d='M2.5 4.5 6 8l3.5-3.5z'/%3E%3C/svg%3E");background-repeat:no-repeat;background-position:right 10px center;padding:0 28px 0 10px}
textarea{resize:vertical}
summary{color:#0f4c81;font-weight:600;padding:8px 0}
details{margin-top:10px}
#count{font-weight:650;color:#0f4c81}
#download,#mockDownload{display:block;text-align:center;background:#0f4c81;color:white;font-weight:650;text-decoration:none;padding:10px;border-radius:5px}
#download[aria-disabled=true],#mockDownload[aria-disabled=true]{background:#64748b;cursor:not-allowed}
ol{padding-left:22px}
li{margin:10px 0}
pre,code{font-size:13px;overflow-wrap:anywhere}
pre{white-space:pre-wrap;max-height:260px;overflow:auto;padding:10px;background:#f4f5f7}
#message{color:#982612}
.sample{border-block:1px solid #d8dee6;margin:16px 0;padding:12px 0}
.sample strong{font-size:15px}
.sample a{display:block;text-decoration:none;font-size:14px;line-height:1.45;padding:5px 0;color:#153b60}
.sample a:hover{text-decoration:underline}
#previewTitles{margin:6px 0;overflow-wrap:anywhere}
#previewTitles li{margin:0}
#mock{color:#102840;background:#fffdfa;width:min(94vw,680px);max-height:90dvh;border:1px solid #bbc7d6;padding:clamp(16px,4vw,32px);overflow-wrap:anywhere}
#mock::backdrop{background:rgb(15 23 42 / 55%)}
#mock h2{font-size:26px;margin:12px 0;border-bottom:2px solid currentColor;padding-bottom:12px}
#mock article{border-bottom:1px solid #d7dfe5;padding:13px 0}
#mock article small{display:block;color:#506175;margin-bottom:4px}
#mock article a{font-weight:650;text-decoration:none}
#mock article:first-child a{font-size:20px}
#mock article a:hover{text-decoration:underline}
#mock header{display:flex;align-items:center;justify-content:space-between;gap:8px;background:transparent;font-size:13px}
#mock p{font-size:13px}
#showMock{display:block;background:#153b60;color:white;margin:10px 0 0}
#sharePreset{font-size:13px;padding:4px 10px}
#shareStatus,.sample small{font-size:12px;color:#52637a}
#support{background:#f1f6fc;padding:12px;font-size:14px;margin:12px 0}
#support a{display:block;font-weight:650}
aside{position:sticky;top:12px;overflow-wrap:anywhere}
@media(max-width:780px){.layout{grid-template-columns:1fr;gap:18px}nav,main{padding:0 14px}section,aside{padding:16px}#presets{grid-template-columns:repeat(2,minmax(0,1fr))}aside{position:static}}
@media(max-width:480px){.grid,#sources{grid-template-columns:1fr}}
</style>
</head>
<body>
<header><nav><a href="../">信号早报 · Signal Brief</a><button id="language">English</button></nav></header>
<main>
<h1 data-en="Build your morning brief">定制你的早报</h1>
<p data-en="Choose public feeds, set priorities and download a configuration for your own repository. Edits stay in this tab.">选好公开信源和关注词，下载配置到自己的仓库。编辑内容仅保留在当前页面。</p>
<noscript>请启用 JavaScript 使用配置器。 Enable JavaScript to customize your brief.</noscript>
<div class="layout">
<div>
<section>
<h2 data-en="Choose your sources">选择信源</h2>
<div id="presets"></div>
<div class="sample">
<div class="row" style="justify-content:space-between;margin:0">
<strong data-en="Current headlines from selected feeds">当期预览 · 已选信源</strong>
<button type="button" id="sharePreset" data-en="Copy preset link">复制模板链接</button>
</div>
<div role="status" id="shareStatus"></div>
<ol id="previewTitles"></ol>
<small id="previewNote"></small>
<button type="button" id="showMock" aria-haspopup="dialog" data-en="Preview my front page">预览我的早报首页</button>
<dialog id="mock" aria-labelledby="mockHeading">
<header><span id="mockMeta"></span><form method="dialog"><button data-en="Close">关闭</button></form></header>
<h2 id="mockHeading"></h2>
<div id="mockCards"></div>
<p data-en="Preview using this edition and your source and keyword choices. Custom feeds are fetched at build time. Your changes stay here.">预览取自本期内容，随所选信源和关键词变化。自定义信源会在构建时抓取。修改仅保留在本页。</p>
<div class="row">
<a id="mockDownload" download="feeds.json" data-en="Download feeds.json">下载 feeds.json</a>
<button type="button" id="mockGuide" aria-controls="publishSteps" data-en="View publishing steps →">查看建仓和发布步骤 →</button>
</div>
<p data-en="In a public repository, anyone can read your feed URLs and keywords. Check them before committing.">公开仓库中的信源地址和关键词人人可见，请在提交前检查。</p>
<p><a id="liveExample" href="../" target="_blank" rel="noopener" data-en="Visit the full public edition ↗">查看正式站完整示例 ↗</a></p>
</dialog>
</div>
<p data-en="Changing presets resets source selections. Your custom feeds stay in the list.">切换方案会重置信源勾选，新增的信源会保留在列表内。</p>
<div class="row">
<input type="search" id="find" aria-label="Search sources / 搜索信源" placeholder="搜索信源 / Search">
<button id="all" data-en="Select visible">选中可见项</button>
<button id="none" data-en="Clear visible">清除可见项</button>
</div>
<div id="sources" tabindex="0"></div>
<details>
<summary data-en="Add a public RSS or Atom feed">添加公开 RSS 或 Atom 源</summary>
<form id="custom">
<label><span data-en="Source name">信源名称</span><input id="name" type="text" required maxlength="80"></label>
<label><span data-en="Public feed URL">公开订阅地址</span><input id="url" type="url" placeholder="https://example.org/feed.xml" required></label>
<div class="grid">
<label><span data-en="Section">频道</span><select id="category"></select></label>
<label><span data-en="Language">语言</span><select id="lang"><option data-en="Chinese" value="zh">中文</option><option value="en">English</option></select></label>
</div>
<p data-en="Use public URLs only. The repository and generated site can expose feed URLs. The first build checks availability.">请仅添加公开链接。仓库与生成的网站会展示信源地址，首次构建时检查可用性。</p>
<button data-en="Add source">添加信源</button>
<p id="message" role="alert"></p>
</form>
</details>
</section>
<section>
<h2 data-en="Fine-tune ranking">调整排序与过滤</h2>
<p data-en="Separate terms with commas or new lines. Leave blank to preserve the original rules.">用逗号或换行分隔，留空沿用原有规则。</p>
<label><span data-en="Extra keywords to boost">额外优先显示</span><textarea id="boost" rows="2" placeholder="OpenAI, NVIDIA, 机器人"></textarea></label>
<label><span data-en="Extra terms to exclude">额外过滤词</span><textarea id="mute" rows="2" placeholder="Giveaway, 促销"></textarea></label>
</section>
</div>
<aside>
<h2 data-en="Use this configuration">使用这份配置</h2>
<p id="count" role="status"></p>
<a id="download" download="feeds.json" data-en="Download feeds.json">下载 feeds.json</a>
<div id="support" hidden>
<span data-en="Keep up with new sources and templates.">想继续跟进新信源和模板？</span>
<a href="https://github.com/ChengTang1205/signal-brief" data-github-target="github_builder_star" data-star-context="builder_star" target="_blank" rel="noopener" data-en="☆ Star Signal Brief on GitHub ↗">☆ 在 GitHub 给信号早报点 Star ↗</a>
</div>
<details><summary data-en="Preview JSON">预览 JSON</summary><pre id="preview"></pre></details>
<label><span data-en="Delivery guide">推送设置指引</span>
<select id="delivery">
<option value="" data-en="Website and RSS">网站与 RSS</option>
<option value="feishu" data-en="Feishu">飞书</option>
<option value="wecom" data-en="WeCom">企业微信</option>
<option value="telegram">Telegram</option>
</select></label>
<ol id="publishSteps">
<li><a id="createRepo" target="_blank" rel="noopener" href="https://github.com/ChengTang1205/signal-brief/generate" data-en="Create a repository from the template">从 GitHub 模板创建仓库</a><span data-en=". Replace ">，用下载的文件替换 </span><code>brief_runner/feeds.json</code><span data-en=" with your download and commit it to the default branch.">，提交到默认分支。</span></li>
<li><span data-en="Set Settings → Pages → Source to GitHub Actions.">在 Settings → Pages → Source 选择 GitHub Actions。</span></li>
<li id="secrets"></li>
<li data-en="Run Actions → Build & Deploy Signal Brief → Run workflow. Check the preview log and your Pages site. Manual runs skip delivery.">在 Actions → Build & Deploy Signal Brief 点击 Run workflow，查看预览日志和 Pages 网站。手动运行只预览推送。</li>
</ol>
<p data-en="Delivery settings live in GitHub Actions. Only source and ranking rules go into the file.">推送渠道由 GitHub Actions 配置。下载的文件只包含信源和排序过滤规则。</p>
<a href="https://github.com/ChengTang1205/signal-brief" data-en="View source on GitHub ↗">查看 GitHub 源码 ↗</a>
</aside>
</div>
</main>
<script id="settings" type="application/json">__CONFIG__</script>
<script>
const el = id => document.getElementById(id);
const config = JSON.parse(el("settings").textContent);
const feeds = [...config.feeds];
const sourceLabels = new Map(Object.entries(__SOURCE_LABELS__));
const headlines = __HEADLINES__;
// A template selects a public feed set. Never serialize private edits into a URL.
const presets = [
  ["综合早报", "All topics", "all", () => true],
  ["全球市场", "Markets", "markets", f => ["finance","world","cn"].includes(f.category)],
  ["AI 与开发", "AI & code", "ai", f => ["ai_tech","dev_sec"].includes(f.category)],
  ["创投出海", "Startups", "startup", f => ["startup","cn","world"].includes(f.category)],
  ["新能源车", "EVs", "ev", f => ["ev_auto","gadgets","ai_tech"].includes(f.category)],
  ["科学健康", "Science", "science", f => ["science","health"].includes(f.category)],
  ["港股早报", "Hong Kong", "hk", f => /香港|港交所|港股|HKEX|FT中文|华尔街见闻|英为财情中文|中新网财经|经济观察|36氪|财联社|南华早报/i.test(f.name)],
  ["NBA 早报", "NBA", "nba", f => /NBA/i.test(f.name)],
  ["开源动态", "Open source", "github", f => /GitHub|Hacker News Frontpage|Lobsters|OSCHINA/i.test(f.name)],
  ["AI 论文", "AI research", "research", f => /arXiv|HuggingFace|MIT News Research|OpenAI News/i.test(f.name)]
];
function selectPreset(index) {
  preset = index;
  selected.clear();
  for (const feed of config.feeds.filter(presets[index][3])) selected.add(feed);
}
function templateUrl(sharing) {
  const url = new URL(location.href);
  if (sharing) {url.search = ""; url.hash = ""; url.searchParams.set("utm_source","builder_share");}
  url.searchParams.set("lang", english ? "en" : "zh");
  if (preset >= 0) url.searchParams.set("preset", presets[preset][2]);
  else url.searchParams.delete("preset");
  return url.href;
}
function preview(result) {
  const language = english ? "en" : "zh";
  const names = new Set(result.feeds.map(feed => feed.name));
  const mute = keywords([], el("mute").value).map(s=>s.toLowerCase());
  const boost = keywords([], el("boost").value).map(s=>s.toLowerCase());
  const matches = (terms,row) => terms.some(term => (row.en+" "+row.zh).toLowerCase().includes(term));
  const items = headlines.filter(row=>row[language] && names.has(row.source) && !matches(mute,row))
    .sort((a,b)=>Number(matches(boost,b))-Number(matches(boost,a))).slice(0,5);
  const list = el("previewTitles");
  el("showMock").disabled = !items.length;
  el("showMock").onclick = () => {
    if (!items.length) return;
    el("mockMeta").textContent = english ? "PREVIEW · " + names.size + " feeds" : "预览 · 已选 " + names.size + " 个信源";
    el("mockHeading").textContent = preset < 0 ? (english ? "My brief" : "我的早报") : presets[preset][english ? 1 : 0];
    el("liveExample").href = english ? "../en/live/" : "../?lang=zh";
    const cards = el("mockCards");
    cards.replaceChildren();
    for (const row of items) {
      const card = document.createElement("article");
      const meta = document.createElement("small");
      meta.textContent = (english ? sourceLabels.get(row.source) || row.source : row.source) +
        (matches(boost,row) ? (english ? " · PRIORITY" : " · 关键词优先") : "");
      const link = document.createElement("a");
      link.href = "../?lang=" + language + "&event=" + encodeURIComponent(row.id);
      link.target = "_blank";
      link.rel = "noopener";
      link.textContent = row[language];
      card.append(meta,link);
      cards.append(card);
    }
    el("mock").showModal();
    window.sbPulse?.("tool_use","builder_preview");
  };
  list.replaceChildren();
  for (const row of items) {
    const li = document.createElement("li");
    const link = document.createElement("a");
    link.href = "../?lang=" + language + "&event=" + encodeURIComponent(row.id);
    link.textContent = row[language];
    li.append(link);
    list.append(li);
  }
  el("previewNote").textContent = items.length
    ? (english ? "Sample only. Custom feeds are read on your next build." : "排序仅供预览。自定义信源在下次构建时抓取。")
    : (english ? "No matching headlines in this edition." : "本期暂无匹配的新闻，可调整信源或过滤词。");
  el("sharePreset").disabled = preset < 0;
  el("shareStatus").textContent = preset < 0
    ? (english ? "Custom feeds stay private. Select a preset to share it." : "自定义信源仅保存在本页。重新选模板后可分享。") : "";
  if (window.history && location.href) window.history.replaceState(window.history.state, "", templateUrl(false));
}
const channels = {
  feishu: "FEISHU_WEBHOOK_URL", wecom: "WECOM_WEBHOOK_URL", telegram: "TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID"
};
let english = new URLSearchParams(location.search).get("lang") === "en";
let preset = 0;
let downloadUrl;
const selected = new Set(feeds);
const labels = new Map();
function keywords(original, input) {
  const extra = input.split(/[,\n，]/).map(term => term.trim()).filter(Boolean);
  return [...new Set([...(original || []), ...extra])];
}
function buildConfig() {
  return {...config, feeds: feeds.filter(feed => selected.has(feed)),
          boost_keywords: keywords(config.boost_keywords, el("boost").value),
          mute_keywords: keywords(config.mute_keywords, el("mute").value)};
}
function update() {
  const result = buildConfig();
  const json = JSON.stringify(result, null, 2) + "\n";
  const count = result.feeds.length;
  el("count").textContent = count
    ? (english ? count + " selected sources" : "已选择 " + count + " 个信源")
    : (english ? "Select at least one source." : "请至少选择一个信源。");
  el("preview").textContent = json;
  preview(result);
  if (downloadUrl) URL.revokeObjectURL(downloadUrl);
  downloadUrl = count ? URL.createObjectURL(new Blob([json], {type:"application/json"})) : null;
  for (const link of [el("download"), el("mockDownload")]) {
    link.setAttribute("aria-disabled", String(!count));
    if (downloadUrl) link.href = downloadUrl;
    else link.removeAttribute("href");
  }
  Array.from(el("presets").children).forEach((button, index) => {
    button.disabled = !config.feeds.some(presets[index][3]);
    button.setAttribute("aria-pressed", String(preset === index));
  });
}
function matchingFeeds() {
  const query = el("find").value.trim().toLowerCase();
  return feeds.filter(feed => (feed.name + " " + (sourceLabels.get(feed.name) || "") + " " + feed.category).toLowerCase().includes(query));
}
function renderSources() {
  el("sources").replaceChildren();
  for (const feed of matchingFeeds()) {
    const label = document.createElement("label");
    const box = document.createElement("input");
    box.type = "checkbox";
    box.checked = selected.has(feed);
    box.onchange = () => {
      if (box.checked) selected.add(feed);
      else selected.delete(feed);
      preset = -1;
      update();
    };
    label.append(box, english ? sourceLabels.get(feed.name) || feed.name : feed.name);
    el("sources").append(label);
  }
}
function filterSources(mode) {
  for (const feed of matchingFeeds()) {
    if (mode === "all") selected.add(feed);
    else selected.delete(feed);
  }
  preset = -1;
  renderSources();
  update();
}
function guide() {
  const secrets = channels[el("delivery").value];
  el("secrets").textContent = secrets
    ? (english ? "Set these repository secrets in Settings → Secrets and variables → Actions. " :
        "在 Settings → Secrets and variables → Actions 添加仓库密钥 ") + secrets
    : (english ? "The website and RSS need no messaging credentials." : "只发布网站与 RSS 时，无需配置推送密钥。");
}
function translate() {
  document.documentElement.lang = english ? "en" : "zh-CN";
  document.title = english ? "Signal Brief Builder" : "自建早报配置器 · 信号早报";
  el("find").placeholder = english ? "Search sources" : "搜索信源";
  el("boost").placeholder = english ? "OpenAI, NVIDIA, robotics" : "OpenAI, NVIDIA, 机器人";
  el("mute").placeholder = english ? "Giveaway, sales" : "Giveaway, 促销";
  renderSources();
  el("language").textContent = english ? "中文" : "English";
  for (const node of document.querySelectorAll("[data-en]")) {
    if (!labels.has(node)) labels.set(node, node.textContent);
    node.textContent = english ? node.dataset.en : labels.get(node);
  }
  el("presets").replaceChildren();
  presets.forEach(([zh, en, slug], index) => {
    const button = document.createElement("button");
    button.textContent = english ? en : zh;
    button.onclick = () => {
      selectPreset(index);
      window.sbPulse?.("tool_use","builder_preset_" + slug);
      el("find").value = "";
      renderSources();
      update();
    };
    el("presets").append(button);
  });
  guide();
  update();
}
el("custom").onsubmit = event => {
  event.preventDefault();
  const name = el("name").value.trim();
  let url;
  try { url = new URL(el("url").value.trim()); } catch { url = null; }
  if (!name || !url || !["https:", "http:"].includes(url.protocol) || url.username || url.password) {
    el("message").textContent = english ? "Enter a name and a public HTTP(S) URL." : "请填写名称与公开的 HTTP(S) 地址。";
    return;
  }
  if (feeds.some(feed => feed.name.toLowerCase() === name.toLowerCase() || feed.url === url.href)) {
    el("message").textContent = english ? "This name or URL already exists." : "该信源名称或网址已存在。";
    return;
  }
  const feed = {name, url:url.href, category:el("category").value, lang:el("lang").value, weight:1};
  feeds.unshift(feed);
  selected.add(feed);
  preset = -1;
  el("custom").reset();
  el("find").value = "";
  el("message").textContent = "";
  renderSources();
  el("sources").scrollTop = 0;
  update();
};
for (const key of Object.keys(config.topic_keywords || {general: []})) el("category").add(new Option(key, key));
el("language").onclick = () => { english = !english; translate(); };
el("find").oninput = renderSources;
el("all").onclick = () => filterSources("all");
el("none").onclick = () => filterSources("none");
el("mockGuide").onclick = () => {
  el("mock").close();
  el("createRepo").focus({preventScroll:true});
  el("publishSteps").scrollIntoView({block:"center"});
};
el("mockDownload").onclick = el("download").onclick = () => {
  if (!selected.size) return;
  window.sbPulse?.("tool_use", "builder_download");
  el("support").hidden = false;
};
el("sharePreset").onclick = async () => {
  if (preset < 0) return;
  const link = templateUrl(true);
  try {
    await navigator.clipboard.writeText(link);
    el("shareStatus").textContent = english ? "Preset link copied. Custom edits excluded." : "已复制模板链接，不含私人修改。";
    window.sbPulse?.("brief_share", "builder_" + presets[preset][2]);
  } catch { window.prompt(english ? "Copy preset link" : "复制模板链接",link); }
};
const requested = new URLSearchParams(location.search).get("preset");
const initial = presets.findIndex(p => p[2] === requested && config.feeds.some(p[3]));
if (initial >= 0) selectPreset(initial);
el("delivery").onchange = guide;
el("boost").oninput = update;
el("mute").oninput = update;
translate();
</script>
</body>
</html>
"""
