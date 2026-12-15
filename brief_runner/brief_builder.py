"""Generate the static, browser-only feed configuration editor."""

import html
import json
from pathlib import Path

if __package__:
    from .en_labels import SOURCES
else:
    from en_labels import SOURCES


def write_builder(app_dir: Path, site_base: str) -> None:
    config = json.loads(Path(__file__).with_name("feeds.json").read_text(encoding="utf-8"))
    # A feed title or URL can contain HTML. Keep it inside the JSON script.
    encoded = json.dumps(config, ensure_ascii=False).replace("<", r"\u003c")
    page = _PAGE.replace("__BASE__", html.escape(site_base.rstrip("/"))).replace("__CONFIG__", encoded)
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
<meta name="description" content="从六种早报模板开始，选择中英文 RSS 信源、关键词与推送渠道，下载可用于 GitHub Actions 的 feeds.json。">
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
#download{display:block;text-align:center;background:#0f4c81;color:white;font-weight:650;text-decoration:none;padding:10px;border-radius:5px}
#download[aria-disabled=true]{background:#64748b;cursor:not-allowed}
ol{padding-left:22px}
li{margin:10px 0}
pre,code{font-size:13px;overflow-wrap:anywhere}
pre{white-space:pre-wrap;max-height:260px;overflow:auto;padding:10px;background:#f4f5f7}
#message{color:#982612}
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
<details><summary data-en="Preview JSON">预览 JSON</summary><pre id="preview"></pre></details>
<label><span data-en="Delivery guide">推送设置指引</span>
<select id="delivery">
<option value="" data-en="Website and RSS">网站与 RSS</option>
<option value="feishu" data-en="Feishu">飞书</option>
<option value="wecom" data-en="WeCom">企业微信</option>
<option value="telegram">Telegram</option>
</select></label>
<ol>
<li><a target="_blank" rel="noopener" href="https://github.com/ChengTang1205/signal-brief/generate" data-en="Create a repository from the template">从 GitHub 模板创建仓库</a><span data-en=" and replace ">，用下载的文件替换 </span><code>brief_runner/feeds.json</code><span data-en=".">。</span></li>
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
const presets = [
  ["综合早报", "All topics", []],
  ["全球市场", "Markets", ["finance", "world", "cn"]],
  ["AI 与开发", "AI & code", ["ai_tech", "dev_sec"]],
  ["创投出海", "Startups", ["startup", "cn", "world"]],
  ["新能源车", "EVs", ["ev_auto", "gadgets", "ai_tech"]],
  ["科学健康", "Science", ["science", "health"]]
];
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
  const link = el("download");
  if (downloadUrl) URL.revokeObjectURL(downloadUrl);
  link.setAttribute("aria-disabled", String(!count));
  if (count) {
    downloadUrl = URL.createObjectURL(new Blob([json], {type:"application/json"}));
    link.href = downloadUrl;
  } else {
    link.removeAttribute("href");
  }
  Array.from(el("presets").children).forEach((button, index) => {
    const categories = presets[index][2];
    button.disabled = categories.length > 0 && !feeds.some(feed => categories.includes(feed.category));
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
  presets.forEach(([zh, en, categories], index) => {
    const button = document.createElement("button");
    button.textContent = english ? en : zh;
    button.onclick = () => {
      preset = index;
      selected.clear();
      for (const feed of feeds) {
        if (!categories.length || categories.includes(feed.category)) selected.add(feed);
      }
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
el("download").onclick = () => {
  if (selected.size) window.sbPulse?.("tool_use", "builder_download");
};
el("delivery").onchange = guide;
el("boost").oninput = update;
el("mute").oninput = update;
translate();
</script>
</body>
</html>
"""
