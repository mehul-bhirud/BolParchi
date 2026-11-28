/* Shared helpers for the speaker app and the patient page.
   Speaker and card text is always inserted as text (textContent), never as HTML. */
"use strict";

window.BP = (function () {
  const VOICE_TAGS = { hi: ["hi-IN", "hi"], mr: ["mr-IN", "mr", "hi-IN", "hi"], en: ["en-IN", "en-GB", "en-US", "en"], bn: ["bn-IN", "bn-BD", "bn"] };
  const synth = window.speechSynthesis || null;
  let voices = [];
  let runId = 0;

  function loadVoices() {
    if (!synth) return Promise.resolve([]);
    voices = synth.getVoices();
    if (voices.length) return Promise.resolve(voices);
    return new Promise(function (resolve) {
      const done = function () { voices = synth.getVoices(); resolve(voices); };
      synth.addEventListener("voiceschanged", done, { once: true });
      setTimeout(done, 1500);
    });
  }

  function voiceFor(lang) {
    const tags = VOICE_TAGS[lang] || [lang];
    for (const tag of tags) {
      const exact = voices.find(function (v) { return v.lang.replace("_", "-").toLowerCase() === tag.toLowerCase(); });
      if (exact) return exact;
      const prefix = voices.find(function (v) { return v.lang.toLowerCase().startsWith(tag.toLowerCase()); });
      if (prefix) return prefix;
    }
    return null;
  }

  /* Hosted voices: a map from each spoken line to its audio URL (from the card API), or null.
     One shared <audio> element, so phones that need a tap for each new player still allow the chain. */
  let audioMap = null;
  const player = typeof Audio === "function" ? new Audio() : null;

  function useHostedAudio(map, prefetchLines) {
    audioMap = map || null;
    if (!audioMap) return;
    // Warm the server cache two lines at a time so playback has no gaps; only the lines Play all says.
    const lines = prefetchLines || Object.keys(audioMap);
    const urls = Array.from(new Set(lines.map(function (l) { return audioMap[l]; }).filter(Boolean)));
    let next = 0;
    const pump = function () {
      if (next >= urls.length) return;
      fetch(urls[next++]).catch(function () {}).finally(pump);
    };
    pump(); pump();
  }

  let finishCurrent = null;   // resolves the line now playing, so stop() never leaves a run hanging

  function playUrl(url, myRun) {
    return new Promise(function (resolve) {
      if (!player || myRun !== runId) { resolve(false); return; }
      let settled = false;
      const done = function (ok) {
        if (settled) return;
        settled = true;
        // Only clear handlers this call still owns: a newer run may already have set its own.
        if (player.onended === onEnded) player.onended = null;
        if (player.onerror === onError) player.onerror = null;
        if (finishCurrent === done) finishCurrent = null;
        resolve(ok);
      };
      const onEnded = function () { done(true); };
      const onError = function () { done(false); };
      player.onended = onEnded;
      player.onerror = onError;
      finishCurrent = done;
      player.src = url;
      player.play().catch(function () { done(false); });
    });
  }

  async function canSpeak(lang) {
    if (audioMap && player) return true;
    await loadVoices();
    return Boolean(synth && voiceFor(lang));
  }

  function stop() {
    runId += 1;
    if (synth) synth.cancel();
    if (player) player.pause();
    if (finishCurrent) finishCurrent(false);
  }

  function speakLine(line, voice, myRun) {
    if (!synth || !voice || myRun !== runId) return Promise.resolve();
    return new Promise(function (resolve) {
      const u = new SpeechSynthesisUtterance(line);
      u.voice = voice;
      u.lang = voice.lang;
      u.rate = 0.85;
      u.onend = resolve;
      u.onerror = resolve;
      synth.speak(u);
    });
  }

  /* groups: array of arrays of lines. Speaks each line as its own utterance,
     with a pause between groups. Calls onGroup(index) as each group starts. */
  async function speakGroups(groups, lang, handlers) {
    handlers = handlers || {};
    stop();
    const myRun = runId;
    await loadVoices();
    const voice = voiceFor(lang);
    if (!audioMap && (!synth || !voice)) { if (handlers.onEnd) handlers.onEnd(false); return false; }
    let heard = 0;
    for (let g = 0; g < groups.length; g += 1) {
      if (myRun !== runId) return false;
      if (handlers.onGroup) handlers.onGroup(g);
      for (const line of groups[g]) {
        if (myRun !== runId) return false;
        // Hosted audio first; if it is missing or fails, the phone's voice says the same line.
        const played = audioMap && audioMap[line] ? await playUrl(audioMap[line], myRun) : false;
        if (played) heard += 1;
        else if (synth && voice) { await speakLine(line, voice, myRun); heard += 1; }
      }
      await new Promise(function (resolve) { setTimeout(resolve, 600); });
    }
    // false when nothing could be played at all (no hosted audio and no phone voice)
    if (myRun === runId && handlers.onEnd) handlers.onEnd(heard > 0);
    return true;
  }

  function recognition() {
    return window.SpeechRecognition || window.webkitSpeechRecognition || null;
  }

  async function api(path, options) {
    options = options || {};
    const init = { method: options.method || "GET", headers: {} };
    if (options.body !== undefined) {
      init.headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(options.body);
    }
    const response = await fetch(path, init);
    let data = null;
    try { data = await response.json(); } catch (e) { data = null; }
    if (!response.ok) {
      const message = data && data.error ? data.error.message : "request failed";
      const error = new Error(message);
      error.status = response.status;
      error.code = data && data.error ? data.error.code : "error";
      throw error;
    }
    return data;
  }

  /* el("div", {class: "x", text: "hello", onclick: fn}, [children]) */
  function el(tag, attrs, children) {
    const node = document.createElement(tag);
    attrs = attrs || {};
    Object.keys(attrs).forEach(function (key) {
      const value = attrs[key];
      if (value === null || value === undefined || value === false) return;
      if (key === "text") node.textContent = value;
      else if (key === "class") node.className = value;
      else if (key.startsWith("on") && typeof value === "function") node.addEventListener(key.slice(2), value);
      else node.setAttribute(key, value === true ? "" : value);
    });
    (children || []).forEach(function (child) {
      if (child === null || child === undefined || child === false) return;
      node.appendChild(typeof child === "string" ? document.createTextNode(child) : child);
    });
    return node;
  }

  /* Icons are CSS masks so they take the text colour (see .icon in base.css).
     Pass a label only when the icon carries meaning on its own. */
  function icon(name, label, size) {
    const node = el("span", { class: "icon" + (size ? " " + size : ""), role: label ? "img" : null,
      "aria-label": label || null, "aria-hidden": label ? null : "true" });
    node.style.setProperty("--icon", "url('/static/icons/" + name + ".svg')");
    return node;
  }

  const SLOT_KEYS = ["morning", "afternoon", "evening", "night"];

  /* Day strip: four fixed positions; active ones show the amount.
     labels: optional {morning: "...", ...} shown under each icon. */
  function dayStrip(item, labels) {
    const amount = item.amount === null || item.amount === undefined ? "●" : String(item.amount);
    const on = SLOT_KEYS.filter(function (k) { return item.slots[k]; });
    const spoken = on.map(function (k) { return labels ? labels[k] : k; }).join(", ");
    return el("div", { class: "strip", role: "img", "aria-label": spoken },
      SLOT_KEYS.map(function (key) {
        const active = Boolean(item.slots[key]);
        return el("div", { class: "slot " + (active ? "on" : "off") }, [
          icon(key, null, "lg"),
          el("span", { class: "dose", text: active ? amount : "" }),
          labels ? el("span", { class: "slot-label", text: labels[key] }) : null,
        ]);
      }));
  }

  return { loadVoices: loadVoices, voiceFor: voiceFor, canSpeak: canSpeak, speakGroups: speakGroups, stop: stop,
           useHostedAudio: useHostedAudio,
           recognition: recognition, api: api, el: el, icon: icon, dayStrip: dayStrip, SLOT_KEYS: SLOT_KEYS };
})();
