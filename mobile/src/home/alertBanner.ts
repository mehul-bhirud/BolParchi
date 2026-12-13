// Pure rules for the in-app banner that announces a new alert. No native imports.

import type { Alert } from "../api/types.ts";
import { alertLine } from "./view.ts";

export const BANNER_MS = 12_000;

// Alerts not in the previous list; null means no list was loaded yet, so nothing counts as new.
export function newAlerts<T extends Pick<Alert, "id">>(seenIds: readonly number[] | null, alerts: readonly T[]): T[] {
  if (seenIds === null) return [];
  const seen = new Set(seenIds);
  return alerts.filter((a) => !seen.has(a.id));
}

// One line for the banner: the first new alert, with a count when there are more.
export function bannerText(fresh: readonly Alert[], nameFor: (a: Alert) => string | null): string | null {
  const first = fresh[0];
  if (!first) return null;
  const line = alertLine(first, nameFor(first));
  return fresh.length > 1 ? `${line} (+${fresh.length - 1} more)` : line;
}
