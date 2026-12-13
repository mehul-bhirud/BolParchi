// Turn sending shared by the app and the contract script. No native imports.

import type { Api } from "../api/client.ts";
import type { TurnEvent, TurnResponse } from "../api/types.ts";

export interface TurnSource {
  transcript?: string;
  audioUri?: string;
  event?: TurnEvent;
  imageUri?: string;
  imageUris?: string[];
  pendingId?: string | null;
}

export async function sendTurn(api: Api, source: TurnSource): Promise<TurnResponse> {
  const transcript = source.transcript?.trim();
  return api.turn({
    transcript: transcript ? transcript : undefined,
    audioUri: source.audioUri,
    imageUri: source.imageUri,
    imageUris: source.imageUris,
    context: source.pendingId ? { event: source.event ?? "press", pending_id: source.pendingId } : { event: source.event ?? "press" },
  });
}

export const sendTypedTurn = (api: Api, text: string): Promise<TurnResponse> => sendTurn(api, { transcript: text });

export type NextStep =
  | { kind: "none" }
  | { kind: "listen" }
  | { kind: "camera"; camera: "prescription" | "pack"; pendingId: string | null };

// What the app does once the lines are spoken: listen again, open the camera, or wait.
export function nextStep(r: TurnResponse): NextStep {
  const a = r.action;
  // ask_photo and ask_stock listen for speech; the screen also shows Camera and Upload buttons.
  if (a.type === "start_dictation" || a.type === "confirm" || a.type === "ask_photo" || a.type === "ask_stock") {
    return { kind: "listen" };
  }
  if (a.type === "open_camera") return { kind: "camera", camera: a.camera_kind ?? "prescription", pendingId: a.pending_id };
  return { kind: "none" };
}

// Audio alone is worth a turn only when the server transcribes it; otherwise an empty transcript is dropped.
export function shouldSubmit(said: string, audioUri: string | undefined, stt: "sarvam" | "device"): boolean {
  if (said.trim()) return true;
  return !!audioUri && stt === "sarvam";
}
