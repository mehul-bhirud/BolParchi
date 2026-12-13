/* Speaker app: who is speaking, speak, check, hand over (docs/product/ux-spec.md S0-S3). */
"use strict";

(function () {
  const $ = function (id) { return document.getElementById(id); };
  const el = BP.el;
  const ROLE_KEY = "bp_role";
  const INTRO_KEY = "bp_intro_seen";
  const CLINIC_KEY = "bp_clinic";
  const EXAMPLE = "Pan 40 ek goli subah khali pet 5 din. Azee 500 ek goli raat khane ke baad 3 din. Crocin 650 ek goli bukhar ho to, din mein teen se zyada nahi.";
  const UNITS = [["", "Unit"], ["tablet", "tablet"], ["capsule", "capsule"], ["ml", "ml"], ["spoon", "spoon"], ["drops", "drops"], ["puff", "puff"], ["application", "application"]];
  const FOODS = [["empty_stomach", "Empty stomach"], ["before", "Before food"], ["after", "After food"], ["with", "With food"]];
  const REASONS = [["", "Any need"], ["fever", "Fever"], ["pain", "Pain"], ["acidity", "Acidity"], ["cough", "Cough"], ["vomiting", "Vomiting"]];
  const SLOT_LABELS = { morning: "Morning", afternoon: "Afternoon", evening: "Evening", night: "Night" };
  const PROBLEM_TEXT = {
    name_ambiguous: "choose which medicine", amount_missing: "how much", unit_missing: "the unit",
    timing_missing: "when", duration_missing: "how many days",
  };

  const state = {
    role: null, text: "", items: [], unused: [], language: null,
    edits: 0, startedAt: null, config: null, card: null, preview: null, repeatOf: null, repeatDate: null,
  };

  // ------------------------------------------------------------ storage (role only)
  function readRole() { try { return localStorage.getItem(ROLE_KEY); } catch (e) { return null; } }
  function writeRole(role) { try { localStorage.setItem(ROLE_KEY, role); } catch (e) { /* private mode */ } }
  function readClinic() { try { return localStorage.getItem(CLINIC_KEY) || ""; } catch (e) { return ""; } }
  function writeClinic(v) { try { if (v) localStorage.setItem(CLINIC_KEY, v); else localStorage.removeItem(CLINIC_KEY); } catch (e) { /* private mode */ } }

  // Clinic name: typed once on a doctor's device, shown on its cards, never spoken.
  function renderClinic(editing) {
    const doctor = state.role === "doctor";
    $("clinic-box").classList.toggle("hidden", !doctor);
    const name = readClinic();
    const showForm = doctor && (editing || !name);
    $("clinic-form").classList.toggle("hidden", !showForm);
    $("clinic-show").classList.toggle("hidden", showForm || !name);
    $("clinic-name").textContent = name;
    if (showForm) $("clinic-input").value = name;
  }

  function introSeen() { try { return localStorage.getItem(INTRO_KEY) === "1"; } catch (e) { return false; } }
  function markIntroSeen() { try { localStorage.setItem(INTRO_KEY, "1"); } catch (e) { /* private mode */ } }

  const STEP_OF = { s0: 0, s1: 1, s2: 2, s3: 3 };
  function show(id) {
    ["s0", "s1", "s2", "s3"].forEach(function (s) { $(s).classList.toggle("hidden", s !== id); });
    const step = STEP_OF[id];
    document.body.dataset.screen = id;
    $("steps").classList.toggle("hidden", step === 0);
    document.querySelectorAll("#steps li").forEach(function (li) {
      const n = Number(li.dataset.step);
      li.classList.toggle("current", n === step);
      li.classList.toggle("done", n < step);
      if (n === step) li.setAttribute("aria-current", "step"); else li.removeAttribute("aria-current");
    });
    $("change-role").classList.toggle("hidden", step === 0 || !state.role);
    if (id === "s2") $("rows").querySelectorAll(".med-name").forEach(growToFit);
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
    $("change-role").textContent = doctor ? "Doctor" : "Family";
    $("s1-lead").textContent = doctor
      ? "Tell the patient the medicines as you normally would. The same words write the card."
      : "Repeat the medicines back to the doctor or chemist. They only need to listen and say yes.";
    $("family-helper").classList.toggle("hidden", doctor);
    $("confirm-doctor").classList.toggle("hidden", !doctor);
    $("confirm-family").classList.toggle("hidden", doctor);
    $("intro").classList.toggle("hidden", introSeen());
    renderClinic(false);
    show("s1");
    $("dictation").focus();
  }

  document.querySelectorAll("[data-role]").forEach(function (b) {
    b.addEventListener("click", function () { setRole(b.getAttribute("data-role")); });
  });
  $("change-role").addEventListener("click", function () { show("s0"); });
  $("intro-close").addEventListener("click", function () {
    markIntroSeen();
    $("intro").classList.add("hidden");
    dictation.focus();
  });

  const dictation = $("dictation");
  dictation.addEventListener("input", function () {
    if (!state.startedAt) state.startedAt = Date.now();
    $("s1-error").classList.add("hidden");
  });
  dictation.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) makeCard();
  });
  $("clinic-edit").addEventListener("click", function () { renderClinic(true); $("clinic-input").focus(); });
  $("clinic-form").addEventListener("submit", function (e) {
    e.preventDefault();
    writeClinic($("clinic-input").value.trim().slice(0, 60));
    renderClinic(false);
  });

  // Same medicines as last time: start from an earlier card, change only what is different.
  $("repeat-open").addEventListener("click", function () {
    $("repeat-box").classList.toggle("hidden");
    $("repeat-error").classList.add("hidden");
    if (!$("repeat-box").classList.contains("hidden")) $("repeat-ref").focus();
  });
  $("repeat-cancel").addEventListener("click", function () { $("repeat-box").classList.add("hidden"); });
  $("repeat-box").addEventListener("submit", async function (e) {
    e.preventDefault();
    const ref = $("repeat-ref").value.trim();
    const err = $("repeat-error");
    err.classList.add("hidden");
    if (!ref) { $("repeat-ref").focus(); return; }
    try {
      const data = await BP.api("/api/repeat?ref=" + encodeURIComponent(ref));
      state.items = data.items.map(function (it, i) { return Object.assign({}, it, { n: i + 1, flags: [], not_said: [] }); });
      state.text = "";
      state.unused = [];
      state.repeatOf = data.source_card;
      state.repeatDate = String(data.created_at || "").slice(0, 10);
      state.language = data.language;
      state.startedAt = Date.now();
      state.preview = null;
      $("repeat-box").classList.add("hidden");
      $("repeat-ref").value = "";
      renderReview();
      show("s2");
    } catch (ex) {
      err.textContent = ex.status === 409
        ? "That card was private, so it kept no medicine names. Please speak the medicines."
        : ex.status === 404 ? "No card found with that code or link." : "Could not load the card: " + ex.message;
      err.classList.remove("hidden");
    }
  });

  $("example").addEventListener("click", function () {
    dictation.value = EXAMPLE;
    dictation.dispatchEvent(new Event("input"));
    dictation.focus();
  });

  const Recognition = BP.recognition();
  if (Recognition) {
    const mic = $("mic");
    const micLabel = mic.lastElementChild;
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
      rec.onend = function () { listening = null; micLabel.textContent = "Browser mic"; };
      rec.onerror = rec.onend;
      listening = rec;
      micLabel.textContent = "Listening… tap to stop";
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
      state.repeatOf = null;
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

  // ------------------------------------------------------------ S2 controls
  function stepper(value, step, min, max, onChange, label, emptyText) {
    const shown = el("span", { class: "value" + (value === null ? " empty" : ""), "aria-live": "polite",
      text: value === null ? emptyText : String(value) });
    const set = function (next) { onChange(next); touched(); };
    return el("div", { class: "stepper", role: "group", "aria-label": label }, [
      el("button", { type: "button", "aria-label": "Less " + label.toLowerCase(), disabled: value === null || value <= min,
        onclick: function () { set(Math.max(min, value - step)); } }, [BP.icon("minus")]),
      shown,
      el("button", { type: "button", "aria-label": "More " + label.toLowerCase(),
        onclick: function () { set(value === null ? (step < 1 ? 1 : min) : Math.min(max, value + step)); } }, [BP.icon("plus")]),
    ]);
  }

  function select(options, value, onChange, label) {
    return el("select", { "aria-label": label, onchange: function (e) { onChange(e.target.value || null); } },
      options.map(function (o) { return el("option", { value: o[0], text: o[1], selected: (value || "") === o[0] }); }));
  }

  function pills(options, value, onChange, label, allowNone) {
    return el("div", { class: "pills", role: "group", "aria-label": label }, options.map(function (o) {
      const on = value === o[0];
      return el("button", { type: "button", class: "pill", "aria-pressed": on ? "true" : "false", text: o[1],
        onclick: function () { onChange(on && allowNone ? null : o[0]); touched(); } });
    }));
  }

  function check(label, checked, onChange) {
    return el("label", { class: "inline-check" }, [
      el("input", { type: "checkbox", checked: checked, onchange: function (e) { onChange(e.target.checked); touched(); } }), label]);
  }

  function notSaidButton(item, field) {
    return el("button", { type: "button", class: "notsaid", text: "Not said", onclick: function () {
      if (item.not_said.indexOf(field) === -1) item.not_said.push(field);
      touched();
    } });
  }

  function field(label, flagText, controls, notSaid) {
    return el("div", { class: "field" + (flagText ? " flagged" : "") }, [
      el("div", { class: "field-label" }, [el("span", { text: flagText || label }), notSaid || null]),
      el("div", { class: "field-row" }, controls),
    ]);
  }

  function rowFor(item, index) {
    const p = problems(item);
    const has = function (code) { return p.indexOf(code) !== -1; };

    // A one-line text area that grows, so long brand names wrap instead of being cut off.
    const nameInput = el("textarea", { class: "med-name", rows: "1", text: item.name_heard, placeholder: "Medicine name",
      "aria-label": "Medicine " + item.n + " name", autocomplete: "off", spellcheck: "false",
      oninput: function (e) { growToFit(e.target); },
      onkeydown: function (e) { if (e.key === "Enter") { e.preventDefault(); e.target.blur(); } },
      onchange: function (e) {
        item.name_heard = e.target.value.trim(); item.name_core = item.name_heard;
        item.name_matched = null; item.generic = null; item.match_status = "unmatched"; item.match_options = [];
        item.strength = null;
        touched();
      } });

    const meta = [];
    if (item.match_status === "matched" && item.generic) meta.push(el("span", { class: "tag good", text: item.generic }));
    if (item.match_status === "unmatched" && item.name_heard) meta.push(el("span", { class: "tag", text: "Not in list · spelled as heard" }));
    if (item.special) meta.push(el("span", { class: "tag warn", text: "Special schedule · patient will be told to ask" }));

    const parts = [
      el("div", { class: "med-top" }, [
        el("span", { class: "med-no", text: String(item.n) }), nameInput,
        el("button", { type: "button", class: "med-remove", "aria-label": "Remove medicine " + item.n, onclick: function () {
          state.items.splice(index, 1);
          state.items.forEach(function (it, i) { it.n = i + 1; });
          touched();
        } }, [BP.icon("close")]),
      ]),
      meta.length ? el("div", { class: "med-meta" }, meta) : null,
    ];

    if (item.match_status === "ambiguous") {
      parts.push(field("", "Which medicine did you mean?", item.match_options.map(function (brand) {
        return el("button", { type: "button", class: "pill", text: brand, onclick: async function () {
          item.name_matched = brand; item.match_status = "matched";
          try {
            const r = await BP.api("/api/drugs?q=" + encodeURIComponent(brand));
            const hit = r.results.find(function (d) { return d.brand === brand; });
            item.generic = hit ? hit.generic : null;
          } catch (e) { item.generic = null; }
          touched();
        } });
      })));
    }

    if (!item.special) {
      const amountFlag = has("amount_missing") ? "How much — not said yet" : has("unit_missing") ? "Unit — not said yet" : "";
      parts.push(field("How much", amountFlag, [
        stepper(item.amount, 0.5, 0.5, 100, function (v) { item.amount = v; }, "Amount", "—"),
        select(UNITS, item.unit, function (v) { item.unit = v; item.unit_source = v ? "speaker" : null; touched(); }, "Unit"),
        item.unit_source === "list" ? el("span", { class: "tag", text: "unit from list" }) : null,
      ], has("amount_missing") ? notSaidButton(item, "amount") : has("unit_missing") ? notSaidButton(item, "unit") : null));

      if (!item.as_needed) {
        parts.push(field("When", has("timing_missing") ? "When — not said yet" : "", [
          el("div", { class: "tiles" }, BP.SLOT_KEYS.map(function (k) {
            return el("button", { type: "button", class: "tile", "aria-pressed": item.slots[k] ? "true" : "false", onclick: function () {
              item.slots[k] = !item.slots[k];
              if (k === "night" && !item.slots.night) item.bedtime = false;
              touched();
            } }, [BP.icon(k, null, "lg"), SLOT_LABELS[k]]);
          })),
          item.slots.night ? check("Before sleeping", item.bedtime, function (v) { item.bedtime = v; }) : null,
        ], has("timing_missing") ? notSaidButton(item, "slots") : null));
      }

      parts.push(field("Food", "", [pills(FOODS, item.food, function (v) { item.food = v; }, "Food", true)]));

      if (!item.as_needed) {
        parts.push(field("Days", has("duration_missing") ? "Days — not said yet" : "", [
          item.continue ? null : stepper(item.duration_days, 1, 1, 365, function (v) { item.duration_days = v; }, "Days", "—"),
          check("Keep taking, no end date", item.continue, function (v) { item.continue = v; }),
        ], has("duration_missing") ? notSaidButton(item, "duration_days") : null));
      }

      parts.push(el("div", { class: "more field" }, [
        check("Only when needed", item.as_needed, function (v) { item.as_needed = v; if (!v) item.max_per_day = null; }),
        item.as_needed ? el("div", { class: "field-row" }, [
          select(REASONS, item.as_needed_reason, function (v) { item.as_needed_reason = v; touched(); }, "Reason"),
          el("span", { class: "field-label", text: "Max per day" }),
          stepper(item.max_per_day, 1, 1, 12, function (v) { item.max_per_day = v; }, "Max per day", "—"),
        ]) : null,
      ]));
    }

    return el("article", { class: "med-card sheet" + (p.length ? " attention" : ""), "aria-label": "Medicine " + item.n }, parts);
  }

  function growToFit(area) {
    area.style.height = "auto";
    // While the step is still hidden there is no height to measure; keep "auto" so the name stays visible.
    if (area.scrollHeight) area.style.height = area.scrollHeight + "px";
  }

  function renderRows() {
    const rows = $("rows");
    rows.textContent = "";
    state.items.forEach(function (item, i) { rows.appendChild(rowFor(item, i)); });
    rows.querySelectorAll(".med-name").forEach(growToFit);
    if (!state.items.length) {
      rows.appendChild(el("p", { class: "note note-plain", text: "No medicines were recognised. Add one below, or speak again." }));
    }
    const ready = allClear() && state.language;
    ["confirm", "confirm-yes", "confirm-memory"].forEach(function (id) { $(id).disabled = !ready; });
    $("confirm-hint").textContent = hintText();
  }

  function hintText() {
    if (!state.items.length) return "Add at least one medicine.";
    const open = [];
    state.items.forEach(function (it) {
      problems(it).forEach(function (code) { open.push("medicine " + it.n + ": " + PROBLEM_TEXT[code]); });
    });
    if (open.length) return "Still needed — " + open.slice(0, 2).join("; ") + (open.length > 2 ? "; and " + (open.length - 2) + " more" : "");
    if (!state.language) return "Choose the patient's language.";
    return "";
  }

  function renderSaid() {
    const box = $("said-text");
    box.textContent = "";
    if (state.repeatOf && !state.text) {
      box.textContent = "Copied from the earlier card of " + state.repeatDate + ". Change only what is different.";
    }
    let rest = state.text;
    state.unused.forEach(function (run) {
      const first = run.split(" ")[0];
      const at = rest.indexOf(first);
      if (at === -1) return;
      box.appendChild(document.createTextNode(rest.slice(0, at)));
      let end = at;
      run.split(" ").forEach(function (w) { const i = rest.indexOf(w, end); if (i !== -1) end = i + w.length; });
      box.appendChild(el("mark", { text: rest.slice(at, end) }));
      rest = rest.slice(end);
    });
    box.appendChild(document.createTextNode(rest));

    const unused = $("unused");
    unused.textContent = "";
    unused.classList.toggle("hidden", state.unused.length === 0);
    if (state.unused.length) {
      unused.appendChild(el("div", { class: "note note-attention" }, [BP.icon("caution"),
        el("div", {}, [
          el("strong", { text: "Not used. " }),
          el("span", { text: "These words did not go into any medicine. Check nothing important was missed." }),
          el("div", { class: "unused-chips" }, state.unused.map(function (run, i) {
            return el("span", { class: "unused-chip" }, [run, el("button", { type: "button", text: "Ignore", "aria-label": "Ignore " + run, onclick: function () {
              state.unused.splice(i, 1); state.edits += 1; renderSaid();
            } })]);
          })),
        ])]));
    }
  }

  function renderLanguages() {
    const box = $("languages");
    box.textContent = "";
    state.config.languages.forEach(function (lang) {
      box.appendChild(el("button", { type: "button", class: "lang", lang: lang.code, "aria-pressed": state.language === lang.code ? "true" : "false",
        onclick: function () { state.language = lang.code; renderLanguages(); renderRows(); schedulePreview(); } },
        [lang.name_native, lang.reviewed ? null : el("small", { lang: "en", text: "not yet reviewed" })]));
    });
  }

  function renderReview() {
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
      return el("div", { class: "pair" + (single ? " single" : "") }, [
        el("span", { lang: state.language, text: line.text }),
        single ? null : el("span", { class: "en", lang: "en", text: line.english })]);
    };
    body.appendChild(el("div", { class: "preview-plain" }, [pair(state.preview.opening)]));
    state.preview.medicines.forEach(function (m) {
      body.appendChild(el("div", { class: "preview-block" }, m.lines.map(pair)));
    });
    body.appendChild(el("div", { class: "preview-plain" }, [pair(state.preview.closing)]));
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
        edits: state.edits, seconds_to_confirm: state.startedAt ? Math.round((Date.now() - state.startedAt) / 1000) : 0,
        clinic_label: state.role === "doctor" ? (readClinic() || null) : null, repeat_of: state.repeatOf } });
      state.card = card;
      state.preview = preview;
      try { state.full = await BP.api("/api/cards/" + card.id); } catch (e) { state.full = null; }
      BP.useHostedAudio(state.full ? state.full.audio : null, state.full ? [state.full.opening].concat(
        state.full.sentences.reduce(function (all, s) { return all.concat(s.lines); }, []), [state.full.closing]) : null);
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
      qr.appendChild(el("img", { src: "/api/cards/" + card.id + "/qr.svg", alt: "QR code for the patient's card", width: 176, height: 176 }));
      $("short-code").textContent = card.short_code;
      $("code-url").textContent = window.location.host + "/k/" + card.short_code;
      $("open-card").href = "/c/" + card.id;
      // WhatsApp: a neutral line in the patient's language plus the link; never a medicine name.
      const waText = state.full && state.full.page ? state.full.page.wa_text : "";
      $("whatsapp").href = "https://wa.me/?text=" + encodeURIComponent((waText ? waText + " " : "") + card.url);
    }
    $("print").href = "/c/" + card.id + "/print#print";
    const box = $("handoff-preview");
    box.textContent = "";
    const hidden = $("private").checked;
    state.preview.medicines.forEach(function (m, i) {
      const item = state.items[i];
      box.appendChild(el("div", { class: "handoff-med sheet", id: "hp-" + i }, [
        el("div", { class: "med-top" }, [el("span", { class: "med-no", text: String(m.n) }),
          el("strong", { text: hidden ? "" : item.name_heard })]),
        item.special || item.as_needed ? null : BP.dayStrip(item, SLOT_LABELS),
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
      document.querySelectorAll("#handoff-preview .handoff-med").forEach(function (n, i) {
        const on = i === g - 1;
        n.classList.toggle("speaking", on);
        if (on) n.scrollIntoView({ block: "nearest", behavior: "smooth" });
      });
    }, onEnd: function () {
      document.querySelectorAll("#handoff-preview .speaking").forEach(function (n) { n.classList.remove("speaking"); });
    } });
  }
  $("play").addEventListener("click", play);

  $("next").addEventListener("click", function () {
    BP.stop();
    BP.useHostedAudio(null);
    dictation.value = "";
    $("private").checked = false;
    $("play-only").checked = false;
    Object.assign(state, { text: "", items: [], unused: [], language: null, edits: 0, startedAt: null, card: null, preview: null,
      full: null, repeatOf: null, repeatDate: null });
    show("s1");
    dictation.focus();
  });

  // ------------------------------------------------------------ start
  (async function start() {
    try { state.config = await BP.api("/api/config"); }
    catch (e) { state.config = { reader_model: false, hosted_tts: false, languages: [{ code: "hi", name_native: "हिन्दी", reviewed: true }, { code: "en", name_native: "English", reviewed: true }] }; }
    const off = [];
    if (!state.config.reader_model) off.push("Smart reading: key not set.");
    if (!state.config.hosted_tts) off.push("Hosted voices: key not set, phone voices are used.");
    $("mode-note").textContent = off.join(" ");
    BP.loadVoices();
    const role = readRole();
    if (role === "doctor" || role === "family") setRole(role); else show("s0");
  })();
})();
