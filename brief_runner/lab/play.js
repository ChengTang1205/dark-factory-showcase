// Keep title guards in sync with news_dedup_engine.py and shared fixtures.
// Original headlines stay unmodified for display, copying and export.
const financeFold = new Map([..."營業淨潤報績併實現歸屬預計發證臺積電雲騰訊國際華銀團聯創達資訊龍號萬"]
  .map((c, i) => [c, "营业净润报绩并实现归属预计发证台积电云腾讯国际华银团联创达资讯龙号万"[i]]));
function financialSubject(clean) {
  const text = clean.slice(0, 150);
  const cn = text.replace(/\s/g, "").match(
    /^([a-z0-9\u4e00-\u9fff]{2,24}?)(?:\((?:hk:|tw:)?([a-z0-9.\-]{2,12})\))?:?(?:预计|公布|发布|披露)?((?:(?:20\d{2}年度?|第?[一二三四1-4]季[度报]?|q[1-4]|前三季度?|[上下]半年|半年报|全年|年报|(?:1[0-2]|0?[1-9])月):?){1,3})(?:预计|实现|合并|归母|归属母公司)?(?:净利润|营业收入|营收|营业利润|净利|业绩预告|业绩快报|财报|盈余)/
  );
  const report = cn || text.match(
    /^([a-z][a-z0-9&. -]{0,55}?)(?:['’]s)?(?:\s*\((?:(?:nasdaq|nyse|hk):\s*)?([a-z0-9.-]{1,12})\))?(?:[: ,]+(?:reports?|posts?|announces?|releases?|sees|reported|posted))?[: ,]+((?:(?:q[1-4]|[1-4]q|(?:first|second|third|fourth)[ -]quarter|(?:fy\s*|fiscal )?20\d{2}|h[12])[: ,]+){1,3})(?:net |operating |quarterly )?(?:profits?|incomes?|earnings|revenues?|sales|results|eps)\b/
  );
  if (!report) return {};
  const [, issuer, ticker, period] = report;
  const subject = { [cn ? "issuer_zh" : "issuer_en"]: issuer.replace(/\s/g, ""), span: "fy" };
  if (ticker) subject.ticker = ticker;
  const year = period.match(/20\d{2}/);
  if (year) subject.year = year[0];
  const month = period.match(/(\d{1,2})月/);
  const quarter = period.match(/第?([一二三四1-4])季|q([1-4])|([1-4])q/);
  const ordinal = period.match(/(first|second|third|fourth)[ -]quarter/);
  if (month) subject.span = "m" + Number(month[1]);
  else if (period.includes("前三季")) subject.span = "9m";
  else if (/半年|h[12]/.test(period)) subject.span = /下半年|h2/.test(period) ? "h2" : "h1";
  else if (ordinal) subject.span = "q" + (1 + ["first", "second", "third", "fourth"].indexOf(ordinal[1]));
  else if (quarter) {
    const digit = quarter[1] || quarter[2] || quarter[3];
    subject.span = "q" + (Number(digit) || "一二三四".indexOf(digit) + 1);
  }
  return subject;
}

// Keep template vetoes aligned with _template_subject in news_dedup_engine.
const teamAlias = { 公鹿:"雄鹿", 溜马:"步行者", 暴龙:"猛龙", 灰狼:"森林狼", 快艇:"快船", 独行侠:"小牛", 塞尔提克:"凯尔特人" };
const makes = {
  本田:"honda", 马自达:"mazda", 馬自達:"mazda", 极氪:"zeekr", 極氪:"zeekr", 蔚来:"nio", 蔚來:"nio",
  比亚迪:"byd", 比亞迪:"byd", 小鹏:"xpeng", 特斯拉:"tesla", 丰田:"toyota", 宝马:"bmw", 奥迪:"audi", 日产:"nissan"
};
const vehicle = new RegExp(
  '^[“"「【]?(?:(?:20\\d\\d|all-new|new|全新|新款|改款)\\s*){0,2}(' +
  [...new Set([...Object.keys(makes), ...Object.values(makes)])].join("|") + ")(?![a-z])" +
  "(?:\\s*(model\\s*[3sxy]|[a-z]{1,4}-?\\d{1,3}[a-z]?|[a-z]{1,3}-[a-z]|\\d{3})(?![a-z0-9]))?"
);
function templateSubject(text) {
  const match = text.match(/(?:^|[【\[:])\s*([\u4e00-\u9fff]{2,12})\s*(?:vs\.?|对阵|對陣)\s*([\u4e00-\u9fff]{2,12})(?=[】\]\s,:。]|$)/);
  if (match && /nba|直播|常规赛|篮球|足球|联赛|锦标赛/.test(text))
    return { matchup: match.slice(1).map(name => teamAlias[name] || name).sort().join("/") };
  const guide = text.match(/^([\u4e00-\u9fff]{2,16}?)的?(?:早期|初期|晚期|常见|常見|典型)?的?症[状狀](?:有哪|是什|[?:])/);
  if (guide) return { condition: guide[1] };
  const market = text.match(/^([a-z ]{2,30}) box office:/);
  if (market) return { box_office_market: market[1] };
  const payout = text.match(/\bdeclares (?:a )?\$(\d+(?:\.\d+)?) (?:quarterly )?dividend\b/);
  if (payout) return { dividend_usd: payout[1].includes(".") ? payout[1].replace(/0+$/, "").replace(/\.$/, "") : payout[1] };
  const car = text.match(vehicle);
  if (car && /休旅|开卖|開賣|上市|预售|預售|新车|新車|车款|車款|launch|presales?|pre-sales?|unveil/.test(text)) {
    const result = { vehicle_make: makes[car[1]] || car[1] };
    if (car[2]) result.vehicle_model = car[2].replace(/[-\s]/g, "");
    return result;
  }
  return {};
}

const topicPhrases = /\b(wall street|today in history|ai agents?|senate hearing|google deepmind|google research|claude code|openai codex|artificial intelligence|nba|wants? to)\b|华尔街|历史上的今天|人工智能|智能体|大模型|独立游戏|开发者|公司股票/g;
const actions = [
  /\b(?:parting ways|step(?:s|ping)? down|resigns?|quits?)\b|离职|离任/,
  /\b(?:fined?|punish(?:es|ed)?|found guilty|penalt(?:y|ies))\b|罚款|处罚/,
  /\b(?:prediction market (?:bets?|odds)|odds of)\b|赔率/,
  /\bopen[ -]sources?\b|开源/,
  /\b(?:bugs?|flaws?|vulnerabilit(?:y|ies))\b|漏洞|缺陷/,
  /\bblacklist|\bsanctions?\b|黑名单|制裁/,
  /\bsnl\b|\bparody\b|周六夜现场|恶搞/,
  /\b(confirms?|approves?)\b|批准|确认提名|确认.{0,10}委员/,
  /\b(rejects?|blocks?|vetoes?)\b|否决|驳回/
];

// Mirrors _action_constraints in news_dedup_engine.py. Compare only the lead
// clause so a second firm in a roundup cannot reverse the first firm's action.
const claimPrefix = "((?:[暂暫]停|停止|取消|放[弃棄])了?\\s*|(?:[没沒]有|未[曾能]?|不再|否[认認])\\s*|" +
  "(?:\\b(?:not(?: yet)?|skips?|skipped|pauses?|paused|halts?|halted|stops?|stopped|" +
  "suspends?|suspended|cancels?|cancelled|canceled)|n['’]t(?: yet)?)\\s+)?";
const claims = {
  launch_claim: new RegExp(claimPrefix + "(?:发布(?!会|會)|推出|\\b(?:launch(?:es|ed|ing)?|unveil(?:s|ed|ing)?|release[sd]?)\\b)", "g"),
  delivery_claim: new RegExp(claimPrefix + "(?:交付|发[货貨]|\\b(?:deliver(?:s|ed|ing)?|ship(?:s|ped|ping)?)\\b)", "g")
};
for (const [symbol, asset] of [["btc", "(?:比特[币幣]|\\b(?:bitcoin|btc)\\b)"], ["eth", "(?:以太(?:坊|[币幣])|\\b(?:ether|ethereum|eth)\\b)"]]) {
  claims[symbol + "_purchase"] = new RegExp(claimPrefix +
    "(?:(?:增持|新增|[买買购購]入|\\b(?:buys?|bought|buying|purchases?|purchased|purchasing|adds?|added)\\b)" +
    "\\s*(?:\\d[\\d,.]*\\s*[枚个個]?\\s*)?" + asset + "|" + asset + "\\s+purchases?\\b)", "g");
}
const eventDate = /\bon\s+(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?\s+(\d{1,2})(?:st|nd|rd|th)?\b(?:,?\s+(20\d\d)\b)?|(?:(20\d\d)年)?(\d{1,2})月(\d{1,2})[日号號]|(?:^|[^\d])(20\d\d)-(\d{2})-(\d{2})(?!\d)/g;
// A shared platform can report bets on unrelated events. Only veto explicit,
// single-location strike headlines. A country mention alone is insufficient.
const strikePlaces = {古巴:"cuba", 伊朗:"iran", 伊拉克:"iraq", 叙利亚:"syria", 敘利亞:"syria",
  黎巴嫩:"lebanon", 也门:"yemen", 葉門:"yemen", 乌克兰:"ukraine", 烏克蘭:"ukraine", 以色列:"israel"};
const strikePlacePattern = new RegExp("\\b(?:" + [...new Set(Object.values(strikePlaces))].join("|") +
  ")\\b|" + Object.keys(strikePlaces).join("|"), "g");
function strikeLocation(text) {
  if (!/\b(?:air[ -]?)?strikes?\b|空[袭襲]|[轰轟]炸|打[击擊]/.test(text)) return "";
  const places = new Set();
  const normalized = text.replace(strikePlacePattern, p => { places.add(strikePlaces[p] || p); return "§"; });
  if (places.size !== 1) return "";
  const [place] = places;
  return /\b(?:air[ -]?)?strikes? (?:on|in|against) §|\bthe § (?:air[ -]?)?strikes?\b|(?:空[袭襲]|[轰轟]炸|打[击擊])§|(?:[对對]§(?:的|[发發][动動])?|§遭(?:到)?)(?:空[袭襲]|[轰轟]炸|打[击擊])/.test(normalized) ? place : "";
}
function actionConstraints(text) {
  if (text.includes("?")) return {};
  const lead = text.split(/[;。!、]|,(?!\d|\s*20\d\d\b)|\b(?:while|whereas|but|as)\b|但|而/, 1)[0];
  const result = {};
  const place = strikeLocation(text);
  if (place) result.strike_location = place;
  for (const [key, pattern] of Object.entries(claims)) {
    const polarities = new Set(Array.from(lead.matchAll(pattern), m => Boolean(m[1])));
    if (polarities.size === 1) result[key] = polarities.has(true) ? "negative" : "positive";
  }
  const stopped = /停[产產]|(?:[暂暫]停|停止)生[产產]|\b(?:halts?|halted|pauses?|paused|suspends?|suspended) production\b/.test(lead);
  const resumed = /[复復][产產]|恢[复復]生[产產]|\b(?:resumes?|resumed|restarts?|restarted) production\b/.test(lead);
  if (stopped !== resumed && !/\bnot\b|n['’]t|未|[没沒]有|否[认認]/.test(lead))
    result.production = stopped ? "stop" : "resume";
  const delivery = "delivery_claim" in result;
  const trade = /\b(?:buys?|bought|purchases?|purchased|sells?|sold|acquires?|acquired)\b|增持|[减減]持|[买買]入|[卖賣]出|收[购購]/.test(lead)
    || Object.keys(result).some(k => k.endsWith("_purchase"));
  if (delivery === trade || /\b(?:from|until|between|through)\b|至|以来|[–—]/.test(lead)) return result;
  const dates = [...lead.matchAll(eventDate)];
  if (dates.length !== 1 || /^\s*(?:-|to\b|到|或|and\b)/.test(lead.slice(dates[0].index + dates[0][0].length))) return result;
  const [, name, day, yr, cy, cm, cd, iy, im, iday] = dates[0];
  const year = yr || cy || iy;
  const month = name ? 1 + "jan feb mar apr may jun jul aug sep oct nov dec".split(" ").indexOf(name.slice(0, 3)) : Number(cm || im);
  const d = Number(day || cd || iday);
  const stamp = new Date(Date.UTC(Number(year || 2000), month - 1, d));
  if (stamp.getUTCMonth() + 1 !== month || stamp.getUTCDate() !== d) return result;
  const kind = delivery ? "delivery" : "trade";
  result[kind + "_day"] = stamp.toISOString().slice(5, 10);
  if (year) result[kind + "_year"] = year;
  return result;
}

// Local, title-only approximation of news_dedup_engine.py. No translation,
// article leads, centroid re-clustering or network access is required.
function groupHeadlines(raw, onConflict) {
  if (raw.length > 65000) return { error: "size" };
  const rows = raw.split(/\r\n?|\n/).map((text, i) => ({ line: i + 1, title: text.trim() })).filter(row => row.title);
  const n = rows.length;
  if (n < 2 || n > 100) return { error: "count" };
  const long = rows.find(row => [...row.title].length > 300);
  if (long) return { error: "length", line: long.line };

  const stop = new Set("in is are this on at the a an to by from for after of and as new it be how with has up says said will its what why their they do news today over off again own more or you into without out take under reports now".split(" "));
  const df = new Map();
  function describe({ title }) {
    const clean = title.normalize("NFKC").replace(/[\u4e00-\u9fff]/g, c => financeFold.get(c) || c).replace(/(\d),(?=\d{3}\b)/g, "$1").toLowerCase();
    const subject = { ...financialSubject(clean), ...templateSubject(clean.slice(0, 200)), ...actionConstraints(clean.slice(0, 240)) };
    const edition = clean.match(/第\s*(\d+)\s*期|\badvent day (\d+)\b/);
    if (edition) subject.edition = edition[1] || edition[2];
    const fund = clean.match(/^(.{2,100}? etf) declares\b/);
    if (fund) subject.fund = fund[1];
    const trade = clean.match(/^(.{2,60}?)(?:出售|斥资|减持|增持).{0,40}?公司股票/);
    if (trade) subject.insider = trade[1];
    const project = clean.match(/^([a-z][\w./-]{1,42}):/);
    if (project && /open.source|agents?\b|developer tools?|智能体|开源/.test(clean)) subject.project = project[1];
    const work = clean.match(/《[^《》]{2,60}》/g);
    if (work?.length === 1 && /动画|电影|开播|上映|剧场版/.test(clean)) {
      const name = work[0].match(/[\u4e00-\u9fff]{2,}/);
      if (name) subject.work = name[0].replace(/剧场版$/, "");
    }
    const amounts = [...clean.matchAll(/\$\s*(\d+(?:\.\d+)?)\s*(million|billion|[mb])\b/g)];
    if (amounts.length === 1 && /\b(?:mov(?:es?|ed)|transfers?|transferred|sent)\b/.test(clean))
      subject.transfer = amounts[0][1] + amounts[0][2][0];
    const matches = actions.filter(re => re.test(clean));
    if (matches.length === 1) subject.action = matches[0];
    const price = clean.match(/^(?:现货)?(黄金|白银|比特币|以太坊|以太币|[a-z]{2,8})\s*(突破|跌破|站上|跌至|升至)\s*(\d+(?:\.\d+)?)/);
    if (price) {
      const asset = ({ 比特币: "btc", 以太坊: "eth", 以太币: "eth" })[price[1]] || price[1];
      subject.quote = asset + price[2] + price[3];
    }
    const stock = clean.match(/^([a-z][a-z0-9.-]*)(?:\(([a-z][a-z0-9.-]*)\))?\s*股票盘中/);
    if (stock) subject.quote = stock[2] || stock[1];
    const product = clean.match(/\b(nano banana|gta|pixel(?: watch)?|iphone|ipados|ipad|ios|gpt|chatgpt|airpods(?: pro)?|apple watch|gemini minis|muse (?:realtime voice|glimmer)|claude (?:code|opus|sonnet|haiku))\b(?:[ -]*(\d+(?:\.\d+)*)(?:\s+(pro|mini|ultra))?)?/);
    if (product) {
      subject.product = product[1] === "chatgpt" ? "gpt" : product[1];
      if (product[2]) subject.version = product[2] + (product[3] || "");
      if (/上手|实测|教程|\b(hands[- ]on|review|how to)\b/.test(clean)) subject.story = "review";
      else if (/推出|开放|发布|launch|unveil|introduc/.test(clean)) subject.story = "launch";
    }
    if (/\bminis\b/.test(clean) && /google|谷歌|gemini/.test(clean)) subject.product = "gemini minis";
    if (/\b(ai agents?|virtual co-workers?)\b|工作助手|ai\s*(助手|同事|代理)/.test(clean)) subject.kind = "agent";
    else if (/image (model|generat|edit)|图像(生成|模型)|[修改]图|拆图层/.test(clean)) subject.kind = "image";

    if (!subject.product) {
      const launch = title.match(/(?:推出|发布|开放|launch(?:es)? |unveils? |introduces? )\s*[“‘"]?([A-Z][a-zA-Z0-9-]{2,})/);
      if (launch && !/^(the|new|its|api|app|pro)$/i.test(launch[1])) subject.launch = launch[1].toLowerCase();
    }
    const names = new Set((title.match(/\b[A-Z][a-zA-Z]{2,}\b/g) || []).map(word => word.toLowerCase()));
    const tf = new Map();
    for (const token of clean.match(/[\p{Script=Han}]+|[a-z]+\d*|\d+(?:\.\d+)?/gu) || []) {
      if (stop.has(token)) continue;
      const add = key => tf.set(key, (tf.get(key) || 0) + 1);
      if (/\p{Script=Han}/u.test(token)) {
        const chars = [...token];
        for (let j = 1; j < chars.length; j++) add(chars[j-1] + chars[j]);
      } else {
        add(token);
      }
    }
    for (const term of tf.keys()) df.set(term, (df.get(term) || 0) + 1);
    const terms = new Set();
    const headline = clean.includes("直播") && clean.includes("nba")
      ? clean.replace(/直播网?|(?:免费)?(?:在线|线上)(?:观看|转播|看)?| - [^ -]+$/g, " ") : clean;
    for (const token of headline.replace(topicPhrases, " ").match(/[\p{Script=Han}]+|[a-z]+\d*/gu) || []) {
      if (/\p{Script=Han}/u.test(token)) {
        for (let j = 1; j < token.length; j++) terms.add(token.slice(j-1, j+1));
      } else if (token.length > 1 && !stop.has(token) && !/^(ai|agents?|jr|sr|million|billion|year|years|week|weeks|days|more|its|now|what|only|two|other|like|first|second|third)$/.test(token)) {
        terms.add(token.replace(/^([a-z]{3,}ia)n$/, "$1").replace(/s$/, "").replace(/^merg(?:er|ing|ed|e)$/, "merg").replace(/^worker$/, "work"));
      }
    }
    return { clean, tf, subject, names, terms };
  }

  const docs = rows.map(describe);
  for (const doc of docs) {
    let norm = 0;
    for (const [term, freq] of doc.tf) {
      const weight = Math.log1p(freq) * Math.log1p((n + 1) / (df.get(term) + 0.5));
      doc.tf.set(term, weight);
      norm += weight * weight;
    }
    doc.norm = Math.sqrt(norm);
  }
  function similarity(a, b) {
    for (const key of Object.keys(a.subject)) {
      if (b.subject[key] && b.subject[key] !== a.subject[key]) {
        if (n === 2) onConflict?.(key);
        return -1;
      }
    }
    if (a.clean === b.clean) return 1;
    if (!a.norm || !b.norm) return 0;
    const sameProduct = a.subject.product && a.subject.product === b.subject.product &&
      (a.subject.product === "gemini minis" || (a.subject.version && a.subject.version === b.subject.version));
    if (!sameProduct && !(a.subject.quote && b.subject.quote)) {
      const shared = [...a.terms].filter(term => b.terms.has(term));
      if (!/\p{Script=Han}/u.test(a.clean + b.clean)) {
        const lo = Math.min(a.terms.size, b.terms.size), hi = Math.max(a.terms.size, b.terms.size);
        const n = shared.length;
        const deal = shared.includes("merg") ? n >= 3 : lo <= 4 && n >= 2 && (a.terms.has("merg") || b.terms.has("merg"));
        const short = lo <= 3 && n === lo;
        const enough = n === 3 ? n / lo >= 0.42 && n / hi >= 0.27 : n >= 4 && n / lo >= 0.35;
        if (!short && !enough && !deal) return 0;
      }
      const sameTerm = shared.length === 1 && a.terms.size === 1 && b.terms.size === 1;
      if ((!sameTerm && shared.length < 2) || (shared.length === 2 && shared.every(term => /\p{Script=Han}/u.test(term))
          && Math.min(a.terms.size, b.terms.size) > 5)) return 0;
    }
    let dot = 0;
    for (const [token, weight] of a.tf) dot += weight * (b.tf.get(token) || 0);
    let sim = dot / (a.norm * b.norm);
    // Weight a pair of matching names more than a shared company alone.
    let common = 0;
    for (const word of a.names) if (a.tf.has(word) && b.names.has(word)) common++;
    if (common >= 2 && sim >= 0.05) sim = Math.min(1, sim + 0.16);
    if (sameProduct) {
      if ((a.subject.story === "review") !== (b.subject.story === "review")) return -1;
      if (/[\u4e00-\u9fff]/.test(a.clean + b.clean)) sim = Math.max(sim, 0.55);
    }
    return sim;
  }
  const scores = docs.map((a, i) => docs.map((b, j) => j > i ? similarity(a, b) : 0));
  // Complete conflict veto, then average linkage with a density floor. At 100
  // rows or fewer we can recompute each candidate from the pair table.
  const clusters = docs.map((_, i) => [i]);
  function link(left, right) {
    let sum = 0, edges = 0;
    for (const a of left) for (const b of right) {
      const score = scores[Math.min(a,b)][Math.max(a,b)];
      if (score < 0) return -1;
      sum += score;
      if (score >= 0.105) edges++;
    }
    const pairs = left.length * right.length;
    return edges / pairs >= 0.55 ? sum / pairs : -1;
  }
  while (clusters.length > 1) {
    let best = 0.18, to = 0, from = -1;
    for (let i = 0; i < clusters.length; i++) {
      for (let j = i + 1; j < clusters.length; j++) {
        const score = link(clusters[i], clusters[j]);
        if (score > best) { best = score; to = i; from = j; }
      }
    }
    if (from === -1) break;
    clusters[to].push(...clusters.splice(from, 1)[0]);
  }

  const groups = clusters.map(ids => {
    const counts = new Map();
    for (const i of ids) for (const key of docs[i].tf.keys()) counts.set(key, (counts.get(key) || 0) + 1);
    const shared = [...counts].filter(([, count]) => count > 1)
      .sort((a,b) => b[1] - a[1]).slice(0, 5).map(([key]) => key);
    const members = ids.sort((a,b) => a - b).map(i => rows[i]);
    return { members, shared };
  });
  return { engine: "signal-brief-browser-v2", count: n, groups };
}

if (typeof document !== "undefined") {
  const $ = id => document.getElementById(id);
  const t = (zh, en) => document.documentElement.lang === "en" ? en : zh;
  const titles = $("titles");
  const samples = document.querySelectorAll("[data-sample]");
  const pulse = action => window.sbPulse?.("tool_use", action);
  // First input / validation failure per category per page, never keystrokes.
  const reported = new Set();
  function pulseOnce(action) {
    if (reported.has(action)) return;
    reported.add(action);
    pulse(action);
  }
  // Compare locally so reordering or combining archived samples doesn't count
  // as trying a new headline. Only fixed event names go to analytics.
  const key = title => title.normalize("NFKC").trim().toLowerCase().replace(/\s+/g, " ");
  const sampleTitles = new Set();
  let report;
  // A sample click must not destroy pasted work. Keep at most one draft,
  // in memory for this page only, and drop it on an explicit clear.
  let draft = "";
  const lab = $("replay").href;
  const originalPair = $("data-contrast")?.content?.textContent;
  const identicalPair = originalPair?.replace("没有", "");
  const issuerPair = $("data-issuer")?.content?.textContent;
  const companyNames = t(["星屿科技", "远海科技"], ["LumenBay", "OrbitCo"]);
  const sameIssuer = issuerPair?.replace(companyNames[1], companyNames[0]);
  const prompts = {
    issuer: t("虚构财报。只改第二条的公司名，看看分组会不会变化。", "Fictional earnings reports. Change only the second company and compare the groups."),
    contrast: t("虚构测试标题。试试删除或补回第一行的「没有」，再运行分组。", "Fictional Chinese headlines. Remove or restore 没有 (did not) in line 1, then group again."),
    edition: t("当期两组新闻，各取两家媒体的原题。比较浏览器和 Python 分组。", "Compare both engines on four original headlines from this edition."),
    quick: t("六条标题来自哪两场发布？", "Which two launches do these six headlines cover?"),
    revenue: t("14 份公告的写法相似，哪些公司应当分开？", "Fourteen revenue reports use a similar template. Which belong apart?"),
    merger: t("7 个标题提到了股价、估值和比特币，讲的是几笔交易？", "Seven headlines mention prices, valuation or Bitcoin. How many deals are there?"),
    markets: t("同一个价格关口，日内涨幅和 24 小时涨幅能合并吗？", "One price level, two time windows. Should the updates merge?"),
    models: t("几种模型名称相近，版本号会改变分组吗？", "The names look alike. Which product versions belong together?")
  };
  function caseLinks(sample) {
    const prompt = prompts[sample?.dataset.sample] || "";
    $("challenge").textContent = prompt;
    $("challenge").hidden = !prompt;
    // Only use known sample keys from the static controls. Never propagate
    // arbitrary query parameters or put pasted headlines into a link.
    $("language").search = sample ? "?sample=" + sample.dataset.sample : "";
    const archive = sample?.dataset.sample;
    const contrast = archive === "contrast";
    const replay = archive === "quick" ? "models" : archive;
    $("replay").href = lab + (replay && replay !== "edition" && !contrast && archive !== "issuer" ? replay + "/" : "");
    if ($("zip-note")) {
      $("wheel").hidden = $("install-note").hidden = contrast;
      $("zip-note").hidden = !contrast;
      if (contrast) $("zip-panel").open = true;
    }
  }
  function reset(sample) {
    report = null;
    caseLinks(sample);
    $("groups").replaceChildren();
    $("group-lines").textContent = "";
    $("results").hidden = true;
    $("error").textContent = "";
    titles.removeAttribute("aria-invalid");
    $("own").hidden = !sample || !!draft;
    $("restore").hidden = !sample || !draft;
    $("txt").disabled = !titles.value.trim();
    for (const button of samples) button.setAttribute("aria-pressed", String(button === sample));
  }
  for (const button of samples) {
    const text = $("data-" + button.dataset.sample).content.textContent;
    for (const title of text.split("\n")) sampleTitles.add(key(title));
    button.onclick = event => {
      titles.value = text;
      reset(button);
      if (["quick", "edition", "contrast", "issuer"].includes(button.dataset.sample)) {
        if (event && button.dataset.sample === "edition") pulse("dedup_play_real");
        showGroups(true);
        if (event) $("summary").focus();
      }
    };
  }
  const params = new URLSearchParams(window.location.search);
  // A fragment is untrusted. Remove it even on a malformed link and never
  // copy it to language switches, analytics, issue links or a saved draft.
  function readPair() {
    const hash = window.location.hash;
    if (!hash?.startsWith("#pair=")) return "";
    try {
      window.history.replaceState(null, "", window.location.pathname + window.location.search);
      if (params.get("mode") !== "own" || hash.length > 6000) return "";
      const pair = JSON.parse(decodeURIComponent(hash.slice(6)));
      if (!Array.isArray(pair) || pair.length !== 2 ||
          !pair.every(v => typeof v === "string" && v.trim() && [...v].length <= 200 &&
            !/[\x00-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069]/u.test(v))) return "";
      return pair.map(v => v.trim()).join("\n");
    } catch {
      return "";
    }
  }
  const linked = readPair();
  const requested = params.get("sample");
  const selected = [...samples].find(button => button.dataset.sample === requested);
  const activeCase = () => [...samples].find(button => button.getAttribute("aria-pressed") === "true");

  titles.oninput = () => {
    const sample = activeCase()?.dataset.sample;
    if ((sample === "contrast" && [originalPair, identicalPair].includes(titles.value)) ||
        (sample === "issuer" && [issuerPair, sameIssuer].includes(titles.value))) {
      reset(activeCase());
      return;
    }
    draft = titles.value;
    if (draft.trim()) pulseOnce("dedup_play_input");
    reset();
  };
  $("restore").onclick = () => {
    titles.value = draft;
    reset();
    titles.focus();
  };
  $("own").disabled = false;
  $("own").onclick = $("clear").onclick = () => {
    draft = titles.value = "";
    reset();
    titles.focus();
  };
  if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
    $("copy-commands").hidden = false;
    $("copy-commands").onclick = async () => {
      try {
        await navigator.clipboard.writeText($("commands").textContent);
        $("copy-status").textContent = t("已复制", "Copied");
        pulse("dedup_play_copy_command");
      } catch {
        $("copy-status").textContent = t("请手动复制上方命令。", "Select the commands above to copy manually.");
      }
    };
  }
  function save(filename, data, type) {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([data], {type}));
    link.download = filename;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 10000);
  }
  function node(tag, value, parent) {
    const el = document.createElement(tag);
    el.textContent = value;
    parent.append(el);
    return el;
  }
  $("run").disabled = false;
  $("txt").disabled = !titles.value.trim();
  $("txt").onclick = () => {
    save("headlines.txt", titles.value, "text/plain;charset=utf-8");
    pulse("dedup_play_text");
  };
  $("zip").onclick = () => pulse("dedup_play_zip");
  if ($("edition-save") && $("data-edition")) {
    $("edition-save").onclick = () => {
      save("headlines.txt", $("data-edition").content.textContent, "text/plain;charset=utf-8");
      pulse("dedup_play_text");
    };
    $("edition-zip").onclick = $("zip").onclick;
  }
  $("json").onclick = () => {
    if (!report) return;
    save("groups.json", JSON.stringify(report, null, 2), "application/json");
    pulse("dedup_play_export");
  };
  // Analytics loads after this deferred script. A passive preview is never a
  // sample run. Only report it when the tab still shows the preview.
  function notePreview() {
    if (document.visibilityState === "hidden") {
      document.addEventListener("visibilitychange", notePreview, {once:true});
    } else if (!$("results").hidden && $("results").className === "quick") {
      pulseOnce("dedup_play_preview");
    }
  }
  function showGroups(preview) {
    let conflict;
    const result = groupHeadlines(titles.value, name => { conflict = name; });
    if (result.error) {
      if (!preview) pulseOnce("dedup_play_invalid_" + result.error);
      const line = result.line;
      $("error").textContent = {
        count: t("请输入 2–100 条标题。", "Enter 2–100 headlines."),
        length: t("第 " + line + " 行超过 300 个字符。", "Line " + line + " exceeds 300 characters."),
        size: t("输入内容太长，请分批处理。", "Too much text. Try a smaller batch.")
      }[result.error];
      titles.setAttribute("aria-invalid", "true");
      titles.focus();
      return;
    }
    report = result;
    const count = report.groups.length;
    $("group-lines").textContent = JSON.stringify(report.groups.map(g => g.members.map(m => m.line)));
    const next = $("replace-sample");
    next.hidden = !activeCase();
    next.textContent = draft ? $("restore").textContent : $("own").textContent;
    next.onclick = draft ? $("restore").onclick : $("own").onclick;
    $("summary").textContent = t(report.count + " 条标题，分为 " + count + " 组",
      report.count + " headlines in " + count + (count === 1 ? " group" : " groups"));
    const groups = $("groups");
    const results = $("results");
    // Put the result before the editor for first visits. For manual runs,
    // keep exports above even a long list of user-supplied headlines.
    const sample = activeCase()?.dataset.sample;
    const edition = sample === "edition";
    const issuer = sample === "issuer";
    const contrast = sample === "contrast" || issuer;
    const why = $("pair-why");
    if (why) why.hidden = report.count !== 2 || contrast;
    if (why && !why.hidden) {
      if (conflict === "strike_location") {
        why.textContent = t("空袭涉及的地点不同。试着只改其中一处地名，再运行分组。",
          "The strike locations differ. Change only one place name and rerun.");
      } else if (["issuer_en", "issuer_zh", "ticker"].includes(conflict)) {
        why.textContent = t("两条财报的公司名或股票代码不同。试着改成同一家公司，再运行分组。",
          "The company names or tickers differ. Try matching the companies and rerun.");
      } else if (conflict) {
        why.textContent = t("两条标题有互相冲突的线索。核对主体、动作和时间，再尝试修改其中一项。",
          "The headlines have conflicting clues. Check the subjects, actions and dates. Change one detail and rerun.");
      } else {
        why.textContent = count === 1
          ? t("两条标题的措辞足够相似。试着只改第二条的公司名或地点，再运行分组。", "The wording is similar enough to group. Try changing just one company or place.")
          : t("原标题的共同线索不足。浏览器不翻译标题，中英文报道即使谈论同一件事也可能分开。", "Too little overlap in the original wording. The browser skips translation, so bilingual reports can split.");
      }
    }
    results.className = preview ? "quick" : contrast ? "quick rerun" : "";
    $("quick-note").hidden = $("quick-edit").hidden = !preview || sample !== "quick";
    if ($("contrast-example")) $("contrast-example").hidden = !contrast;
    if (contrast) {
      const original = titles.value === (issuer ? issuerPair : originalPair);
      if ($("example-label")) $("example-label").textContent = issuer ? t("虚构财报实验", "Fictional earnings reports") : t("虚构标题实验", "Fictional Chinese headlines");
      if (issuer) {
        $("contrast-note").textContent = original
          ? t("两家公司同一季度的营收都增长了 20%。公司名不同，财报分开。", "Both report 20% growth in the same quarter. Different company names keep these two reports separate.")
          : t("现在公司名、季度和增幅都相同，两条标题合并了。", "The company, quarter and growth figures now match. Both headlines are in one group.");
        $("contrast-toggle").textContent = original
          ? t("把远海科技改成星屿科技再分组", "Change OrbitCo to LumenBay and rerun")
          : t("恢复远海科技再分组", "Restore OrbitCo and rerun");
      } else {
        $("contrast-note").textContent = original
          ? t("两行只差「没有」两个字。第一行说本周没发布，第二行说已经发布。删掉「没有」，看看分组怎么变。",
              "The first says a company did not launch a lidar sensor this week. The second says it did. Only 没有 (did not) differs.")
          : t("删掉「没有」后，两行完全相同。把它加回来，再对照分组。", "The headlines now match exactly. Put 没有 (did not) back to compare the results.");
        $("contrast-toggle").textContent = original
          ? t("删掉「没有」再分组", "Remove 没有 and rerun")
          : t("加回「没有」再分组", "Restore 没有 and rerun");
      }
      $("contrast-toggle").onclick = () => {
        titles.value = issuer ? (original ? sameIssuer : issuerPair) : (original ? identicalPair : originalPair);
        showGroups(false);
      };
    }
    if ($("edition-result")) {
      $("edition-result").hidden = !edition;
      if (edition) $("browser-lines").textContent = $("group-lines").textContent;
    }
    if (preview || contrast) {
      $("editor").before(results);
      $(contrast ? "try-next" : "export-actions").before(groups);
    } else {
      $("editor").after(results);
      $("export-actions").after(groups);
    }
    groups.replaceChildren();
    for (const [i, {members, shared}] of report.groups.entries()) {
      const cluster = node("section", "", groups);
      cluster.className = "cluster";
      const product = preview && sample === "quick" && ({"1,3,5": "Nano Banana 3", "2,4,6": "Gemini Minis"})[members.map(m => m.line).join(",")];
      node("h3", product || t("第 " + (i+1) + " 组 · " + members.length + " 条",
        "Group " + (i+1) + " · " + members.length + (members.length === 1 ? " headline" : " headlines")), cluster);
      if (!product && shared.length) {
        node("p", t("重复出现的词或数字　", "Repeated terms and numbers · ") + shared.join(" · "), cluster).className = "why";
      }
      const list = node("ul", "", cluster);
      for (const member of members) {
        const item = node("li", "", list);
        node("span", "#" + member.line, item);
        const headline = node("bdi", member.title, item);
        if (issuer) {
          const name = companyNames.find(value => member.title.startsWith(value));
          if (name) {
            headline.textContent = "";
            node("mark", name, headline);
            headline.append(member.title.slice(name.length));
          }
        } else if (contrast) {
          headline.lang = "zh-CN";
          if (member.title.includes("没有")) {
            const [before, after] = member.title.split("没有");
            headline.textContent = before;
            node("mark", "没有", headline);
            headline.append(after);
          }
        }
      }
    }
    results.hidden = false;
    if (preview) {
      if (document.readyState === "loading" || (document.readyState === "interactive" && !window.sbPulse)) {
        document.addEventListener("DOMContentLoaded", notePreview, {once:true});
      } else notePreview();
      return;
    }
    $("summary").focus({preventScroll:true});
    $("summary").scrollIntoView({block: "start"});
    const custom = report.groups.some(g => g.members.some(m => !sampleTitles.has(key(m.title))));
    pulse(custom ? "dedup_play_custom" : "dedup_play_run");
  }
  $("run").onclick = () => showGroups(false);
  // Keep a prefilled draft intact if a browser restored it during navigation.
  if (typeof titles.defaultValue === "string" && titles.value !== titles.defaultValue) {
    draft = titles.value;
    reset();
  } else if (selected) selected.onclick();
  else if (params.get("mode") === "own") {
    draft = titles.value = linked;
    reset();
    if (linked) {
      for (const value of linked.split("\n")) sampleTitles.add(key(value));
      $("challenge").textContent = t("先给这两条标题分组，再改一个地名或公司名重跑。浏览器只比较原标题。",
        "Group the two headlines. Then change one place or company and rerun. The browser compares the originals.");
      $("challenge").hidden = false;
    }
    $("language").search = "?mode=own";
  } else caseLinks(activeCase());
}
