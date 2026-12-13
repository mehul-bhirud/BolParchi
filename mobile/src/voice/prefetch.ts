// Pure helpers for hosted-line prefetch and the audio upload decision. No native imports.

export const PREFETCH_AHEAD = 3;

// Indices of the next hosted-audio lines from `from` onward, at most `max`.
export function prefetchIndices(lines: { audio_url?: string | null }[], from: number, max = PREFETCH_AHEAD): number[] {
  const out: number[] = [];
  for (let i = from; i < lines.length && out.length < max; i += 1) {
    if (lines[i].audio_url) out.push(i);
  }
  return out;
}

// Recorded audio is uploaded only when the server transcribes it.
export function audioForUpload(uri: string | undefined, stt: "sarvam" | "device"): string | undefined {
  return stt === "sarvam" ? uri : undefined;
}
