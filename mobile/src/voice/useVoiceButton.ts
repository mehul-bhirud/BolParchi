// Press to talk: device speech recognition with a persisted recording, one turn per press.

import { ExpoSpeechRecognitionModule, useSpeechRecognitionEvent } from "expo-speech-recognition";
import { useCallback, useRef, useState } from "react";

import { api, type Language, type TurnEvent, type TurnResponse } from "../api";
import { isSpeaking, SPEECH_LOCALES, speak, stopSpeaking } from "./speak";
import { listensAgain, sendTurn, sendTypedTurn } from "./sendTurn";

export interface Exchange {
  said: string;
  response: TurnResponse;
}

interface Options {
  language: Language;
  // When set, the transcript goes here and no turn is sent (used for spoken codes).
  onTranscript?: (text: string) => void;
  onExchange?: (exchange: Exchange) => void;
  onError?: (message: string) => void;
}

export function useVoiceButton({ language, onTranscript, onExchange, onError }: Options) {
  const [listening, setListening] = useState(false);
  const [busy, setBusy] = useState(false);
  const [interim, setInterim] = useState("");
  const finals = useRef("");
  const partial = useRef("");
  const owner = useRef(false);
  const autoStop = useRef(false);
  const audioUri = useRef<string | undefined>(undefined);
  const starting = useRef(false);
  const startRef = useRef<(auto?: boolean) => Promise<void>>(async () => undefined);

  const handleResponse = useCallback(
    async (said: string, response: TurnResponse) => {
      onExchange?.({ said, response });
      await speak(response.lines);
      if (listensAgain(response)) await startRef.current(true);
    },
    [onExchange],
  );

  const submit = useCallback(
    async (said: string, uri?: string) => {
      setBusy(true);
      try {
        const response = await sendTurn(api, { transcript: said, audioUri: uri });
        setBusy(false);
        await handleResponse(said, response);
      } catch (e) {
        setBusy(false);
        onError?.(e instanceof Error ? e.message : "Something went wrong");
      }
    },
    [handleResponse, onError],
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
  });
  useSpeechRecognitionEvent("audioend", (event) => {
    if (owner.current) audioUri.current = event.uri ?? undefined;
  });
  useSpeechRecognitionEvent("error", (event) => {
    if (!owner.current) return;
    if (event.error !== "no-speech" && event.error !== "aborted") onError?.(event.message);
  });
  useSpeechRecognitionEvent("end", () => {
    if (!owner.current) return;
    owner.current = false;
    setListening(false);
    const said = `${finals.current} ${partial.current}`.trim();
    const uri = audioUri.current;
    finals.current = "";
    partial.current = "";
    audioUri.current = undefined;
    setInterim("");
    if (!said && !uri) return;
    if (onTranscript) onTranscript(said);
    else void submit(said, uri);
  });

  const start = useCallback(async (auto = false) => {
    if (starting.current) return;
    starting.current = true;
    try {
      const perm = await ExpoSpeechRecognitionModule.requestPermissionsAsync();
      if (!perm.granted) {
        onError?.("Microphone permission is needed");
        return;
      }
      finals.current = "";
      partial.current = "";
      audioUri.current = undefined;
      owner.current = true;
      autoStop.current = auto;
      setListening(true);
      ExpoSpeechRecognitionModule.start({
        lang: SPEECH_LOCALES[language],
        interimResults: true,
        // Held presses run until release; auto-listen ends at the first final result.
        continuous: !auto,
        recordingOptions: ExpoSpeechRecognitionModule.supportsRecording()
          ? { persist: true, outputSampleRate: 16000, outputEncoding: "pcmFormatInt16" }
          : undefined,
      });
    } finally {
      starting.current = false;
    }
  }, [language, onError]);
  startRef.current = start;

  const press = useCallback(async () => {
    if (isSpeaking()) {
      stopSpeaking();
      return;
    }
    await start(false);
  }, [start]);

  const release = useCallback(() => {
    if (listening) ExpoSpeechRecognitionModule.stop();
  }, [listening]);

  const sendTyped = useCallback(
    async (text: string) => {
      if (!text.trim()) return;
      setBusy(true);
      try {
        const response = await sendTypedTurn(api, text);
        setBusy(false);
        await handleResponse(text, response);
      } catch (e) {
        setBusy(false);
        onError?.(e instanceof Error ? e.message : "Something went wrong");
      }
    },
    [handleResponse, onError],
  );

  // A turn with no speech, for events such as a tapped reminder.
  const sendEvent = useCallback(
    async (event: TurnEvent) => {
      setBusy(true);
      try {
        const response = await sendTurn(api, { event });
        setBusy(false);
        await handleResponse("", response);
      } catch (e) {
        setBusy(false);
        onError?.(e instanceof Error ? e.message : "Something went wrong");
      }
    },
    [handleResponse, onError],
  );

  return { listening, busy, interim, press, release, sendTyped, sendEvent };
}
