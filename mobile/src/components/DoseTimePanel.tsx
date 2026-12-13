// Small panel to set or remove one medicine's own time for a slot. Core components only.

import { useEffect, useState } from "react";
import { Modal, Pressable, Text, View } from "react-native";

import { api } from "../api";
import type { Slot } from "../api";
import { PERIOD_HINT, periodOf, stepTime, TIME_PRESETS, timeLabel } from "../home/doseTime";
import { Button, colors } from "./ui";

export interface DoseTimeTarget {
  medicineId: string;
  name: string;
  slot: Slot;
  slotLabel: string;
  // The medicine's own time, or null when it has none.
  current: string | null;
  // Where the steppers start when there is no own time yet.
  start: string;
}

function Stepper({ label, onStep }: { label: string; onStep: (dir: 1 | -1) => void }) {
  const round = {
    width: 64,
    height: 64,
    borderRadius: 32,
    borderWidth: 2,
    borderColor: colors.primary,
    alignItems: "center",
    justifyContent: "center",
  } as const;
  return (
    <View style={{ alignItems: "center", gap: 6 }}>
      <Text style={{ fontSize: 18, color: colors.muted }}>{label}</Text>
      <View style={{ flexDirection: "row", gap: 16 }}>
        <Pressable accessibilityRole="button" accessibilityLabel={`${label} earlier`} onPress={() => onStep(-1)} style={round}>
          <Text style={{ fontSize: 36, fontWeight: "700", color: colors.primary }}>-</Text>
        </Pressable>
        <Pressable accessibilityRole="button" accessibilityLabel={`${label} later`} onPress={() => onStep(1)} style={round}>
          <Text style={{ fontSize: 36, fontWeight: "700", color: colors.primary }}>+</Text>
        </Pressable>
      </View>
    </View>
  );
}

export function DoseTimePanel({
  target,
  onClose,
  onSaved,
}: {
  target: DoseTimeTarget | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [value, setValue] = useState("08:00");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (target) {
      setValue(target.current ?? target.start);
      setError(null);
    }
  }, [target]);

  const submit = async (time: string | null) => {
    if (!target || busy) return;
    setBusy(true);
    setError(null);
    try {
      await api.setMedicineTime(target.medicineId, target.slot, time);
      onSaved();
      onClose();
    } catch {
      setError("Could not save. Try again.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal visible={target !== null} transparent animationType="fade" onRequestClose={onClose}>
      <View style={{ flex: 1, justifyContent: "center", padding: 24, backgroundColor: "rgba(0,0,0,0.5)" }}>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Close"
          onPress={onClose}
          style={{ position: "absolute", top: 0, left: 0, right: 0, bottom: 0 }}
        />
        {target ? (
          <View style={{ backgroundColor: colors.bg, borderRadius: 16, padding: 20, gap: 16 }}>
            <Text style={{ fontSize: 24, fontWeight: "700", color: colors.ink }}>{target.name}</Text>
            <Text style={{ fontSize: 18, color: colors.muted }}>Set a time for the {target.slotLabel.toLowerCase()} dose</Text>
            <Text
              accessibilityRole="header"
              accessibilityLabel={`Time ${timeLabel(value)}`}
              style={{ fontSize: 44, fontWeight: "800", color: colors.ink, textAlign: "center" }}
            >
              {timeLabel(value)}
            </Text>
            <View style={{ flexDirection: "row", justifyContent: "space-around" }}>
              <Stepper label="Hour" onStep={(d) => setValue((v) => stepTime(v, "hour", d))} />
              <Stepper label="Minute" onStep={(d) => setValue((v) => stepTime(v, "minute", d))} />
            </View>
            <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8, justifyContent: "center" }}>
              {TIME_PRESETS[target.slot].map((p) => (
                <Pressable
                  key={p}
                  accessibilityRole="button"
                  accessibilityLabel={timeLabel(p)}
                  accessibilityState={{ selected: p === value }}
                  onPress={() => setValue(p)}
                  style={{
                    borderWidth: 2,
                    borderColor: p === value ? colors.primary : colors.border,
                    backgroundColor: p === value ? "#E8F1FD" : colors.bg,
                    borderRadius: 12,
                    paddingVertical: 10,
                    paddingHorizontal: 14,
                  }}
                >
                  <Text style={{ fontSize: 18, color: p === value ? colors.primary : colors.ink, fontWeight: p === value ? "700" : "400" }}>
                    {timeLabel(p)}
                  </Text>
                </Pressable>
              ))}
            </View>
            {/* A time outside this dose's period cannot be saved, so the hint turns red. */}
            <Text style={{ fontSize: 16, color: periodOf(value) === target.slot ? colors.muted : colors.danger }}>
              {PERIOD_HINT[target.slot]}
            </Text>
            {error ? <Text style={{ fontSize: 16, color: colors.danger }}>{error}</Text> : null}
            <Button label="Save" disabled={busy || periodOf(value) !== target.slot} onPress={() => void submit(value)} />
            {target.current ? <Button label="Remove time" secondary disabled={busy} onPress={() => void submit(null)} /> : null}
            <Button label="Cancel" secondary disabled={busy} onPress={onClose} />
          </View>
        ) : null}
      </View>
    </Modal>
  );
}
