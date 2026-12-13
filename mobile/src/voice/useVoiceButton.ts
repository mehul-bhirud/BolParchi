// Tap to talk, tap again to send: device speech recognition with a persisted recording, one turn per tap.

import { ExpoSpeechRecognitionModule, useSpeechRecognitionEvent } from "expo-speech-recognition";
import { useCallback, useRef, useState } from "react";

import { api, type Language, type TurnEvent, type TurnResponse } from "../api";
import { capture, captureMany } from "../camera/capture";
import { createPressSession, createSingleFlight, shouldProceedWithStart, shouldRunNextStep, tapIntent } from "./flow";
import { audioForUpload } from "./prefetch";
import { isSpeaking, markAudioModeStale, SPEECH_LOCALES, speak, stopSpeaking } from "./speak";
import { nextStep, sendTurn, shouldSubmit } from "./sendTurn";

export interface Exchange {
  said: string;
  response: TurnResponse;
}

interface Options {
  language: Language;
  // How the server turns audio into text; "device" means audio without a transcript is dropped.
  serverStt?: "sarvam" | "device";
  // When set, the transcript goes here and no turn is sent (used for spoken codes).
  onTranscript?: (text: string) => void;
  onExchange?: (exchange: Exchange) => void;
  onError?: (message: string) => void;
}

// A tap-started listen sends on its own after this much quiet, once something was heard.
export const PAUSE_SEND_MS = 2000;

