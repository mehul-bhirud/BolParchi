// Plays response lines one after another: server audio when present, else the device voice.

import { createAudioPlayer, setAudioModeAsync, type AudioPlayer } from "expo-audio";
import * as Speech from "expo-speech";

import { api, type Language, type TurnLine } from "../api";
import { createSpeakingFlag } from "./flow";
import { prefetchIndices } from "./prefetch";

export const SPEECH_LOCALES: Record<Language, string> = {
  hi: "hi-IN",
  en: "en-IN",
  mr: "mr-IN",
  bn: "bn-IN",
};

let generation = 0;
let activePlayer: AudioPlayer | null = null;
let finishCurrent: (() => void) | null = null;
// Every player created and not yet released, so a stop can free the prefetched ones too.
const created = new Set<AudioPlayer>();
// On for the whole speak() call, including the gaps between lines while audio is fetched.
const speaking = createSpeakingFlag();
// The audio mode is set once at app start; a listen may change the iOS session, so re-apply after one.
let modeStale = true;

const LOAD_TIMEOUT_MS = 5000;

function safe(fn: () => void): void {
  try {
    fn();
  } catch {
    // The player may already be released.
  }
}

// Called when the mic opens, since listening can reset the iOS audio session.
export function markAudioModeStale(): void {
  modeStale = true;
}

// Applies the silent-mode playback setting; called at app start and after a listen.
export async function applyAudioMode(): Promise<void> {
  modeStale = false;
  await setAudioModeAsync({ playsInSilentMode: true }).catch(() => {
    modeStale = true;
  });
}

async function createPlayer(line: TurnLine, gen: number): Promise<AudioPlayer | null> {
  try {
    const source = await api.audioSource(line.audio_url as string);
    if (gen !== generation) return null;
    const player = createAudioPlayer(source);
    created.add(player);
    return player;
  } catch {
    return null;
  }
}

function playPrepared(player: AudioPlayer, gen: number): Promise<boolean> {
  return new Promise((resolve) => {
    if (gen !== generation) return resolve(false);
    activePlayer = player;
    let loaded = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const done = (ok: boolean) => {
      clearTimeout(timer);
      if (activePlayer === player) activePlayer = null;
      if (finishCurrent === stopHook) finishCurrent = null;
      sub.remove();
      created.delete(player);
      safe(() => player.release());
      resolve(ok);
    };
    const stopHook = () => done(true);
    const sub = player.addListener("playbackStatusUpdate", (status) => {
      if (status.isLoaded) {
        loaded = true;
        clearTimeout(timer);
      }
      if (status.didJustFinish) done(true);
      else if (/error|fail/i.test(status.playbackState ?? "")) done(false);
    });
    // A 404 or 502 from the audio route never loads, so give up and let the device voice speak.
    timer = setTimeout(() => {
      if (!loaded) done(false);
    }, LOAD_TIMEOUT_MS);
    finishCurrent = stopHook;
    player.play();
  });
}

function speakDevice(line: TurnLine): Promise<void> {
  return new Promise((resolve) => {
    const finish = () => {
      if (finishCurrent === finish) finishCurrent = null;
      resolve();
    };
    finishCurrent = finish;
    Speech.speak(line.text, {
      language: SPEECH_LOCALES[line.language],
      onDone: finish,
      onStopped: finish,
      onError: finish,
    });
  });
}

export function isSpeaking(): boolean {
  return speaking.active() || finishCurrent !== null;
}

export function stopSpeaking(): void {
  generation += 1;
  speaking.clear();
  Speech.stop();
  if (activePlayer) {
    const active = activePlayer;
    safe(() => active.pause());
  }
  finishCurrent?.();
  finishCurrent = null;
  for (const player of created) safe(() => player.release());
  created.clear();
  activePlayer = null;
}

// Resolves true when every line played to its end, false when stopped or superseded.
export async function speak(lines: TurnLine[]): Promise<boolean> {
  stopSpeaking();
  const gen = generation;
  speaking.begin(gen);
  try {
    if (modeStale) await applyAudioMode();
    const pending = new Map<number, Promise<AudioPlayer | null>>();
    const ensure = (from: number) => {
      for (const i of prefetchIndices(lines, from)) {
        if (!pending.has(i)) pending.set(i, createPlayer(lines[i], gen));
      }
    };
    for (let i = 0; i < lines.length; i += 1) {
      if (gen !== generation) return false;
      ensure(i);
      const line = lines[i];
      let played = false;
      if (line.audio_url) {
        const player = await pending.get(i)!;
        if (player) played = await playPrepared(player, gen);
      }
      if (!played && gen === generation) await speakDevice(line);
    }
    return gen === generation;
  } finally {
    speaking.end(gen);
  }
}
