// Turn sending shared by the app and the contract script. No native imports.

import type { Api } from "../api/client.ts";
import type { TurnEvent, TurnResponse } from "../api/types.ts";

export interface TurnSource {
  transcript?: string;
  audioUri?: string;
  event?: TurnEvent;
}

export async function sendTurn(api: Api, source: TurnSource): Promise<TurnResponse> {
  const transcript = source.transcript?.trim();
  return api.turn({
    transcript: transcript ? transcript : undefined,
    audioUri: source.audioUri,
    context: { event: source.event ?? "press" },
  });
}

export const sendTypedTurn = (api: Api, text: string): Promise<TurnResponse> => sendTurn(api, { transcript: text });

// Actions after which the app listens again once the lines are spoken.
export const listensAgain = (r: TurnResponse): boolean =>
  r.action.type === "start_dictation" || r.action.type === "confirm";