export function useVoiceButton({ language, serverStt = "device", onTranscript, onExchange, onError }: Options) {
  const [listening, setListening] = useState(false);
  const [busy, setBusy] = useState(false);
  const [interim, setInterim] = useState("");
  const finals = useRef("");
  const partial = useRef("");
  const owner = useRef(false);
  const autoStop = useRef(false);
  const audioUri = useRef<string | undefined>(undefined);
  const pauseTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const clearPause = () => {
    if (pauseTimer.current) clearTimeout(pauseTimer.current);
    pauseTimer.current = null;
  };
  const [session] = useState(createPressSession);
  const [flight] = useState(createSingleFlight);
  // Set after the first granted permission; auto-listen follow-ups then skip the request.
  const micGranted = useRef(false);
  const startRef = useRef<(auto?: boolean) => Promise<void>>(async () => undefined);

  const pendingId = useRef<string | null>(null);
  // Bumped by every send and cancel so a start still awaiting permission can tell it is stale.
  const generation = useRef(0);
  // Drops an open speech session so its end event cannot submit a stale turn.
  const cancelListening = useCallback(() => {
    generation.current += 1;
    if (!owner.current) {
      // A press still starting must stop as soon as the mic is on.
      session.release();
      return;
    }
    owner.current = false;
    session.ended();
    finals.current = "";
    partial.current = "";
    audioUri.current = undefined;
    setInterim("");
    setListening(false);
    clearPause();
    ExpoSpeechRecognitionModule.abort();
  }, [session]);

  const handleRef = useRef<(said: string, response: TurnResponse) => Promise<void>>(async () => undefined);

  // Sends one turn at a time; a request made while another is in flight is dropped (returns false).
  const runTurn = useCallback(
    async (said: string, make: () => Promise<TurnResponse>): Promise<boolean> => {
      const out: { response?: TurnResponse } = {};
      const ran = await flight(async () => {
        setBusy(true);
        try {
          out.response = await make();
        } catch (e) {
          onError?.(e instanceof Error ? e.message : "Something went wrong");
        } finally {
          setBusy(false);
        }
      });
      if (ran && out.response) await handleRef.current(said, out.response);
      return ran;
    },
    [flight, onError],
  );

  // Sends a photo as an image turn answering the open pending action.
  const sendPhoto = useCallback(
    async (camera: "prescription" | "pack", pending: string | null, source: "camera" | "gallery" = "camera") => {
      cancelListening();
      const photo = await capture(camera, source);
      if (!photo) return;
      await runTurn("", () => sendTurn(api, { imageUri: photo.uri, event: "image", pendingId: pending }));
    },
    [runTurn, cancelListening],
  );

  const handleResponse = useCallback(
    async (said: string, response: TurnResponse) => {
      pendingId.current = response.action.pending_id;
      onExchange?.({ said, response });
      const completed = await speak(response.lines);
      // A tap that cut the voice off already started listening; do not cancel or restart it.
      if (!shouldRunNextStep(completed)) return;
      const step = nextStep(response);
      if (step.kind === "listen") await startRef.current(true);
      else if (step.kind === "camera") {
        try {
          await sendPhoto(step.camera, step.pendingId);
        } catch (e) {
          onError?.(e instanceof Error ? e.message : "Camera not available");
        }
      }
    },
    [onExchange, onError, sendPhoto],
  );
  handleRef.current = handleResponse;

  const submit = useCallback(
    async (said: string, uri?: string) => {
      generation.current += 1;
      await runTurn(said, () => sendTurn(api, { transcript: said, audioUri: audioForUpload(uri, serverStt), pendingId: pendingId.current }));
    },
    [runTurn, serverStt],
  );

  useSpeechRecognitionEvent("result", (event) => {
    if (!owner.current) return;
    const text = event.results[0]?.transcript ?? "";
    if (event.isFinal) {
      finals.current = `${finals.current} ${text}`.trim();
      partial.current = "";
      if (autoStop.current) ExpoSpeechRecognitionModule.stop();
    } else {
      partial.current = text;
    }
    setInterim(`${finals.current} ${partial.current}`.trim());
    // Each new word restarts the pause timer; a quiet gap stops and sends.
    clearPause();
    if (`${finals.current} ${partial.current}`.trim()) {
      pauseTimer.current = setTimeout(() => {
        pauseTimer.current = null;
        if (owner.current) ExpoSpeechRecognitionModule.stop();
      }, PAUSE_SEND_MS);
    }
  });
  useSpeechRecognitionEvent("audioend", (event) => {
    if (owner.current) audioUri.current = event.uri ?? undefined;
  });
  useSpeechRecognitionEvent("error", (event) => {
    if (!owner.current) return;
    if (event.error === "no-speech" || event.error === "aborted") return;
    // The mic can still be held by the voice reply that just played; a second tap works.
    if (event.error === "audio-capture" || event.error === "busy") onError?.("The microphone was busy. Tap Speak again.");
    else onError?.(event.message);
  });
  useSpeechRecognitionEvent("end", () => {
    clearPause();
    if (!owner.current) return;
    owner.current = false;
    session.ended();
    setListening(false);
    const said = `${finals.current} ${partial.current}`.trim();
    const uri = audioUri.current;
    finals.current = "";
    partial.current = "";
    audioUri.current = undefined;
    setInterim("");
    if (onTranscript) {
      if (said || uri) onTranscript(said);
    } else if (shouldSubmit(said, uri, serverStt)) void submit(said, uri);
  });

  const start = useCallback(async (auto = false) => {
    if (session.press() === "ignore") return;
    const startedAt = generation.current;
    try {
      let granted = auto && micGranted.current;
      if (!granted) {
        const perm = await ExpoSpeechRecognitionModule.requestPermissionsAsync();
        granted = perm.granted;
        if (granted) micGranted.current = true;
      }
      if (!shouldProceedWithStart(startedAt, generation.current)) {
        // A turn was sent while permission was pending; do not open the mic for it.
        session.failed();
        return;
      }
      if (!granted) {
        session.failed();
        onError?.("Microphone permission is needed");
        return;
      }
      finals.current = "";
      partial.current = "";
      audioUri.current = undefined;
      owner.current = true;
      autoStop.current = auto;
      setListening(true);
      markAudioModeStale();
      ExpoSpeechRecognitionModule.start({
        lang: SPEECH_LOCALES[language],
        interimResults: true,
        // Held presses run until release; auto-listen ends at the first final result.
        continuous: !auto,
        // The recording is kept only when the server transcribes it.
        recordingOptions: serverStt === "sarvam" && ExpoSpeechRecognitionModule.supportsRecording()
          ? { persist: true, outputSampleRate: 16000, outputEncoding: "pcmFormatInt16" }
          : undefined,
      });
      if (session.started() === "stop") ExpoSpeechRecognitionModule.stop();
    } catch (e) {
      owner.current = false;
      setListening(false);
      session.failed();
      onError?.(e instanceof Error ? e.message : "Could not start listening");
    }
  }, [language, onError, serverStt, session]);
  startRef.current = start;

  const press = useCallback(async () => {
    if (isSpeaking()) {
      stopSpeaking();
      return;
    }
    await start(false);
  }, [start]);

  const release = useCallback(() => {
    if (session.release() === "stop") ExpoSpeechRecognitionModule.stop();
  }, [session]);

  // One tap starts listening; the next tap stops and sends. A tap while speaking cuts in and listens.
  const toggle = useCallback(async () => {
    if (tapIntent(isSpeaking()) === "barge-in") {
      stopSpeaking();
      await start(false);
      return;
    }
    const r = session.release();
    if (r === "stop") ExpoSpeechRecognitionModule.stop();
    else if (r === "ignore") await start(false);
  }, [session, start]);

  // The Camera and Upload buttons answer the open photo question directly.
  const takePhoto = useCallback(
    async (source: "camera" | "gallery") => {
      try {
        await sendPhoto("prescription", pendingId.current, source);
      } catch (e) {
        onError?.(e instanceof Error ? e.message : "Camera not available");
      }
    },
    [sendPhoto, onError],
  );

  // Takes or picks photos for the stock queue and returns their file uris (empty on cancel).
  const capturePhotos = useCallback(
    async (source: "camera" | "gallery", limit: number): Promise<string[]> => {
      cancelListening();
      try {
        return (await captureMany(source, limit)).map((p) => p.uri);
      } catch (e) {
        onError?.(e instanceof Error ? e.message : "Camera not available");
        return [];
      }
    },
    [cancelListening, onError],
  );

  // Sends all queued photos in one image turn; true only when the server answered.
  const sendPhotos = useCallback(
    async (uris: string[]): Promise<boolean> => {
      if (uris.length === 0) return false;
      cancelListening();
      let answered = false;
      await runTurn("", async () => {
        const r = await sendTurn(api, { imageUris: uris, event: "image", pendingId: pendingId.current });
        answered = true;
        return r;
      });
      return answered;
    },
    [runTurn, cancelListening],
  );

  // Returns false when the text was empty or another turn is still in flight.
  const sendTyped = useCallback(
    async (text: string): Promise<boolean> => {
      if (!text.trim()) return false;
      cancelListening();
      return runTurn(text, () => sendTurn(api, { transcript: text, pendingId: pendingId.current }));
    },
    [runTurn, cancelListening],
  );

  // A turn with no speech, for events such as a tapped reminder; false when dropped as busy.
  const sendEvent = useCallback(
    async (event: TurnEvent): Promise<boolean> => {
      cancelListening();
      return runTurn("", () => sendTurn(api, { event }));
    },
    [runTurn, cancelListening],
  );

  return { listening, busy, interim, press, release, toggle, takePhoto, capturePhotos, sendPhotos, sendTyped, sendEvent };
}
