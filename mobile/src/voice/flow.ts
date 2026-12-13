// Pure press-to-talk bookkeeping: tracks one mic session so a release never reads stale state.

export type PressAction = "start" | "ignore";
export type ReleaseAction = "stop" | "defer" | "ignore";

export function createPressSession() {
  let phase: "idle" | "starting" | "listening" = "idle";
  let wantStop = false;
  return {
    // A press opens a session only when none is open or starting.
    press(): PressAction {
      if (phase !== "idle") return "ignore";
      phase = "starting";
      wantStop = false;
      return "start";
    },
    // A release during start is remembered and applied once the mic is on.
    release(): ReleaseAction {
      if (phase === "listening") return "stop";
      if (phase === "starting") {
        wantStop = true;
        return "defer";
      }
      return "ignore";
    },
    started(): "stop" | "keep" {
      phase = "listening";
      return wantStop ? "stop" : "keep";
    },
    ended() {
      phase = "idle";
      wantStop = false;
    },
    failed() {
      phase = "idle";
      wantStop = false;
    },
  };
}

// Runs one task at a time; a call made while another is running is dropped and returns false.
export function createSingleFlight() {
  let running = false;
  return async (task: () => Promise<void>): Promise<boolean> => {
    if (running) return false;
    running = true;
    try {
      await task();
    } finally {
      running = false;
    }
    return true;
  };
}

// A start that began at generation g may open the mic only if no turn or cancel happened since.
export function shouldProceedWithStart(startedAt: number, current: number): boolean {
  return startedAt === current;
}

// True from the start of a spoken response until its last line ends or it is stopped.
export function createSpeakingFlag() {
  let current: number | null = null;
  return {
    begin(gen: number) {
      current = gen;
    },
    // An older, superseded call cannot clear a newer one.
    end(gen: number) {
      if (current === gen) current = null;
    },
    clear() {
      current = null;
    },
    active(): boolean {
      return current !== null;
    },
  };
}

// A tap while the app speaks stops the voice and starts listening in the same tap.
export function tapIntent(speaking: boolean): "barge-in" | "toggle" {
  return speaking ? "barge-in" : "toggle";
}

// The next step (listen or camera) runs only when the speech played to its end.
export function shouldRunNextStep(completed: boolean): boolean {
  return completed;
}
