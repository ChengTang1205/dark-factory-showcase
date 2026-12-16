// Generate the standalone n8n imports with: node integrations/n8n/build.mjs
import { createHash } from 'node:crypto';
import { writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

// n8n Code nodes use the following functions verbatim. Keep them dependency-free.
function matches(text, term) {
  const word = String(term).trim().toLowerCase();
  if (!word) return false;
  text = text.toLowerCase();
  // Match Chinese substrings, but don't find AI inside "said" or ARM in "farm".
  if (/[^\x00-\x7f]/.test(word)) return text.includes(word);
  for (let at = text.indexOf(word); at !== -1; at = text.indexOf(word, at + 1)) {
    if (!/[a-z0-9]/.test(text[at - 1] || '') && !/[a-z0-9]/.test(text[at + word.length] || '')) return true;
  }
  return false;
}

function selectNews({ title, detail }, rules) {
  const text = title + ' ' + detail;
  if (rules.exclude.some(term => matches(text, term))) return;
  const topic = rules.topics.find(term => matches(text, term));
  if (rules.topics.length && !topic) return;
  const summary = detail.split(/\s*\|\s*来源：/)[0].replace(/^来源：.*$/, '');
  return { label: topic, summary: summary === title ? '' : summary, rank: 0 };
}

function selectStocks({ title, detail, time }, rules) {
  const text = title + ' ' + detail.replace(/(?:^|\|\s*)来源：.*$/, '');
  const hits = Object.entries(rules.watchlist)
    .filter(([ticker, aliases]) => [ticker, ...aliases].some(term => matches(text, term)));
  if (!hits.length) return;
  return { label: hits.map(([ticker]) => ticker).join(' / '), rank: time };
}

function selectPapers({ title, detail, url }, rules) {
  const paper = /^https?:\/\/arxiv\.org\/abs\/(\d{4}\.\d{4,5})(?:v\d+)?$/i.exec(url);
  if (!paper) return;
  const kind = /Announce Type:\s*([\w-]+)/i.exec(detail)?.[1].toLowerCase();
  if (kind && !rules.announcements.includes(kind)) return;
  const abstract = detail.replace(/^.*?\bAbstract:\s*/i, '');
  if (!abstract) return;
  const score = rules.topics.reduce((sum, term) => sum +
    (matches(title, term) ? 3 : matches(abstract, term) ? 1 : 0), 0);
  if (rules.topics.length && score === 0) return;
  return { key: paper[1], label: paper[1], summary: abstract, rank: score };
}

function compose(rules, rows, seen, select) {
  const clean = value => String(value || '').replace(/<[^>]*>/g, ' ').replace(/\s+/g, ' ').trim();
  const escape = str => str.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const clip = (s, n) => escape([...s].length <= n ? s : [...s].slice(0, n - 1).join('') + '…');
  const now = Date.now();
  if (!Number.isInteger(rules.limit) || rules.limit < 1 || rules.limit > 10 ||
      !Number.isFinite(rules.hours) || rules.hours <= 0) throw Error('Check limit (1–10) and hours (>0)');
  const candidates = [];
  for (const row of rows) {
    const title = clean(row.title);
    const detail = clean(row.contentSnippet || row.content || row.description);
    const url = String(row.link || '').trim();
    const time = Date.parse(row.isoDate || row.pubDate);
    if (!Number.isFinite(time) || time > now || time < now - rules.hours * 3600000) continue;
    if (!title || url.length > 1500 || !/^https?:\/\/[a-z0-9.-]+(?:\/[^\s"'<>\\]*)?$/i.test(url)) continue;
    const item = select({ title, detail, url, time }, rules);
    if (!item) continue;
    const key = item.key || String(row.guid || url);
    if (!seen.has(key)) candidates.push({ ...item, title, url, key });
  }
  // Stable sort preserves the feed's original ranking on ties.
  candidates.sort((a, b) => b.rank - a.rank);
  let text = '<b>' + clip(String(rules.heading), 72) + '</b>';
  const keys = [], urls = new Set();
  for (const item of candidates) {
    if (keys.length >= rules.limit) break;
    if (urls.has(item.url) || keys.includes(item.key)) continue;
    const label = item.label ? '<b>' + clip(item.label, 48) + '</b> · ' : '';
    let block = '\n\n' + label + '<a href="' + escape(item.url) + '">' + clip(item.title, 154) + '</a>';
    if (item.summary) block += '\n' + clip(item.summary, 260);
    if ((text + block).length > 3950) continue;
    text += block;
    keys.push(item.key);
    urls.add(item.url);
  }
  return { text: keys.length ? text : 'No new matches', keys };
}

function run() {
  const rules = $('Choose briefing rules').first().json;
  const live = $execution.mode === 'production' && rules.deliver === true;
  const seen = live ? $getWorkflowStaticData('global').delivered || [] : [];
  const digest = compose(rules, $input.all().map(item => item.json), new Set(seen), select);
  return [{ json: { ...digest, send: live && digest.keys.length > 0 } }];
}

function remember() {
  const response = $input.first().json;
  if ($execution.mode !== 'production' || !(response.result?.message_id || response.message_id)) {
    throw Error('Missing Telegram confirmation. No delivery recorded.');
  }
  const keys = $('Compose one digest').first().json.keys;
  const data = $getWorkflowStaticData('global');
  data.delivered = [...(data.delivered || []), ...keys].slice(-500);
  return [{ json: { delivered: keys.length } }];
}

const base = 'https://signal-brief-e8i.pages.dev/';
const definitions = [
  {
    slug: 'ai-news',
    name: 'Filter AI headlines in English and Chinese into a morning Telegram digest',
    schedule: 'Daily at 08:00', interval: { field: 'days', daysInterval: 1, triggerAtHour: 8, triggerAtMinute: 0 },
    rules: {
      url: base + 'rss-ai_tech.xml', heading: 'AI · Morning news', hours: 24, limit: 5,
      topics: ['AI', '人工智能', '模型', 'LLM', 'OpenAI', 'Anthropic', 'DeepSeek', 'Gemini'], exclude: [],
    },
    select: selectNews,
    overview: 'At 08:00 Hong Kong time, this workflow filters a Chinese-first AI news feed by topic, removes excluded headlines and preserves source ranking. It sends one digest with links and available snippets to Telegram.',
    customize: 'Edit topics and exclude using either language. Clear topics to take all matching feed entries. The feed covers up to 25 stories.',
    section: 'Keep stories matching any topic, skip excluded terms and preserve feed order.',
  },
  {
    slug: 'stock-watch',
    name: 'Track ticker and company aliases across four news feeds with Telegram alerts',
    schedule: 'Every 30 minutes', interval: { field: 'minutes', minutesInterval: 30 },
    rules: {
      feeds: ['finance', 'ai_tech', 'cn', 'ev_auto'].map(channel => base + 'rss-' + channel + '.xml'),
      heading: 'Watchlist · News', hours: 6, limit: 6,
      watchlist: { NVDA: ['NVIDIA', '英伟达', '輝達'], TSLA: ['Tesla', '特斯拉'], '0700.HK': ['Tencent', '腾讯', '騰訊'] },
    },
    select: selectStocks,
    overview: 'Every 30 minutes, this workflow scans four Chinese-first RSS feeds for company aliases. It labels each headline with all matching tickers, sorts by recency and sends one compact Telegram message. Feed coverage is limited and keyword matches can be ambiguous.',
    customize: 'Set a ticker and an array of aliases for each company under watchlist. Include Chinese names to improve recall. Adjust hours and limit to change alert volume.',
    section: 'Check tickers and aliases across feeds. Label multi-company stories once and sort newest first.',
  },
  {
    slug: 'arxiv-digest',
    name: 'Rank new arXiv papers by title and abstract relevance for a Telegram reading list',
    schedule: 'Daily at 15:00', interval: { field: 'days', daysInterval: 1, triggerAtHour: 15, triggerAtMinute: 0 },
    rules: {
      url: 'https://rss.arxiv.org/rss/cs.AI', heading: 'arXiv · AI reading list', hours: 30, limit: 4,
      topics: ['retrieval', 'reasoning', 'evaluation'], announcements: ['new', 'cross'],
    },
    select: selectPapers,
    overview: 'At 15:00 Hong Kong time, this workflow ranks new and cross-listed arXiv cs.AI papers by topic. Title matches outweigh abstract matches. Researchers receive one Telegram reading list with excerpts from the original abstracts and links to the papers.',
    customize: 'Edit topics or change the arXiv RSS category. A topic in the title scores three points, in the abstract alone one. Revisions share the same paper ID.',
    section: 'Rank title matches above abstract mentions. Keep one entry per paper across versions.',
  },
];

function id(key) {
  const hex = createHash('sha256').update(key).digest('hex');
  return [hex.slice(0, 8), hex.slice(8, 12), '4' + hex.slice(13, 16), '8' + hex.slice(17, 20), hex.slice(20, 32)].join('-');
}

function workflow(d) {
  const nodes = [], connections = {};
  function node(name, type, typeVersion, position, parameters = {}, extra = {}) {
    nodes.push({ id: id(d.slug + name), name, type: 'n8n-nodes-base.' + type, typeVersion, position, parameters, ...extra });
    return name;
  }
  function connect(from, ...to) {
    connections[from] = { main: to.map(name => [{ node: name, type: 'main', index: 0 }]) };
  }
  const intro = [
    '### How it works', d.overview,
    'Only scheduled runs with delivery enabled can send. Empty results stay quiet. Recent IDs are saved after Telegram confirms delivery.',
    '### Setup',
    '1. Open **Choose briefing rules**. Leave **deliver** false. Run **Compose one digest** as an individual step to preview its text.',
    '2. In **Send digest to Telegram**, select a Telegram bot credential and replace the chat ID. Start a chat with your bot first.',
    '3. Set **deliver** to true, then publish. Check the first scheduled run.',
    '### Customization', d.customize,
  ].join('\n\n');
  node('Workflow overview', 'stickyNote', 1, [-560, -270], { content: intro, width: 500, height: 760, color: 1 });
  node('Reading rules', 'stickyNote', 1, [0, -220], {
    content: '## Select the stories\n' + d.section, width: 1030, height: 600, color: 7,
  });
  node('Delivery rules', 'stickyNote', 1, [1060, -220], {
    content: '## Deliver once\nOnly live runs with new matches reach Telegram. Unconfirmed sends stay eligible for retry.',
    width: 720, height: 600, color: 7,
  });
  const manual = node('Preview without sending', 'manualTrigger', 1, [55, -65]);
  const timer = node(d.schedule, 'scheduleTrigger', 1.2, [55, 175], { rule: { interval: [d.interval] } });
  const options = node('Choose briefing rules', 'set', 3.4, [260, 60], {
    mode: 'raw', jsonOutput: JSON.stringify({ deliver: false, ...d.rules }, null, 2), options: {},
  });
  connect(manual, options);
  connect(timer, options);
  let input = options;
  if (d.rules.feeds) {
    input = node('List news feeds', 'splitOut', 1, [455, 60], {
      fieldToSplitOut: 'feeds', options: { destinationFieldName: 'url' },
    });
    connect(options, input);
  }
  const rss = node('Read RSS stories', 'rssFeedRead', 1.2, [655, 60],
    { url: '={{ $json.url }}', options: {} }, { alwaysOutputData: true });
  const code = [matches, d.select, compose, run].map(fn => fn.toString()).join('\n\n') +
    '\n\nconst select = ' + d.select.name + ';\nreturn run();';
  const digest = node('Compose one digest', 'code', 2, [865, 60], { mode: 'runOnceForAllItems', jsCode: code });
  const gate = node('Ready to send?', 'if', 2.2, [1120, 60], {
    conditions: {
      options: { caseSensitive: true, leftValue: '', typeValidation: 'strict', version: 2 },
      conditions: [{ id: id(d.slug + 'gate'), leftValue: '={{ $json.send }}', rightValue: '',
        operator: { type: 'boolean', operation: 'true', singleValue: true } }],
      combinator: 'and',
    }, options: {},
  });
  const telegram = node('Send digest to Telegram', 'telegram', 1.2, [1360, -55], {
    resource: 'message', operation: 'sendMessage', chatId: 'REPLACE_WITH_CHAT_ID', text: '={{ $json.text }}',
    additionalFields: { appendAttribution: false, disable_web_page_preview: true, parse_mode: 'HTML' },
  });
  const save = node('Remember confirmed IDs', 'code', 2, [1590, -55], {
    mode: 'runOnceForAllItems', jsCode: remember.toString() + '\nreturn remember();',
  });
  const preview = node('Preview or no matches', 'noOp', 1, [1360, 185]);
  connect(input, rss);
  connect(rss, digest);
  connect(digest, gate);
  connect(gate, telegram, preview);
  connect(telegram, save);
  return { name: d.name, active: false, nodes, connections, settings: { executionOrder: 'v1', timezone: 'Asia/Hong_Kong' } };
}

export function generate() {
  return definitions.map(d => [d.slug + '.json', JSON.stringify(workflow(d), null, 2) + '\n']);
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  for (const [file, content] of generate()) writeFileSync(new URL(file, import.meta.url), content);
}
