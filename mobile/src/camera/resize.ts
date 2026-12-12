// Pure sizing for photos sent to the server. No native imports, so scripts can run it.

export const MAX_LONG_EDGE = 1600;

// Which side to pass to the resizer so the long edge becomes 1600; null when no shrink is needed.
export function resizeTarget(width: number, height: number): { width: number } | { height: number } | null {
  if (!(width > 0) || !(height > 0)) return null;
  if (Math.max(width, height) <= MAX_LONG_EDGE) return null;
  return width >= height ? { width: MAX_LONG_EDGE } : { height: MAX_LONG_EDGE };
}
