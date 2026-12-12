// Best-effort cleanup before this phone forgets its token. No native imports.

export interface SignOutDeps {
  cancelReminders: () => Promise<void>;
  // Null when the device has no push token registered.
  clearPushToken: (() => Promise<unknown>) | null;
}

// Each step may fail or hang without blocking sign out; a step gets timeoutMs at most.
export async function cleanupBeforeSignOut(deps: SignOutDeps, timeoutMs = 3000): Promise<void> {
  const bounded = (task: (() => Promise<unknown>) | null) =>
    task
      ? Promise.race([
          Promise.resolve().then(task).catch(() => undefined),
          new Promise((resolve) => setTimeout(resolve, timeoutMs)),
        ])
      : Promise.resolve();
  await Promise.all([bounded(deps.clearPushToken), bounded(deps.cancelReminders)]);
}
