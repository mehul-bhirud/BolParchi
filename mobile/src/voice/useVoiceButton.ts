// Press to talk: device speech recognition with a persisted recording, one turn per press.

import { ExpoSpeechRecognitionModule, useSpeechRecognitionEvent } from "expo-speech-recognition";
import { useCallback, useRef, useState } from "react";

import { api, type Language, type TurnResponse } from "../api";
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
  const transcript = useRef("");
  const interimRef = useRef("");
  const audioUri = useRef<string | undefined>(undefined);
  const starting = useRef(false);
  const startRef = useRef<() => Promise<void>>(async () => undefined);

  const handleResponse = useCallback(
    async (said: string, response: TurnResponse) => {
      onExchange?.({ said, response });
      await speak(response.lines);
      if (listensAgain(response)) await startRef.current();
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
    const text = event.results[0]?.transcript ?? "";
    if (event.isFinal) transcript.current = text;
    interimRef.current = text;
    setInterim(text);
  });
  useSpeechRecognitionEvent("audioend", (event) => {
    audioUri.current = event.uri ?? undefined;
  });
  useSpeechRecognitionEvent("error", (event) => {
    if (event.error !== "no-speech" && event.error !== "aborted") onError?.(event.message);
  });
  useSpeechRecognitionEvent("end", () => {
    setListening(false);
    const said = transcript.current || interimRef.current;
    const uri = audioUri.current;
    transcript.current = "";
    interimRef.current = "";
    audioUri.current = undefined;
    setInterim("");
    if (!said.trim() && !uri) return;
    if (onTranscript) onTranscript(said);
    else void submit(said, uri);
  });

  const start = useCallback(async () => {
    if (starting.current) return;
    starting.current = true;
    try {
      const perm = await ExpoSpeechRecognitionModule.requestPermissionsAsync();
      if (!perm.granted) {
        onError?.("Microphone permission is needed");
        return;
      }
      transcript.current = "";
      audioUri.current = undefined;
      setListening(true);
      ExpoSpeechRecognitionModule.start({
        lang: SPEECH_LOCALES[language],
        interimResults: true,
        recordingOptions: ExpoSpeechRecognitionModule.supportsRecording() ? { persist: true } : undefined,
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
    await start();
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

  return { listening, busy, interim, press, release, sendTyped };
}
