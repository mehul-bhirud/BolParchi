/* Patient page: card, self-check, doctor view. All card data goes in as text. */
"use strict";
(function () {
  const el = BP.el;
  const root = document.getElementById("app");
  const cardId = decodeURIComponent(location.pathname.split("/").filter(Boolean).pop() || "");

  const FOOD_EN = { empty_stomach: "empty stomach", before: "before food", after: "after food", with: "with food" };
  const SOURCE_EN = {
    clinician: "Entered at the clinic",
    family_confirmed: "Entered by family, confirmed by read-back",
    family_unconfirmed: "Entered by family from memory, not confirmed"
  };

  let card = null;
  let L = null;   // page labels, from app/patterns via the card API
  let canSpeak = true;
  let view = 0; /* bumped on every view change so stale async flows stop */

  function record(kind, itemN, correct) {
    const body = { kind: kind };
    if (itemN) body.item_n = itemN;
    if (correct !== undefined) body.correct = correct;
    try { BP.api("/api/cards/" + encodeURIComponent(cardId) + "/events", { method: "POST", body: body }).catch(function () {}); } catch (e) { /* ignore */ }
  }

  function show(nodes) {
    view += 1;
    BP.stop();
    root.replaceChildren.apply(root, nodes);
    window.scrollTo(0, 0);
  }

  function notFound() {
    document.documentElement.lang = "en";
    show([el("div", { class: "sheet empty" }, [
      el("p", { class: "q-text", lang: "hi", text: "यह पर्ची नहीं मिली।" }),
      el("p", { class: "q-text", lang: "en", text: "This card was not found." })])]);
  }

  /* ------------------------------------------------------------ card view */

  function linesOf(n) {
    const s = card.sentences.find(function (x) { return x.n === n; });
    return s ? s.lines : [];
  }

  function chip(children) { return el("span", { class: "chip" }, children); }

  function medicineCard(item) {
    const lines = linesOf(item.n);
    const names = [];
    if (item.name_heard) names.push(el("div", { class: "name", text: item.name_heard }));
    if (item.generic) names.push(el("div", { class: "generic", text: item.generic }));
    const playBtn = el("button", { type: "button", class: "med-play", "aria-label": L.play_item + " " + item.n }, [BP.icon("play", null, "lg")]);
    playBtn.dataset.n = String(item.n);
    const head = [el("div", { class: "med-no lg", text: String(item.n) }), el("div", { class: "names" }, names), playBtn];

    const parts = [el("div", { class: "med-head" }, head)];
    // Chips carry an icon and a short word in the patient's language (from app/patterns "page").
    if (item.special) {
      parts.push(el("div", { class: "chips" }, [chip([BP.icon("question"), el("span", { text: L.special })])]));
    } else if (item.as_needed) {
      parts.push(el("div", { class: "chips" }, [chip([BP.icon("hand"), el("span", { text: L.as_needed })])]));
    } else {
      parts.push(BP.dayStrip(item, L.slots));
      const chips = [];
      if (item.food && (item.not_said || []).indexOf("food") < 0) {
        chips.push(chip([BP.icon("food_" + item.food), el("span", { text: L.food[item.food] })]));
      }
      if (item.duration_days !== null && item.duration_days !== undefined) {
        chips.push(chip([BP.icon("calendar"), el("span", { class: "num",
          text: item.duration_days + " " + (item.duration_days === 1 ? L.day : L.days) })]));
      } else if (item.continue) {
        chips.push(chip([BP.icon("loop"), el("span", { text: L.ongoing })]));
      }
      if (chips.length) parts.push(el("div", { class: "chips" }, chips));
    }
    parts.push(el("div", { class: "lines", lang: card.language }, lines.map(function (t) { return el("p", { text: t }); })));
    return el("section", { class: "med sheet", "data-n": String(item.n) }, parts);
  }

  function cardDate() {
    try {
      const d = new Date(card.created_at);
      if (isNaN(d.getTime())) return "";
      return d.toLocaleDateString(card.language + "-IN", { day: "numeric", month: "short", year: "numeric" });
    } catch (e) { return ""; }
  }

  function renderCard() {
    const lang = card.language;
    const unconfirmed = card.source === "family_unconfirmed";
    const nodes = [];
    nodes.push(el("div", { class: "topbar" }, [
      el("span", { class: "brand" }, [
        el("span", { class: "brand-mark", "aria-hidden": "true" }),
        el("span", { class: "wordmark" }, [el("span", { class: "wm-bol", text: "Bol" }), document.createTextNode("Parchi")])
      ]),
      el("span", { class: "date", text: cardDate() })
    ]));
    if (unconfirmed) {
      nodes.push(el("div", { class: "note note-attention caution", lang: lang }, [BP.icon("caution", null, "lg"), el("span", { text: card.opening })]));
    } else {
      nodes.push(el("h1", { class: "opening", lang: lang, text: card.opening }));
    }
    // Shown, never spoken: the clinic name set on the device that made this card.
    if (card.clinic_name) {
      nodes.push(el("p", { class: "clinic-line" }, [el("span", { lang: lang, text: L.clinic + ": " }), el("b", { text: card.clinic_name })]));
    }

    const playAll = el("button", { type: "button", class: "btn-listen btn-lg btn-block play-all" });
    const noVoice = el("p", { class: "note note-plain novoice hidden", lang: lang, text: card.ui.no_voice });
    nodes.push(playAll, noVoice);

    const list = el("div", { class: "meds" }, card.items.map(medicineCard));
    nodes.push(list);
    nodes.push(el("p", { class: "closing", lang: lang, text: card.closing }));

    const toast = el("p", { class: "toast hidden", role: "status" });
    const acts = [];
    // A play-here-only card has no link worth sharing.
    if (card.handoff !== "play_only") acts.push(actionButton("share", L.share, function () { share(toast); }));
    acts.push(actionButton("tick", L.check, startCheck));
    if (!card.private) acts.push(actionButton("doctor", L.doctor, renderDoctor));
    nodes.push(el("div", { class: "actionbar" }, [toast, el("div", { class: "actions" }, acts)]));

    show(nodes);

    /* speaking state */
    let playing = false;
    function clearHighlight() {
      list.querySelectorAll(".med.speaking").forEach(function (m) { m.classList.remove("speaking"); });
    }
    function highlight(n) {
      clearHighlight();
      const m = list.querySelector('.med[data-n="' + n + '"]');
      if (!m) return;
      m.classList.add("speaking");
      const reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      m.scrollIntoView({ block: "center", behavior: reduce ? "auto" : "smooth" });
    }
    function setPlaying(on) {
      playing = on;
      playAll.replaceChildren(BP.icon(on ? "stop" : "play", null, "xl"), el("span", { text: on ? L.stop : L.play }));
      playAll.classList.toggle("btn-listen", !on);
      playAll.classList.toggle("is-stop", on);
      playAll.setAttribute("aria-label", on ? L.stop : L.play);
      if (!on) clearHighlight();
    }
    setPlaying(false);

    playAll.addEventListener("click", function () {
      if (playing) { BP.stop(); setPlaying(false); return; }
      const groups = [[card.opening]].concat(card.items.map(function (it) { return linesOf(it.n); }), [[card.closing]]);
      const items = card.items;
      record("play_all");
      setPlaying(true);
      BP.speakGroups(groups, lang, {
        onGroup: function (g) { if (g >= 1 && g <= items.length) highlight(items[g - 1].n); else clearHighlight(); },
        onEnd: function (ok) { setPlaying(false); if (ok === false) noVoice.classList.remove("hidden"); }
      });
    });
    list.addEventListener("click", function (ev) {
      const btn = ev.target.closest(".med-play");
      if (!btn) return;
      const n = Number(btn.dataset.n);
      record("play_item", n);
      setPlaying(false);
      highlight(n);
      BP.speakGroups([linesOf(n)], lang, { onEnd: function () { clearHighlight(); } });
    });

    BP.canSpeak(lang).then(function (ok) {
      canSpeak = ok;
      if (ok) return;
      noVoice.classList.remove("hidden");
      playAll.disabled = true;
      list.querySelectorAll(".med-play").forEach(function (b) { b.disabled = true; });
    });
  }

  function actionButton(iconName, label, handler) {
    return el("button", { type: "button", onclick: handler }, [BP.icon(iconName, null, "lg"), el("span", { text: label })]);
  }

  function share(toast) {
    const url = location.origin + "/c/" + encodeURIComponent(cardId);
    function say(text) {
      toast.textContent = text;
      toast.classList.remove("hidden");
      setTimeout(function () { toast.classList.add("hidden"); }, 3000);
    }
    // Phones: the share sheet (WhatsApp is in it). Elsewhere: open WhatsApp with a neutral message.
    // The message never names a medicine.
    if (navigator.share) {
      navigator.share({ title: "BolParchi", text: L.wa_text, url: url }).catch(function () {});
      return;
    }
    const wa = window.open("https://wa.me/?text=" + encodeURIComponent(L.wa_text + " " + url), "_blank", "noopener");
    if (wa) return;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(url).then(function () { say(L.copied); }, function () { say(url); });
    } else {
      say(url);
    }
  }

  /* ------------------------------------------------------------ self-check */

  function startCheck() {
    if (!card.check.length) { renderCard(); return; }
    const results = [];
    let idx = 0;
    let attempt = 1;
    let busy = false;
    let chosen = new Set();

    function speak(lines) { return BP.speakGroups([lines], card.language); }

    function feedbackNote(text, kind) {
      return el("p", { class: "note note-" + kind + " feedback", role: "status", lang: card.language },
        [BP.icon(kind === "ok" ? "tick" : "caution"), el("span", { text: text })]);
    }

    function drawQuestion(retryNote) {
      const q = card.check[idx];
      chosen = new Set();
      const buttons = BP.SLOT_KEYS.map(function (key) {
        const b = el("button", { type: "button", class: "slotbtn", "aria-pressed": "false" },
          [BP.icon(key, null, "lg"), el("span", { text: L.slots[key] }), el("span", { class: "tick" }, [BP.icon("tick")])]);
        b.addEventListener("click", function () {
          if (busy) return;
          if (chosen.has(key)) chosen.delete(key); else chosen.add(key);
          b.setAttribute("aria-pressed", chosen.has(key) ? "true" : "false");
        });
        return b;
      });
      const done = el("button", { type: "button", class: "btn-primary btn-lg btn-block", onclick: function () { submit(q); } },
        [BP.icon("tick", null, "lg"), el("span", { text: L.done })]);
      const replay = el("button", { type: "button", class: "btn-quiet", "aria-label": L.repeat, onclick: function () { if (!busy) speak([q.question]); } },
        [BP.icon("play"), el("span", { text: L.repeat })]);
      const nodes = [el("div", { class: "sheet qcard" }, [
        el("div", { class: "q-head" }, [el("div", { class: "med-no lg", text: String(q.n) }), replay]),
        el("p", { class: "q-text", lang: card.language, text: q.question })
      ])];
      if (retryNote) nodes.push(feedbackNote(retryNote, "attention"));
      nodes.push(el("div", { class: "slots" }, buttons), done,
        el("button", { type: "button", class: "back btn-block", onclick: renderCard }, [el("span", { text: L.back })]));
      show(nodes);
      liveId = view; /* this screen is the live one; leaving it bumps view */
      if (canSpeak) speak([q.question]);
    }

    let liveId = 0;
    function stillHere() { return view === liveId; }

    async function submit(q) {
      if (busy) return;
      const want = q.answer_slots.slice().sort().join(",");
      const got = Array.from(chosen).sort().join(",");
      const correct = want === got;
      if (attempt === 1) {
        record("check", q.n, correct);
        results[idx] = correct;
      }
      busy = true;
      if (correct) {
        if (attempt === 2) results[idx] = true;
        const fb = feedbackNote(card.ui.right, "ok");
        root.querySelector(".slots").before(fb);
        if (canSpeak) await speak([card.ui.right]);
        if (!stillHere()) return;
        next();
      } else if (attempt === 1) {
        if (canSpeak) {
          await speak([card.ui.wrong]);
          if (!stillHere()) return;
          await speak(linesOf(q.n));
          if (!stillHere()) return;
        }
        attempt = 2;
        busy = false;
        drawQuestion(card.ui.wrong);
      } else {
        next();
      }
    }

    function next() {
      idx += 1;
      attempt = 1;
      busy = false;
      if (idx < card.check.length) drawQuestion(); else drawSummary();
    }

    function drawSummary() {
      const marks = card.check.map(function (q, i) {
        return el("div", { class: "sum-item sheet" }, [el("div", { class: "med-no lg", text: String(q.n) }),
          results[i] ? BP.icon("tick", null, "xl") : null]);
      });
      show([
        el("div", { class: "summary" }, marks),
        el("button", { type: "button", class: "btn-primary btn-lg btn-block", onclick: renderCard }, [el("span", { text: L.back })])
      ]);
    }

    drawQuestion();
  }

  /* ------------------------------------------------------------ doctor view */

  function renderDoctor() {
    const date = String(card.created_at || "").slice(0, 10);
    const head = [el("h2", { text: "Medicines as told on " + date })];
    if (card.clinic_name) head.push(el("p", { text: card.clinic_name }));
    head.push(el("p", { class: "src", text: SOURCE_EN[card.source] || card.source }));

    const cols = ["#", "Brand", "Generic", "Strength", "Amount", "M-A-E-N", "Food", "Duration"];
    const rows = card.items.map(function (it) {
      const times = it.special ? "special" : it.as_needed ? "as needed" + (it.as_needed_reason ? " (" + it.as_needed_reason + ")" : "")
        : BP.SLOT_KEYS.map(function (k) { return it.slots[k] ? "1" : "0"; }).join("-");
      const amount = it.amount === null || it.amount === undefined ? "" : String(it.amount) + (it.unit ? " " + it.unit : "");
      const duration = it.duration_days !== null && it.duration_days !== undefined ? it.duration_days + " days" : it.continue ? "continue" : "";
      const food = it.food && (it.not_said || []).indexOf("food") < 0 ? FOOD_EN[it.food] : "";
      const cells = [String(it.n), it.name_matched || it.name_heard || "", it.generic || "", it.strength || "", amount, times, food, duration];
      // data-label lets narrow screens show each row as a labelled block instead of a wide table.
      return el("tr", {}, cells.map(function (c, i) { return el("td", { text: c, "data-label": cols[i] }); }));
    });
    const table = el("table", {}, [
      el("thead", {}, [el("tr", {}, cols.map(function (c) { return el("th", { text: c }); }))]),
      el("tbody", {}, rows)
    ]);

    show([el("div", { class: "doc sheet", lang: "en" }, [
      el("div", { class: "doc-head" }, head),
      el("div", { class: "tablewrap" }, [table]),
      el("p", { class: "said", text: "Speaker said: " + (card.source_text || "") }),
      el("p", { class: "notice", text: "This card relays what the patient was told. It is not a prescription." }),
      el("button", { type: "button", class: "back btn-block", onclick: renderCard }, [el("span", { text: "Back" })])
    ])]);
  }

  /* ------------------------------------------------------------ start */

  BP.api("/api/cards/" + encodeURIComponent(cardId)).then(function (data) {
    card = data;
    L = card.page;
    // Hosted Indian voices when the server has them; else phone voices. Warm only what Play all says.
    BP.useHostedAudio(card.audio, [card.opening].concat(
      card.sentences.reduce(function (all, s) { return all.concat(s.lines); }, []), [card.closing]));
    document.documentElement.lang = card.language;
    renderCard();
  }).catch(notFound);
})();
