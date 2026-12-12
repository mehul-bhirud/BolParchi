// Hand-off from a tapped reminder to the home screen, which sends the turn.

let pending = false;
const listeners = new Set<() => void>();

export function requestNotificationTurn(): void {
  pending = true;
  listeners.forEach((l) => l());
}

// True once per tap; clears the flag.
export function takeNotificationTurn(): boolean {
  const was = pending;
  pending = false;
  return was;
}

export function onNotificationTurn(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
