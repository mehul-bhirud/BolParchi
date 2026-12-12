// Pure session check: what the stored token and /me say about this phone. No native imports.

import { ApiError } from "../api/client.ts";
import type { Me } from "../api/types.ts";

export type Resolved =
  | { kind: "unregistered" }
  | { kind: "ready"; me: Me }
  | { kind: "unauthorized" }
  | { kind: "unreachable" };

// Only a rejected token ends the session; every other failure means the server cannot be used now.
export async function resolveSession(loadToken: () => Promise<string | null>, fetchMe: () => Promise<Me>): Promise<Resolved> {
  try {
    if (!(await loadToken())) return { kind: "unregistered" };
    return { kind: "ready", me: await fetchMe() };
  } catch (e) {
    if (e instanceof ApiError && e.code === "unauthorized") return { kind: "unauthorized" };
    return { kind: "unreachable" };
  }
}
