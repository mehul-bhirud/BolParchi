// Pure rules for the stock photo queue on the home screen. No native imports.

export const MAX_PHOTOS = 6;

/** True while the server waits for stock pack photos, so the multi photo buttons show. */
export const asksStock = (action: string | undefined): boolean => action === "ask_stock";

// Appends uris up to the limit; `dropped` counts the ones that did not fit.
export function addPhotos(queue: readonly string[], uris: readonly string[], max = MAX_PHOTOS): { queue: string[]; dropped: number } {
  const room = Math.max(0, max - queue.length);
  const next = [...queue, ...uris.slice(0, room)];
  return { queue: next, dropped: Math.max(0, uris.length - room) };
}

// The queue only lives while the stock step is open.
export const queueForAction = (queue: readonly string[], action: string | undefined): string[] =>
  asksStock(action) ? [...queue] : [];

export const photoCountText = (n: number): string => (n === 1 ? "1 photo" : `${n} photos`);

// How many more photos the gallery picker may offer.
export const roomLeft = (queue: readonly string[], max = MAX_PHOTOS): number => Math.max(0, max - queue.length);
