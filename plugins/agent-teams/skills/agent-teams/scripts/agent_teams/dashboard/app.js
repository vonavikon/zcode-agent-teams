/* Dashboard logic (v2.1 spec, sections 4, 5, 8 and 16). Reads a read-only
   API, keeps what the reader is doing while data refreshes, and never
   touches team state.

   The page holds no word of the product of its own. Its words come from
   the dictionary the server also reads (messages/page.json, served as
   /static/i18n.js); the words of the data come from the server, in the
   language every request names. A state is told by its key, never read
   from its words. */
(function () {
  "use strict";
  var params = new URLSearchParams(location.search);
  var TEAM = params.get("team") || "";
  /* Every request names the language of the words in its answer. */
  var WORDS = window.AT_I18N || {langs: [], default: "en", messages: {}};
  var MESSAGES = WORDS.messages || {};
  var POLL_MS = 3000;       // how often the page asks whether anything changed
  var RESYNC_MS = 30000;    // and how often it takes a fresh snapshot anyway
  var prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;

  /* Preferences live in the browser only. Storage can be unavailable in a
     private window; the page then simply starts with its defaults. */
  function readPref(key, fallback) {
    try { return localStorage.getItem(key) || fallback; } catch (e) { return fallback; }
  }
  function writePref(key, value) {
    try { localStorage.setItem(key, value); } catch (e) { /* a preference is not worth an error */ }
  }
  var store = { mode: readPref("at.mode", "simple"),
                theme: readPref("at.theme", prefersDark ? "dark" : "light"),
                // The language of the address wins over the remembered one:
                // a link carries its language.
                lang: params.get("lang") || readPref("at.lang", WORDS.default),
                control: false };      // whether the owner can act (never persisted)
  if (WORDS.langs.indexOf(store.lang) < 0) store.lang = WORDS.default;
  function api() { return "?team=" + encodeURIComponent(TEAM) + "&lang=" + encodeURIComponent(store.lang); }
  var API = api();

  /* The plural form a number takes in the language of the page. */
  function form(n) {
    if (store.lang !== "ru") return n === 1 ? "one" : "other";
    if (typeof n !== "number" || !isFinite(n)) return "other";
    var abs = Math.abs(Math.floor(n)), last = abs % 10, tenth = abs % 100;
    if (last === 1 && tenth !== 11) return "one";
    if (last >= 2 && last <= 4 && (tenth < 12 || tenth > 14)) return "few";
    return "other";
  }
  /* A message of the dictionary, its {fields} filled. A message of plural
     forms takes its number as n. (Named tr: a callback of this page often
     holds a task in a variable called t.) A key nobody wrote is shown as it is
     (and said in the console): the tests refuse one, so it never reaches
     a reader; and the page never stops for a word. */
  function tr(key, fields) {
    var message = MESSAGES[key], text = message && message[store.lang];
    if (!text) {
      if (window.console) console.error("dashboard: no message " + key + " in " + store.lang);
      return key;
    }
    if (typeof text === "object") text = text[form(fields && fields.n)] || text.other;
    return text.replace(/\{([a-z0-9_]+)\}/g, function (_match, name) {
      return fields && fields[name] != null ? String(fields[name]) : "{" + name + "}";
    });
  }
  function locale() { return store.lang === "ru" ? "ru-RU" : "en-US"; }

  var ICONS = {
    circle: '<circle cx="12" cy="12" r="8"/>',
    progress: '<circle cx="12" cy="12" r="8"/><path d="M12 8v4l2.5 2.5"/>',
    search: '<circle cx="11" cy="11" r="6"/><path d="M20 20l-4.2-4.2"/>',
    check: '<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.6 2.6L16 9.5"/>',
    alert: '<path d="M12 4l9 16H3z"/><path d="M12 10v4M12 17.2v.1"/>',
    minus: '<circle cx="12" cy="12" r="9"/><path d="M8 12h8"/>',
    hourglass: '<path d="M7 3h10M7 21h10M7 3c0 5 10 5 10 9s-10 4-10 9M17 3c0 5-10 5-10 9s10 4 10 9"/>',
    refresh: '<path d="M20 12a8 8 0 1 1-2.6-5.9"/><path d="M20 4v5h-5"/>'
  };
  function icon(name) { return '<svg class="i" viewBox="0 0 24 24" aria-hidden="true">' + (ICONS[name] || ICONS.circle) + '</svg>'; }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]; }); }
  function $(id) { return document.getElementById(id); }
  /* A block is written only when its markup changed (v2.1 spec 21): a
     refresh that moved nothing leaves the screen exactly as it was, and
     one that moved a single card redraws that card alone. What the page
     changes inside a block afterwards (a bar's width, the graph's
     position, an open file) is kept, because the block is not rebuilt. */
  function paint(el, html) {
    if (!el) return false;
    if (el.painted === html) return false;
    el.painted = html;
    el.innerHTML = html;
    return true;
  }
  function list(value) { return Array.isArray(value) ? value : []; }
  /* ---- long lists: a list longer than FOLD_AT rows shows its first
     FOLD_AT rows and a button with the number of the rest. The reader
     opens the rest with one click; it stays open while the page lives,
     through refreshes and switches of level and language. ---- */
  var FOLD_AT = 20;
  var unfolded = {};
  function fold(id, items, draw) {
    var whole = unfolded[id] || items.length <= FOLD_AT;
    return (whole ? items : items.slice(0, FOLD_AT)).map(draw).join("") +
      (whole ? "" : '<button type="button" class="more" data-more="' + id + '">' +
        esc(tr("page.fold.more", {n: items.length - FOLD_AT})) + "</button>");
  }
  document.addEventListener("click", function (event) {
    var node = event.target, more = node && node.closest ? node.closest("[data-more]") : null;
    if (!more) return;
    unfolded[more.getAttribute("data-more")] = true;
    if (lastSnap) render(lastSnap, null);   // the same snapshot, the list open; nothing else moves
  });
  function fmtDur(s) {
    s = Math.max(0, s | 0);
    var unit = function (name) { return tr("page.duration." + name); };
    if (s < 60) return s + " " + unit("second");
    if (s < 3600) return Math.floor(s / 60) + " " + unit("minute");
    var h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
    return h + " " + unit("hour") + (m ? " " + m + " " + unit("minute") : "");
  }
  var CLOCK = {hour: "2-digit", minute: "2-digit", hourCycle: "h23"};
  function fmtClock(iso) {
    if (!iso) return "";
    var d = new Date(iso);
    return isNaN(d.getTime()) ? "" : d.toLocaleTimeString(locale(), CLOCK);
  }
  function fmtStart(iso) {
    if (!iso) return "";
    var d = new Date(iso);
    if (isNaN(d.getTime())) return "";
    return d.toLocaleDateString(locale(), {day: "numeric", month: "short"}) + ", " + fmtClock(iso);
  }
  /* The avatar letter stands for the role ("AI analyst" -> "A"), never for
     an internal identifier. */
  function roleLetter(role) {
    var word = String(role || "").replace(/^AI[-\s]+/, "").trim();
    return word ? word[0].toUpperCase() : "?";
  }
  function fileChip(name, bad) {
    return '<span class="file' + (bad ? " bad" : "") + '">' +
      (bad ? icon("alert") + tr("page.file.outside") : "") + esc(name) + '</span>';
  }
  function join(parts) { return parts.filter(Boolean).join(" · "); }
  /* How much of a name fits the column of names of the timeline. The
     column is measured in pixels; a letter, in parts of the font size,
     is first estimated by its kind (a Cyrillic letter, a capital, a wide
     letter and a thin one are not of one width; the numbers are the
     widths measured in the system font). In a browser the name is then
     measured in its real font, from the whole name (measureTitles), and
     the real font decides: the estimate is what the fake page of the
     tests keeps. What does not fit ends with an ellipsis; where only a
     letter or two of the next word would stay, the name ends at the word
     before it. The whole name stays in the hint of the row. */
  var TINY_LETTER = /[ijl]/, THIN_LETTER = /[tfr]/, STOP_SIGN = /[.,:;!|'"()]/,
      WIDE_LETTER = /[mwMW\u0416\u0424\u0428\u0429\u042b\u042e\u041c\u0436\u0444\u0448\u0449\u044b\u044e\u043c]/,
      LATIN_CAPITAL = /[A-Z]/, CYRILLIC_CAPITAL = /[\u0410-\u042f\u0401]/, CYRILLIC_LETTER = /[\u0430-\u044f\u0451]/;
  var TITLE_MARGIN = 22;      // 12px before the name, 10px after it, before the plot
  function letterEm(ch) {
    if (ch === " ") return 0.28;
    if (TINY_LETTER.test(ch)) return 0.27;
    if (THIN_LETTER.test(ch)) return 0.39;
    if (STOP_SIGN.test(ch)) return 0.33;
    if (WIDE_LETTER.test(ch)) return 0.9;
    if (LATIN_CAPITAL.test(ch)) return 0.69;
    if (CYRILLIC_CAPITAL.test(ch)) return 0.76;
    if (CYRILLIC_LETTER.test(ch)) return 0.62;
    return 0.6;
  }
  function cutTitle(text, cut) {
    if (cut >= text.length) return text;
    var kept = text.slice(0, cut).replace(/[\s,;:!?(-]+$/, "");
    var space = kept.lastIndexOf(" ");
    if (space > 0 && kept.length - space - 1 < 3) kept = kept.slice(0, space);
    return kept + "…";
  }
  function fitTitle(text, width, size) {
    text = String(text || "");
    var room = (width - TITLE_MARGIN) / size - 0.6;   // and the ellipsis
    var used = 0, cut = text.length;
    for (var i = 0; i < text.length; i++) {
      used += letterEm(text.charAt(i));
      if (used > room) { cut = i; break; }
    }
    return cutTitle(text, cut);
  }
  function measureTitles(width) {
    var svg = $("timeline");
    if (!svg || typeof svg.querySelectorAll !== "function") return;   // the fake page of the tests
    var room = width - TITLE_MARGIN;
    Array.prototype.forEach.call(svg.querySelectorAll(".row-title"), function (el) {
      var node = el.lastChild, whole = el.firstChild;
      if (!node || typeof node.data !== "string" || !whole ||
          typeof el.getComputedTextLength !== "function") return;
      // The real font decides from the whole name: a first cut by proportion,
      // then by the letter, until what is shown fits the room.
      var text = whole.textContent;
      node.data = text;
      var w = el.getComputedTextLength();
      if (w <= room) return;
      var cut = Math.min(text.length - 1, Math.floor(text.length * room / w) + 1);
      do {
        node.data = cutTitle(text, cut);
        cut -= 1;
      } while (el.getComputedTextLength() > room && cut > 0);
    });
  }
  /* How many pixels the widest whole name of the rows takes in the real
     font. The fake page of the tests has no measure and asks for no
     column of a particular width (Infinity: the widest there is). */
  function namesWidth(rows) {
    var svg = $("timeline");
    if (!svg || typeof document.createElementNS !== "function") return Infinity;
    var probe = document.createElementNS("http://www.w3.org/2000/svg", "text");
    if (typeof probe.getComputedTextLength !== "function") return Infinity;
    probe.setAttribute("class", "row-title");
    svg.appendChild(probe);
    var widest = 0;
    rows.forEach(function (row) {
      probe.textContent = String(row.title || "");
      widest = Math.max(widest, probe.getComputedTextLength());
    });
    svg.removeChild(probe);
    return widest || Infinity;
  }
  /* Technical fields as one "key: value" line each; empty fields are left
     out, nested ones stay JSON. Readable first, complete second. The key
     and the value are two colours, so the eye finds the field by its key
     and reads the value. */
  function fmtTech(obj) {
    return Object.keys(obj || {}).filter(function (k) {
      var v = obj[k];
      return v !== null && v !== undefined && v !== "" && !(Array.isArray(v) && !v.length);
    }).map(function (k) {
      var v = obj[k];
      return '<span class="k">' + esc(k) + ":</span> " +
        esc(v && typeof v === "object" ? JSON.stringify(v) : String(v));
    }).join("\n");
  }
  function techBlock(tech) {
    return store.mode === "advanced" && tech ? '<div class="tech hidden">' + fmtTech(tech) + '</div>' : "";
  }

  /* ---- theme & mode: persisted, never touch team state ---- */
  function applyPrefs() {
    document.documentElement.setAttribute("data-theme", store.theme);
    $("modeSimple").setAttribute("aria-pressed", String(store.mode === "simple"));
    $("modeAdvanced").setAttribute("aria-pressed", String(store.mode === "advanced"));
    Array.prototype.forEach.call(document.querySelectorAll(".tech"), function (el) {
      el.classList.toggle("hidden", store.mode !== "advanced");
    });
  }
  $("themeBtn").addEventListener("click", function () {
    store.theme = store.theme === "light" ? "dark" : "light";
    writePref("at.theme", store.theme); applyPrefs();
  });
  /* ---- language: remembered like the theme. The words of the data come
     from the server, so another language is another picture; the reader's
     place (the scroll, the open sheet, the graph, the filters) stays. ---- */
  function applyLanguage() {
    document.documentElement.setAttribute("lang", store.lang);
    document.title = tr("page.title");
    var select = $("langSelect");
    if (select && select.value !== store.lang) select.value = store.lang;
    // The lists of the feed's two selects come with the data; until then,
    // and in a language just chosen, each holds its one "all" option.
    $("feedWho").innerHTML = '<option value="">' + esc(tr("page.feed.who_all")) + "</option>";
    $("feedTask").innerHTML = '<option value="">' + esc(tr("page.feed.task_all")) + "</option>";
    Array.prototype.forEach.call(document.querySelectorAll("[data-i18n]"), function (el) {
      el.textContent = tr(el.getAttribute("data-i18n"));
    });
    Array.prototype.forEach.call(document.querySelectorAll("[data-i18n-aria-label]"), function (el) {
      el.setAttribute("aria-label", tr(el.getAttribute("data-i18n-aria-label")));
    });
    Array.prototype.forEach.call(document.querySelectorAll("[data-i18n-placeholder]"), function (el) {
      el.setAttribute("placeholder", tr(el.getAttribute("data-i18n-placeholder")));
    });
  }
  $("langSelect").addEventListener("change", function () {
    var lang = $("langSelect").value;
    if (lang === store.lang || WORDS.langs.indexOf(lang) < 0) return;
    store.lang = lang;
    writePref("at.lang", lang);
    // The address says the language too, so a reload and a shared link keep it.
    params.set("lang", lang);
    if (window.history && window.history.replaceState) {
      window.history.replaceState(null, "", location.pathname + "?" + params.toString() + location.hash);
    }
    API = api();
    feedView.older = [];             // their titles are in the language just left
    applyLanguage();
    takeSnapshot(true);
    if (sheetTarget && sheetTarget.kind === "task") loadHistory(sheetTarget.key);
  });
  function switchMode(mode) {
    store.mode = mode; writePref("at.mode", mode); applyPrefs();
    takeSnapshot();   // the other level shows other things even on a quiet team
  }
  $("modeSimple").addEventListener("click", function () { switchMode("simple"); });
  $("modeAdvanced").addEventListener("click", function () { switchMode("advanced"); });

  /* ---- connection states (spec 16.4) ---- */
  var conn = $("conn");
  function setConn(state, text) {
    conn.className = "conn" + (state ? " show " + state : "");
    conn.textContent = text || "";
  }
  function setRefreshing(on) { $("updatedAt").classList.toggle("refreshing", on); }

  /* ---- rendering ---- */
  var lastSnap = null, lastGood = null, shownLevel = null, requestTimer = null, snapshotAt = 0;
  var sheet = $("sheet"), sheetTarget = null;

  function timers() {
    /* Minutes pass between snapshots: the clock values follow them. */
    if (!lastSnap) return;
    var delta = Math.round((Date.now() - snapshotAt) / 1000);
    var elapsed = $("elapsed");
    elapsed.textContent = tr(lastSnap.finished ? "page.header.elapsed.finished" : "page.header.elapsed.running",
      {duration: fmtDur(Number(lastSnap.elapsed_s) + (lastSnap.finished ? 0 : delta))});
    var timed = document.querySelectorAll("[data-silent],[data-worked]");
    Array.prototype.forEach.call(timed, function (el) {
      var silent = el.getAttribute("data-silent"), worked = el.getAttribute("data-worked");
      if (silent !== null) el.textContent = tr("page.silent_ago", {duration: fmtDur(Number(silent) + delta)});
      else if (worked !== null && el.getAttribute("data-live")) el.textContent = fmtDur(Number(worked) + delta);
    });
  }

  function renderHeader(snap) {
    var project = snap.project || {}, rs = snap.run || {};
    $("projectName").textContent = project.name || tr("page.project.fallback");
    $("projectGoal").textContent = project.goal || rs.hint || "";
    $("runStateText").textContent = rs.state || tr("page.run.no_data");
    // The tone of the state is the server's key; the words are not read.
    var rsKind = !rs.state ? "idle" : rs.kind || "busy";
    $("runState").className = "pill";
    $("runDot").className = "dot " + rsKind;
    $("elapsed").classList.remove("hidden");
    var started = $("startedAt");
    started.classList.remove("hidden");
    started.textContent = tr("page.header.started", {when: fmtStart(project.started_at)});
    timers();
  }
  function setUpdated(now) { $("updatedAt").textContent = tr("page.updated", {time: fmtClock(now)}); }

  function renderProgress(p) {
    // Numbers from the wire are forced to numbers before they reach the
    // markup; everything else goes through esc().
    var done = Number(p.done) || 0, active = Number(p.active) || 0;
    var attention = Number(p.needs_attention) || 0, total = Number(p.total) || 0;
    var cancelled = Number(p.cancelled) || 0, pct = Number(p.percent) || 0, c = 2 * Math.PI * 52;
    var bar = $("ringBar");
    bar.style.strokeDasharray = c;
    bar.style.strokeDashoffset = c * (1 - pct / 100);
    bar.style.opacity = "1";       // the bar is not drawn before the first answer
    $("ringPct").textContent = pct + "%";
    $("ringImg").setAttribute("aria-label", tr("page.progress.aria", {pct: pct}));
    var noun = function (n) { return tr("page.noun.stage", {n: n}); };
    var story;
    if (total === 0) story = tr("page.progress.story.empty");
    // A team the lead stopped is not "all done": its cancelled stages count.
    else if (p.stopped === true) story = tr("page.progress.story.team_stopped",
                                           {done: done, total: total, cancelled: cancelled});
    else if (total && done === total) story = tr("page.progress.story.all_done");
    else if (attention && active) story = attention === 1
      ? tr("page.progress.story.active_one", {n: active, noun: noun(active)})
      : tr("page.progress.story.active_many", {n: active, noun: noun(active), m: attention, noun2: noun(attention)});
    else if (attention) story = attention === 1
      ? tr("page.progress.story.stopped")
      : tr("page.progress.story.stopped_many", {n: attention});
    else if (active) story = tr("page.progress.story.working", {n: active});
    else story = tr("page.progress.story.queued");
    $("storyLine").textContent = story;
    $("counters").innerHTML =
      '<span class="counter"><span class="dot done"></span>' + tr("page.progress.done") + ' <b>' + done + "</b> " +
        tr("page.progress.of") + " " + total + '</span>' +
      '<span class="counter"><span class="dot busy"></span>' + tr("page.progress.in_work") + ' <b>' + active + '</b></span>' +
      (attention ? '<span class="counter"><span class="dot attention"></span>' + tr("page.progress.needs_attention") +
        ' <b>' + attention + '</b></span>' : '') +
      (p.stopped === true && cancelled ? '<span class="counter"><span class="dot idle"></span>' +
        tr("page.progress.cancelled") + ' <b>' + cancelled + '</b></span>' : '');
  }

  /* The three checkpoints the engine really records. No percentage is
     invented between them (spec 4.2). */
  function track(points, labels) {
    var names = ["started", "submitted", "accepted"].map(function (k) { return tr("page.checkpoint." + k); });
    var passed = points.filter(Boolean).length;
    return '<span class="track" role="img" aria-label="' + esc(tr("page.track.aria", {passed: passed})) + '">' +
      points.map(function (on, i) {
        return (i ? '<i class="link' + (points[i] && points[i - 1] ? " on" : "") + '"></i>' : "") +
          '<i class="point' + (on ? " on" : "") + '"' + (labels ? ' title="' + names[i] + '"' : "") + '></i>';
      }).join("") + '</span>';
  }
  function checkpoints(t) { var c = t.checkpoints || {}; return [!!c.started, !!c.submitted, !!c.accepted]; }

  function renderNow(tasks, cost) {
    var live = tasks.filter(function (t) { return t.active; });
    var html = fold("nowList", live, function (t) {
      var since = t.silent_s == null ? "" :
        '<div class="since" data-silent="' + (Number(t.silent_s) || 0) + '">' +
        esc(tr("page.silent_ago", {duration: fmtDur(Number(t.silent_s) || 0)})) + "</div>";
      var attempt = Number(t.attempt) || 0;
      var doing = t.silent ? tr("page.now.silent")
        : t.state_key === "awaiting_verification" ? tr("page.now.on_check")
        : tr("page.now.working") + (attempt > 1 ? tr("page.now.attempt", {n: attempt}) : "");
      var worked = t.worked_s == null ? "" :
        " · " + tr("page.now.in_work") + ' <span data-worked="' + (Number(t.worked_s) || 0) + '" data-live="1">' + fmtDur(Number(t.worked_s) || 0) + "</span>";
      var last = t.last_event && t.last_event.title ?
        '<div class="last">' + esc(tr("page.now.last_update")) + esc(t.last_event.title) +
          (t.last_event.detail ? ' <span class="muted">' + esc(t.last_event.detail) + "</span>" : "") + "</div>" : "";
      return '<article class="now-card"><div class="avatar" aria-hidden="true">' + esc(roleLetter(t.role)) + '</div>' +
        '<div><h3>' + esc(t.title) + '</h3><div class="role">' + esc(t.role) + '</div>' +
        '<div class="doing">' + esc(doing) + worked + '</div>' + last + '</div>' +
        '<div class="meta"><span class="state ' + esc(t.kind) + '">' + icon(t.icon) + esc(t.state) + '</span>' + since + '</div>' +
        (t.violations && t.violations.length ? '<div class="files">' + t.violations.map(function (f) { return fileChip(f, true); }).join("") + '</div>' : '') +
        '</article>';
    });
    if (!live.length) {
      var anyDone = tasks.some(function (t) { return t.kind === "done"; });
      html = '<div class="empty">' + esc(anyDone ? tr("page.now.none_done") : tr("page.now.none_yet")) + '</div>';
    }
    if (cost) {
      var spend;
      if (!(Number(cost.tokens) || 0) && !(Number(cost.usd) || 0)) spend = tr("page.now.no_spend_data");
      else if (Number(cost.usd) > 0) spend = (cost.complete ? "" : tr("page.now.at_least")) + "$" + Number(cost.usd).toFixed(2);
      else spend = tr("page.now.spend_undefined");
      html += '<div class="small muted cost">' + esc(tr("page.now.spend")) + '<b>' + esc(spend) + '</b>' +
        (cost.complete || Number(cost.usd) > 0 ? "" : ' <span class="muted">' + esc(tr("page.now.prices_unknown")) + '</span>') +
        ' · <span class="nowrap">' + esc(tr("page.now.ai_usage")) + (Number(cost.tokens) || 0).toLocaleString(locale()) + '</span></div>';
    }
    paint($("nowList"), html);
  }

  /* The tone of a specialist's pill. The server sends the key of the
     state (the word changes with the language, the key never); the
     stylesheet knows five tones, the same ones the report uses. */
  var AGENT_TONE = {working: "busy", verifying: "busy", waiting: "attention",
                    recovering: "attention", problem: "problem", done: "done", free: "idle"};
  function agentTone(a) { return AGENT_TONE[a.state_key] || "idle"; }

  function renderTeam(agents) {
    paint($("teamList"), fold("teamList", agents, function (a, index) {
      var facts = [];
      if (a.checks != null) facts.push(tr("page.team.checks") + (Number(a.checks) || 0) +
        (Number(a.completed) > 0 ? tr("page.team.accepted_by_check") + (Number(a.completed) || 0) : ""));
      else facts.push(tr("page.team.completed_of", {done: Number(a.completed) || 0, total: Number(a.total) || 0}));
      if (a.worked_s != null) facts.push(tr("page.team.in_work") + ' <span data-worked="' + (Number(a.worked_s) || 0) + '" data-live="1">' + fmtDur(Number(a.worked_s) || 0) + "</span>");
      if (a.silent_s != null) facts.push('<span data-silent="' + (Number(a.silent_s) || 0) + '">' +
        esc(tr("page.silent_ago", {duration: fmtDur(Number(a.silent_s) || 0)})) + "</span>");
      return '<article class="person ' + agentTone(a) + '" role="button" tabindex="0" data-specialist="' + index + '">' +
        '<div class="avatar" aria-hidden="true">' + esc(roleLetter(a.name)) + '</div>' +
        '<div class="who"><h3>' + esc(a.name) + '</h3><div class="does">' + esc(a.does) + '</div>' +
        '<div class="doing">' + esc(a.doing) + '</div><div class="facts">' + facts.join(" · ") + "</div></div>" +
        '<span class="state ' + agentTone(a) + '">' + icon(a.icon) + esc(a.state) + "</span>" +
        "</article>";
    }) || '<div class="empty">' + esc(tr("page.team.empty")) + '</div>');
  }

  function renderAttention(items, stopped) {
    $("attCount").textContent = items.length;
    $("attCount").className = "pill" + (items.length ? " state attention" : "");
    $("attCard").className = "card" + (items.length ? " attention" : "");
    // A stopped team does not "manage on its own": there is nothing left to manage.
    if (!items.length) { paint($("attList"), '<div class="empty">' + esc(tr(stopped ? "page.attention.empty_stopped" : "page.attention.empty")) + '</div>'); return; }
    paint($("attList"), fold("attList", items, function (a) {
      return '<article class="attention-item ' + esc(a.kind) + '"><h3>' + icon(a.icon) + '<span>' + esc(a.title) + '</span></h3>' +
        (a.remarks ? '<div class="remarks"><b>' + esc(tr("page.attention.remarks")) + '</b>' + esc(a.remarks) + '</div>' : '') +
        "<dl>" +
        "<dt>" + esc(tr("page.attention.what")) + "</dt><dd>" + esc(a.what) + "</dd>" +
        "<dt>" + esc(tr("page.attention.why")) + "</dt><dd>" + esc(a.why) + "</dd>" +
        "<dt>" + esc(tr("page.attention.tried")) + "</dt><dd>" + esc(a.tried) + "</dd>" +
        "<dt>" + esc(tr("page.attention.action")) + '</dt><dd class="ask">' + esc(a.action) + "</dd>" +
        "<dt>" + esc(tr("page.attention.if_nothing")) + "</dt><dd>" + esc(a.if_nothing) + "</dd></dl></article>";
    }));
  }

  function renderPlan(tasks) {
    paint($("planList"), fold("planList", tasks, function (t, i) {
      var bad = list(t.violations);
      var changed = list(t.changed_files);
      var files = changed.map(function (f) { return fileChip(f, bad.indexOf(f) >= 0); }).join("") +
        bad.filter(function (f) { return changed.indexOf(f) < 0; }).map(function (f) { return fileChip(f, true); }).join("");
      var deps = list(t.deps).filter(Boolean);
      var failed = Number(t.failed_checks) || 0;
      var expected = list(t.expected);
      return '<div class="stage ' + esc(t.kind) + '" role="button" tabindex="0" data-task="' + esc(t.id) + '">' +
        '<div class="mark">' + icon(t.icon) + '</div>' +
        '<div><div class="t">' + (i + 1) + ". " + esc(t.title) + '</div>' +
        '<div class="s"><div>' + esc(t.state_hint) + "</div>" +
        (deps.length ? "<div>" + esc(tr("page.plan.after")) + esc(deps.join(", ")) + "</div>" : "") +
        (t.next_step ? "<div>" + esc(tr("page.plan.next")) + esc(t.next_step) + "</div>" : "") + "</div>" +
        track(checkpoints(t), false) +
        (files ? '<div class="files">' + files + "</div>" :
          expected.length ? '<div class="files"><span class="label">' + esc(tr("page.plan.result")) + '</span>' +
            expected.map(function (f) { return fileChip(f, false); }).join("") + "</div>" : "") +
        techBlock(t.tech) +
        "</div>" +
        '<div class="who">' + esc(t.role) + (failed ? "<br>" + esc(tr("page.plan.returned", {n: failed})) : "") + "</div>" +
        "</div>";
    }) || '<div class="empty">' + esc(tr("page.plan.empty")) + '</div>');
  }

  function renderFeed(events, knownSeq) {
    // Where the reader of the feed is, read before the lines change: a
    // reader at the newest line stays on it, one who went up to read
    // the history stays where they are (render hands this to layout).
    var stick = atBottom($("feed"));
    var all = feedItems(events);
    var shown = all.filter(feedMatches);
    var listEvents = shown;
    if (feedView.paused) {          // the list is held where the reader paused it
      listEvents = shown.filter(function (e) { return e.seq <= feedView.frozen; });
      feedView.unseen = shown.length - listEvents.length;
    }
    var names = {};
    // The lead and the system are no card: their lines are found by name.
    all.forEach(function (e) { if (e.specialist && e.by == null) names[e.specialist] = true; });
    var who = $("feedWho"), current = feedView.who;
    paint(who, '<option value="">' + esc(tr("page.feed.who_all")) + "</option>" +
      list(lastSnap && lastSnap.agents).map(function (a, index) {
        return '<option value="' + index + '">' + esc(a.name) + "</option>";
      }).join("") + Object.keys(names).map(function (name) { return '<option value="' + esc(name) + '">' + esc(name) + "</option>"; }).join(""));
    who.value = current;
    var stage = $("feedTask");
    paint(stage, '<option value="">' + esc(tr("page.feed.task_all")) + "</option>" +
      list(lastSnap && lastSnap.tasks).map(function (t) {
        return '<option value="' + esc(t.title) + '">' + esc(t.title) + "</option>";
      }).join(""));
    stage.value = feedView.task;
    var idsByTitle = {};
    list(lastSnap && lastSnap.tasks).forEach(function (t) { idsByTitle[t.title] = t.id; });
    var pause = $("feedPause");
    pause.textContent = feedView.paused
      ? tr("page.feed.resume") + (feedView.unseen ? tr("page.feed.resume_new", {n: feedView.unseen}) : "")
      : tr("page.feed.pause");
    pause.setAttribute("aria-pressed", String(feedView.paused));
    pause.classList.toggle("on", feedView.paused);
    var oldest = all.reduce(function (low, e) { return Math.min(low, e.seq); }, Infinity);
    $("feedOlder").classList.toggle("hidden", !(lastSnap && isFinite(oldest) && oldest > 1));
    events = listEvents;
    paint($("feed"), events.map(function (e) {
      var isNew = knownSeq !== null && e.seq > knownSeq;
      var cls = "feed-item " + esc(e.kind || "normal") + (isNew ? " is-new" : "");
      var sub = join([e.specialist, e.task]);
      var stage = idsByTitle[e.task];       // a line about a stage opens that stage
      return '<div class="' + cls + '"' + (stage ? ' data-task="' + esc(stage) + '" role="button" tabindex="0"' : "") +
        '><time>' + fmtClock(e.ts) + '</time><div class="mark" aria-hidden="true">' + icon(e.icon) + '</div><div>' +
        '<div class="tt">' + esc(e.title) + '</div>' +
        (sub ? '<div class="sub">' + esc(sub) + '</div>' : '') +
        (e.detail ? '<div class="dd">' + esc(e.detail) + '</div>' : '') +
        techBlock(e.tech) +
        "</div></div>";
    }).join("") || '<div class="empty">' + esc(all.length ? tr("page.feed.empty_filtered") : tr("page.feed.empty")) + "</div>");
    return stick;
  }

  /* ---- the plan as a graph (spec 6): left to right, the position is the
     reader's and survives refreshes ---- */
  var NODE_W = 196, NODE_H = 64, COL_GAP = 36, ROW_GAP = 22;
  var graph = { k: 1, x: 0, y: 0, filter: "all", q: "", width: 0, height: 0 };

  function graphShown(t) {
    var q = graph.q.trim().toLowerCase();
    if (graph.filter === "problem" && t.kind !== "problem") return false;
    if (graph.filter === "open" && t.kind === "done") return false;
    if (q && String(t.title || "").toLowerCase().indexOf(q) < 0) return false;
    return true;
  }
  function graphMove() {
    var viewport = $("graphViewport");
    if (viewport) viewport.setAttribute("transform", "translate(" + graph.x + " " + graph.y + ") scale(" + graph.k + ")");
  }
  function graphFit() {
    var plan = lastSnap && lastSnap.plan;
    if (!plan) return;
    graph.width = plan.columns * NODE_W + (plan.columns + 1) * COL_GAP;
    graph.height = plan.rows * NODE_H + (plan.rows + 1) * ROW_GAP;
    var room = ($("graphWrap").clientWidth || 600) - 4;
    // The whole plan across the width, never larger than life, and never
    // so small that its words cannot be read: what does not fit at three
    // quarters is panned, on a phone as on a desk.
    graph.k = Math.max(0.75, Math.min(1, room / graph.width));
    graph.x = Math.max(0, (room - graph.width * graph.k) / 2);   // a plan narrower than the room stands in the middle
    graph.y = 0;
  }
  /* The box of the drawing is the room and there is no viewBox: a unit is
     a pixel, so the plan is drawn at the scale the reader chose and only
     that one. With a viewBox the browser fitted the box a second time,
     and a plan of a hundred stages came out at a third of its size. */
  function graphBox() {
    var room = ($("graphWrap").clientWidth || 600) - 4;
    $("graph").setAttribute("width", room);
    $("graph").setAttribute("height", Math.max(120, Math.ceil(graph.height * graph.k)));
  }
  function renderGraph(tasks) {
    var plan = (lastSnap && lastSnap.plan) || { nodes: [], edges: [], columns: 0, rows: 0 };
    var byId = {};
    tasks.forEach(function (t) { byId[t.id] = t; });
    var shown = {};
    tasks.forEach(function (t) { shown[t.id] = graphShown(t); });
    var width = plan.columns * NODE_W + (plan.columns + 1) * COL_GAP;
    var height = plan.rows * NODE_H + (plan.rows + 1) * ROW_GAP;
    if (width !== graph.width || height !== graph.height) graphFit();   // the plan itself changed
    var pos = {};
    plan.nodes.forEach(function (n) {
      pos[n.id] = { x: COL_GAP + n.col * (NODE_W + COL_GAP), y: ROW_GAP + n.row * (NODE_H + ROW_GAP) };
    });
    var links = plan.edges.map(function (e) {
      var a = pos[e.from], b = pos[e.to];
      if (!a || !b) return "";
      var x1 = a.x + NODE_W, y1 = a.y + NODE_H / 2, x2 = b.x, y2 = b.y + NODE_H / 2, mx = (x1 + x2) / 2;
      return '<path class="link ' + esc((byId[e.from] || {}).kind || "idle") + (shown[e.from] && shown[e.to] ? "" : " dim") +
        '" d="M' + x1 + " " + y1 + "C" + mx + " " + y1 + " " + mx + " " + y2 + " " + x2 + " " + y2 + '"><title>' +
        esc(tr("page.graph.link_title", {from: (byId[e.from] || {}).title || e.from,
                                        to: (byId[e.to] || {}).title || e.to})) + "</title></path>";
    }).join("");
    var nodes = plan.nodes.map(function (n) {
      var t = byId[n.id] || {}, p = pos[n.id];
      var tech = store.mode === "advanced" && t.tech ? '<text class="node-tech" x="12" y="' + (NODE_H - 6) + '">' +
        esc(n.id + (t.tech.branch ? " · " + String(t.tech.branch).split("/").pop() : "")) + "</text>" : "";
      return '<g class="node ' + esc(t.kind || "idle") + (shown[n.id] ? "" : " dim") + '" data-task="' + esc(n.id) +
        '" role="button" tabindex="0" aria-label="' + esc((t.title || n.id) + ", " + (t.state || "")) + '" transform="translate(' + p.x + " " + p.y + ')">' +
        '<rect class="box" width="' + NODE_W + '" height="' + NODE_H + '" rx="16"/><circle class="mark" cx="18" cy="18" r="6"/>' +
        '<text class="node-state" x="32" y="22">' + esc(t.state || "") + "</text>" +
        '<foreignObject x="12" y="27" width="' + (NODE_W - 24) + '" height="' + (tech ? 22 : 32) + '">' +
        '<div xmlns="http://www.w3.org/1999/xhtml" class="node-title">' + esc(t.title || n.id) + "</div></foreignObject>" + tech + "</g>";
    }).join("");
    graphBox();
    paint($("graph"), '<g id="graphViewport">' + links + nodes + "</g>");
    graphMove();
  }
  function redrawGraph() { if (lastSnap) renderGraph(lastSnap.tasks); }
  (function graphControls() {
    var wrap = $("graphWrap"), drag = null, moved = false;
    function zoom(factor, cx, cy) {
      var k = Math.min(2.5, Math.max(0.25, graph.k * factor));
      graph.x = cx - (cx - graph.x) * (k / graph.k);
      graph.y = cy - (cy - graph.y) * (k / graph.k);
      graph.k = k; graphMove();
    }
    wrap.addEventListener("wheel", function (event) {   // the wheel zooms around the pointer
      if (!lastSnap || !lastSnap.plan || !lastSnap.plan.nodes.length) return;
      event.preventDefault();
      var rect = wrap.getBoundingClientRect();
      zoom(event.deltaY < 0 ? 1.12 : 1 / 1.12, event.clientX - rect.left, event.clientY - rect.top);
    }, { passive: false });
    wrap.addEventListener("pointerdown", function (event) {
      if (event.target.closest && event.target.closest("[data-task]")) return;   // a node is pressed, not the canvas
      drag = { x: event.clientX, y: event.clientY, ox: graph.x, oy: graph.y };
      wrap.setPointerCapture && wrap.setPointerCapture(event.pointerId);
    });
    wrap.addEventListener("pointermove", function (event) {
      if (!drag) return;
      graph.x = drag.ox + event.clientX - drag.x;
      graph.y = drag.oy + event.clientY - drag.y;
      moved = true; graphMove();
    });
    function stop() { drag = null; }
    wrap.addEventListener("pointerup", stop);
    wrap.addEventListener("pointercancel", stop);
    wrap.addEventListener("click", function (event) {   // a drag must not open a sheet
      if (moved) { moved = false; event.stopPropagation(); event.preventDefault(); }
    }, true);
    $("graphZoomIn").addEventListener("click", function () { zoom(1.25, (wrap.clientWidth || 600) / 2, 150); });
    $("graphZoomOut").addEventListener("click", function () { zoom(0.8, (wrap.clientWidth || 600) / 2, 150); });
    $("graphReset").addEventListener("click", function () { graphFit(); graphMove(); });
    $("graphSearch").addEventListener("input", function () { graph.q = $("graphSearch").value; redrawGraph(); });
    Array.prototype.forEach.call(document.querySelectorAll("[data-plan-filter]"), function (chip) {
      chip.addEventListener("click", function () {
        graph.filter = chip.getAttribute("data-plan-filter");
        Array.prototype.forEach.call(document.querySelectorAll("[data-plan-filter]"), function (other) {
          var on = other === chip;
          other.classList.toggle("on", on);
          other.setAttribute("aria-pressed", String(on));
        });
        redrawGraph();
      });
    });
    window.addEventListener("resize", function () {
      graphFit(); graphBox(); graphMove();
      if (lastSnap) renderTimeline(lastSnap.timeline);   // the column of names follows the card
    });
  })();
  opener($("graph"), "data-task", openStage);

  /* ---- the timeline (spec 7): what the journal says happened, and when ---- */
  var SPAN_ORDER = ["work", "check", "fix", "wait", "recovery", "done", "stopped"];
  function renderTimeline(tl) {
    var rows = list(tl && tl.rows);
    if (!tl || !rows.length) {
      paint($("timeline"), ""); paint($("timeLegend"), "");
      $("timeMore").classList.add("hidden");
      return;
    }
    var start = Date.parse(tl.start), end = Date.parse(tl.end) || Date.now();
    if (!(end > start)) end = start + 3600000;
    var top = 34, rowH = 46, titleSize = 12.5;
    // Drawn at real size: shrinking a diagram makes its words unreadable.
    // A narrow window scrolls it sideways instead.
    // A long list folds like the other lists; its button stands under the diagram.
    var whole = unfolded.timeline || rows.length <= FOLD_AT;
    var shownRows = whole ? rows : rows.slice(0, FOLD_AT);
    // The room is the card's, not the diagram's own width (which is set
    // here and would feed itself back). The column of names takes what its
    // widest whole name needs (measured in the real font), at most 256px,
    // and never what would push the plot under its least readable width,
    // 264px (its five marks of the clock still stand apart), or under a
    // sideways scroll on a desktop window: from 172 to 256px. The plot
    // gets the rest.
    var wrap = $("timeline").parentElement;
    var card = wrap && wrap.clientWidth || 680, plotMin = 264, edge = 8;
    var left = Math.max(172, Math.min(256, namesWidth(shownRows) + TITLE_MARGIN, card - plotMin - edge));
    var plotW = Math.max(plotMin, card - left - edge);
    var width = left + plotW + edge, height = top + shownRows.length * rowH + 12;
    var more = $("timeMore");
    more.classList.toggle("hidden", whole);
    if (!whole) more.textContent = tr("page.fold.more", {n: rows.length - FOLD_AT});
    var spanName = function (sp) { return (tl.span_text || {})[sp.kind] || sp.text || sp.kind; };
    var at = function (iso) {
      var t = Date.parse(iso);
      return left + plotW * Math.min(1, Math.max(0, (t - start) / (end - start)));
    };
    var axis = "";
    for (var i = 0; i <= 4; i++) {
      var ts = start + (end - start) * i / 4, x = left + plotW * i / 4;
      axis += '<line class="grid" x1="' + x + '" y1="' + top + '" x2="' + x + '" y2="' + (height - 12) + '"/>' +
        '<text class="tick" x="' + x + '" y="' + (top - 10) + '" text-anchor="' + (i === 0 ? "start" : i === 4 ? "end" : "middle") + '">' +
        fmtClock(new Date(ts).toISOString()) + "</text>";
    }
    var body = shownRows.map(function (row, index) {
      var y = top + index * rowH;
      var spans = list(row.spans).map(function (sp) {
        var x1 = at(sp.from), x2 = Math.max(at(sp.to), x1 + 3);
        return '<rect class="span ' + esc(sp.kind) + '" x="' + x1 + '" y="' + (y + 12) + '" width="' + (x2 - x1) + '" height="18" rx="9">' +
          "<title>" + esc(tr("page.timeline.span_title", {text: spanName(sp), from: fmtClock(sp.from),
                                                        to: fmtClock(sp.to)})) + "</title></rect>";
      }).join("");
      var marks = list(row.marks).map(function (m) {
        return '<circle class="tmark ' + esc(m.kind || "normal") + '" cx="' + at(m.ts) + '" cy="' + (y + 21) + '" r="4">' +
          "<title>" + esc(tr("page.timeline.mark_title", {time: fmtClock(m.ts), title: m.title,
                                                        detail: m.detail || ""})) + "</title></circle>";
      }).join("");
      // An invisible plate the size of the whole row: without it only the
      // letters and the bars of a row answer the pointer, in gaps between
      // them it does not, and the row is a smaller target than it looks.
      return '<g class="trow" data-task="' + esc(row.id) + '" role="button" tabindex="0" aria-label="' + esc(row.title + ", " + row.state) + '">' +
        '<rect class="hit" x="0" y="' + y + '" width="' + width + '" height="' + rowH + '"/>' +
        '<text class="row-title" x="12" y="' + (y + 18) + '"><title>' + esc(row.title) + "</title>" +
        esc(fitTitle(row.title, left, titleSize)) + "</text>" +
        '<text class="row-state" x="12" y="' + (y + 34) + '">' + esc(row.state) + "</text>" + spans + marks +
        // What is not drawn is said: the marks of a long history are counted,
        // under the end of the bars where no bar covers the words.
        (Number(row.marks_more) > 0 ? '<text class="row-more" x="' + (width - 12) + '" y="' + (y + 43) +
          '" text-anchor="end">' + esc(tr("page.timeline.more", {n: row.marks_more})) + "</text>" : "") + "</g>";
    }).join("");
    $("timeline").setAttribute("viewBox", "0 0 " + width + " " + height);
    $("timeline").setAttribute("width", width);
    $("timeline").setAttribute("height", height);
    paint($("timeline"), axis + body);
    measureTitles(left);
    var present = {};   // the legend explains what is drawn: the rows that are shown
    shownRows.forEach(function (row) { list(row.spans).forEach(function (sp) { present[sp.kind] = true; }); });
    paint($("timeLegend"), SPAN_ORDER.filter(function (kind) { return present[kind]; }).map(function (kind) {
      return '<span class="legend-item"><i class="swatch ' + esc(kind) + '"></i>' + esc(tl.span_text[kind] || kind) + "</span>";
    }).join("") + '<span class="legend-item"><i class="swatch mark"></i>' + esc(tr("page.timeline.event")) + "</span>");
  }
  opener($("timeline"), "data-task", openStage);

  /* ---- the activity feed: filters, search, pause, further back (spec 9) ---- */
  var feedView = { q: "", kind: "all", who: "", task: "", hour: false, paused: false, frozen: null,
                   unseen: 0, older: [] };
  function feedMatches(e) {
    if (feedView.kind !== "all" && (e.kind || "normal") !== feedView.kind) return false;
    if (feedView.who !== "" && String(e.by) !== feedView.who && e.specialist !== feedView.who) return false;
    if (feedView.task !== "" && e.task !== feedView.task) return false;
    if (feedView.hour && !(Date.parse(e.ts) >= Date.now() - 3600000)) return false;
    var q = feedView.q.trim().toLowerCase();
    if (q && [e.title, e.detail, e.task, e.specialist].join(" ").toLowerCase().indexOf(q) < 0) return false;
    return true;
  }
  function feedItems(events) {
    var merged = feedView.older.slice();
    events.forEach(function (e) { merged.push(e); });
    var seen = {}, out = [];
    merged.forEach(function (e) { if (!seen[e.seq]) { seen[e.seq] = true; out.push(e); } });
    return out;
  }
  (function feedControls() {
    $("feedSearch").addEventListener("input", function () { feedView.q = $("feedSearch").value; redrawFeed(); });
    $("feedWho").addEventListener("change", function () { feedView.who = $("feedWho").value; redrawFeed(); });
    $("feedTask").addEventListener("change", function () { feedView.task = $("feedTask").value; redrawFeed(); });
    $("feedHour").addEventListener("click", function () {
      feedView.hour = !feedView.hour;
      $("feedHour").setAttribute("aria-pressed", String(feedView.hour));
      $("feedHour").classList.toggle("on", feedView.hour);
      redrawFeed();
    });
    Array.prototype.forEach.call(document.querySelectorAll("[data-feed-kind]"), function (chip) {
      chip.addEventListener("click", function () {
        feedView.kind = chip.getAttribute("data-feed-kind");
        Array.prototype.forEach.call(document.querySelectorAll("[data-feed-kind]"), function (other) {
          var on = other === chip;
          other.classList.toggle("on", on);
          other.setAttribute("aria-pressed", String(on));
        });
        redrawFeed();
      });
    });
    $("feedPause").addEventListener("click", function () {
      feedView.paused = !feedView.paused;
      if (feedView.paused) {
        var shownNow = feedItems(lastSnap ? lastSnap.events : []).filter(feedMatches);
        var newest = shownNow.length ? shownNow[shownNow.length - 1].seq : 0;
        feedView.frozen = newest;          // the reader holds the list at this event
        feedView.unseen = 0;
      }
      redrawFeed();
    });
    $("feedOlder").addEventListener("click", function () {
      if (!lastSnap) return;
      var oldest = feedItems(lastSnap.events).reduce(function (low, e) { return Math.min(low, e.seq); }, Infinity);
      if (!isFinite(oldest) || oldest <= 1) return;
      $("feedOlder").disabled = true;
      request("/api/events" + API + "&level=" + encodeURIComponent(store.mode) + "&before=" + oldest + "&limit=100")
        .then(function (page) {
          $("feedOlder").disabled = false;
          feedView.older = list(page.events).concat(feedView.older);
          redrawFeed();
        }, function () { $("feedOlder").disabled = false; });
    });
  })();
  function redrawFeed() { if (lastSnap) renderFeed(lastSnap.events, null); }
  opener($("feed"), "data-task", openStage);

  /* ---- what the numbers mean (spec 10 to 13). A figure always comes
     with the words that say what it counts; a bar gets its width through
     the style object, never through a style attribute (the page's policy
     allows no inline style). ---- */
  function stats(items, cls) {
    return '<div class="stats' + (cls ? " " + cls : "") + '">' + items.map(function (it) {
      return '<div class="stat"><b>' + esc(it.n) + "</b><span>" + esc(it.label) + "</span>" +
        (it.note ? '<small>' + esc(it.note) + "</small>" : "") + "</div>";
    }).join("") + "</div>";
  }
  function moneyText(usd) {
    usd = Number(usd) || 0;
    return "$" + (usd >= 0.01 || usd === 0 ? usd.toFixed(2) : usd.toFixed(6));
  }
  /* The lines of one bar list of the money card. A stage or a specialist
     some of whose records have no price keeps its known sum and says so;
     one with no priced record at all is "not defined", never a zero. */
  function moneyRows(sums, unknown) {
    sums = sums || {};
    unknown = unknown || {};
    var names = {};
    Object.keys(sums).forEach(function (k) { names[k] = true; });
    Object.keys(unknown).forEach(function (k) { names[k] = true; });
    return Object.keys(names).map(function (name) {
      var value = Number(sums[name]) || 0, missing = Number(unknown[name]) || 0;
      return {name: name, value: value, text: value ? moneyText(value) : tr("page.money.undefined"),
              note: missing ? tr("page.money.rows_note", {n: missing}) : ""};
    });
  }
  function bars(rows) {
    if (!rows.length) return '<p class="muted small">' + esc(tr("page.money.no_data")) + "</p>";
    var top = Math.max.apply(null, rows.map(function (r) { return Number(r.value) || 0; })) || 1;
    return '<ul class="bars">' + rows.map(function (r) {
      var share = Math.round(100 * (Number(r.value) || 0) / top);
      return '<li><span class="name">' + esc(r.name) + '</span><span class="value">' + esc(r.text) +
        '</span><span class="bar"><i data-w="' + (share < 2 && Number(r.value) > 0 ? 2 : share) +
        '"></i></span>' + (r.note ? '<span class="note">' + esc(r.note) + "</span>" : "") + "</li>";
    }).join("") + "</ul>";
  }
  function fitBars(scope) {
    // Widths go through the style object: a style attribute in markup
    // is refused by the page's policy, this is not.
    Array.prototype.forEach.call((scope || document).querySelectorAll("[data-w]"), function (el) {
      el.style.width = el.getAttribute("data-w") + "%";
    });
  }
  function spark(series, limit) {
    var points = list(series);
    if (points.length < 2) return "";
    var top = limit || Math.max.apply(null, points.map(function (p) { return Number(p.usd) || 0; })) || 1;
    var coords = points.map(function (p, i) {
      return (200 * i / (points.length - 1)).toFixed(1) + "," + (38 - 36 * (Number(p.usd) || 0) / top).toFixed(1);
    }).join(" ");
    return '<svg class="spark" viewBox="0 0 200 40" preserveAspectRatio="none" role="img" aria-label="' +
      esc(tr("page.quality.spark_aria")) + '">' +
      '<polyline points="' + coords + '"/></svg>';
  }
  function duo(leftTitle, leftBody, rightTitle, rightBody) {
    return '<div class="duo"><div><h3>' + esc(leftTitle) + "</h3>" + leftBody + "</div>" +
      "<div><h3>" + esc(rightTitle) + "</h3>" + rightBody + "</div></div>";
  }
  var linesOf = function (items) {
    return items.length ? '<ul class="plain">' + items.map(function (t) { return "<li>" + esc(t) + "</li>"; }).join("") + "</ul>" : "";
  };

  /* How the handed-over results got as far as they did: one bar, every
     result takes a share (spec 10.2). The legend says each share in
     words: colour never carries the meaning alone. */
  function distribution(split) {
    split = split || {};
    var parts = ["first", "reworked", "decision", "awaiting"].map(function (key) {
      return {key: key, label: tr("page.dist." + key), note: tr("page.dist." + key + "_note")};
    });
    var count = function (p) { return Number(split[p.key]) || 0; };
    var total = parts.reduce(function (sum, p) { return sum + count(p); }, 0);
    if (!total) return "";
    return '<div class="dist" role="img" aria-label="' +
      esc(tr("page.dist.aria", {parts: parts.map(function (p) { return p.label + " " + count(p); }).join(", ")})) + '">' +
      parts.map(function (p) {
        return count(p) ? '<i class="' + p.key + '" data-w="' + (100 * count(p) / total).toFixed(2) +
          '" title="' + esc(p.label + ": " + count(p)) + '"></i>' : "";
      }).join("") + "</div>" +
      '<ul class="legend">' + parts.map(function (p) {
        return '<li class="' + (count(p) ? "" : "zero") + '"><span class="swatch ' + p.key +
          '"></span><span><b>' + esc(p.label) + "</b> <span class='num'>" + count(p) + "</span><small>" +
          esc(p.note) + "</small></span></li>";
      }).join("") + "</ul>";
  }
  /* Every check in the order the answers came back, one mark each: a
     result that came back more than once is seen at a glance. */
  function strip(timeline, more) {
    var marks = list(timeline);
    if (!marks.length) return "";
    var fails = {};
    marks.forEach(function (m) { if (m.verdict !== "pass") fails[m.task] = (fails[m.task] || 0) + 1; });
    var again = Object.keys(fails).filter(function (t) { return fails[t] > 1; }).length;
    var passed = tr("page.check.passed_short"), failed = tr("page.check.failed_short");
    return "<h3>" + esc(tr("page.checks.title")) + "</h3>" +
      '<div class="strip" role="img" aria-label="' + esc(tr("page.checks.aria", {n: marks.length})) + '">' +
      marks.map(function (m) {
        var ok = m.verdict === "pass";
        return '<i class="' + (ok ? "ok" : "bad") + '" title="' +
          esc(tr("page.check.mark_title", {time: fmtClock(m.ts), task: m.task,
                                          verdict: ok ? passed : failed})) + '"></i>';
      }).join("") + "</div>" +
      '<p class="small muted">' + esc(tr("page.checks.earlier_left")) + '<span class="swatch ok cap"></span> ' +
      esc(passed) + ", " + '<span class="swatch bad cap"></span> ' + esc(tr("page.checks.sent_back")) + "." +
      (again ? " " + esc(tr("page.checks.again", {n: again})) : "") +
      (Number(more) > 0 ? esc(tr("page.checks.more", {n: Number(more)})) : "") +
      "</p>";
  }
  function renderQuality(q) {
    if (!q) return;
    var machine = q.machine || {};
    var machineBody = machine.run
      ? stats([{n: machine.run, label: tr("page.noun.check", {n: machine.run}),
                note: tr("page.quality.machine_note")},
               {n: machine.passed, label: tr("page.quality.passed")},
               {n: machine.failed, label: tr("page.quality.failed_machine")}])
      : '<p class="muted small">' + esc(tr("page.quality.machine_none")) + "</p>";
    var judgedBody = q.checks
      ? stats([{n: q.checks, label: tr("page.noun.check", {n: q.checks}),
                note: tr("page.quality.judged_note")},
               {n: q.passed, label: tr("page.quality.passed")},
               {n: q.failed, label: tr("page.quality.failed")}])
      : '<p class="muted small">' + esc(tr("page.quality.judged_none")) + "</p>";
    var problems = list(q.problems);
    var qualityHtml =
      '<p class="story-text">' + esc(q.story) + "</p>" +
      stats([{n: q.handed_over, label: tr("page.quality.handed_over"), note: tr("page.quality.handed_over_note")},
             {n: q.first_time, label: tr("page.quality.first_time", {n: q.first_time}),
              note: tr("page.quality.first_note")},
             {n: q.reworked, label: tr("page.noun.rework", {n: q.reworked}),
              note: tr("page.quality.reworked_note")},
             {n: q.accepted_by_decision, label: tr("page.quality.by_decision"),
              note: tr("page.quality.by_decision_note")}]) +
      distribution(q.split) +
      duo(tr("page.quality.machine_title"), machineBody, tr("page.quality.judged_title"), judgedBody) +
      strip(q.timeline, q.timeline_more) +
      (list(q.empty).length ? "<p class='bad-text'>" +
       esc(tr("page.quality.empty_result", {tasks: list(q.empty).join(", ")})) + "</p>" : "") +
      (problems.length ? "<h3>" + esc(tr("page.quality.problems_found")) + " <span class='count'>" +
       (problems.length + (Number(q.problems_more) || 0)) +
       "</span></h3><ul class='plain'>" + problems.slice(0, 20).map(function (p) {
        return "<li><b>" + esc(p.task) + ".</b> " + esc(p.remark || tr("page.quality.no_remark")) + "</li>";
      }).join("") + "</ul>" +
       (problems.length > 20 || Number(q.problems_more) > 0 ? "<p class='small muted'>" +
        esc(tr("page.quality.shown_newest", {shown: Math.min(problems.length, 20),
                                             total: problems.length + (Number(q.problems_more) || 0)})) + "</p>" : "") : "") +
      (list(q.awaited).length ? "<h3>" + esc(tr("page.quality.still_waiting")) + "</h3>" + linesOf(list(q.awaited)) : "") +
      techBlock(q);
    paint($("qualityBody"), qualityHtml);
    fitBars($("qualityBody"));
  }

  function renderMoney(b, cost) {
    if (!b) return;
    var unknown = Number(b.unknown_records) || 0;
    var reliability = unknown === 0 ? tr("page.money.reliability.none")
      : tr("page.money.reliability.some", {n: unknown});
    var html = '<p class="story-text">' + esc(b.story) + "</p>" +
      stats([{n: b.spent_text, label: tr("page.money.spent"), note: reliability},
             {n: b.budget_usd == null ? tr("page.money.unset") : "$" + Number(b.budget_usd).toFixed(2),
              label: tr("page.money.budget")},
             {n: b.remaining_usd == null ? tr("page.money.no_limit") : "$" + Number(b.remaining_usd).toFixed(2),
              label: tr("page.money.left")},
             {n: b.per_task_text, label: tr("page.money.per_task"), note: tr("page.money.per_task_note")},
             {n: b.per_result_text, label: tr("page.money.per_result"), note: tr("page.money.per_result_note")},
             {n: b.per_task_usd == null ? tr("page.money.not_set") : "$" + Number(b.per_task_usd).toFixed(2),
              label: tr("page.money.limit"), note: tr("page.money.limit_note")}], "wide");
    if (b.budget_usd != null) {
      html += '<div class="gauge' + (b.state === "limit" ? " limit" : b.state === "warning" ? " warning" : "") +
        '" role="img" aria-label="' + esc(tr("page.money.gauge_aria", {share: Math.round(100 * (b.share || 0))})) + '">' +
        '<i data-w="' + Math.min(100, Math.round(100 * (b.share || 0))) + '"></i>' +
        '<em data-x="' + Math.round(100 * (b.warn_ratio || 0.8)) + '" title="' + esc(tr("page.money.warn_from")) + '"></em></div>' +
        '<div class="small muted">' + esc(b.state === "limit" ? tr("page.money.limit_reached") :
          b.state === "warning" ? tr("page.money.warning") :
          tr("page.money.until_warning", {share: Math.max(0, Math.round(100 * ((b.warn_ratio || 0.8) - (b.share || 0))))})) +
        "</div>";
    }
    if (b.over_limit && b.over_limit.length) {
      html += "<p class='bad-text'>" + esc(tr("page.money.over_limit", {limit: "$" + Number(b.per_task_usd).toFixed(2),
                                                               tasks: b.over_limit.join(", ")})) + "</p>";
    }
    html += duo(tr("page.money.by_task"), bars(moneyRows(b.by_task, b.unknown_by_task)),
                tr("page.money.by_role"), bars(moneyRows(b.by_role, b.unknown_by_role)));
    if (list(b.series).length >= 2) {
      html += "<h3>" + esc(tr("page.money.spark_title")) + "</h3>" + spark(b.series);
    }
    html += modelsList(cost && cost.models);
    html += techBlock(b);
    paint($("moneyBody"), html);
    fitBars($("moneyBody"));
    Array.prototype.forEach.call($("moneyBody").querySelectorAll("[data-x]"), function (el) {
      el.style.left = el.getAttribute("data-x") + "%";
    });
  }

  /* Tokens and the price per model (spec 11.3), for the technical
     reader only: the simple level is not loaded with tariffs. A block
     per model, so it fits any width without a scroll of its own. */
  var KNOWN_QUALITY = ["estimated", "unknown"];   // the two qualities of a price the engine writes
  function modelsList(rows) {
    rows = list(rows);
    if (store.mode !== "advanced" || !rows.length) return "";
    // Grouped with an ordinary space, the same on every platform.
    function num(v) { return String(Math.round(Number(v) || 0)).replace(/\B(?=(\d{3})+(?!\d))/g, " "); }
    return "<h3>" + esc(tr("page.models.title")) + "</h3>" + '<div class="records">' + rows.map(function (r) {
      var price = r.price_per_1m;
      var quality = list(r.quality).map(function (q) {
        return KNOWN_QUALITY.indexOf(q) >= 0 ? tr("page.price." + q) : q;
      }).join(", ");
      return '<div class="record"><div class="tt">' + esc(r.model) + ' <span class="muted">· ' + esc(r.provider) +
        " · " + esc(tr("page.models.record", {n: r.records})) + "</span></div>" +
        "<dl><dt>" + esc(tr("page.models.tokens")) + "</dt><dd>" + num(r.input_tokens) + " / " + num(r.output_tokens) + "</dd>" +
        "<dt>" + esc(tr("page.models.cache")) + "</dt><dd>" + num(r.cache_read_tokens) + " / " + num(r.cache_write_tokens) + "</dd>" +
        "<dt>" + esc(tr("page.models.price")) + "</dt><dd>" +
        esc(price ? moneyText(price.input) + " / " + moneyText(price.output) + " / " + moneyText(price.cache_read)
                  : tr("page.models.no_price")) + "</dd>" +
        "<dt>" + esc(tr("page.models.spend")) + "</dt><dd>" + (r.usd ? moneyText(r.usd) : tr("page.money.undefined")) +
        (r.unknown ? ' <span class="muted">(' + esc(tr("page.models.unpriced", {n: r.unknown})) + ")</span>" : "") +
        ' <span class="muted">' + esc(quality || tr("page.price.unknown")) + "</span></dd></dl></div>";
    }).join("") + "</div>";
  }
  function renderProblems(r) {
    if (!r) return;
    var incidents = list(r.incidents);
    var html = '<p class="story-text">' + esc(r.story) + "</p>";
    if (incidents.length) {
      html += '<div class="tags">' + list(r.kinds).map(function (k) {
        return '<span class="tag">' + esc(k.title) + " · " + k.count + "</span>";
      }).join("") + "</div>";
      html += '<ul class="incidents">' + incidents.slice(0, 8).map(function (i) {
        return '<li class="' + (i.human_needed ? "open" : "closed") + '">' + icon(i.human_needed ? "alert" : "check") +
          "<div><div class='tt'>" + esc(i.title) +
          (i.task ? " <span class='muted'>· " + esc(i.task) + "</span>" : "") +
          (i.when ? " <time class='muted small'>" + esc(fmtClock(i.when)) + "</time>" : "") + "</div>" +
          (i.detail ? '<div class="dd">' + esc(i.detail) + "</div>" : "") +
          '<div class="dd">' + esc(tr("page.problems.system_did", {did: i.did.join(", ")})) + ".</div>" +
          (i.saved ? '<div class="dd">' + esc(tr("page.problems.saved")) + esc(i.saved) + ".</div>" : "") +
          '<div class="dd outcome">' + esc(tr("page.problems.outcome")) + esc(i.outcome) +
          (i.risk_of_loss ? esc(tr("page.problems.risk")) : ".") + "</div>" +
          (i.human_needed ? '<div class="dd"><b>' + esc(i.action) + "</b></div>" : "") +
          "</div></li>";
      }).join("") + "</ul>";
      if (Number(r.more) > 0) {
        html += "<p class='small muted'>" +
          esc(tr("page.problems.shown_newest", {shown: r.shown, total: r.total})) + "</p>";
      }
      var repeated = Object.keys(r.repeated || {});
      if (repeated.length) {
        html += "<p class='small muted'>" + esc(tr("page.problems.repeated")) + esc(repeated.map(function (t) {
          return t + " (" + tr("page.problems.times", {n: r.repeated[t]}) + ")";
        }).join(", ")) + ".</p>";
      }
    }
    html += techBlock(r);
    paint($("problemBody"), html);
  }

  function renderBuild(g) {
    if (!g) return;
    var steps = list(g.steps);
    paint($("buildBody"), '<p class="story-text">' + esc(g.story) + "</p>" +
      '<ol class="steps big">' + steps.map(function (s) {
        return '<li class="' + (s.done ? "on" : "") + '">' + icon(s.done ? "check" : "circle") + "<span><b>" + esc(s.title) +
          "</b><small>" + esc(s.text) + "</small></span></li>";
      }).join("") + "</ol>" +
      (g.conflict ? '<div class="remarks"><b>' + esc(tr("page.build.trouble")) + '</b>' + esc(g.conflict.title) +
       ". " + esc(g.conflict.detail) + "</div>" : "") +
      techBlock(g));
  }

  /* ---- comparing teams that ran one set of tasks (spec 19). The card
     exists only for a team that declared its benchmark; a sentence about
     speed or money comes from the engine, never made up here. ---- */
  function renderBenchmark(b) {
    var card = $("benchCard");
    if (!b) { card.classList.add("hidden"); return; }
    card.classList.remove("hidden");
    // A block per team: every measure is visible at any width, where a
    // table of eight columns would hide its last three behind an edge.
    var rows = list(b.rows);
    var measured = function (v) { return v == null ? tr("page.bench.no_data") : String(v); };
    var blocks = rows.length ? '<div class="records">' + rows.map(function (r) {
      var people = r.executors == null ? tr("page.bench.people_unknown")
        : tr("page.bench.people", {n: r.executors});
      return '<div class="record ' + (r.finished ? "finished" : "unfinished") + '">' +
        '<div class="tt">' + esc(r.team) + ' <span class="muted">· ' + esc(people) + "</span> " +
        '<span class="state ' + (r.finished ? "done" : "idle") + '">' +
        esc(r.finished ? tr("page.bench.finished") : tr("page.bench.unfinished")) + "</span></div>" +
        "<dl><dt>" + esc(tr("page.bench.time")) + "</dt><dd>" +
        esc(r.finished ? fmtDur(Number(r.duration_s) || 0) : tr("page.bench.unfinished")) + "</dd>" +
        "<dt>" + esc(tr("page.bench.spend")) + "</dt><dd>" +
        esc(r.cost_complete ? moneyText(r.spent_usd) : tr("page.bench.spend_undefined")) + "</dd>" +
        "<dt>" + esc(tr("page.bench.first_time")) + "</dt><dd>" +
        esc(r.judged ? tr("page.bench.of", {n: r.first_time, m: r.judged}) : tr("page.bench.no_checks")) + "</dd>" +
        "<dt>" + esc(tr("page.bench.per_result")) + "</dt><dd>" +
        esc(r.usd_per_result == null ? tr("page.bench.undefined") : moneyText(r.usd_per_result)) + "</dd>" +
        "<dt>" + esc(tr("page.bench.checks")) + "</dt><dd>" + esc(measured(r.attempts)) + "</dd>" +
        "<dt>" + esc(tr("page.bench.problems")) + "</dt><dd>" + esc(measured(r.problems)) + "</dd>" +
        "<dt>" + esc(tr("page.bench.conflicts")) + "</dt><dd>" + esc(measured(r.conflicts)) + "</dd></dl></div>";
    }).join("") + "</div>" : "";
    paint($("benchBody"), (b.statement ? '<p class="story-text"><b>' + esc(b.statement) + "</b></p>" :
      '<p class="story-text">' + esc(b.note || "") + "</p>") + blocks + techBlock(b));
  }

  /* ---- the detail sheet: a specialist or a task (spec 5.1, 8) ---- */
  var CHECK_NAMES = ["started", "submitted", "accepted"];   // keys of the checkpoints' words
  function eventList(events) {
    return events.length ? '<ol class="history">' + events.map(function (e) {
      return "<li><time>" + fmtClock(e.ts) + "</time><div><div class='tt'>" + esc(e.title) + "</div>" +
        (e.detail ? '<div class="dd">' + esc(e.detail) + "</div>" : "") + techBlock(e.tech) + "</div></li>";
    }).join("") + "</ol>" : '<div class="empty">' + esc(tr("page.sheet.no_events")) + '</div>';
  }
  function renderSheet() {
    if (!sheetTarget || !lastSnap) return;
    var body = $("sheetBody"), title = "", html = "";
    if (sheetTarget.kind === "specialist") {
      var a = list(lastSnap.agents)[sheetTarget.key];
      if (!a) return;
      title = a.name;
      var mine = list(a.tasks);
      var history = list(lastSnap.events).filter(function (e) {
        return e.by === sheetTarget.key || (e.by == null && e.specialist === a.name);
      }).reverse();
      html = '<p class="does">' + esc(a.does) + "</p>" +
        '<div class="row"><span class="state ' + agentTone(a) + '">' + icon(a.icon) + esc(a.state) + "</span>" +
        "<span>" + esc(a.state_hint) + "</span></div>" +
        "<h3>" + esc(tr("page.sheet.current_work")) + "</h3><p>" + esc(a.doing) + "</p>" +
        (a.checks != null ? "<h3>" + esc(tr("page.sheet.checks")) + "</h3><p>" +
          esc(tr("page.sheet.checks_done", {n: Number(a.checks) || 0}) +
              (Number(a.completed) > 0 ? tr("page.sheet.accepted", {n: Number(a.completed) || 0}) : "")) +
          "</p><p class='muted'>" + esc(tr("page.sheet.checker_note")) + "</p>" : "") +
        (mine.length ? "<h3>" + esc(tr("page.sheet.tasks")) + "</h3><ul class='tasks'>" + mine.map(function (t) {
          return "<li><span>" + esc(t.title) +
            (t.role && t.role !== a.name ? ' <span class="muted small">' + esc(tr("page.sheet.as_role")) + esc(t.role) + "</span>" : "") +
            '</span><span class="state ' + esc(t.kind) + '">' + esc(t.state) + "</span></li>";
        }).join("") + "</ul>" : "") +
        "<h3>" + esc(tr("page.sheet.history")) + "</h3>" + eventList(history) + techBlock(a.tech);
    } else {
      var t = list(lastSnap.tasks).filter(function (x) { return x.id === sheetTarget.key; })[0];
      if (!t) return;
      title = t.title;
      var owner = list(lastSnap.agents).filter(function (a) {
        return list(a.tasks).some(function (x) { return x.id === t.id; });
      })[0];
      html = "<h3>" + esc(tr("page.task.to_do")) + "</h3>" +
        (t.description ? "<p>" + esc(t.description) + "</p>" : "") +
        '<div class="row"><span class="state ' + esc(t.kind) + '">' + icon(t.icon) + esc(t.state) + "</span>" +
        "<span>" + esc(t.state_hint) + "</span></div>" +
        "<p>" + esc(tr("page.task.next")) + esc(t.next_step) + "</p>" +
        (list(t.expected).length ? "<p>" + esc(tr("page.task.expected")) + esc(t.expected.join(", ")) + "</p>" : "") +
        (list(t.criteria).length ? "<h4>" + esc(tr("page.task.how_checked")) + "</h4><ul class='plain'>" + list(t.criteria).map(function (c) {
          return "<li>" + esc(c.text) + ' <span class="muted">(' + esc(c.how) + ")</span></li>";
        }).join("") + "</ul>" : "") +
        "<h3>" + esc(tr("page.task.who")) + "</h3><p>" + esc(t.role) +
        (owner ? ", " + esc(owner.state) : "") +
        (t.worked_s == null ? "" : esc(tr(t.active ? "page.task.in_work" : "page.task.lasted")) +
         esc(fmtDur(Number(t.worked_s) || 0))) + "</p>" +
        "<h3>" + esc(tr("page.task.done_so_far")) + "</h3>" + track(checkpoints(t), true) +
        '<ol class="steps">' + CHECK_NAMES.map(function (key, i) {
          return '<li class="' + (checkpoints(t)[i] ? "on" : "") + '">' + esc(tr("page.checkpoint." + key)) + "</li>";
        }).join("") + "</ol>" +
        (list(t.changed_files).length ? "<p>" + esc(tr("page.task.changed_files")) +
          esc(list(t.changed_files).join(", ")) +
          (list(t.violations).length ? " <span class='bad-text'>" + esc(tr("page.task.outside_zone")) +
            esc(list(t.violations).join(", ")) + ")</span>" : "") + "</p>" : "") +
        (t.last_event && t.last_event.title ? "<p>" + esc(tr("page.task.last_update")) + esc(t.last_event.title) + "</p>" : "") +
        "<h3>" + esc(tr("page.task.check_title")) + "</h3>" +
        (list(t.checks).length ? "<ol class='checks'>" + list(t.checks).map(function (c) {
          var verdict = c.passed ? (c.manual ? "page.task.verdict_manual" : "page.task.verdict_passed")
            : "page.task.verdict_failed";
          return "<li>" + icon(c.passed ? "check" : "alert") + "<div><div class='tt'>" + esc(tr(verdict)) + "</div>" +
            (c.feedback ? '<div class="dd">' + esc(c.feedback) + "</div>" : "") + "</div></li>";
        }).join("") + "</ol>" : '<p class="muted">' + esc(tr("page.task.not_handed")) + "</p>") +
        "<h3>" + esc(tr("page.task.result_title")) + "</h3>" + resultBlock(t) +
        "<h3>" + esc(tr("page.task.history")) + "</h3><div id=\"taskHistory\">" +
        eventList(list(sheetTarget.history || [])) + "</div>" + techBlock(t.tech);
    }
    $("sheetTitle").textContent = title;
    body.innerHTML = html;
    applyPrefs();
    if (sheetTarget.openFile && sheetTarget.kind === "task") showResult(sheetTarget.key, sheetTarget.openFile);
  }
  /* The files a task produced, and one of them opened (spec 8.5). The
     text comes from the board's own address and is shown as text. */
  var resultCache = {};
  function resultBlock(t) {
    var files = list(t.result && t.result.files);
    if (!files.length) return "<p class='muted'>" + esc(
      t.result && t.result.handed_over ? tr("page.result.empty") : tr("page.result.none")) + "</p>";
    var times = Number(t.result.handed_over_count) || 0;
    return "<p>" + esc(t.result.ready ? tr("page.result.accepted") : tr("page.result.intermediate")) +
      (times > 1 ? esc(tr("page.result.times", {n: times})) : "") + esc(tr("page.result.files")) + "</p>" +
      '<ul class="files">' + files.map(function (f) {
        var open = sheetTarget && sheetTarget.openFile === f;
        return '<li><button type="button" class="file-btn' + (open ? " on" : "") + '" data-result-file="' + esc(f) +
          '" aria-pressed="' + String(!!open) + '">' + esc(f) + "</button></li>";
      }).join("") + "</ul>" + '<div class="result" id="resultView"></div>';
  }
  function resultUrl(id, file) {
    return "/api/results/" + encodeURIComponent(id) + "/" + file.split("/").map(encodeURIComponent).join("/") + API;
  }
  function showResult(id, file) {
    var box = $("resultView");
    if (!box) return;
    var key = id + "/" + file;
    if (resultCache[key]) { box.innerHTML = resultCache[key]; return; }
    box.innerHTML = '<p class="muted">' + esc(tr("page.result.opening")) + "</p>";
    fetch(resultUrl(id, file), { credentials: "same-origin", cache: "no-store" })
      .then(function (r) {
        if (!r.ok) throw new Error("HTTP " + r.status);
        return r.text();
      })
      .then(function (text) {
        var picture = /\.(png|jpe?g|gif|webp|ico|bmp)$/i.test(file);
        resultCache[key] = picture
          ? '<img class="result-img" src="' + esc(resultUrl(id, file)) + '" alt="' + esc(file) + '">'
          : '<pre class="result-text">' + esc(text) + "</pre>";
        if (sheetTarget && sheetTarget.kind === "task" && sheetTarget.key === id && sheetTarget.openFile === file) {
          box.innerHTML = resultCache[key];
        }
      })
      .catch(function () { box.innerHTML = "<p class='muted'>" + esc(tr("page.result.failed")) + "</p>"; });
  }
  $("sheetBody").addEventListener("click", function (event) {
    var button = event.target.closest ? event.target.closest("[data-result-file]") : null;
    if (!button || !sheetTarget) return;
    var file = button.getAttribute("data-result-file");
    sheetTarget.openFile = sheetTarget.openFile === file ? null : file;
    renderSheet();
    if (sheetTarget.openFile) showResult(sheetTarget.key, sheetTarget.openFile);
  });

  function openSheet(kind, key) {
    sheetTarget = { kind: kind, key: key };
    renderSheet();
    if (!sheet.open) sheet.showModal();
  }
  function closeSheet() {
    sheetTarget = null;
    if (sheet.open) sheet.close();
  }
  $("sheetClose").addEventListener("click", closeSheet);
  sheet.addEventListener("close", function () { sheetTarget = null; });
  sheet.addEventListener("click", function (event) { if (event.target === sheet) closeSheet(); });

  /* Clicks and the keyboard open the same sheets. */
  function opener(container, attribute, open) {
    function find(event) {
      var node = event.target;
      return node && node.closest ? node.closest("[" + attribute + "]") : null;
    }
    container.addEventListener("click", function (event) {
      var target = find(event);
      if (target) open(target.getAttribute(attribute));
    });
    container.addEventListener("keydown", function (event) {
      if (event.key !== "Enter" && event.key !== " ") return;
      var target = find(event);
      if (target) { event.preventDefault(); open(target.getAttribute(attribute)); }
    });
  }
  opener($("teamList"), "data-specialist", function (index) { openSheet("specialist", Number(index)); });
  opener($("planList"), "data-task", openStage);

  function loadHistory(id) {
    fetch("/api/tasks/" + encodeURIComponent(id) + API + "&level=" + encodeURIComponent(store.mode),
      { credentials: "same-origin", cache: "no-store" })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (!sheetTarget || sheetTarget.kind !== "task" || sheetTarget.key !== id) return;  // the reader moved on
        sheetTarget.history = data.events;
        renderSheet();
      })
      .catch(function () { /* the sheet keeps what the snapshot already told */ });
  }
  /* A stage is opened the same way from the plan, the graph, the timeline
     and the feed: its sheet, with the history the snapshot does not carry. */
  function openStage(id) { openSheet("task", id); loadHistory(id); }

  /* The bento area has two columns and cards of very different heights (an
     empty attention card is one line, two blocked tasks are a page). A
     fixed placement leaves a hole under the shorter column, so the cards
     are split into the two most even groups, measured after every render,
     and each column keeps the reading priority. */
  var CARD_ORDER = ["actCard", "attCard", "nowCard", "teamCard", "planCard", "timeCard", "feedCard",
                    "qualityCard", "moneyCard", "problemCard", "buildCard", "benchCard"];
  function atBottom(feed) {
    return feed.scrollHeight - feed.scrollTop - feed.clientHeight < 48;
  }
  function layoutColumns(stick) {
    var a = $("colA"), b = $("colB"), feed = $("feed");
    if (stick === undefined) stick = atBottom(feed);  // a resize: keep where the reader is
    // A card the data does not fill (no benchmark declared) stays out.
    var cards = CARD_ORDER.filter(function (id) { return !$(id).classList.contains("hidden"); });
    if (window.matchMedia("(max-width: 900px)").matches) {
      cards.forEach(function (id) { a.appendChild($(id)); });
    } else {
      var height = {};
      cards.forEach(function (id) { height[id] = $(id).offsetHeight; });
      var bestMask = 0, bestDiff = Infinity;
      for (var mask = 0; mask < (1 << cards.length); mask++) {  // a set bit = column B
        var ha = 0, hb = 0;
        cards.forEach(function (id, j) { if ((mask >> j) & 1) hb += height[id]; else ha += height[id]; });
        if (Math.abs(ha - hb) < bestDiff) { bestDiff = Math.abs(ha - hb); bestMask = mask; }
      }
      cards.forEach(function (id, j) { ((bestMask >> j) & 1 ? b : a).appendChild($(id)); });
    }
    // A card moved to another column starts scrolled to its top. The
    // feed goes back to its newest line, unless the reader has scrolled
    // up to read the history.
    if (stick) feed.scrollTop = feed.scrollHeight;
  }

  function render(snap, knownSeq) {
    renderHeader(snap);
    setUpdated(snap.now);
    renderProgress(snap.progress);
    renderNow(snap.tasks, snap.cost);
    renderTeam(snap.agents);
    renderPlan(snap.tasks);
    renderGraph(snap.tasks);
    renderTimeline(snap.timeline);
    renderActions(snap);
    renderAttention(snap.attention, !!(snap.run && snap.run.stopped));
    renderQuality(snap.quality);
    renderMoney(snap.budget, snap.cost);
    renderProblems(snap.recovery);
    renderBuild(snap.integration);
    renderBenchmark(snap.benchmark);
    var stick = renderFeed(snap.events, knownSeq);
    applyPrefs();
    layoutColumns(stick);
    renderSheet();   // an open sheet follows the data, it is not closed by a refresh
  }

  /* ---- what the owner can do (spec 17). The engine offers, the page
     asks for a confirmation where there are consequences, and the server
     does it through the engine: the lead token is in the memory of the
     server and never in this page. ---- */
  /* What an answer of the engine is called, by the key of the action and
     by the kind of a refusal (page.action.said.*, page.action.not_done.*). */
  var SAID = ["pause", "resume", "retry", "cancel", "request_check", "abort", "apply"];
  var NOT_DONE = ["state", "budget", "forbidden", "not_found", "origin", "usage"];
  var acting = false;
  function sayAction(text, bad) {
    var box = $("actResult");
    box.textContent = text;
    box.className = "action-result" + (bad ? " bad" : "");
  }
  function renderActions(snap) {
    var card = $("actCard");
    // Only a board started with the lead's authority can act.
    if (snap.control === false) store.control = false;
    if (snap.control === true) store.control = true;
    // The report needs no authority: the card is there on a read-only
    // board too, with nothing else in it.
    card.classList.remove("hidden");
    $("reportLink").setAttribute("href", "/api/report" + API);
    if (!store.control) { paint($("actList"), ""); return; }
    var actions = list(snap.actions);
    if (!actions.length) {
      paint($("actList"), '<p class="muted">' + esc(tr("page.actions.nothing")) + "</p>");
      return;
    }
    paint($("actList"), actions.map(function (a) {
      return '<button type="button" class="action' + (a.confirm ? " danger" : "") + '" data-action="' +
        esc(a.key) + '" data-task="' + esc(a.task || "") + '" data-confirm="' + esc(a.confirm || "") +
        '" data-ask="' + esc(a.ask || "") + '">' + esc(a.label) + "</button>";
    }).join(""));
  }
  function doAction(button) {
    if (acting) return;
    var action = button.getAttribute("data-action");
    var body = {action: action, confirm: true};
    // An action with consequences is done only after the owner agrees to it.
    var asked = button.getAttribute("data-confirm");
    if (asked && !window.confirm(asked)) return;
    var question = button.getAttribute("data-ask");
    if (question) {
      var given = window.prompt(question, "");
      if (given == null || given.trim() === "") return;
      var usd = Number(String(given).replace(/\s|\$/g, "").replace(",", "."));
      if (!(usd > 0)) { sayAction(tr("page.action.need_number"), true); return; }
      body.usd = usd;
    }
    var task = button.getAttribute("data-task");
    if (task) body.task = task;
    acting = true;
    button.disabled = true;
    sayAction(tr("page.action.doing"), false);
    fetch("/api/actions" + API, { method: "POST", credentials: "same-origin",
      headers: {"Content-Type": "application/json"}, body: JSON.stringify(body) })
      .then(answer, function () { throw {kind: "connection"}; })
      .then(function (result) {
        var said = SAID.indexOf(action) >= 0 ? tr("page.action.said." + action) : tr("page.action.said.default");
        if (action === "integrate") {
          said = result.ok === false ? tr("page.action.integrate_failed")
            : result.applied === true ? tr("page.action.integrate_applied")
            : tr("page.action.integrated");
        }
        if (action === "budget") said = tr("page.action.budget_changed", {amount: moneyText(result.budget_usd)});
        if (store.mode === "advanced" && result.error) said += " (" + result.error + ")";
        sayAction(said, false);
      }, function (err) {
        var kind = err && err.kind;
        var text = NOT_DONE.indexOf(kind) >= 0 ? tr("page.action.not_done." + kind) : tr("page.action.connection");
        if (store.mode === "advanced" && err && err.message) text += " (" + err.message + ")";
        sayAction(text, true);
      })
      .then(function () {
        acting = false;
        button.disabled = false;
        takeSnapshot(true);        // the state may have moved: show it as it is now
      });
  }
  $("actList").addEventListener("click", function (event) {
    var node = event.target;
    var button = node && node.closest ? node.closest("[data-action]") : null;
    if (button) doAction(button);
  });

  /* ---- polling: refresh data, keep user context (spec 16.4) ----
     Every few seconds the page asks a light "has anything changed?". The
     whole snapshot, with the whole feed, is taken only when something did
     (or once in a while, so the clocks stay true). */
  function show(snap, force) {
    var known = lastSnap ? lastSnap.last_seq : null;
    lastGood = Date.now(); snapshotAt = Date.now(); lastSnap = snap;
    setConn("", "");
    /* A quiet team has nothing new in the journal, but the two levels
       show different things: the level the reader picked redraws too. */
    if (!force && known !== null && snap.last_seq === known && snap.level === shownLevel) {
      timers();
      setUpdated(snap.now);
      return;
    }
    try {
      render(snap, known);
      shownLevel = snap.level;
    } catch (error) {
      /* A fault of the page, not of the server: said so, and whatever
         was on screen stays there. */
      if (window.console) console.error("dashboard: could not render the snapshot", error);
      setConn("lost", tr("page.conn.render_failed"));
    }
  }

  function requestFailed(err) {
    clearTimeout(requestTimer);
    if (err && err.status) {
      /* The request itself is wrong (unknown team, bad value). The
         engine text goes to the console; the reader gets the next step. */
      if (window.console) console.error("dashboard:", err.message);
      lastGood = null;
      setConn("lost", tr("page.conn.request_failed"));
      return;
    }
    /* Keep the last known state on screen. Never pretend work is live. */
    if (lastGood && Date.now() - lastGood < 15000) setConn("stale", tr("page.conn.stale"));
    else setConn("lost", tr("page.conn.lost", {time: fmtClock(new Date(lastGood || Date.now()).toISOString())}));
  }

  function answer(r) {
    return r.json().catch(function () { return {}; }).then(function (body) {
      if (!r.ok) {
        var err = new Error(body.error || ("HTTP " + r.status));
        err.status = r.status;
        err.kind = body.kind;        // why the server refused, for the owner's words
        throw err;
      }
      return body;
    });
  }

  function request(url) {
    var controller = new AbortController();
    clearTimeout(requestTimer);
    requestTimer = setTimeout(function () { controller.abort(); }, 8000);
    setRefreshing(true);
    return fetch(url, { signal: controller.signal, credentials: "same-origin", cache: "no-store" })
      .then(function (r) { clearTimeout(requestTimer); return answer(r); })
      .then(function (body) { setRefreshing(false); return body; },
            function (err) { setRefreshing(false); throw err; });
  }

  function takeSnapshot(force) {
    return request("/api/snapshot" + API + "&level=" + encodeURIComponent(store.mode))
      .then(function (snap) { show(snap, force); }, requestFailed);
  }

  function load() {
    if (!lastSnap) return takeSnapshot();   // nothing on screen yet
    request("/api/status" + API)
      .then(function (status) {
        lastGood = Date.now();
        setConn("", "");
        // The right to act can change only with a restart of the board,
        // and then the picture has to follow at once.
        var controlChanged = typeof status.control === "boolean" && status.control !== store.control;
        if (controlChanged) store.control = status.control;
        var changed = status.last_seq !== lastSnap.last_seq;
        if (changed || controlChanged || Date.now() - snapshotAt > RESYNC_MS) return takeSnapshot(controlChanged);
        setUpdated(status.now);
        timers();
      }, requestFailed);
  }
  applyPrefs();
  applyLanguage();
  if (!TEAM) {
    setConn("lost", tr("page.conn.no_team"));
    return;
  }
  load();
  setInterval(load, POLL_MS);
  setInterval(timers, 1000);
  document.addEventListener("visibilitychange", function () { if (!document.hidden) load(); });
  window.addEventListener("resize", function () { layoutColumns(); });
})();
