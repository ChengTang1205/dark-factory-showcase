import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { generate } from '../integrations/n8n/build.mjs';

const node = (flow, name) => flow.nodes.find(n => n.name === name);
const read = file => readFileSync(new URL('../integrations/n8n/' + file, import.meta.url), 'utf8');
const rules = flow => JSON.parse(node(flow, 'Choose briefing rules').parameters.jsonOutput);
const flow = slug => JSON.parse(read(slug + '.json'));
const news = (guid, title, extra = {}) => ({
  guid, title, link: 'https://example.org/' + guid,
  pubDate: new Date(Date.now() - 60000).toUTCString(), ...extra,
});

// Run the actual serialized Code nodes against n8n-shaped inputs. All fixtures are local.
function execute(w, rows, { mode = 'test', config = {}, store = {} } = {}) {
  const settings = { ...rules(w), ...config };
  const compose = new Function('$input', '$', '$execution', '$getWorkflowStaticData',
    node(w, 'Compose one digest').parameters.jsCode);
  const remember = new Function('$input', '$', '$execution', '$getWorkflowStaticData',
    node(w, 'Remember confirmed IDs').parameters.jsCode);
  const ref = name => ({ first: () => ({ json: name === 'Choose briefing rules' ? settings : result }) });
  const state = key => { assert.equal(key, 'global'); return store; };
  const [item] = compose({ all: () => rows.map(json => ({ json })) }, ref, { mode }, state);
  const result = item.json;
  const confirm = json => remember({ first: () => ({ json }) }, ref, { mode }, state);
  return { ...result, confirm };
}

test('n8n imports regenerate exactly and use valid connected node names without secrets', () => {
  for (const [file, serialized] of generate()) {
    assert.equal(read(file), serialized);
    const w = JSON.parse(serialized);
    assert.equal(w.active, false);
    assert.equal(w.settings.timezone, 'Asia/Hong_Kong');
    assert.equal(rules(w).deliver, false);
    assert.equal(new Set(w.nodes.map(n => n.id)).size, w.nodes.length);
    assert.equal(new Set(w.nodes.map(n => n.name)).size, w.nodes.length);
    assert.ok(w.nodes.every(n => !n.credentials && n.type.startsWith('n8n-nodes-base.')));
    const reached = new Set();
    function visit(name) {
      if (reached.has(name)) return;
      assert.ok(node(w, name));
      reached.add(name);
      for (const next of (w.connections[name]?.main ?? []).flat()) visit(next.node);
    }
    for (const n of w.nodes.filter(n => n.type.endsWith('Trigger'))) visit(n.name);
    assert.equal(reached.size, w.nodes.filter(n => !n.type.endsWith('.stickyNote')).length);
    const tg = node(w, 'Send digest to Telegram').parameters;
    assert.equal(tg.chatId, 'REPLACE_WITH_CHAT_ID');
    assert.equal(tg.additionalFields.parse_mode, 'HTML');
    const [yes, no] = w.connections['Ready to send?'].main;
    assert.equal(yes[0].node, 'Send digest to Telegram');
    assert.equal(no[0].node, 'Preview or no matches');
    assert.equal(w.connections['Send digest to Telegram'].main[0][0].node, 'Remember confirmed IDs');
    assert.equal(execute(w, [{}], { mode: 'production', config: { deliver: true } }).send, false);
  }
  const timer = slug => flow(slug).nodes.find(n => n.type.endsWith('scheduleTrigger')).parameters.rule.interval[0];
  assert.equal(timer('ai-news').triggerAtHour, 8);
  assert.equal(timer('stock-watch').minutesInterval, 30);
  assert.equal(timer('arxiv-digest').triggerAtHour, 15);
});

