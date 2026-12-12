// Plays response lines one after another: server audio when present, else the device voice.

import { createAudioPlayer, setAudioModeAsync, type AudioPlayer } from "expo-audio";
import * as Speech from "expo-speech";

import { api, type Language, type TurnLine } from "../api";

export const SPEECH_LOCALES: Record<Language, string> = {
  hi: "hi-IN",
  en: "en-IN",
  mr: "mr-IN",
  bn: "bn-IN",
};

let generation = 0;
let activePlayer: AudioPlayer | null = null;
let finishCurrent: (() => void) | null = null;

const LOAD_TIMEOUT_MS = 5000;

function playUrl(line: TurnLine, gen: number): Promise<boolean> {
  return new Promise((resolve) => {
    (async () => {
      try {
        const source = await api.audioSource(line.audio_url as string);
        if (gen !== generation) return resolve(false);
        const player = createAudioPlayer(source);
        activePlayer = player;
        let loaded = false;
        let timer: ReturnType<typeof setTimeout> | undefined;
        const done = (ok: boolean) => {
          clearTimeout(timer);
          if (activePlayer === player) activePlayer = null;
          if (finishCurrent === stopHook) finishCurrent = null;
          sub.remove();
          player.release();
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
      } catch {
        resolve(false);
      }
    })();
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
  return finishCurrent !== null;
}

export function stopSpeaking(): void {
  generation += 1;
  Speech.stop();
  activePlayer?.pause();
  finishCurrent?.();
  finishCurrent = null;
}

export async function speak(lines: TurnLine[]): Promise<void> {
  stopSpeaking();
  const gen = generation;
  await setAudioModeAsync({ playsInSilentMode: true }).catch(() => undefined);
  for (const line of lines) {
    if (gen !== generation) return;
    const played = line.audio_url ? await playUrl(line, gen) : false;
    if (!played && gen === generation) await speakDevice(line);
  }
}
