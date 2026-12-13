// Checks a server address typed by hand. No native imports.

export type ServerUrl = { ok: true; url: string | null } | { ok: false; message: string };

// Empty clears the setting; a bare host gets http://; only http and https pass.
export function normalizeServerUrl(input: string): ServerUrl {
  const text = input.trim();
  if (!text) return { ok: true, url: null };
  const withScheme = /^[a-z][a-z0-9+.-]*:\/\//i.test(text) ? text : `http://${text}`;
  try {
    const parsed = new URL(withScheme);
    if ((parsed.protocol !== "http:" && parsed.protocol !== "https:") || !parsed.hostname) throw new Error("bad");
    return { ok: true, url: withScheme.replace(/\/+$/, "") };
  } catch {
    return { ok: false, message: "Enter an address like http://192.168.1.5:8000" };
  }
}