test('daily digest preserves ranking, applies exclusions, skips invalid items and escapes HTML', () => {
  const w = flow('ai-news');
  const items = [
    news('a', 'AI & robotics', { link: 'https://example.org/f?a=1&b=2' }),
    news('a', 'AI duplicate'), news('b', 'AI sponsored'), news('c', 'Said hello'),
    news('d', '人工智能模型', { contentSnippet: '摘要 <b>safe</b> | 来源：ABC' }),
    news('e', 'AI old', { pubDate: '2020-01-01' }), news('f', 'AI bad link', { link: 'javascript:alert(1)' }),
    news('g', 'AI unpublished', { pubDate: 'not a date' }),
  ];
  const result = execute(w, items, { config: { exclude: ['sponsored'] } });
  assert.deepEqual(result.keys, ['a', 'd']);
  assert.match(result.text, /AI &amp; robotics/);
  assert.match(result.text, /a=1&amp;b=2/);
  assert.doesNotMatch(result.text, /来源|<b>safe/);
  const large = execute(w, Array.from({ length: 10 }, (_, i) => news(i + 1, 'AI ' + '🎯'.repeat(200),
    { contentSnippet: '摘要'.repeat(300) })), { config: { limit: 10 } });
  assert.ok(large.text.length <= 3950 && large.keys.length > 0);
  assert.ok(!/[\ud800-\udfff]/u.test(large.text));
});

test('stock alerts label all company matches and avoid ticker substrings and duplicate URLs', () => {
  const w = flow('stock-watch');
  const items = [
    news('a', 'BlackRock said the farm would sell'),
    news('b', 'TSLA and 英伟达', { pubDate: new Date(Date.now() - 7200000).toUTCString() }),
    news('c', '騰訊'),
    news('d', '腾讯', { link: 'https://example.org/c' }),
    news('e', 'No news', { content: '来源：Tencent' }),
  ];
  const result = execute(w, items, { config: { watchlist: { ...rules(w).watchlist, ARM: [] } } });
  assert.deepEqual(result.keys, ['c', 'b']);
  assert.match(result.text, /NVDA \/ TSLA/);
  assert.match(result.text, /0700\.HK/);
  assert.equal(rules(w).feeds.length, 4);
  assert.equal(node(w, 'List news feeds').parameters.options.destinationFieldName, 'url');
});

test('arXiv prioritizes title matches, excludes replacements and merges versions', () => {
  const w = flow('arxiv-digest');
  const paper = (n, v, title, kind) => news(n + v, title, {
    link: 'https://arxiv.org/abs/2612.' + n + 'v' + v,
    contentSnippet: 'arXiv:2612.' + n + ' Announce Type: ' + kind + '\nAbstract: Retrieval matters.',
  });
  const items = [paper(10001, 1, 'Test', 'new'), paper(10002, 1, 'Reasoning', 'cross'),
    paper(10002, 2, 'Reasoning', 'new'), paper(10003, 1, 'Evaluation', 'replace'),
    news('url', 'retrieval', { contentSnippet: 'Unknown' })];
  const result = execute(w, items);
  assert.deepEqual(result.keys, ['2612.10002', '2612.10001']);
  assert.match(result.text, /Retrieval matters/);
  assert.doesNotMatch(result.text, /Announce Type|Abstract:/);
});

test('manual runs and defaults never send, only confirmed live messages update bounded history', () => {
  const w = flow('ai-news'), rows = [news('abc', 'OpenAI')], store = {};
  const config = { deliver: true }, mode = 'production';
  assert.equal(execute(w, rows, { mode }).send, false);
  assert.equal(execute(w, rows, { config }).send, false);
  const live = execute(w, rows, { mode, config, store });
  assert.equal(live.send, true);
  assert.throws(() => live.confirm({ ok: false }), /Missing Telegram/);
  assert.deepEqual(store, {});
  store.delivered = Array.from({ length: 500 }, (_, n) => String(n));
  live.confirm({ ok: true, result: { message_id: 10 } });
  assert.equal(store.delivered.length, 500);
  assert.equal(execute(w, rows, { mode, config, store }).send, false);
  assert.deepEqual(execute(w, rows, { store }).keys, ['abc']);
});
