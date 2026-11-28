/* Patient page: card, self-check, doctor view. All card data goes in as text. */
"use strict";
(function () {
  const el = BP.el;
  const root = document.getElementById("app");
  const cardId = decodeURIComponent(location.pathname.split("/").filter(Boolean).pop() || "");

  /* Small page chrome labels per language. Not part of the sentence templates; unreviewed. */
  const LABELS = {
    en: { play: "Play all", stop: "Stop", share: "Share", check: "Check yourself", doctor: "For doctor", back: "Back",
          done: "Done", copied: "Link copied", play_item: "Play medicine", repeat: "Play",
          slots: { morning: "Morning", afternoon: "Afternoon", evening: "Evening", night: "Night" } },
    hi: { play: "सब सुनें", stop: "रोकें", share: "साझा करें", check: "खुद जाँचें", doctor: "डॉक्टर के लिए", back: "वापस",
          done: "हो गया", copied: "लिंक कॉपी हुआ", play_item: "यह दवा सुनें", repeat: "सुनें",
          slots: { morning: "सुबह", afternoon: "दोपहर", evening: "शाम", night: "रात" } },
    mr: { play: "सर्व ऐका", stop: "थांबा", share: "शेअर करा", check: "स्वतः तपासा", doctor: "डॉक्टरांसाठी", back: "मागे",
          done: "झाले", copied: "लिंक कॉपी झाली", play_item: "हे औषध ऐका", repeat: "ऐका",
          slots: { morning: "सकाळ", afternoon: "दुपार", evening: "संध्याकाळ", night: "रात्र" } },
    bn: { play: "সব শুনুন", stop: "থামুন", share: "শেয়ার", check: "নিজে যাচাই", doctor: "ডাক্তারের জন্য", back: "ফিরে যান",
          done: "হয়েছে", copied: "লিংক কপি হয়েছে", play_item: "এই ওষুধ শুনুন", repeat: "শুনুন",
          slots: { morning: "সকাল", afternoon: "দুপুর", evening: "সন্ধ্যা", night: "রাত" } }
  };
  const FOOD_EN = { empty_stomach: "empty stomach", before: "before food", after: "after food", with: "with food" };
  const SOURCE_EN = {
    clinician: "Entered at the clinic",
    family_confirmed: "Entered by family, confirmed by read-back",
    family_unconfirmed: "Entered by family from memory, not confirmed"
  };

  let card = null;
  let L = LABELS.en;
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
    show([el("p", { class: "q-text", lang: "hi", text: "यह पर्ची नहीं मिली।" }),
          el("p", { class: "q-text", lang: "en", text: "This card was not found." })]);
  }

  /* ------------------------------------------------------------ card view */

  function itemOf(n) { return card.items.find(function (i) { return i.n === n; }); }
  function linesOf(n) {
    const s = card.sentences.find(function (x) { return x.n === n; });
    return s ? s.lines : [];
  }

  function medicineCard(item) {
    const lines = linesOf(item.n);
    const head = [el("div", { class: "num", text: String(item.n) })];
    const names = [];
    if (item.name_heard) names.push(el("div", { class: "name", text: item.name_heard }));
    if (item.generic) names.push(el("div", { class: "generic", text: item.generic }));
    head.push(el("div", { class: "names" }, names));
    const playBtn = el("button", { type: "button", class: "med-play", "aria-label": L.play_item + " " + item.n });
    playBtn.appendChild(BP.icon("play"));
    playBtn.dataset.n = String(item.n);
    head.push(playBtn);

    const parts = [el("div", { class: "med-head" }, head)];
    if (item.special) {
      parts.push(el("div", { class: "extras" }, [BP.icon("question")]));
    } else if (item.as_needed) {
      parts.push(el("div", { class: "extras" }, [BP.icon("hand")]));
    } else {
      parts.push(BP.dayStrip(item));
      const extras = [];
      if (item.food && (item.not_said || []).indexOf("food") < 0) extras.push(el("span", { class: "extra" }, [BP.icon("food_" + item.food)]));
      if (item.duration_days !== null && item.duration_days !== undefined) {
        extras.push(el("span", { class: "extra" }, [BP.icon("calendar"), el("span", { text: String(item.duration_days) })]));
      } else if (item.continue) {
        extras.push(el("span", { class: "extra" }, [BP.icon("loop")]));
      }
      if (extras.length) parts.push(el("div", { class: "extras" }, extras));
    }
    parts.push(el("div", { class: "lines", lang: card.language }, lines.map(function (t) { return el("p", { text: t }); })));
    const node = el("section", { class: "med", "data-n": String(item.n) }, parts);
    return node;
  }

  function renderCard() {
    const lang = card.language;
    const unconfirmed = card.source === "family_unconfirmed";
    const nodes = [];
    if (unconfirmed) {
      nodes.push(el("div", { class: "banner amber caution", lang: lang }, [BP.icon("caution"), el("span", { text: card.opening })]));
    } else {
      nodes.push(el("p", { class: "opening", lang: lang, text: card.opening }));
    }

    const playAll = el("button", { type: "button", class: "primary big-btn", "aria-label": L.play });
    const noVoice = el("p", { class: "banner amber novoice hidden", lang: lang, text: card.ui.no_voice });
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
    const actions = el("div", { class: "actions" }, acts);
    if (acts.length < 3) actions.style.gridTemplateColumns = "repeat(" + acts.length + ", 1fr)";
    nodes.push(actions, toast);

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
      playAll.replaceChildren(BP.icon(on ? "stop" : "play"), el("span", { text: on ? L.stop : L.play }));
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
        onEnd: function () { setPlaying(false); }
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
    return el("button", { type: "button", onclick: handler }, [BP.icon(iconName), el("span", { text: label })]);
  }

  function share(toast) {
    const url = location.origin + "/c/" + encodeURIComponent(cardId);
    function say(text) {
      toast.textContent = text;
      toast.classList.remove("hidden");
      setTimeout(function () { toast.classList.add("hidden"); }, 3000);
    }
    if (navigator.share) {
      navigator.share({ title: "BolParchi", url: url }).catch(function () {});
      return;
    }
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

    function drawQuestion() {
      const q = card.check[idx];
      chosen = new Set();
      const buttons = BP.SLOT_KEYS.map(function (key) {
        const b = el("button", { type: "button", class: "slotbtn", "aria-pressed": "false", "aria-label": L.slots[key] },
          [BP.icon(key), el("span", { text: L.slots[key] })]);
        b.addEventListener("click", function () {
          if (busy) return;
          if (chosen.has(key)) chosen.delete(key); else chosen.add(key);
          b.setAttribute("aria-pressed", chosen.has(key) ? "true" : "false");
        });
        return b;
      });
      const done = el("button", { type: "button", class: "primary big-btn", "aria-label": L.done, onclick: function () { submit(q); } },
        [BP.icon("tick"), el("span", { text: L.done })]);
      const replay = el("button", { type: "button", "aria-label": L.repeat, onclick: function () { if (!busy) speak([q.question]); } }, [BP.icon("play")]);
      show([
        el("div", { class: "q-head" }, [
          el("div", { class: "num", text: String(q.n) }),
          el("div", { class: "names" }, [BP.icon("question")]),
          replay
        ]),
        el("p", { class: "q-text", lang: card.language, text: q.question }),
        el("div", { class: "slots" }, buttons),
        done,
        el("button", { type: "button", class: "back", onclick: renderCard }, [BP.icon("play"), el("span", { text: L.back })])
      ]);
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
        drawQuestion();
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
        return el("div", { class: "sum-item" }, [el("div", { class: "num small", text: String(q.n) }), results[i] ? BP.icon("tick") : null]);
      });
      show([
        el("div", { class: "summary" }, marks),
        el("button", { type: "button", class: "primary big-btn", onclick: renderCard }, [el("span", { text: L.back })])
      ]);
    }

    drawQuestion();
  }

  /* ------------------------------------------------------------ doctor view */

  function renderDoctor() {
    const date = String(card.created_at || "").slice(0, 10);
    const head = [el("h2", { text: "Medicines as told on " + date })];
    if (card.clinic_name) head.push(el("p", { text: card.clinic_name }));
    head.push(el("p", { text: SOURCE_EN[card.source] || card.source }));

    const cols = ["#", "Brand", "Generic", "Strength", "Amount", "M-A-E-N", "Food", "Duration"];
    const rows = card.items.map(function (it) {
      const times = it.special ? "special" : it.as_needed ? "as needed" + (it.as_needed_reason ? " (" + it.as_needed_reason + ")" : "")
        : BP.SLOT_KEYS.map(function (k) { return it.slots[k] ? "1" : "0"; }).join("-");
      const amount = it.amount === null || it.amount === undefined ? "" : String(it.amount) + (it.unit ? " " + it.unit : "");
      const duration = it.duration_days !== null && it.duration_days !== undefined ? it.duration_days + " days" : it.continue ? "continue" : "";
      const food = it.food && (it.not_said || []).indexOf("food") < 0 ? FOOD_EN[it.food] : "";
      const cells = [String(it.n), it.name_matched || it.name_heard || "", it.generic || "", it.strength || "", amount, times, food, duration];
      return el("tr", {}, cells.map(function (c) { return el("td", { text: c }); }));
    });
    const table = el("table", {}, [
      el("thead", {}, [el("tr", {}, cols.map(function (c) { return el("th", { text: c }); }))]),
      el("tbody", {}, rows)
    ]);

    show([el("div", { class: "doc", lang: "en" }, [
      el("div", {}, head),
      el("div", { class: "tablewrap" }, [table]),
      el("p", { class: "said", text: "Speaker said: " + (card.source_text || "") }),
      el("p", { class: "notice", text: "This card relays what the patient was told. It is not a prescription." }),
      el("button", { type: "button", class: "back", onclick: renderCard }, [el("span", { text: "Back" })])
    ])]);
  }

  /* ------------------------------------------------------------ start */

  BP.api("/api/cards/" + encodeURIComponent(cardId)).then(function (data) {
    card = data;
    L = LABELS[card.language] || LABELS.en;
    document.documentElement.lang = card.language;
    renderCard();
  }).catch(notFound);
})();
