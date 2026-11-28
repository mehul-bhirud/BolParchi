/* Speaker app: who is speaking, dictate, review, hand-off (docs/05-ux-spec.md S0-S3). */
"use strict";

(function () {
  const $ = function (id) { return document.getElementById(id); };
  const el = BP.el;
  const ROLE_KEY = "bp_role";
  const UNITS = ["tablet", "capsule", "ml", "spoon", "drops", "puff", "application"];
  const FOODS = [["", "Not said"], ["empty_stomach", "Empty stomach"], ["before", "Before food"], ["after", "After food"], ["with", "With food"]];
  const REASONS = [["", "Any need"], ["fever", "Fever"], ["pain", "Pain"], ["acidity", "Acidity"], ["cough", "Cough"], ["vomiting", "Vomiting"]];
  const SLOT_LABELS = { morning: "Morning", afternoon: "Afternoon", evening: "Evening", night: "Night" };

  const state = {
    role: null, text: "", items: [], unused: [], language: null,
    edits: 0, startedAt: null, config: null, card: null, preview: null,
  };

  // ------------------------------------------------------------ storage (role only)
  function readRole() { try { return localStorage.getItem(ROLE_KEY); } catch (e) { return null; } }
  function writeRole(role) { try { localStorage.setItem(ROLE_KEY, role); } catch (e) { /* private mode */ } }

  function show(id) {
    ["s0", "s1", "s2", "s3"].forEach(function (s) { $(s).classList.toggle("hidden", s !== id); });
    window.scrollTo(0, 0);
  }

  // ------------------------------------------------------------ blocking checks (mirror of the server)
  function problems(item) {
    const out = [];
    if (item.match_status === "ambiguous") out.push("name_ambiguous");
    if (item.special) return out;
    const said = function (f) { return item.not_said.indexOf(f) === -1; };
    const anySlot = BP.SLOT_KEYS.some(function (k) { return item.slots[k]; });
    if (item.amount === null && said("amount")) out.push("amount_missing");
    if (item.amount !== null && !item.unit && said("unit")) out.push("unit_missing");
    if (!anySlot && !item.as_needed && said("slots")) out.push("timing_missing");
    if (item.duration_days === null && !item.continue && !item.as_needed && said("duration_days")) out.push("duration_missing");
    return out;
  }
  function allClear() { return state.items.length > 0 && state.items.every(function (it) { return problems(it).length === 0; }); }

  // "Not said" only stands while the field is empty; filling the field withdraws it.
  function clearFilledNotSaid(item) {
    const filled = { amount: item.amount !== null, unit: Boolean(item.unit),
      slots: BP.SLOT_KEYS.some(function (k) { return item.slots[k]; }), food: Boolean(item.food),
      duration_days: item.duration_days !== null };
    item.not_said = item.not_said.filter(function (f) { return !filled[f]; });
  }

  function touched() {
    state.edits += 1;
    state.items.forEach(clearFilledNotSaid);
    renderRows();
    schedulePreview();
  }

  // ------------------------------------------------------------ S0 / S1
  function setRole(role) {
    state.role = role;
    writeRole(role);
    const doctor = role === "doctor";
    $("role-label").textContent = doctor ? "doctor" : "family";
    $("s1-lead").textContent = doctor
      ? "Tell the patient the medicines. Say it once; this writes the card."
      : "Repeat the medicines back to the doctor or chemist. They only need to listen.";
    $("family-helper").classList.toggle("hidden", doctor);
    $("confirm-doctor").classList.toggle("hidden", !doctor);
    $("confirm-family").classList.toggle("hidden", doctor);
    show("s1");
    $("dictation").focus();
  }

  document.querySelectorAll("[data-role]").forEach(function (b) {
    b.addEventListener("click", function () { setRole(b.getAttribute("data-role")); });
  });
  $("change-role").addEventListener("click", function () { show("s0"); });

  const dictation = $("dictation");
  dictation.addEventListener("input", function () {
    if (!state.startedAt) state.startedAt = Date.now();
  });
  dictation.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey) && dictation.value.trim()) makeCard();
  });

  const Recognition = BP.recognition();
  if (Recognition) {
    const mic = $("mic");
    mic.classList.remove("hidden");
    let listening = null;
    mic.addEventListener("click", function () {
      if (listening) { listening.stop(); return; }
      const rec = new Recognition();
      rec.lang = "hi-IN";
      rec.interimResults = false;
      rec.onresult = function (event) {
        const heard = Array.from(event.results).map(function (r) { return r[0].transcript; }).join(" ");
        dictation.value = (dictation.value.trim() + " " + heard).trim();
        dictation.dispatchEvent(new Event("input"));
      };
      rec.onend = function () { listening = null; mic.lastChild.textContent = "Use browser mic"; };
      rec.onerror = rec.onend;
      listening = rec;
      mic.lastChild.textContent = "Listening… tap to stop";
      rec.start();
    });
  }

  async function makeCard() {
    const button = $("make-card");
    // Checked at click time: some dictation tools insert text without firing "input".
    if (!dictation.value.trim()) {
      $("s1-error").textContent = "Speak or type the medicines first.";
      $("s1-error").classList.remove("hidden");
      dictation.focus();
      return;
    }
    if (!state.startedAt) state.startedAt = Date.now();
    button.disabled = true;
    button.textContent = "Reading…";
    $("s1-error").classList.add("hidden");
    try {
      const data = await BP.api("/api/parse", { method: "POST", body: { text: dictation.value } });
      state.text = dictation.value;
      state.items = data.items;
      state.unused = data.unused;
      state.preview = null;
      renderReview();
      show("s2");
    } catch (err) {
      $("s1-error").textContent = "Could not read the text: " + err.message;
      $("s1-error").classList.remove("hidden");
    } finally {
      button.textContent = "Make card";
      button.disabled = false;
    }
  }
  $("make-card").addEventListener("click", makeCard);

  // ------------------------------------------------------------ S2 review
  function renderSaid() {
    const box = $("said-text");
    box.textContent = "";
    let rest = state.text;
    state.unused.forEach(function (run) {
      const first = run.split(" ")[0];
      const at = rest.indexOf(first);
      if (at === -1) return;
      box.appendChild(document.createTextNode(rest.slice(0, at)));
      const words = run.split(" ");
      let end = at;
      words.forEach(function (w) { const i = rest.indexOf(w, end); if (i !== -1) end = i + w.length; });
      box.appendChild(el("mark", { text: rest.slice(at, end) }));
      rest = rest.slice(end);
    });
    box.appendChild(document.createTextNode(rest));

    const unused = $("unused");
    unused.textContent = "";
    unused.classList.toggle("hidden", state.unused.length === 0);
    if (state.unused.length) {
      unused.appendChild(el("p", { class: "banner amber", text: "Not used — these words did not go into any medicine. Check nothing important was missed." }));
      unused.appendChild(el("div", { class: "chips" }, state.unused.map(function (run, i) {
        return el("span", { class: "chip" }, [run, el("button", { text: "Ignore", "aria-label": "Ignore " + run, onclick: function () {
          state.unused.splice(i, 1); state.edits += 1; renderSaid();
        } })]);
      })));
    }
  }

  function numberInput(value, step, min, max, onChange, label) {
    return el("input", { type: "number", step: step, min: min, max: max, value: value === null ? "" : value, "aria-label": label,
      onchange: function (e) {
        const v = e.target.value === "" ? null : Number(e.target.value);
        onChange(v === null || isNaN(v) ? null : v);
      } });
  }

  function select(options, value, onChange, label) {
    return el("select", { "aria-label": label, onchange: function (e) { onChange(e.target.value || null); } },
      options.map(function (o) { return el("option", { value: o[0], text: o[1], selected: (value || "") === o[0] }); }));
  }

  function notSaidButton(item, field) {
    return el("button", { class: "notsaid", text: "Not said", onclick: function () {
      if (item.not_said.indexOf(field) === -1) item.not_said.push(field);
      touched();
    } });
  }

  function field(label, flagged, children) {
    return el("div", { class: "field" + (flagged ? " flagged" : "") }, [el("span", { class: "label", text: label })].concat(children));
  }

  function rowFor(item, index) {
    const p = problems(item);
    const nameInput = el("input", { type: "text", value: item.name_heard, "aria-label": "Medicine " + item.n + " name",
      onchange: function (e) {
        item.name_heard = e.target.value.trim(); item.name_core = item.name_heard;
        item.name_matched = null; item.generic = null; item.match_status = "unmatched"; item.match_options = [];
        item.strength = null;
        touched();
      } });
    const tags = [];
    if (item.match_status === "matched" && item.generic) tags.push(el("span", { class: "tag", text: item.generic }));
    if (item.match_status === "unmatched") tags.push(el("span", { class: "tag", text: "Spelled as heard" }));
    if (item.special) tags.push(el("span", { class: "tag amber", text: "Special schedule: patient will be told to ask their doctor or chemist" }));

    let chooser = null;
    if (item.match_status === "ambiguous") {
      chooser = field("Which medicine did you mean?", true, item.match_options.map(function (brand) {
        return el("button", { text: brand, onclick: async function () {
          item.name_matched = brand; item.match_status = "matched";
          try {
            const r = await BP.api("/api/drugs?q=" + encodeURIComponent(brand));
            const hit = r.results.find(function (d) { return d.brand === brand; });
            item.generic = hit ? hit.generic : null;
          } catch (e) { item.generic = null; }
          touched();
        } });
      }));
    }

    const timeButtons = el("div", { class: "times" }, BP.SLOT_KEYS.map(function (k) {
      return el("button", { "aria-pressed": item.slots[k] ? "true" : "false", onclick: function () {
        item.slots[k] = !item.slots[k];
        if (k === "night" && !item.slots.night) item.bedtime = false;
        touched();
      } }, [BP.icon(k), SLOT_LABELS[k]]);
    }));

    const amountFlag = p.indexOf("amount_missing") !== -1;
    const unitFlag = p.indexOf("unit_missing") !== -1;
    const timeFlag = p.indexOf("timing_missing") !== -1;
    const durFlag = p.indexOf("duration_missing") !== -1;

    const children = [
      el("div", { class: "med-head" }, [el("div", { class: "bignum", text: String(item.n) }), nameInput,
        el("button", { text: "Remove", "aria-label": "Remove medicine " + item.n, onclick: function () {
          state.items.splice(index, 1);
          state.items.forEach(function (it, i) { it.n = i + 1; });
          touched();
        } })]),
      el("div", {}, tags),
      chooser,
    ];
    if (!item.special) {
      children.push(
        field(amountFlag ? "How much — not said" : unitFlag ? "Unit — not said" : "How much", amountFlag || unitFlag, [
          numberInput(item.amount, 0.5, 0.5, 100, function (v) { item.amount = v; }, "Amount"),
          select([["", "Unit…"]].concat(UNITS.map(function (u) { return [u, u]; })), item.unit, function (v) { item.unit = v; item.unit_source = v ? "speaker" : null; touched(); }, "Unit"),
          item.unit_source === "list" ? el("span", { class: "tag", text: "from list" }) : null,
          amountFlag ? notSaidButton(item, "amount") : null,
          unitFlag ? notSaidButton(item, "unit") : null,
        ]),
        field(timeFlag ? "When — not said" : "When", timeFlag, [timeButtons, timeFlag ? notSaidButton(item, "slots") : null,
          item.slots.night ? el("label", { class: "check" }, [el("input", { type: "checkbox", checked: item.bedtime, onchange: function (e) { item.bedtime = e.target.checked; touched(); } }), "Before sleeping"]) : null]),
        field("Food", false, [select(FOODS, item.food, function (v) { item.food = v; touched(); }, "Food")]),
        field(durFlag ? "Days — not said" : "Days", durFlag, [
          numberInput(item.duration_days, 1, 1, 365, function (v) { item.duration_days = v === null ? null : Math.round(v); }, "Days"),
          el("label", { class: "check" }, [el("input", { type: "checkbox", checked: item.continue, onchange: function (e) { item.continue = e.target.checked; touched(); } }), "Continue, no end date"]),
          durFlag ? notSaidButton(item, "duration_days") : null,
        ]),
        field("Only when needed", false, [
          el("label", { class: "check" }, [el("input", { type: "checkbox", checked: item.as_needed, onchange: function (e) { item.as_needed = e.target.checked; touched(); } }), "As needed"]),
          item.as_needed ? select(REASONS, item.as_needed_reason, function (v) { item.as_needed_reason = v; touched(); }, "Reason") : null,
          item.as_needed ? el("span", {}, ["Max per day ", numberInput(item.max_per_day, 1, 1, 12, function (v) { item.max_per_day = v === null ? null : Math.round(v); }, "Maximum per day")]) : null,
        ])
      );
    }
    // number inputs commit on change, then re-render
    children.forEach(function (c) {
      if (c) c.querySelectorAll && c.querySelectorAll("input[type=number]").forEach(function (inp) { inp.addEventListener("change", touched); });
    });
    return el("article", { class: "med-row" + (p.length ? " attention" : ""), "aria-label": "Medicine " + item.n }, children);
  }

  function renderRows() {
    const rows = $("rows");
    rows.textContent = "";
    state.items.forEach(function (item, i) { rows.appendChild(rowFor(item, i)); });
    const ready = allClear() && state.language;
    ["confirm", "confirm-yes", "confirm-memory"].forEach(function (id) { $(id).disabled = !ready; });
  }

  function renderLanguages() {
    const box = $("languages");
    box.textContent = "";
    state.config.languages.forEach(function (lang) {
      box.appendChild(el("button", { lang: lang.code, "aria-pressed": state.language === lang.code ? "true" : "false",
        onclick: function () { state.language = lang.code; renderLanguages(); renderRows(); schedulePreview(); } },
        [lang.name_native, lang.reviewed ? null : el("span", { class: "tag", lang: "en", text: "unreviewed" })]));
    });
  }

  function renderReview() {
    $("said-text").setAttribute("lang", "");
    renderSaid();
    renderLanguages();
    renderRows();
    schedulePreview();
  }

  let previewTimer = null;
  function schedulePreview() {
    clearTimeout(previewTimer);
    previewTimer = setTimeout(loadPreview, 250);
  }

  async function loadPreview() {
    const panel = $("preview");
    if (!state.language || !allClear()) { panel.classList.add("hidden"); state.preview = null; return; }
    try {
      state.preview = await BP.api("/api/preview", { method: "POST", body: {
        items: state.items, language: state.language, source: sourceFor("yes"), private: $("private").checked } });
    } catch (err) {
      // e.g. a name that is not a medicine name: say so and block Confirm until fixed.
      panel.classList.add("hidden");
      state.preview = null;
      $("s2-error").textContent = "Fix this before confirming: " + err.message;
      $("s2-error").classList.remove("hidden");
      ["confirm", "confirm-yes", "confirm-memory"].forEach(function (id) { $(id).disabled = true; });
      return;
    }
    $("s2-error").classList.add("hidden");
    const body = $("preview-body");
    body.textContent = "";
    const single = state.language === "en";
    const pair = function (line) {
      return el("div", { class: "pair" + (single ? " single" : "") }, [el("span", { lang: state.language, text: line.text }), single ? null : el("span", { class: "en", lang: "en", text: line.english })]);
    };
    body.appendChild(pair(state.preview.opening));
    state.preview.medicines.forEach(function (m) {
      body.appendChild(el("div", { class: "preview-med" }, m.lines.map(pair)));
    });
    body.appendChild(pair(state.preview.closing));
    panel.classList.remove("hidden");
  }

  $("private").addEventListener("change", schedulePreview);
  $("add-row").addEventListener("click", function () {
    state.items.push({ n: state.items.length + 1, name_heard: "", name_core: "", name_matched: null, generic: null,
      match_status: "unmatched", match_options: [], strength: null, form: null, amount: null, unit: null,
      unit_source: null, slots: { morning: false, afternoon: false, evening: false, night: false }, bedtime: false,
      food: null, duration_days: null, continue: false, as_needed: false, as_needed_reason: null, max_per_day: null,
      special: false, source_text: "", flags: [], not_said: [] });
    touched();
  });
  $("speak-again").addEventListener("click", function () { show("s1"); dictation.focus(); });

  function sourceFor(kind) {
    if (state.role === "doctor") return "clinician";
    return kind === "memory" ? "family_unconfirmed" : "family_confirmed";
  }

  async function confirm(kind) {
    const error = $("s2-error");
    error.classList.add("hidden");
    const source = sourceFor(kind);
    const buttons = ["confirm", "confirm-yes", "confirm-memory"].map($);
    if (buttons.some(function (b) { return b.dataset.busy; })) return;   // no double cards
    buttons.forEach(function (b) { b.dataset.busy = "1"; b.disabled = true; });
    try {
      const preview = await BP.api("/api/preview", { method: "POST", body: {
        items: state.items, language: state.language, source: source, private: $("private").checked } });
      const card = await BP.api("/api/cards", { method: "POST", body: {
        source_text: state.text, items: state.items, language: state.language, source: source,
        private: $("private").checked, handoff: $("play-only").checked ? "play_only" : "link", confirmed: true,
        edits: state.edits, seconds_to_confirm: state.startedAt ? Math.round((Date.now() - state.startedAt) / 1000) : 0 } });
      state.card = card;
      state.preview = preview;
      renderHandoff();
      show("s3");
      play();
    } catch (err) {
      error.textContent = "Card not saved. Try again. (" + err.message + ")";
      error.classList.remove("hidden");
    } finally {
      buttons.forEach(function (b) { delete b.dataset.busy; });
      renderRows();
    }
  }
  $("confirm").addEventListener("click", function () { confirm("yes"); });
  $("confirm-yes").addEventListener("click", function () { confirm("yes"); });
  $("confirm-memory").addEventListener("click", function () { confirm("memory"); });

  // ------------------------------------------------------------ S3 hand-off
  function renderHandoff() {
    const card = state.card;
    const linked = Boolean(card.short_code);
    $("handoff-link").classList.toggle("hidden", !linked);
    const qr = $("qr");
    qr.textContent = "";
    if (linked) {
      qr.appendChild(el("img", { src: "/api/cards/" + card.id + "/qr.svg", alt: "QR code for the patient's card", width: 240, height: 240 }));
      $("short-code").textContent = card.short_code;
      $("code-url").textContent = window.location.origin + "/k/" + card.short_code;
      $("open-card").href = "/c/" + card.id;
    }
    $("print").href = "/c/" + card.id + "/print#print";
    $("number-reminder").classList.toggle("banner", true);
    const box = $("handoff-preview");
    box.textContent = "";
    state.preview.medicines.forEach(function (m, i) {
      const item = state.items[i];
      box.appendChild(el("div", { class: "preview-med", id: "hp-" + i }, [
        el("div", { class: "med-head" }, [el("div", { class: "bignum", text: String(m.n) }),
          el("strong", { text: $("private").checked ? "" : item.name_heard })]),
        item.special || item.as_needed ? null : BP.dayStrip(item),
      ].concat(m.lines.map(function (l) { return el("p", { lang: state.language, text: l.text }); }))));
    });
  }

  async function play() {
    const lang = state.language;
    const ok = await BP.canSpeak(lang);
    const note = $("no-voice");
    if (!ok) {
      // Shown to the speaker, so in English: they may not read the patient's language.
      const name = (state.config.languages.find(function (l) { return l.code === lang; }) || {}).name_native || lang;
      note.textContent = "This device has no " + name + " voice. Print the slip, or let the patient play the card on their own phone.";
      note.classList.remove("hidden");
      return;
    }
    note.classList.add("hidden");
    const p = state.preview;
    const groups = [[p.opening.text]].concat(p.medicines.map(function (m) { return m.lines.map(function (l) { return l.text; }); })).concat([[p.closing.text]]);
    BP.speakGroups(groups, lang, { onGroup: function (g) {
      document.querySelectorAll("#handoff-preview .preview-med").forEach(function (n, i) { n.classList.toggle("speaking", i === g - 1); });
    }, onEnd: function () {
      document.querySelectorAll("#handoff-preview .speaking").forEach(function (n) { n.classList.remove("speaking"); });
    } });
  }
  $("play").addEventListener("click", play);

  $("next").addEventListener("click", function () {
    BP.stop();
    dictation.value = "";
    $("private").checked = false;
    $("play-only").checked = false;
    Object.assign(state, { text: "", items: [], unused: [], language: null, edits: 0, startedAt: null, card: null, preview: null });
    show("s1");
    dictation.focus();
  });

  // ------------------------------------------------------------ start
  (async function start() {
    try { state.config = await BP.api("/api/config"); }
    catch (e) { state.config = { reader_model: false, hosted_tts: false, languages: [{ code: "hi", name_native: "हिन्दी", reviewed: true }, { code: "en", name_native: "English", reviewed: true }] }; }
    const off = [];
    if (!state.config.reader_model) off.push("Smart reading: key not set.");
    if (!state.config.hosted_tts) off.push("Hosted voices: key not set (phone voices are used).");
    $("mode-note").textContent = off.join(" ");
    BP.loadVoices();
    const role = readRole();
    if (role === "doctor" || role === "family") setRole(role); else show("s0");
  })();
})();
