/* CanonBench results page. Vanilla JavaScript, no build step, no external requests.
   Reads data/leaderboard.json, data/index.json and data/examples.json, then one data/books/... file per book.
   Everything that comes from the data (model names, book text, judge reasons) is inserted as text, never as HTML. */
(function () {
  "use strict";

  // Data files sit next to the page. document.baseURI follows the <base> the page adds for itself when it is served
  // without a trailing slash (a proxy that serves it at /canonbench), so this works under any path.
  var DATA = new URL("data/", document.baseURI).href;
  var HASH_FIX = !!document.querySelector("base[href]");
  var MODES = ["longctx", "ledger"];
  var MODE_LABEL = { longctx: "Whole book in context", ledger: "Fact ledger" };
  var MODE_SHORT = { longctx: "In context", ledger: "Ledger" };
  var MODE_KEY = { longctx: "k1", ledger: "k2" };
  var SVGNS = "http://www.w3.org/2000/svg";

  var S = {
    lb: null, idx: null, ex: null,
    lbMode: "longctx", sort: { key: "rank", dir: 1 },
    cache: new Map(),
    bookIndex: new Map()
  };
  var R = { slug: null, mode: "longctx", brief: null, ch: 1, both: false, book: null, entry: null, ref: null, factsOpen: null, seq: 0 };

  // ------------------------------------------------------------------ helpers

  function $(sel, root) { return (root || document).querySelector(sel); }

  function add(el, kids) {
    for (var i = 0; i < kids.length; i++) {
      var k = kids[i];
      if (k == null || k === false) continue;
      if (Array.isArray(k)) { add(el, k); continue; }
      el.appendChild(typeof k === "string" || typeof k === "number" ? document.createTextNode(String(k)) : k);
    }
    return el;
  }

  function setAttrs(el, attrs) {
    if (!attrs) return el;
    Object.keys(attrs).forEach(function (k) {
      var v = attrs[k];
      if (v == null || v === false) return;
      if (k === "class") el.setAttribute("class", v);
      else if (k === "text") el.textContent = v;
      else if (k.slice(0, 2) === "on" && typeof v === "function") el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v === true ? "" : String(v));
    });
    return el;
  }

  function h(tag, attrs) {
    var el = setAttrs(document.createElement(tag), attrs);
    return add(el, Array.prototype.slice.call(arguments, 2));
  }

  function sv(tag, attrs) {
    var el = setAttrs(document.createElementNS(SVGNS, tag), attrs);
    return add(el, Array.prototype.slice.call(arguments, 2));
  }

  function isNum(v) { return typeof v === "number" && isFinite(v); }
  var NF = new Intl.NumberFormat("en-US");
  function fInt(v) { return isNum(v) ? NF.format(Math.round(v)) : "n/a"; }
  function f1(v) { return isNum(v) ? v.toFixed(1) : "n/a"; }
  function fPct(v) { return isNum(v) ? Math.round(v * 100) + "%" : "n/a"; }
  function fMoney(v) {
    if (!isNum(v)) return "n/a";
    if (v >= 10) return "$" + v.toFixed(0);
    if (v >= 0.1) return "$" + v.toFixed(2);
    return "$" + Number(v.toPrecision(2));
  }
  function fDate(s) {
    if (!s) return "";
    var d = new Date(s.length <= 10 ? s + "T12:00:00Z" : s);
    if (isNaN(d)) return s;
    return new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }).format(d);
  }
  function plural(n, one, many) { return fInt(n) + " " + (n === 1 ? one : (many || one + "s")); }
  function cap(s) { return s ? s.charAt(0).toUpperCase() + s.slice(1) : s; }
  function quoted(s) { return "“" + String(s || "").trim().replace(/^["“”']+|["“”']+$/g, "") + "”"; }
  function andList(xs) { return xs.length < 2 ? xs.join("") : xs.slice(0, -1).join(", ") + " and " + xs[xs.length - 1]; }
  function narrowScreen() { return window.matchMedia("(max-width: 700px)").matches || window.matchMedia("(hover: none)").matches; }

  function fetchJSON(url, opts) {
    return fetch(url, opts).then(function (r) {
      if (!r.ok) throw new Error(r.status + " " + url);
      return r.json();
    });
  }

  function niceScale(maxV, n) {
    if (!(maxV > 0)) maxV = 1;
    var raw = maxV / n, p = Math.pow(10, Math.floor(Math.log10(raw)));
    var step = [1, 2, 2.5, 5, 10].map(function (m) { return m * p; }).filter(function (s) { return s >= raw - 1e-12; })[0];
    var top = Math.ceil(maxV / step - 1e-9) * step;
    var ticks = [];
    for (var v = 0; v <= top + step / 2; v += step) ticks.push(Number(v.toFixed(10)));
    var dec = 0;
    while (dec < 4 && Math.abs(Math.round(step * Math.pow(10, dec)) - step * Math.pow(10, dec)) > 1e-6) dec++;
    return { max: top, ticks: ticks, fmt: function (t) { return t.toFixed(dec); } };
  }

  // ------------------------------------------------------------------ tooltip (charts)

  var tip = null;
  function showTip(kids, cx, cy) {
    tip.replaceChildren();
    add(tip, kids);
    tip.hidden = false;
    var tw = tip.offsetWidth, th = tip.offsetHeight;
    var vw = document.documentElement.clientWidth, vh = window.innerHeight;
    var x = cx + 14, y = cy + 14;
    if (x + tw > vw - 8) x = cx - tw - 14;
    if (x < 8) x = 8;
    if (y + th > vh - 8) y = cy - th - 14;
    if (y < 8) y = 8;
    tip.style.left = x + "px";
    tip.style.top = y + "px";
  }
  function hideTip() { if (tip) tip.hidden = true; }
  function tipRow(mode, value, label) {
    return h("div", { class: "t-row" }, h("span", { class: "lkey " + MODE_KEY[mode] }), h("b", null, value), h("span", null, label));
  }
  function centerOf(el) { var r = el.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }

  // ------------------------------------------------------------------ data lookups

  function cellsFor(mode) { return S.lb.cells.filter(function (c) { return c.mode === mode && isNum(c.rate); }); }
  function cellOf(model, mode) {
    for (var i = 0; i < S.lb.cells.length; i++) { var c = S.lb.cells[i]; if (c.model === model && c.mode === mode && isNum(c.rate)) return c; }
    return null;
  }
  function progressOf(model, mode) {
    for (var i = 0; i < S.lb.progress.length; i++) { var p = S.lb.progress[i]; if (p.model === model && p.mode === mode) return p; }
    return null;
  }
  function modelInfo(name) {
    for (var i = 0; i < S.lb.models.length; i++) if (S.lb.models[i].name === name) return S.lb.models[i];
    return {};
  }
  function judges() { return (S.lb && S.lb.run && S.lb.run.judges) || (S.idx && S.idx.judges) || []; }

  // ------------------------------------------------------------------ hero

  function renderHero() {
    var lb = S.lb, c = lb.counts, hd = lb.headline;
    var nModels = c.models, nBriefs = c.briefs;
    $("#lede").textContent = "CanonBench gives " + fInt(nModels) + " models the same " + (nBriefs === 6 ? "six" : fInt(nBriefs)) +
      " book briefs, each with facts that must hold in every chapter. Every model writes every book twice: once with the whole book in its context, once with a simple fact ledger. Two judges from different labs read every chapter and quote each contradiction they find.";

    function bestTile(mode) {
      var b = hd[mode];
      var kicker = h("div", { class: "tile-kicker" }, h("span", { class: "key " + MODE_KEY[mode], "aria-hidden": "true" }), MODE_LABEL[mode]);
      if (!b) {
        return h("div", { class: "tile" }, kicker,
          h("p", { class: "tile-value na" }, "n/a"),
          h("p", { class: "tile-label" }, "words between contradictions for the best model"),
          h("p", { class: "tile-who muted" }, "Fills in when both judges finish the first book written this way."));
      }
      var zero = !isNum(b.mwbc);
      var books = b.books < nBriefs ? " (" + b.books + " of " + nBriefs + " books so far)" : "";
      return h("div", { class: "tile" }, kicker,
        h("p", { class: "tile-value" }, zero ? fInt(b.words) : fInt(b.mwbc)),
        h("p", { class: "tile-label" }, zero ? "words without a single contradiction, the best model" : "words between contradictions for the best model"),
        h("p", { class: "tile-who" }, h("strong", null, b.model), h("span", { class: "muted" }, books)));
    }

    var imp = hd.improved || { n: 0, of: 0 };
    var t3 = imp.of
      ? h("div", { class: "tile" },
          h("div", { class: "tile-kicker" }, h("span", { class: "key k2", "aria-hidden": "true" }), "Fact ledger against whole book"),
          h("p", { class: "tile-value" }, Math.round(100 * imp.n / imp.of) + "%"),
          h("p", { class: "tile-label" }, "of models made fewer contradictions with the fact ledger"),
          h("p", { class: "tile-who" }, h("span", null, imp.n + " of " + plural(imp.of, "model") + " scored both ways")))
      : h("div", { class: "tile" },
          h("div", { class: "tile-kicker" }, h("span", { class: "key k2", "aria-hidden": "true" }), "Fact ledger against whole book"),
          h("p", { class: "tile-value na" }, "n/a"),
          h("p", { class: "tile-label" }, "of models made fewer contradictions with the fact ledger"),
          h("p", { class: "tile-who muted" }, "Fills in when a model has books fully judged in both modes."));
    // The typical model (median of the whole-book-in-context column), in pages of about 250 words: the most
    // relatable number, and the one the essay and the launch posts lead with.
    var rates = (lb.cells || []).filter(function (x) { return x.mode === "longctx" && isNum(x.rate) && x.rate > 0; })
      .map(function (x) { return x.rate; }).sort(function (a, b) { return a - b; });
    var t0 = rates.length >= 3
      ? h("div", { class: "tile" },
          h("div", { class: "tile-kicker" }, h("span", { class: "key " + MODE_KEY.longctx, "aria-hidden": "true" }), "The typical model"),
          h("p", { class: "tile-value" }, Math.round(10000 / rates[Math.floor(rates.length / 2)] / 250) + " pages"),
          h("p", { class: "tile-label" }, "how often it contradicts its own book (about " +
            fInt(Math.round(10000 / rates[Math.floor(rates.length / 2)] / 100) * 100) + " words, at 250 words a page)"),
          h("p", { class: "tile-who muted" }, "Median of " + rates.length + " models, whole book in context"))
      : null;
    $("#tiles").replaceChildren.apply($("#tiles"), t0 ? [t0, bestTile("longctx"), t3] : [bestTile("ledger"), bestTile("longctx"), t3]);

    var run = lb.run || {};
    var js = judges();
    var done = c.books_complete >= c.books_planned && c.books_planned > 0;
    var left = h("div", null,
      h("p", null, "Run of " + fDate(run.date) + (run.provider ? " on " + run.provider.replace(/ Converse API$/, "") : "") + ". Judges: " + andList(js) + "."),
      done
        ? h("p", null, plural(c.books_complete, "book") + ", " + fInt(c.words_written) + " words, every chapter read by both judges.")
        : h("p", null, "The run is still going. Scores use only books both judges have finished, and fill in as the run goes on."));
    function meter(label, n, of) {
      var pct = of ? Math.min(100, 100 * n / of) : 0;
      return h("div", { class: "meter-row" }, h("span", null, label),
        h("div", { class: "meter", role: "img", "aria-label": label + ": " + n + " of " + of + " books" }, h("span", { style: "width:" + pct.toFixed(1) + "%" })),
        h("span", { class: "num" }, fInt(n) + " / " + fInt(of)));
    }
    $("#runline").replaceChildren(left, h("div", { class: "meters" },
      meter("Books written", c.books_written, c.books_planned),
      meter("Fully judged", c.books_complete, c.books_planned)));
  }

  // ------------------------------------------------------------------ leaderboard

  var COLS = [
    { key: "rank", label: "#", cls: "rank", dir: 1, get: function (r) { return r.rank; } },
    { key: "model", label: "Model", cls: "model", dir: 1, text: true, get: function (r) { return r.m.name.toLowerCase(); } },
    { key: "mwbc", label: "Words between contradictions", cls: "c-wide", dir: -1, get: function (r) { return r.c ? (isNum(r.c.mwbc) ? r.c.mwbc : Infinity) : null; } },
    { key: "rate", label: "Contradictions per 10k words", cls: "c-wide", dir: 1, get: function (r) { return r.c ? r.c.rate : null; } },
    { key: "planted", label: "Brief facts broken per 10k", dir: 1, get: function (r) { return r.c ? r.c.planted_rate : null; } },
    { key: "self", label: "Self-contradictions per 10k", dir: 1, get: function (r) { return r.c ? r.c.self_rate : null; } },
    { key: "beat", label: "Plan beats hit", dir: -1, get: function (r) { return r.c ? r.c.beat : null; } },
    { key: "length", label: "Length vs asked", dir: -1, get: function (r) { return r.c ? r.c.length_ratio : null; } },
    { key: "cost", label: "Cost per book", dir: 1, get: function (r) { return r.c ? r.c.cost_per_book : null; } }
  ];

  function statusText(p) {
    if (!p || !p.books_started) return "not started yet";
    if (p.books_written) return p.books_written + " of " + p.books_planned + " books written, judging";
    return "writing, " + p.chapters_written + " of " + p.chapters_planned + " chapters";
  }

  function renderLeaderboard() {
    var mode = S.lbMode;
    var cells = cellsFor(mode).slice().sort(function (a, b) { return (a.rate - b.rate) || (b.words - a.words); });
    var rank = new Map();
    cells.forEach(function (c, i) { rank.set(c.model, i + 1); });
    var rows = S.lb.models.map(function (m) {
      return { m: m, c: cellOf(m.name, mode), p: progressOf(m.name, mode), rank: rank.get(m.name) || null };
    });
    var col = COLS.filter(function (c) { return c.key === S.sort.key; })[0] || COLS[0];
    var dir = S.sort.dir;
    rows.sort(function (a, b) {
      var x = col.get(a), y = col.get(b);
      if (x == null && y == null) return (a.rank || 999) - (b.rank || 999) || a.m.name.localeCompare(b.m.name);
      if (x == null) return 1;
      if (y == null) return -1;
      if (x === y) return (a.rank || 999) - (b.rank || 999);
      if (col.text) return dir * String(x).localeCompare(String(y));
      return dir * (x < y ? -1 : 1);
    });

    var head = h("tr", null, COLS.map(function (c) {
      var sorted = c.key === S.sort.key;
      var arrow = sv("svg", { class: "arrow", viewBox: "0 0 10 10", "aria-hidden": "true" },
        sv("path", { d: sorted && dir < 0 ? "M5 8 L1.5 3.5 H8.5 Z" : "M5 2 L8.5 6.5 H1.5 Z", fill: "currentColor" }));
      var btn = h("button", { type: "button", class: "sort", "data-key": c.key }, h("span", null, c.label), arrow);
      return h("th", { scope: "col", class: "sortable " + (c.cls || ""), "aria-sort": sorted ? (dir > 0 ? "ascending" : "descending") : null }, btn);
    }));
    $("#lb-head").replaceChildren(head);

    var n = S.lb.counts.briefs;
    var body = rows.map(function (r) {
      var c = r.c, na = function () { return h("span", { class: "na" }, "n/a"); };
      var note = c ? (c.books < n ? c.books + " of " + n + " books" : "") : statusText(r.p);
      var mw = !c ? na() : isNum(c.mwbc) ? h("span", { class: "big" }, fInt(c.mwbc))
        : h("span", { class: "big", title: "No contradiction counted in " + fInt(c.words) + " words" }, "> " + fInt(c.words));
      var ci = c && c.ci && isNum(c.ci[0]) ? h("span", { class: "sub" }, f1(c.ci[0]) + " to " + f1(c.ci[1])) : null;
      var est = r.m.price_estimate ? h("span", { class: "est", title: "Estimated price: " + (r.m.price_source || "not confirmed") }, "est.") : null;
      return h("tr", { class: r.rank === 1 ? "first" : null },
        h("td", { class: "rank" }, r.rank ? String(r.rank) : ""),
        h("td", { class: "model" }, h("span", { class: "mname" }, r.m.name), note ? h("span", { class: "mnote" }, note) : null),
        h("td", null, mw),
        h("td", null, c ? [h("span", null, f1(c.rate)), ci] : na()),
        h("td", null, c ? f1(c.planted_rate) : na()),
        h("td", null, c ? f1(c.self_rate) : na()),
        h("td", null, c ? fPct(c.beat) : na()),
        h("td", null, c ? fPct(c.length_ratio) : na()),
        h("td", null, c ? [fMoney(c.cost_per_book), est] : na()));
    });
    $("#lb-body").replaceChildren.apply($("#lb-body"), body);
    $("#lb-caption").textContent = "Leaderboard, " + MODE_LABEL[mode].toLowerCase() + ", sorted by " + col.label.toLowerCase();
    Array.prototype.forEach.call(document.querySelectorAll("#lb-mode button"), function (b) {
      b.setAttribute("aria-pressed", String(b.dataset.mode === mode));
    });
  }

  function renderJudgesLine() {
    var ag = S.lb.agreement || {}, js = judges();
    var parts = ["The judges are " + andList(js) + "."];
    if (js.length >= 2 && isNum(ag.book_spearman)) {
      parts.push("Across fully judged books, the rank correlation of their contradiction rates is " + ag.book_spearman.toFixed(2) +
        (isNum(ag.cell_spearman) ? ", and across model and mode " + ag.cell_spearman.toFixed(2) : "") + ".");
    }
    var shares = js.filter(function (j) { return ag[j] && ag[j].reported; }).map(function (j) {
      return j + " " + Math.round(100 * ag[j].quote_found / ag[j].reported) + "%";
    });
    if (shares.length) parts.push("Share of reported contradictions whose quote was found in the chapter: " + andList(shares) + ".");
    if (parts.length === 1) parts.push("How far they agree is shown here once enough books are fully judged.");
    $("#judges-line").textContent = parts.join(" ");
  }

  function setupLeaderboard() {
    $("#lb-mode").addEventListener("click", function (e) {
      var b = e.target.closest("button[data-mode]");
      if (!b) return;
      S.lbMode = b.dataset.mode;
      renderLeaderboard();
    });
    $("#lb-head").addEventListener("click", function (e) {
      var b = e.target.closest("button[data-key]");
      if (!b) return;
      var k = b.dataset.key, col = COLS.filter(function (c) { return c.key === k; })[0];
      if (S.sort.key === k) S.sort.dir = -S.sort.dir;
      else S.sort = { key: k, dir: col.dir };
      renderLeaderboard();
      var again = document.querySelector('#lb-head button[data-key="' + k + '"]');
      if (again) again.focus();
    });
  }

  // ------------------------------------------------------------------ charts

  function emptyPlot(plot, msg) {
    plot.replaceChildren(h("div", { class: "empty" }, msg));
  }

  function miniTable(fig, headCells, rows) {
    var wrap = $(".mini-wrap", fig);
    if (!rows.length) { wrap.replaceChildren(h("p", { class: "muted" }, "No numbers yet.")); return; }
    wrap.replaceChildren(h("table", { class: "mini" },
      h("thead", null, h("tr", null, headCells.map(function (c) { return h("th", { scope: "col" }, c); }))),
      h("tbody", null, rows.map(function (r) { return h("tr", null, r.map(function (v, i) { return i ? h("td", null, v) : h("th", { scope: "row" }, v); })); }))));
  }

  function drawDumbbell() {
    var fig = $("#ch-dumbbell"), plot = $(".plot", fig);
    var rows = S.lb.models.map(function (m) { return { m: m, a: cellOf(m.name, "longctx"), b: cellOf(m.name, "ledger") }; })
      .filter(function (r) { return r.a || r.b; });
    rows.sort(function (x, y) {
      var kx = x.b ? x.b.rate : 1e9 + (x.a ? x.a.rate : 0), ky = y.b ? y.b.rate : 1e9 + (y.a ? y.a.rate : 0);
      return kx - ky || ((x.a ? x.a.rate : 0) - (y.a ? y.a.rate : 0));
    });
    miniTable(fig, ["Model", "Whole book in context", "Fact ledger", "Change"], rows.map(function (r) {
      var ch = r.a && r.b && r.a.rate > 0 ? Math.round(100 * (r.b.rate - r.a.rate) / r.a.rate) : null;
      return [r.m.name, r.a ? f1(r.a.rate) : "n/a", r.b ? f1(r.b.rate) : "n/a", ch == null ? "n/a" : (ch > 0 ? "+" : "") + ch + "%"];
    }));
    if (!rows.length) {
      emptyPlot(plot, "No model has a fully judged book yet. A row appears for each model once both judges finish its first book.");
      return;
    }
    var W = Math.max(300, plot.clientWidth), narrow = W < 560;
    var left = narrow ? 118 : 168, right = narrow ? 14 : 28, top = 26, rowH = 34, bottom = 44;
    var innerH = rows.length * rowH, H = top + innerH + bottom;
    var vals = [];
    rows.forEach(function (r) { if (r.a) vals.push(r.a.rate); if (r.b) vals.push(r.b.rate); });
    var sc = niceScale(Math.max.apply(null, vals.concat([0.1])), narrow ? 4 : 5);
    var x = function (v) { return left + (W - left - right) * v / sc.max; };
    var svg = sv("svg", { width: W, height: H, viewBox: "0 0 " + W + " " + H, role: "group", "aria-label": "Dot chart: contradictions per 10,000 words for each model in both writing modes" });
    sc.ticks.forEach(function (t) {
      svg.appendChild(sv("line", { class: "gridline", x1: x(t), x2: x(t), y1: top, y2: top + innerH }));
      svg.appendChild(sv("text", { class: "tick", x: x(t), y: top + innerH + 18, "text-anchor": "middle" }, sc.fmt(t)));
    });
    svg.appendChild(sv("text", { class: "axis-title", x: left + (W - left - right) / 2, y: H - 6, "text-anchor": "middle" }, "Contradictions per 10,000 words"));
    // direct labels above the first row's two dots, in the top margin, when they sit far enough apart
    var r0 = rows[0];
    if (r0.a && r0.b && Math.abs(x(r0.a.rate) - x(r0.b.rate)) > 84) {
      [["longctx", r0.a.rate], ["ledger", r0.b.rate]].forEach(function (p) {
        svg.appendChild(sv("text", { class: "endlabel", x: x(p[1]), y: top - 8, "text-anchor": "middle", "pointer-events": "none" }, MODE_SHORT[p[0]]));
      });
    }
    rows.forEach(function (r, i) {
      var y = top + i * rowH + rowH / 2;
      var desc = r.m.name + ": " + MODE_LABEL.longctx.toLowerCase() + " " + (r.a ? f1(r.a.rate) : "not scored yet") + ", fact ledger " + (r.b ? f1(r.b.rate) : "not scored yet") + " contradictions per 10,000 words";
      var band = sv("rect", { class: "band", x: 0, y: top + i * rowH, width: W, height: rowH, rx: 6, tabindex: 0, role: "img", "aria-label": desc });
      svg.appendChild(band);
      svg.appendChild(sv("text", { class: "rowlabel", x: left - 12, y: y + 4, "text-anchor": "end", "pointer-events": "none" }, r.m.name));
      if (r.a && r.b) svg.appendChild(sv("line", { class: "conn", x1: x(r.a.rate), x2: x(r.b.rate), y1: y, y2: y, "pointer-events": "none" }));
      if (r.a) svg.appendChild(sv("circle", { class: "d1", cx: x(r.a.rate), cy: y, r: 5.5, "pointer-events": "none" }));
      if (r.b) svg.appendChild(sv("circle", { class: "d2", cx: x(r.b.rate), cy: y, r: 5.5, "pointer-events": "none" }));
      function content() {
        var kids = [h("div", { class: "t-head" }, r.m.name)];
        [["longctx", r.a], ["ledger", r.b]].forEach(function (p) {
          var c = p[1];
          kids.push(tipRow(p[0], c ? f1(c.rate) : "n/a", MODE_LABEL[p[0]] + (c && c.ci && isNum(c.ci[0]) ? " (" + f1(c.ci[0]) + " to " + f1(c.ci[1]) + ")" : "")));
        });
        if (r.a && r.b && r.a.rate > 0) {
          var ch = Math.round(100 * (r.b.rate - r.a.rate) / r.a.rate);
          kids.push(h("div", { class: "t-note" }, ch === 0 ? "Same rate with the fact ledger." : "The fact ledger has " + Math.abs(ch) + "% " + (ch < 0 ? "fewer" : "more") + " contradictions."));
        }
        var basis;
        if (r.a && r.b) {
          basis = r.a.books === r.b.books ? plural(r.a.books, "fully judged book") + " in each mode"
            : plural(r.a.books, "fully judged book") + " in context, " + fInt(r.b.books) + " with the ledger";
        } else {
          basis = plural((r.a || r.b).books, "fully judged book") + "; the other mode is not scored yet";
        }
        kids.push(h("div", { class: "t-note" }, "Per 10,000 words, from " + basis + "."));
        return kids;
      }
      band.addEventListener("pointermove", function (e) { showTip(content(), e.clientX, e.clientY); });
      band.addEventListener("pointerleave", hideTip);
      band.addEventListener("focus", function () { var c = centerOf(band); showTip(content(), c[0], c[1]); });
      band.addEventListener("blur", hideTip);
    });
    plot.replaceChildren(svg);
  }

  function drawDrift() {
    var fig = $("#ch-drift"), plot = $(".plot", fig);
    var series = MODES.map(function (md) {
      return { md: md, pts: (S.lb.drift[md] || []).filter(function (p) { return isNum(p.rate); }) };
    }).filter(function (s) { return s.pts.length; });
    var nb = S.lb.drift_books || {};
    var foot = $(".chart-foot", fig) || fig.insertBefore(h("p", { class: "chart-foot" }), $("details", fig));
    foot.textContent = "Based on " + plural(nb.longctx || 0, "fully judged book") + " written with the whole book in context and " + fInt(nb.ledger || 0) + " with the fact ledger.";
    var maxN = 12;
    series.forEach(function (s) { s.pts.forEach(function (p) { maxN = Math.max(maxN, p.n); }); });
    var byN = {};
    series.forEach(function (s) { s.pts.forEach(function (p) { (byN[p.n] = byN[p.n] || {})[s.md] = p.rate; }); });
    var chapters = [];
    for (var n = 1; n <= maxN; n++) chapters.push(n);
    miniTable(fig, ["Chapter", "Whole book in context", "Fact ledger"], series.length ? chapters.map(function (n) {
      var v = byN[n] || {};
      return [String(n), f1(v.longctx), f1(v.ledger)];
    }) : []);
    if (!series.length) {
      emptyPlot(plot, "Appears once both judges have finished a book. Each point is the rate at that chapter position, pooled over every model.");
      return;
    }
    var W = Math.max(280, plot.clientWidth), narrow = W < 520;
    var left = 40, right = narrow ? 12 : 86, top = 14, bottom = 44, H = narrow ? 250 : 290;
    var all = [];
    series.forEach(function (s) { s.pts.forEach(function (p) { all.push(p.rate); }); });
    var sc = niceScale(Math.max.apply(null, all.concat([0.1])), 4);
    var x = function (k) { return left + (W - left - right) * (k - 1) / Math.max(1, maxN - 1); };
    var y = function (v) { return top + (H - top - bottom) * (1 - v / sc.max); };
    var svg = sv("svg", { width: W, height: H, viewBox: "0 0 " + W + " " + H, role: "group", "aria-label": "Line chart: contradictions per 10,000 words by chapter position" });
    sc.ticks.forEach(function (t) {
      svg.appendChild(sv("line", { class: t === 0 ? "axisline" : "gridline", x1: left, x2: W - right, y1: y(t), y2: y(t) }));
      svg.appendChild(sv("text", { class: "tick", x: left - 8, y: y(t) + 4, "text-anchor": "end" }, sc.fmt(t)));
    });
    chapters.forEach(function (k) {
      if (narrow && maxN > 12 && k % 2 === 0) return;
      svg.appendChild(sv("text", { class: "tick", x: x(k), y: H - bottom + 18, "text-anchor": "middle" }, String(k)));
    });
    svg.appendChild(sv("text", { class: "axis-title", x: left + (W - left - right) / 2, y: H - 6, "text-anchor": "middle" }, "Chapter"));
    var ends = [];
    series.forEach(function (s) {
      var pts = s.pts.map(function (p) { return x(p.n).toFixed(1) + "," + y(p.rate).toFixed(1); }).join(" ");
      svg.appendChild(sv("polyline", { class: s.md === "longctx" ? "l1" : "l2", points: pts }));
      s.pts.forEach(function (p) { svg.appendChild(sv("circle", { class: s.md === "longctx" ? "d1" : "d2", cx: x(p.n), cy: y(p.rate), r: 4 })); });
      var last = s.pts[s.pts.length - 1];
      ends.push({ md: s.md, x: x(last.n), y: y(last.rate) });
    });
    if (!narrow && (ends.length < 2 || Math.abs(ends[0].y - ends[1].y) >= 16)) {
      ends.forEach(function (e) { svg.appendChild(sv("text", { class: "endlabel", x: e.x + 10, y: e.y + 4 }, MODE_SHORT[e.md])); });
    }
    var xh = sv("line", { class: "xhair", x1: 0, x2: 0, y1: top, y2: H - bottom, visibility: "hidden" });
    svg.appendChild(xh);
    var halos = sv("g", { "pointer-events": "none" });
    svg.appendChild(halos);
    var hit = sv("rect", { class: "hit", x: left - 10, y: top, width: W - left - right + 20, height: H - top - bottom, tabindex: 0, role: "img",
      "aria-label": "Chapter by chapter values. Use the left and right arrow keys to move between chapters." });
    svg.appendChild(hit);
    var cur = 1;
    function show(k, cx, cy) {
      cur = k;
      xh.setAttribute("x1", x(k)); xh.setAttribute("x2", x(k)); xh.setAttribute("visibility", "visible");
      halos.replaceChildren();
      var v = byN[k] || {};
      MODES.forEach(function (md) { if (isNum(v[md])) halos.appendChild(sv("circle", { class: "halo", cx: x(k), cy: y(v[md]), r: 7 })); });
      var kids = [h("div", { class: "t-head" }, "Chapter " + k)];
      MODES.forEach(function (md) { if (series.some(function (s) { return s.md === md; })) kids.push(tipRow(md, f1(v[md]), MODE_LABEL[md])); });
      kids.push(h("div", { class: "t-note" }, "Contradictions per 10,000 words"));
      if (cx == null) { var r = svg.getBoundingClientRect(); cx = r.left + x(k); cy = r.top + top + 20; }
      showTip(kids, cx, cy);
    }
    function clear() { xh.setAttribute("visibility", "hidden"); halos.replaceChildren(); hideTip(); }
    hit.addEventListener("pointermove", function (e) {
      var r = svg.getBoundingClientRect(), px = e.clientX - r.left;
      var k = Math.round((px - left) / ((W - left - right) / Math.max(1, maxN - 1))) + 1;
      show(Math.min(maxN, Math.max(1, k)), e.clientX, e.clientY);
    });
    hit.addEventListener("pointerleave", clear);
    hit.addEventListener("focus", function () { show(cur); });
    hit.addEventListener("blur", clear);
    hit.addEventListener("keydown", function (e) {
      if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
        e.preventDefault();
        show(Math.min(maxN, Math.max(1, cur + (e.key === "ArrowRight" ? 1 : -1))));
      }
    });
    plot.replaceChildren(svg);
  }

  function drawCost() {
    var fig = $("#ch-cost"), plot = $(".plot", fig);
    var pts = S.lb.cells.filter(function (c) { return isNum(c.cost_per_book) && c.cost_per_book > 0 && isNum(c.rate); })
      .map(function (c) { return { c: c, x: c.cost_per_book, y: c.rate }; });
    miniTable(fig, ["Model", "Mode", "Cost per book", "Per 10k words"], pts.slice().sort(function (a, b) { return a.x - b.x; }).map(function (p) {
      return [p.c.model, MODE_LABEL[p.c.mode], fMoney(p.x) + (modelInfo(p.c.model).price_estimate ? " est." : ""), f1(p.y)];
    }));
    if (!pts.length) {
      emptyPlot(plot, "Appears once both judges have finished a book. Each point is one model in one writing mode.");
      return;
    }
    var W = Math.max(280, plot.clientWidth), narrow = W < 520;
    var left = 40, right = narrow ? 14 : 24, top = 14, bottom = 44, H = narrow ? 270 : 310;
    var lx = pts.map(function (p) { return Math.log10(p.x); });
    var lo = Math.floor(Math.min.apply(null, lx)), hi = Math.ceil(Math.max.apply(null, lx));
    if (hi <= lo) hi = lo + 1;
    var sc = niceScale(Math.max.apply(null, pts.map(function (p) { return p.y; }).concat([0.1])), 4);
    var x = function (v) { return left + (W - left - right) * (Math.log10(v) - lo) / (hi - lo); };
    var y = function (v) { return top + (H - top - bottom) * (1 - v / sc.max); };
    var svg = sv("svg", { width: W, height: H, viewBox: "0 0 " + W + " " + H, role: "group", "aria-label": "Scatter chart: cost per book against contradictions per 10,000 words" });
    sc.ticks.forEach(function (t) {
      svg.appendChild(sv("line", { class: t === 0 ? "axisline" : "gridline", x1: left, x2: W - right, y1: y(t), y2: y(t) }));
      svg.appendChild(sv("text", { class: "tick", x: left - 8, y: y(t) + 4, "text-anchor": "end" }, sc.fmt(t)));
    });
    var xt = [];
    for (var e = lo; e <= hi; e++) {
      xt.push(Math.pow(10, e));
      if (hi - lo <= 2 && e < hi) { xt.push(2 * Math.pow(10, e)); xt.push(5 * Math.pow(10, e)); }
    }
    xt.forEach(function (v) {
      var major = Math.abs(Math.log10(v) - Math.round(Math.log10(v))) < 1e-9;
      svg.appendChild(sv("line", { class: "gridline", x1: x(v), x2: x(v), y1: top, y2: H - bottom }));
      if (major || !narrow) svg.appendChild(sv("text", { class: "tick", x: x(v), y: H - bottom + 18, "text-anchor": "middle" }, "$" + Number(v.toPrecision(2))));
    });
    svg.appendChild(sv("text", { class: "axis-title", x: left + (W - left - right) / 2, y: H - 6, "text-anchor": "middle" }, "Cost to write one book (US$, log scale)"));
    // label the points nobody beats on both cost and contradictions, skipping labels that would collide
    var frontier = new Set(), best = Infinity;
    pts.slice().sort(function (a, b) { return a.x - b.x || a.y - b.y; }).forEach(function (p) { if (p.y < best) { frontier.add(p); best = p.y; } });
    var placed = [];
    pts.forEach(function (p) {
      p.px = x(p.x); p.py = y(p.y);
      svg.appendChild(sv("circle", { class: p.c.mode === "longctx" ? "d1" : "d2", cx: p.px, cy: p.py, r: 5.5 }));
    });
    // marks count as obstacles too, so a label never sits on another point
    pts.forEach(function (p) { placed.push([p.px - 6, p.py - 6, p.px + 6, p.py + 6]); });
    pts.slice().sort(function (a, b) { return a.y - b.y; }).forEach(function (p) {
      if (!frontier.has(p)) return;
      var w = 6.6 * p.c.model.length;
      var tries = [[p.px + 9, p.py - 7], [p.px + 9, p.py + 15], [p.px - 9 - w, p.py - 7], [p.px - 9 - w, p.py + 15],
        [p.px - w / 2, p.py - 12], [p.px - w / 2, p.py + 22], [p.px + 9, p.py - 22], [p.px - 9 - w, p.py - 22]];
      for (var t = 0; t < tries.length; t++) {
        var lx0 = tries[t][0], ly0 = tries[t][1];
        var box = [lx0, ly0 - 11, lx0 + w, ly0 + 3];
        if (box[0] < left || box[2] > W - right || box[1] < 0 || box[3] > H - bottom) continue;
        var hits = placed.some(function (b) { return !(box[2] < b[0] || box[0] > b[2] || box[3] < b[1] || box[1] > b[3]); });
        if (hits) continue;
        placed.push(box);
        svg.appendChild(sv("text", { class: "ptlabel", x: lx0, y: ly0, "pointer-events": "none" }, p.c.model));
        break;
      }
    });
    var halo = sv("circle", { class: "halo", r: 9, visibility: "hidden" });
    svg.appendChild(halo);
    var hit = sv("rect", { class: "hit", x: 0, y: 0, width: W, height: H - bottom + 6, tabindex: 0, role: "img",
      "aria-label": "Points by cost. Use the arrow keys to move between them." });
    svg.appendChild(hit);
    var order = pts.slice().sort(function (a, b) { return a.x - b.x || a.y - b.y; }), cur = 0;
    function content(p) {
      var c = p.c, mi = modelInfo(c.model);
      return [h("div", { class: "t-head" }, c.model),
        tipRow(c.mode, f1(c.rate), "per 10,000 words, " + MODE_LABEL[c.mode].toLowerCase()),
        h("div", { class: "t-note" }, fMoney(c.cost_per_book) + " to write one book" + (mi.price_estimate ? " (estimated price)" : "") + ", " + plural(c.books, "book") + " scored")];
    }
    function show(p, cx, cy) {
      halo.setAttribute("cx", p.px); halo.setAttribute("cy", p.py); halo.setAttribute("visibility", "visible");
      if (cx == null) { var r = svg.getBoundingClientRect(); cx = r.left + p.px; cy = r.top + p.py; }
      showTip(content(p), cx, cy);
    }
    function clear() { halo.setAttribute("visibility", "hidden"); hideTip(); }
    hit.addEventListener("pointermove", function (e) {
      var r = svg.getBoundingClientRect(), px = e.clientX - r.left, py = e.clientY - r.top;
      var bestP = null, bd = 28 * 28;
      pts.forEach(function (p) { var d = (p.px - px) * (p.px - px) + (p.py - py) * (p.py - py); if (d < bd) { bd = d; bestP = p; } });
      if (bestP) { cur = order.indexOf(bestP); show(bestP, e.clientX, e.clientY); } else clear();
    });
    hit.addEventListener("pointerleave", clear);
    hit.addEventListener("focus", function () { show(order[cur]); });
    hit.addEventListener("blur", clear);
    hit.addEventListener("keydown", function (e) {
      if (["ArrowRight", "ArrowLeft", "ArrowUp", "ArrowDown"].indexOf(e.key) < 0) return;
      e.preventDefault();
      cur = (cur + (e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : order.length - 1)) % order.length;
      show(order[cur]);
    });
    plot.replaceChildren(svg);
  }

  var lastWidths = new Map();
  function drawCharts() { drawDumbbell(); drawDrift(); drawCost(); }
  function watchCharts() {
    if (!("ResizeObserver" in window)) { window.addEventListener("resize", drawCharts); return; }
    var pending = false;
    var ro = new ResizeObserver(function (entries) {
      var changed = entries.some(function (en) {
        var w = Math.round(en.contentRect.width);
        if (lastWidths.get(en.target) === w) return false;
        lastWidths.set(en.target, w);
        return true;
      });
      if (!changed || pending) return;
      pending = true;
      requestAnimationFrame(function () { pending = false; hideTip(); drawCharts(); });
    });
    document.querySelectorAll(".chart .plot").forEach(function (p) { lastWidths.set(p, Math.round(p.clientWidth)); ro.observe(p); });
  }

  // ------------------------------------------------------------------ reader: choosing a book

  function bkey(slug, mode, brief) { return slug + "/" + mode + "/" + brief; }

  function resolve(slug, mode, brief, changed) {
    var mine = S.idx.books.filter(function (b) { return b.slug === slug; });
    if (!mine.length) return null;
    var tests = changed === "mode"
      ? [function (b) { return b.mode === mode && b.brief === brief; }, function (b) { return b.mode === mode; }]
      : [function (b) { return b.mode === mode && b.brief === brief; }, function (b) { return b.mode === mode; },
         function (b) { return b.brief === brief; }, function () { return true; }];
    for (var i = 0; i < tests.length; i++) {
      var hit = mine.filter(tests[i]);
      if (hit.length) return hit[0];
    }
    return mine[0];
  }

  function syncControls() {
    var msel = $("#r-model");
    if (R.slug) msel.value = R.slug;
    var mine = S.idx.books.filter(function (b) { return b.slug === R.slug; });
    Array.prototype.forEach.call(document.querySelectorAll("#r-mode button"), function (b) {
      var md = b.dataset.mode;
      b.setAttribute("aria-pressed", String(md === R.mode));
      b.disabled = !mine.some(function (x) { return x.mode === md; });
      b.title = b.disabled ? "No book written this way yet" : "";
    });
    var bsel = $("#r-brief");
    bsel.replaceChildren.apply(bsel, S.idx.briefs.map(function (br) {
      var e = S.bookIndex.get(bkey(R.slug, R.mode, br.id));
      var label = br.title + " (" + br.kind + ")";
      if (!e) label += ", not started";
      else if (!e.done) label += ", writing " + e.written + " of " + e.planned;
      else if (!e.complete) label += ", judging";
      return h("option", { value: br.id, disabled: e ? null : true }, label);
    }));
    if (R.brief) bsel.value = R.brief;
    $("#r-both").checked = R.both;
  }

  function setupReader() {
    S.idx.books.forEach(function (b) { S.bookIndex.set(bkey(b.slug, b.mode, b.brief), b); });
    var msel = $("#r-model");
    msel.replaceChildren.apply(msel, S.idx.models.map(function (m) {
      var n = S.idx.books.filter(function (b) { return b.slug === m.slug; }).length;
      return h("option", { value: m.slug, disabled: n ? null : true }, m.name + (n ? "" : " (no books yet)"));
    }));
    msel.addEventListener("change", function () {
      var e = resolve(msel.value, R.mode, R.brief, "model");
      if (e) openBook(e, 1, { push: true });
    });
    $("#r-brief").addEventListener("change", function (ev) {
      var e = resolve(R.slug, R.mode, ev.target.value, "brief");
      if (e) openBook(e, 1, { push: true });
    });
    $("#r-mode").addEventListener("click", function (ev) {
      var b = ev.target.closest("button[data-mode]");
      if (!b || b.disabled || b.dataset.mode === R.mode) return;
      var e = resolve(R.slug, b.dataset.mode, R.brief, "mode");
      if (e) openBook(e, e.brief === R.brief ? R.ch : 1, { push: true });
    });
    $("#r-both").addEventListener("change", function (ev) {
      R.both = ev.target.checked;
      renderReader();
    });
  }

  function parseRoute() {
    var m = location.hash.match(/^#read\/([^/]+)\/([^/]+)\/([^/]+)(?:\/(\d+))?(?:\/([0-9.]+))?\/?$/);
    if (!m) return null;
    return { slug: decodeURIComponent(m[1]), mode: m[2], brief: m[3], ch: m[4] ? parseInt(m[4], 10) : 1, issue: m[5] || null };
  }

  function pushRoute() {
    var hsh = "#read/" + R.slug + "/" + R.mode + "/" + R.brief + "/" + R.ch;
    // an absolute path, so a <base> element cannot move the address to another folder
    if (location.hash !== hsh && history.replaceState) history.replaceState(null, "", location.pathname + location.search + hsh);
  }

  // Same-page links (#leaderboard, #read/...) when the page carries a <base> for another folder: the browser would
  // treat them as links to that folder and reload the page, so they are followed here instead.
  function followHash(hash, push) {
    if (push) history.pushState(null, "", location.pathname + location.search + hash);
    var rt = parseRoute();
    if (rt) { openRoute(rt); return; }
    var id = decodeURIComponent((hash || "").slice(1));
    var t = id ? document.getElementById(id) : null;
    if (!t) { window.scrollTo(0, 0); return; }
    t.scrollIntoView();
    if (!t.hasAttribute("tabindex")) t.setAttribute("tabindex", "-1");
    t.focus({ preventScroll: true });
  }

  function setupHashLinks() {
    if (!HASH_FIX) return;
    document.addEventListener("click", function (e) {
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      var a = e.target.closest && e.target.closest('a[href^="#"]');
      if (!a) return;
      e.preventDefault();
      followHash(a.getAttribute("href"), true);
    });
    window.addEventListener("popstate", function () { followHash(location.hash, false); });
  }

  function openRoute(rt) {
    var e = S.bookIndex.get(bkey(rt.slug, rt.mode, rt.brief)) || resolve(rt.slug, rt.mode, rt.brief, "model");
    if (!e) { startReader(true); return; }
    openBook(e, rt.ch, { flash: rt.issue, scroll: true, push: false });
  }

  function startReader(ignoreRoute) {
    var rt = ignoreRoute ? null : parseRoute();
    if (rt) { openRoute(rt); return; }
    var top = S.ex && S.ex.examples && S.ex.examples[0];
    var e = top && S.bookIndex.get(bkey(top.slug, top.mode, top.brief));
    if (e) { openBook(e, top.chapter, { push: false }); return; }
    var books = S.idx.books.slice().sort(function (a, b) { return (b.agreed - a.agreed) || (b.issues - a.issues) || (b.written - a.written); });
    if (!books.length) {
      $("#reader-controls").hidden = true;
      $("#reader-out").replaceChildren(h("div", { class: "empty-box" }, "No book has been written yet. They appear here chapter by chapter as the run writes them."));
      return;
    }
    openBook(books[0], 1, { push: false, firstIssue: true });
  }

  function loadBook(entry) {
    if (!S.cache.has(entry.path)) {
      var p = fetchJSON(DATA + entry.path + "?v=" + encodeURIComponent(S.idx.generated || ""));
      p.catch(function () { S.cache.delete(entry.path); });
      S.cache.set(entry.path, p);
    }
    return S.cache.get(entry.path);
  }

  function openBook(entry, ch, opts) {
    opts = opts || {};
    var seq = ++R.seq;
    R.slug = entry.slug; R.mode = entry.mode; R.brief = entry.brief; R.entry = entry;
    syncControls();
    if (!R.book || R.book.slug !== entry.slug || R.book.mode !== entry.mode || R.book.brief !== entry.brief) {
      $("#reader-out").setAttribute("aria-busy", "true");
    }
    return loadBook(entry).then(function (book) {
      if (seq !== R.seq) return;
      R.book = book;
      var n = book.chapters.length;
      var want = ch || 1;
      if (opts.firstIssue) {
        for (var i = 0; i < n; i++) if (visibleIssues(book.chapters[i]).length) { want = i + 1; break; }
      }
      R.ch = Math.min(Math.max(1, want), Math.max(1, n));
      R.ref = opts.ref || null;
      renderReader();
      $("#reader-out").removeAttribute("aria-busy");
      if (opts.push) pushRoute();
      if (opts.scroll) {
        var target = opts.flash ? markFor(opts.flash) : (R.ref ? $("#reader-out mark.refmark") : null);
        if (target) {
          target.scrollIntoView({ block: "center" });
          flash(target);
        } else {
          $("#read").scrollIntoView({ block: "start" });
        }
      }
    }).catch(function () {
      if (seq !== R.seq) return;
      $("#reader-out").removeAttribute("aria-busy");
      $("#reader-out").replaceChildren(h("p", { class: "notice" }, "This book could not be loaded. Try again in a moment; the data may be rebuilding."));
    });
  }

  // ------------------------------------------------------------------ reader: rendering

  function visibleIssues(ch) {
    return (ch && ch.issues || []).filter(function (x) { return !R.both || x.agreed; });
  }

  function whoText(iss, js) {
    if (iss.agreed) return "Both judges";
    if (iss.judges.length > 1) return "Both judges, in different words";
    return js[iss.judges[0]] + " only";
  }

  function issueBody(iss, book, withGoto) {
    var js = book.judges, box = h("div", { class: "issue-body" });
    var groups = [], seen = {};
    iss.items.forEach(function (it) {
      var k = it.ref.kind === "planted" ? it.ref.id : it.judge + ":" + it.ref.id;
      if (!seen[k]) { seen[k] = { ref: it.ref, items: [] }; groups.push(seen[k]); }
      seen[k].items.push(it);
    });
    groups.forEach(function (g) {
      var r = g.ref, br;
      if (r.kind === "planted") {
        br = h("div", { class: "breaks" },
          h("span", { class: "lab" }, "Breaks ", h("span", { class: "factid" }, r.id), " in the brief"),
          h("span", { class: "fact" }, r.text));
      } else {
        br = h("div", { class: "breaks" },
          h("span", { class: "lab" }, r.ch ? "Breaks what chapter " + r.ch + " said" : "Breaks an earlier chapter"),
          h("span", { class: "earlier" }, quoted(r.quote || r.text)));
        if (withGoto && r.ch) {
          br.appendChild(document.createTextNode(" "));
          br.appendChild(h("button", { type: "button", class: "linkbtn", onclick: function () { goToRef(r, iss.id); } }, "Go to chapter " + r.ch));
        }
      }
      box.appendChild(br);
      box.appendChild(h("ul", { class: "reasons" }, g.items.map(function (it) {
        return h("li", null, h("b", null, js[it.judge] + ": "), it.why || "No reason given.");
      })));
    });
    return box;
  }

  function goToRef(r, fromIssue) {
    hidePop();
    R.ref = { ch: r.ch, spans: r.spans || [], from: R.ch, issue: fromIssue };
    R.ch = r.ch;
    renderReader();
    pushRoute();
    var m = $("#reader-out mark.refmark");
    if (m) m.scrollIntoView({ block: "center" });
    else $("#chapter").scrollIntoView({ block: "start" });
  }

  function backFromRef() {
    var ref = R.ref;
    if (!ref) return;
    R.ref = null;
    R.ch = ref.from;
    renderReader();
    pushRoute();
    var m = ref.issue ? markFor(ref.issue) : null;
    if (m) { m.scrollIntoView({ block: "center" }); flash(m); m.focus({ preventScroll: true }); }
    else $("#chapter").scrollIntoView({ block: "start" });
  }

  function markFor(id) {
    var marks = document.querySelectorAll("#reader-out mark.cx");
    for (var i = 0; i < marks.length; i++) {
      if ((" " + marks[i].getAttribute("data-ids") + " ").indexOf(" " + id + " ") >= 0) return marks[i];
    }
    return null;
  }

  function flash(m) {
    var id = (m.getAttribute("data-ids") || "").split(" ")[0];
    document.querySelectorAll("#reader-out mark.cx").forEach(function (x) {
      if (id && (" " + x.getAttribute("data-ids") + " ").indexOf(" " + id + " ") >= 0) {
        x.classList.remove("flash");
        void x.offsetWidth;
        x.classList.add("flash");
      }
    });
  }

  // split chapter text into blocks (paragraphs) with their offsets, so highlights keep exact positions
  function blocksOf(text) {
    var out = [], re = /\n[ \t]*\n+/g, last = 0, m;
    while ((m = re.exec(text))) { out.push([last, m.index]); last = m.index + m[0].length; }
    out.push([last, text.length]);
    return out.map(function (b) {
      var s = b[0], e = b[1];
      while (s < e && /\s/.test(text[s])) s++;
      while (e > s && /\s/.test(text[e - 1])) e--;
      return [s, e];
    }).filter(function (b) { return b[1] > b[0]; });
  }

  var HEAD_RE = /^chapter\s+(?:[0-9]+|[a-z]+(?:[-\s][a-z]+)?)\b\s*(?:[:.\u2013\u2014-]\s*)?/i;
  var EM_RE = /(^|[^\w*])\*([^\s*](?:[^*\n]{0,300}?[^\s*])?)\*(?![\w*])/g;

  // render text[s:e] into parent, wrapping highlighted ranges in <mark> and *emphasis* in <em>
  function renderRange(parent, text, s, e, hl, opts) {
    var hidden = new Set(), ems = [];
    if (opts && opts.em) {
      var seg = text.slice(s, e), m;
      EM_RE.lastIndex = 0;
      while ((m = EM_RE.exec(seg))) {
        var open = s + m.index + m[1].length, close = open + 1 + m[2].length;
        hidden.add(open); hidden.add(close);
        ems.push([open + 1, close]);
      }
    }
    var pts = new Set([s, e]);
    hidden.forEach(function (p) { pts.add(p); pts.add(p + 1); });
    ems.forEach(function (r) { pts.add(r[0]); pts.add(r[1]); });
    hl.forEach(function (r) { if (r.e > s && r.s < e) { pts.add(Math.max(r.s, s)); pts.add(Math.min(r.e, e)); } });
    var sorted = Array.from(pts).filter(function (p) { return p >= s && p <= e; }).sort(function (a, b) { return a - b; });
    var curMark = null, curKey = "";
    for (var i = 0; i < sorted.length - 1; i++) {
      var a = sorted[i], b = sorted[i + 1];
      if (b <= a || (hidden.has(a) && b === a + 1)) continue;
      var node = document.createTextNode(text.slice(a, b));
      if (ems.some(function (r) { return r[0] <= a && r[1] >= b; })) node = h("em", null, node);
      var cover = hl.filter(function (r) { return r.s <= a && r.e >= b; });
      if (!cover.length) { parent.appendChild(node); curMark = null; curKey = ""; continue; }
      var key = cover.map(function (r) { return r.id; }).join(" ");
      if (curMark && key === curKey) { curMark.appendChild(node); continue; }
      var ref = cover.every(function (r) { return r.ref; });
      var issues = cover.filter(function (r) { return !r.ref; });
      if (ref) {
        curMark = h("mark", { class: "refmark" }, node);
      } else {
        var ids = issues.map(function (r) { return r.id; }).join(" ");
        var first = issues.some(function (r) { if (!opts.focused.has(r.id)) { opts.focused.add(r.id); return true; } return false; });
        curMark = h("mark", { class: "cx " + (issues.some(function (r) { return r.agreed; }) ? "both" : "one"), "data-ids": ids,
          role: "button", tabindex: first ? "0" : "-1", "aria-haspopup": "dialog", "aria-expanded": "false" }, node);
      }
      curKey = key;
      parent.appendChild(curMark);
      // after the last piece of an issue, tell screen readers who flagged it
      issues.forEach(function (r) {
        if (r.e <= b && r.e > a && !opts.told.has(r.id)) {
          opts.told.add(r.id);
          parent.appendChild(h("span", { class: "sr-only" }, " (contradiction flagged by " + (r.agreed ? "both judges" : "one judge") + ")"));
          curMark = null; curKey = "";
        }
      });
    }
  }

  function renderChapter(book, chap) {
    var js = book.judges, text = chap.text || "", n = chap.n;
    var vis = visibleIssues(chap);
    var hl = [];
    vis.forEach(function (iss) { iss.spans.forEach(function (sp) { hl.push({ s: sp[0], e: sp[1], id: iss.id, agreed: iss.agreed }); }); });
    if (R.ref && R.ref.ch === n) R.ref.spans.forEach(function (sp, i) { hl.push({ s: sp[0], e: sp[1], id: "ref" + i, ref: true }); });
    var opts = { em: true, focused: new Set(), told: new Set() };

    var blocks = blocksOf(text);
    var title = null;
    if (blocks.length) {
      var b0 = blocks[0], firstLineEnd = text.indexOf("\n", b0[0]);
      if (firstLineEnd < 0 || firstLineEnd > b0[1]) firstLineEnd = b0[1];
      var line = text.slice(b0[0], firstLineEnd), hm = line.match(HEAD_RE);
      if (hm && line.length < 160) {
        var ts = b0[0] + hm[0].length;
        title = h("h4", null);
        if (ts < firstLineEnd) renderRange(title, text, ts, firstLineEnd, hl, opts);
        else title.textContent = chap.title || "Chapter " + n;
        var rest = firstLineEnd;
        while (rest < b0[1] && /\s/.test(text[rest])) rest++;
        if (rest < b0[1]) blocks[0] = [rest, b0[1]];
        else blocks.shift();
      }
    }
    if (!title) title = h("h4", null, chap.title || "Chapter " + n);

    var prose = h("div", { class: "prose" });
    blocks.forEach(function (b) {
      var t = text.slice(b[0], b[1]);
      if (t.length <= 24 && /^[\s*#~_=•·⁂❦-]+$/.test(t)) { prose.appendChild(h("p", { class: "scene", "aria-hidden": "true" }, "* * *")); return; }
      var lines = t.split("\n");
      var isTable = lines.length > 1 && lines.every(function (l) { return /^\s*\|/.test(l); });
      var p = h(isTable ? "pre" : "p", isTable ? { class: "tbl" } : null);
      renderRange(p, text, b[0], b[1], hl, isTable ? { em: false, focused: opts.focused, told: opts.told } : opts);
      prose.appendChild(p);
    });

    var art = h("article", { class: "chapter", id: "chapter", tabindex: "-1", "aria-labelledby": "chapter-title" });
    title.id = "chapter-title";
    art.appendChild(h("p", { class: "chapter-kicker" }, "Chapter " + n + " of " + (book.status.planned || book.chapters.length)));
    art.appendChild(title);
    if (chap.beat) {
      var bh = chap.beat_hit || [], judged = bh.filter(function (x) { return x; });
      var verdict = "";
      if (judged.length === 2) {
        var hits = bh.map(function (x) { return x && x.hit; });
        verdict = hits[0] && hits[1] ? "Both judges found it in the chapter." : hits[0] || hits[1]
          ? js[hits[0] ? 0 : 1] + " found it; " + js[hits[0] ? 1 : 0] + " did not." : "Neither judge found it in the chapter.";
      } else if (judged.length === 1) {
        var ji = bh[0] ? 0 : 1;
        verdict = js[ji] + (bh[ji].hit ? " found it" : " did not find it") + "; the other judge has not read this chapter yet.";
      }
      art.appendChild(h("p", { class: "beat" }, h("strong", null, "The plan: "), chap.beat, verdict ? h("span", { class: "verdict" }, verdict) : null));
    }
    var nj = (chap.judged || []).filter(Boolean).length;
    if (nj === 0) art.appendChild(h("p", { class: "status-note" }, "The judges have not read this chapter yet. Marks appear here when they do."));
    else if (nj < js.length) {
      var who = js.filter(function (j, i) { return chap.judged[i]; });
      art.appendChild(h("p", { class: "status-note" }, "Only " + andList(who) + " has read this chapter so far, so every mark here is from one judge."));
    }
    if (R.ref && R.ref.ch === n) {
      art.appendChild(h("p", { class: "status-note" },
        R.ref.spans.length ? "Marked in blue: the earlier sentence that chapter " + R.ref.from + " contradicts. "
          : "The judge's quote from this chapter could not be found word for word, so nothing is marked in blue. ",
        h("button", { type: "button", class: "linkbtn", onclick: backFromRef }, "Back to chapter " + R.ref.from)));
    }
    art.appendChild(prose);
    return art;
  }

  function renderFlags(book, chap) {
    var vis = visibleIssues(chap), js = book.judges;
    var wrap = h("section", { class: "flags", "aria-labelledby": "flags-title" });
    var nj = (chap.judged || []).filter(Boolean).length;
    wrap.appendChild(h("h5", { id: "flags-title" }, vis.length ? "Flagged in this chapter (" + vis.length + ")" : "Flagged in this chapter"));
    if (!vis.length) {
      var all = (chap.issues || []).length;
      wrap.appendChild(h("p", { class: "muted" }, nj === 0 ? "Nothing yet: the judges have not read this chapter."
        : R.both && all ? "Nothing that both judges flagged. Turn off the switch above to see the " + plural(all, "passage") + " one judge flagged."
        : "No contradiction counted in this chapter."));
      return wrap;
    }
    var list = h("ol", { class: "flag-list" });
    vis.forEach(function (iss) {
      var text = chap.text || "";
      var q = iss.spans.length ? iss.spans.map(function (sp) { return text.slice(sp[0], sp[1]); }).join(" … ") : iss.items[0].quote;
      var show = iss.spans.length ? h("button", { type: "button", class: "linkbtn", onclick: function () {
        var m = markFor(iss.id);
        if (m) { m.scrollIntoView({ block: "center" }); flash(m); m.focus({ preventScroll: true }); }
      } }, "Show in the text") : h("span", { class: "muted" }, "Quote not found word for word in the text");
      list.appendChild(h("li", { class: "flag" },
        h("p", { class: "flag-quote " + (iss.agreed ? "both" : "one") }, quoted(q)),
        h("span", { class: "who " + (iss.agreed ? "both" : "one") }, whoText(iss, js)),
        issueBody(iss, book, true),
        h("div", { class: "row" }, show)));
    });
    wrap.appendChild(list);
    return wrap;
  }

  function renderFacts(book, chap) {
    var counts = {}, here = {};
    book.chapters.forEach(function (c) {
      visibleIssues(c).forEach(function (iss) {
        var ids = {};
        iss.items.forEach(function (it) { if (it.ref.kind === "planted") ids[it.ref.id] = 1; });
        Object.keys(ids).forEach(function (id) { counts[id] = (counts[id] || 0) + 1; if (c.n === chap.n) here[id] = (here[id] || 0) + 1; });
      });
    });
    var n = chap.n;
    var open = R.factsOpen == null ? !window.matchMedia("(max-width: 980px)").matches : R.factsOpen;
    var det = h("details", { class: "side-box", open: open ? true : null });
    det.addEventListener("toggle", function () { R.factsOpen = det.open; });
    det.appendChild(h("summary", null, h("h4", null, "Facts in the brief"), h("span", { class: "count" }, String(book.facts.length))));
    det.appendChild(h("p", { class: "premise" }, book.premise ? book.premise + " " : "", "The person commissioning the book supplied these facts. Every chapter must respect them."));
    var ol = h("ol", { class: "facts" });
    book.facts.forEach(function (f) {
      var inForce = (f.from || 1) <= n && (f.until == null || n <= f.until);
      var c = counts[f.id] || 0, hc = here[f.id] || 0;
      var cnt = c ? h("span", { class: "fcount" + (hc ? " here" : "") }, hc ? "Broken in this chapter" + (c > hc ? ", " + c + " in all" : "") : "Broken " + (c === 1 ? "once" : c + " times")) : null;
      ol.appendChild(h("li", { class: (hc ? "hit " : "") + (inForce ? "" : "off") },
        h("div", { class: "fhead" }, h("span", { class: "factid" }, f.id), h("span", { class: "ftype" }, f.type), cnt),
        f.text,
        f.scope ? h("span", { class: "fscope" }, cap(f.scope) + (inForce ? "" : ", so not yet in force in chapter " + n)) : null));
    });
    det.appendChild(ol);
    return h("aside", { class: "reader-side", "aria-label": "Facts in the brief" }, det);
  }

  function renderReader() {
    hidePop();
    var book = R.book, out = $("#reader-out");
    if (!book) return;
    var js = book.judges, st = book.status, tot = book.totals || {};
    var chap = book.chapters[R.ch - 1];
    if (R.ref && R.ref.ch !== R.ch) R.ref = null;

    var chips = h("ul", { class: "chips" },
      h("li", { class: "chip" + (st.done ? "" : " warn") }, h("strong", null, st.written + " of " + st.planned), " chapters" + (st.done ? "" : ", still writing")),
      h("li", { class: "chip" }, h("strong", null, fInt(book.words)), " words"),
      js.map(function (j, i) {
        return h("li", { class: "chip" + (st.judged[i] >= st.written && st.written ? "" : " warn") }, j + " read ", h("strong", null, st.judged[i] + " of " + st.written));
      }),
      h("li", { class: "chip" }, h("strong", null, fInt(tot.issues || 0)), " flagged, ", h("strong", null, fInt(tot.agreed || 0)), " by both judges"),
      book.mode === "ledger" && tot.fixes ? h("li", { class: "chip", title: "Sentences the model's own ledger check rewrote before the judges read the book" }, h("strong", null, fInt(tot.fixes)), " sentences fixed by the ledger check") : null);
    var head = h("div", { class: "book-head" },
      h("h3", null, book.title),
      h("p", { class: "byline" }, cap(book.kind) + ", written by ", h("strong", null, book.model), h("span", { class: "chip" }, h("span", { class: "key " + MODE_KEY[book.mode], "aria-hidden": "true" }), MODE_LABEL[book.mode])),
      chips);

    var nav = h("ol", { class: "chap-nav", "aria-label": "Chapters" });
    var planned = Math.max(st.planned || 0, book.chapters.length);
    for (var i = 1; i <= planned; i++) {
      (function (k) {
        var c = book.chapters[k - 1], cnt = c ? visibleIssues(c).length : 0;
        var label = "Chapter " + k + (c ? (cnt ? ", " + plural(cnt, "flagged passage") : "") : ", not written yet");
        nav.appendChild(h("li", null, h("button", { type: "button", "aria-current": k === R.ch ? "true" : null, disabled: c ? null : true, "aria-label": label, title: label,
          onclick: function () { goChapter(k); } }, String(k), cnt ? h("span", { class: "badge", "aria-hidden": "true" }, String(cnt)) : null)));
      })(i);
    }
    var legend = h("div", { class: "chap-legend", "aria-hidden": "true" },
      h("span", null, h("span", { class: "sw both" }), "Both judges flagged it"),
      R.both ? null : h("span", null, h("span", { class: "sw one" }), "One judge flagged it"));

    var main = h("div", { class: "reader-main" }, nav, legend);
    if (chap) {
      main.appendChild(renderChapter(book, chap));
      main.appendChild(renderFlags(book, chap));
      var prev = h("button", { type: "button", class: "btn", disabled: R.ch <= 1 ? true : null, onclick: function () { goChapter(R.ch - 1, true); } }, "← Chapter " + (R.ch - 1));
      var next = h("button", { type: "button", class: "btn", disabled: R.ch >= book.chapters.length ? true : null, onclick: function () { goChapter(R.ch + 1, true); } },
        R.ch >= book.chapters.length && !st.done ? "Chapter " + (R.ch + 1) + " is not written yet" : "Chapter " + (R.ch + 1) + " →");
      if (R.ch <= 1) prev.style.visibility = "hidden";
      if (R.ch >= planned) next.style.visibility = "hidden";
      main.appendChild(h("div", { class: "pager" }, prev, next));
    } else {
      main.appendChild(h("p", { class: "muted" }, "No chapter written yet."));
    }
    out.replaceChildren(head, h("div", { class: "reader" }, main, renderFacts(book, chap || { n: 1 })));
  }

  function goChapter(k, fromPager) {
    if (!R.book || k < 1 || k > R.book.chapters.length) return;
    R.ch = k;
    R.ref = null;
    renderReader();
    pushRoute();
    var nav = $("#reader-out .chap-nav");
    if (nav && (fromPager || nav.getBoundingClientRect().top < 0)) nav.scrollIntoView({ block: "start" });
    var cur = $('#reader-out .chap-nav button[aria-current="true"]');
    if (cur && !fromPager) cur.focus({ preventScroll: true });
    else if (fromPager) { var a = $("#chapter"); if (a) a.focus({ preventScroll: true }); }
  }

  // ------------------------------------------------------------------ reader: popover

  var pop = null, popMark = null, hideTimer = 0, popMode = "";

  function setActive(ids) {
    document.querySelectorAll("#reader-out mark.cx.active").forEach(function (m) { m.classList.remove("active"); m.setAttribute("aria-expanded", "false"); });
    if (!ids) return;
    document.querySelectorAll("#reader-out mark.cx").forEach(function (m) {
      var own = (m.getAttribute("data-ids") || "").split(" ");
      if (own.some(function (id) { return ids.indexOf(id) >= 0; })) m.classList.add("active");
    });
  }

  function showPop(mark, mode, evt, viaKeyboard) {
    if (!R.book) return;
    var chap = R.book.chapters[R.ch - 1];
    var ids = (mark.getAttribute("data-ids") || "").split(" ").filter(Boolean);
    var list = ids.map(function (id) { return (chap.issues || []).filter(function (x) { return x.id === id; })[0]; }).filter(Boolean);
    if (!list.length) return;
    clearTimeout(hideTimer);
    setActive(ids);
    var sheet = mode === "pinned" && narrowScreen();
    popMode = mode;
    pop.className = "pop " + mode + (sheet ? " sheet" : "");
    pop.replaceChildren();
    list.forEach(function (iss, i) {
      var who = h("span", { class: "who " + (iss.agreed ? "both" : "one") }, whoText(iss, R.book.judges));
      var block = h("div", { class: "issue" });
      if (i === 0) block.appendChild(h("div", { class: "pop-head" }, who,
        h("button", { type: "button", class: "close", "aria-label": "Close", onclick: function () { hidePop(true); } }, "×")));
      else block.appendChild(who);
      block.appendChild(issueBody(iss, R.book, mode === "pinned"));
      pop.appendChild(block);
    });
    pop.hidden = false;
    popMark = mark;
    mark.setAttribute("aria-expanded", "true");
    if (!sheet) placePop(mark, evt);
    else { pop.style.left = ""; pop.style.top = ""; keepAboveSheet(mark); }
    if (viaKeyboard) pop.focus({ preventScroll: true });
  }

  // every line box of the passage the mark belongs to (a passage can span several marks and lines)
  function passageRects(mark) {
    var ids = (mark.getAttribute("data-ids") || "").split(" ");
    var rects = [];
    document.querySelectorAll("#reader-out mark.cx").forEach(function (m) {
      var own = (m.getAttribute("data-ids") || "").split(" ");
      if (own.some(function (id) { return ids.indexOf(id) >= 0; })) rects.push.apply(rects, Array.prototype.slice.call(m.getClientRects()));
    });
    return rects.length ? rects : Array.prototype.slice.call(mark.getClientRects());
  }

  function placePop(mark, evt) {
    var rects = passageRects(mark);
    var top = Math.min.apply(null, rects.map(function (r) { return r.top; }));
    var bottom = Math.max.apply(null, rects.map(function (r) { return r.bottom; }));
    var leftMost = Math.min.apply(null, rects.map(function (r) { return r.left; }));
    pop.style.left = "0px"; pop.style.top = "0px";
    var pw = pop.offsetWidth, ph = pop.offsetHeight;
    var vw = document.documentElement.clientWidth, vh = window.innerHeight;
    var x = Math.min(Math.max(16, leftMost), vw - pw - 16), y;
    if (bottom + 10 + ph <= vh - 12) y = bottom + 10;          // below the whole passage
    else if (top - 10 - ph >= 12) y = top - 10 - ph;            // above it
    else {                                                      // a long passage: next to the line under the pointer
      var near = rects[0];
      if (evt) near = rects.reduce(function (best, r) {
        return Math.abs(evt.clientY - (r.top + r.bottom) / 2) < Math.abs(evt.clientY - (best.top + best.bottom) / 2) ? r : best;
      });
      y = near.bottom + 10;
      if (y + ph > vh - 12 && near.top - ph - 10 > 12) y = near.top - ph - 10;
    }
    pop.style.left = (x + window.scrollX) + "px";
    pop.style.top = (y + window.scrollY) + "px";
  }

  // on a phone the card is a sheet at the bottom: keep the passage visible above it
  function keepAboveSheet(mark) {
    var rects = passageRects(mark);
    var bottom = Math.max.apply(null, rects.map(function (r) { return r.bottom; }));
    var top = Math.min.apply(null, rects.map(function (r) { return r.top; }));
    var limit = window.innerHeight - pop.offsetHeight - 12;
    var shift = Math.min(bottom - limit, top - (parseInt(getComputedStyle(document.documentElement).getPropertyValue("--top"), 10) || 56) - 12);
    if (bottom > limit && shift > 0) window.scrollBy(0, shift);
  }

  function hidePop(returnFocus) {
    if (!pop || pop.hidden) return;
    pop.hidden = true;
    setActive(null);
    if (returnFocus && popMark && document.body.contains(popMark)) popMark.focus({ preventScroll: true });
    popMark = null;
    popMode = "";
  }

  function setupPopover() {
    pop = h("div", { class: "pop", id: "pop", role: "dialog", "aria-modal": "false", "aria-label": "Why this passage was flagged", tabindex: "-1", hidden: true });
    document.body.appendChild(pop);
    var out = $("#reader-out");
    out.addEventListener("pointerover", function (e) {
      var m = e.target.closest && e.target.closest("mark.cx");
      if (!m || e.pointerType !== "mouse" || popMode === "pinned") return;
      clearTimeout(hideTimer);
      if (popMark !== m) showPop(m, "peek", e);
    });
    out.addEventListener("pointerout", function (e) {
      var m = e.target.closest && e.target.closest("mark.cx");
      if (!m || e.pointerType !== "mouse" || popMode !== "peek") return;
      if (e.relatedTarget && m.contains(e.relatedTarget)) return;
      hideTimer = setTimeout(function () { hidePop(); }, 220);
    });
    pop.addEventListener("pointerenter", function () { clearTimeout(hideTimer); });
    pop.addEventListener("pointerleave", function () { if (popMode === "peek") hideTimer = setTimeout(function () { hidePop(); }, 220); });
    out.addEventListener("click", function (e) {
      var m = e.target.closest && e.target.closest("mark.cx");
      if (!m) return;
      if (popMode === "pinned" && popMark === m) { hidePop(); return; }
      showPop(m, "pinned", e);
    });
    out.addEventListener("keydown", function (e) {
      var m = e.target.closest && e.target.closest("mark.cx");
      if (m && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); showPop(m, "pinned", null, true); }
    });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") { hidePop(true); hideTip(); } });
    document.addEventListener("pointerdown", function (e) {
      if (pop.hidden || popMode !== "pinned") return;
      if (pop.contains(e.target) || (e.target.closest && e.target.closest("mark.cx"))) return;
      hidePop();
    });
    window.addEventListener("scroll", function () { if (popMode === "peek") hidePop(); hideTip(); }, { passive: true });
    window.addEventListener("resize", function () { hidePop(); });
  }

  // ------------------------------------------------------------------ plot holes

  function renderHoles() {
    var box = $("#holes"), ex = (S.ex && S.ex.examples) || [], js = (S.ex && S.ex.judges) || judges();
    if (!ex.length) {
      box.replaceChildren(h("div", { class: "empty-box" },
        h("p", null, "No passage has been flagged by both judges yet."),
        h("p", { class: "muted", style: "margin:0" }, "One appears here when both judges have read a chapter and both counted a contradiction in the same words.")));
      return;
    }
    var rail = h("ul", { class: "rail", tabindex: "0", "aria-label": "Plot holes, " + ex.length + " passages. Scroll sideways for more." });
    ex.forEach(function (e) {
      var br = e.breaks || {};
      var breaks = br.kind === "planted"
        ? h("div", { class: "breaks" }, h("span", { class: "lab" }, "It breaks ", h("span", { class: "factid" }, br.id), " in the brief"), h("span", { class: "fact" }, br.text))
        : h("div", { class: "breaks" }, h("span", { class: "lab" }, br.ch ? "It breaks what chapter " + br.ch + " said" : "It breaks an earlier chapter"), h("span", { class: "earlier" }, quoted(br.quote || br.text)));
      rail.appendChild(h("li", null, h("article", { class: "hole" },
        h("div", { class: "hole-meta" }, h("span", { class: "model" }, e.model), h("span", { class: "chip" }, h("span", { class: "key " + MODE_KEY[e.mode], "aria-hidden": "true" }), MODE_LABEL[e.mode])),
        h("p", { class: "hole-book" }, e.title + ", chapter " + e.chapter),
        h("blockquote", null, h("mark", null, quoted(e.quote))),
        breaks,
        h("ul", { class: "reasons" }, (e.reasons || []).map(function (r) { return h("li", null, h("b", null, js[r.judge] + ": "), r.why); })),
        h("a", { class: "go", href: e.link }, "Read it in context →"))));
    });
    var prev = h("button", { type: "button", "aria-label": "Previous passages" }, "←");
    var next = h("button", { type: "button", "aria-label": "Next passages" }, "→");
    function step(dir) {
      var card = rail.querySelector("li");
      var w = card ? card.getBoundingClientRect().width + 16 : 300;
      rail.scrollBy({ left: dir * w * Math.max(1, Math.floor(rail.clientWidth / w)), behavior: "smooth" });
    }
    prev.addEventListener("click", function () { step(-1); });
    next.addEventListener("click", function () { step(1); });
    function sync() {
      prev.disabled = rail.scrollLeft <= 2;
      next.disabled = rail.scrollLeft + rail.clientWidth >= rail.scrollWidth - 2;
    }
    rail.addEventListener("scroll", sync, { passive: true });
    var bar = h("div", { class: "rail-bar" },
      h("p", null, plural(ex.length, "passage") + (S.ex.candidates > ex.length ? ", the most striking of " + fInt(S.ex.candidates) : "")),
      h("div", { class: "rail-btns" }, prev, next));
    box.replaceChildren(bar, rail);
    requestAnimationFrame(sync);
  }

  // ------------------------------------------------------------------ method, footer

  function renderMethodBits() {
    var js = judges();
    if (js.length) $("#judge-names").textContent = ", " + andList(js) + ",";
    var models = S.lb.models.map(function (m) { return m.name; });
    var both = js.filter(function (j) { return models.indexOf(j) >= 0; });
    if (both.length) {
      $("#limit-judges").textContent = andList(both) + (both.length > 1 ? " judge the books and also write books in the table." : " judges the books and also writes books in the table.") +
        " Each judge's own counts are in the data files, so a home advantage can be checked.";
    }
    var btn = $("#copy-bib");
    btn.addEventListener("click", function () {
      var t = $("#bibtex").textContent;
      var done = function () { btn.textContent = "Copied"; setTimeout(function () { btn.textContent = "Copy BibTeX"; }, 1800); };
      if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(t).then(done, function () { selectText($("#bibtex")); });
      else selectText($("#bibtex"));
    });
  }

  function selectText(el) {
    var r = document.createRange();
    r.selectNodeContents(el);
    var s = window.getSelection();
    s.removeAllRanges();
    s.addRange(r);
  }

  function renderFooter() {
    var g = S.lb.generated;
    if (!g) return;
    var d = new Date(g);
    $("#built-line").textContent = "Data built " + fDate(g) + " at " + d.toISOString().slice(11, 16) + " UTC.";
  }

  // ------------------------------------------------------------------ start

  function loadError() {
    $("#tiles").replaceChildren();
    var el = $("#load-error");
    el.hidden = false;
    el.className = "notice";
    el.textContent = "The results could not be loaded. If you opened this file from disk, serve the folder instead, for example with: python3 -m http.server --directory site";
    $("#lb-body").replaceChildren(h("tr", null, h("td", { colspan: "9", class: "na", style: "text-align:left" }, "No data loaded.")));
    $("#reader-out").replaceChildren(h("p", { class: "muted" }, "No data loaded."));
  }

  function init() {
    tip = $("#tip");
    var o = { cache: "no-cache" };
    Promise.all([fetchJSON(DATA + "leaderboard.json", o), fetchJSON(DATA + "index.json", o), fetchJSON(DATA + "examples.json", o)])
      .then(function (r) {
        S.lb = r[0]; S.idx = r[1]; S.ex = r[2];
        renderHero();
        setupLeaderboard();
        renderLeaderboard();
        renderJudgesLine();
        drawCharts();
        watchCharts();
        renderHoles();
        renderMethodBits();
        renderFooter();
        setupPopover();
        setupReader();
        setupHashLinks();
        startReader();
        window.addEventListener("hashchange", function () { var rt = parseRoute(); if (rt) openRoute(rt); });
        if (location.hash && !parseRoute()) {
          var t = document.getElementById(decodeURIComponent(location.hash.slice(1)));
          if (t) t.scrollIntoView();
        }
      })
      .catch(function (err) {
        if (window.console) console.error(err);
        loadError();
      });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
