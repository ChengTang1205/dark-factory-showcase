(() => {
  "use strict";

  const $ = id => document.getElementById(id);
  const { questions, labels } = JSON.parse($("data").textContent);
  const space = document.documentElement.dataset.space === "true";
  const edition = document.documentElement.lang === "en" ? "en" : "zh";
  const param = new URLSearchParams(location.search).get("lang");
  let lang = space && (param === "zh" || (param !== "en" && navigator.language.startsWith("zh"))) ? "zh" : edition;
  let index = 0;
  let answers = [];
  let copyTimer;

  // Only aggregate actions reach the site's existing, optional pulse client.
  // The chosen answers and final score live in memory until restart or reload.
  function track(name) {
    if (!space) window.sbPulse?.("tool_use", "dedup_quiz_" + name);
  }

  const canonical = code => document.querySelector('link[hreflang="' + (code === "en" ? "en" : "zh-CN") + '"]').href;
  function siteLink(path) {
    if (!space) return path;
    const url = new URL(path, canonical(lang));
    url.searchParams.set("utm_source", "hf_quiz");
    return url.href;
  }

  function localize() {
    const copy = labels[lang];
    const en = lang === "en";
    document.documentElement.lang = en ? "en" : "zh-CN";
    document.title = copy.heading;
    for (const id of ["brand", "title", "intro", "merge", "split", "play", "source", "note", "replay", "language", "share"]) {
      $(id).textContent = copy[id];
    }
    $("manual").hidden = true;
    $("manual").setAttribute("aria-label", copy.manual);
    $("home").href = siteLink(en ? "../../live/" : "../../?lang=zh");
    $("play").href = siteLink("../play/");
    $("language").href = space ? (en ? "?lang=zh" : "?lang=en") : (en ? "../../../lab/quiz/" : "../../en/lab/quiz/");
    document.querySelector('link[rel="canonical"]').href = canonical(lang);
    const image = new URL("../../lab/quiz/quiz-" + lang + ".png", canonical("zh")).href;
    const meta = {
      "og:url": canonical(lang), "og:locale": en ? "en_US" : "zh_CN", description: copy.description,
      "og:title": copy.heading, "twitter:title": copy.heading,
      "og:description": copy.description, "twitter:description": copy.description,
      "og:image": image, "twitter:image": image, "og:image:alt": copy.image_alt, "twitter:image:alt": copy.image_alt
    };
    for (const [name, text] of Object.entries(meta)) {
      document.querySelector('meta[name="' + name + '"],meta[property="' + name + '"]').content = text;
    }
  }

  function headline(node, title, highlight) {
    const start = title.indexOf(highlight);
    if (answers.length <= index || start === -1) {
      node.textContent = title;
      return;
    }
    const em = document.createElement("em");
    em.textContent = highlight;
    node.replaceChildren(title.slice(0, start), em, title.slice(start + highlight.length));
  }

  function render() {
    const q = questions[index];
    const {topic, titles, highlights, reason} = q[lang];
    const copy = labels[lang];
    const shown = answers.length > index;
    const done = answers.length === questions.length;
    const number = n => String(n).padStart(2, "0");
    $("count").textContent = number(index + 1) + " / " + number(questions.length) + " · " + topic;
    $("steps").replaceChildren(...questions.map((_, n) => {
      const step = document.createElement("span");
      step.className = n < answers.length ? "past" : n === index ? "active" : "";
      return step;
    }));
    headline($("first"), titles[0], highlights[0]);
    headline($("second"), titles[1], highlights[1]);
    for (const key of ["merge", "split"]) {
      $(key).disabled = shown;
      $(key).classList.toggle("picked", shown && answers[index] === (key === "merge"));
    }
    $("feedback").hidden = !shown;
    if (!shown) return;
    const score = answers.filter((value, i) => questions[i].same === value).length;
    const comparison = answers[index] === q.same ? copy.agree : copy.differ;
    const detail = done ? copy.score + " " + score + "/" + questions.length : comparison;
    $("label").textContent = [copy.result, q.same ? copy.merge : copy.split, detail].join(" · ");
    $("reason").textContent = reason;
    $("replay").href = siteLink("../dedup/" + q.key + "/");
    $("next").textContent = done ? copy.reset : copy.next;
  }

  function choose(value) {
    if (answers.length !== index) return;
    answers.push(value);
    render();
    $("label").focus({preventScroll: true});
    $("feedback").scrollIntoView({block: "nearest"});
    if (answers.length === 1) track("start");
    if (answers.length === questions.length) track("complete");
  }

  $("merge").onclick = () => choose(true);
  $("split").onclick = () => choose(false);
  $("next").onclick = () => {
    if (answers.length !== index + 1) return;
    index++;
    if (index === questions.length) {
      index = 0;
      answers = [];
    }
    render();
    $("title").focus({preventScroll: true});
    window.scrollTo(0, 0);
  };
  $("replay").onclick = () => track("replay");
  $("play").onclick = () => track("play");
  $("language").onclick = event => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    // Preserve progress within the tab without persisting answers or putting them into links.
    if (!space) {
      try { history.replaceState(null, "", $("language").href); }
      catch { return; }
    }
    event.preventDefault();
    clearTimeout(copyTimer);
    lang = lang === "en" ? "zh" : "en";
    localize();
    render();
  };
  $("share").onclick = async () => {
    clearTimeout(copyTimer);
    const url = new URL(canonical(lang));
    url.search = "?utm_source=quiz_share";
    $("manual").hidden = true;
    try {
      await navigator.clipboard.writeText(url.href);
      $("share").textContent = labels[lang].copied;
      copyTimer = setTimeout(() => { $("share").textContent = labels[lang].share; }, 2400);
      if (!space) window.sbPulse?.("brief_share", "dedup_quiz_share");
    } catch {
      $("manual").value = url.href;
      $("manual").hidden = false;
      $("manual").focus();
      $("manual").select();
    }
  };

  localize();
  render();
  $("share").hidden = false;
  document.querySelector(".choices").hidden = false;
})();
