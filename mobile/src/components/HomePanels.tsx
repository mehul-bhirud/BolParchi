// Today strip for the patient and medicines plus alerts for the guardian.

import { useState } from "react";
import { Pressable, Text, View } from "react-native";

import type { Alert, Medicine, Today, TodayDose, TodaySlot } from "../api";
import { alertLine, daysLeftText, doseLabel, doseText, isLowStock, isUrgentAlert, slotMark } from "../home/view";
import { DoseTimePanel, type DoseTimeTarget } from "./DoseTimePanel";
import { colors, styles } from "./ui";

const SLOT_LABELS = { morning: "Morning", afternoon: "Afternoon", evening: "Evening", night: "Night" } as const;
const TONE = { ok: "#1B6B34", due: colors.primary, alert: colors.danger, quiet: colors.muted };

// The next card is filled and large with white text; the others stay quiet.
function SlotCard({ slot, onPick }: { slot: TodaySlot; onPick: (dose: TodayDose) => void }) {
  const m = slotMark(slot.state);
  const next = slot.next;
  if (!next) return <SlotChip slot={slot} />;
  const ink = next ? colors.primaryInk : colors.ink;
  const tone = next ? colors.primaryInk : TONE[m.tone];
  const empty = slot.state === "empty";
  const names = slot.doses.map((d) => doseLabel(d)).join("; ");
  return (
    <View
      accessible={slot.doses.length === 0}
      accessibilityLabel={`${next ? "Next. " : ""}${SLOT_LABELS[slot.slot]}, ${m.label}${names ? `. ${names}` : ""}`}
      style={{
        flexBasis: "100%",
        flexGrow: 1,
        paddingVertical: next ? 16 : 8,
        paddingHorizontal: 12,
        gap: next ? 8 : 4,
        borderRadius: 12,
        borderWidth: 2,
        borderColor: next ? colors.primary : empty ? colors.border : TONE[m.tone],
        backgroundColor: next ? colors.primary : colors.bg,
        opacity: empty ? 0.6 : 1,
      }}
    >
      {next ? (
        <View style={{ alignSelf: "flex-start", backgroundColor: colors.primaryInk, borderRadius: 8, paddingHorizontal: 10, paddingVertical: 2 }}>
          <Text style={{ fontSize: 18, fontWeight: "800", color: colors.primary }}>Next</Text>
        </View>
      ) : null}
      <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
        <Text style={{ fontSize: next ? 30 : 20, fontWeight: next ? "800" : "400", color: ink }}>{SLOT_LABELS[slot.slot]}</Text>
        <Text style={{ fontSize: next ? 30 : 24, fontWeight: "800", color: tone }}>{m.mark}</Text>
      </View>
      {!empty ? <Text style={{ fontSize: next ? 20 : 16, fontWeight: next ? "700" : "400", color: tone }}>{m.label}</Text> : null}
      {slot.doses.map((d) => {
        const t = doseText(d);
        return (
          <Pressable
            key={d.medicine_id}
            accessibilityRole="button"
            accessibilityLabel={`${doseLabel(d)}. ${d.time ? "Tap to change the time" : "Tap to set a time"}`}
            onPress={() => onPick(d)}
            style={{ minHeight: 44, justifyContent: "center" }}
          >
            <Text style={{ fontSize: next ? 24 : 18, fontWeight: next ? "800" : "500", color: ink }}>{t.name}</Text>
            {t.time ? <Text style={{ fontSize: next ? 20 : 16, fontWeight: next ? "700" : "400", color: ink }}>{t.time}</Text> : null}
          </Pressable>
        );
      })}
    </View>
  );
}

// A small chip for a period that is not next: its name and how it went, in large text.
function SlotChip({ slot }: { slot: TodaySlot }) {
  const m = slotMark(slot.state);
  const empty = slot.state === "empty";
  const names = slot.doses.map((d) => doseLabel(d)).join("; ");
  return (
    <View
      accessible
      accessibilityLabel={`${SLOT_LABELS[slot.slot]}, ${m.label}${names ? `. ${names}` : ""}`}
      style={{
        flexBasis: "22%",
        flexGrow: 1,
        alignItems: "center",
        paddingVertical: 6,
        borderRadius: 10,
        borderWidth: 2,
        borderColor: empty ? colors.border : TONE[m.tone],
        opacity: empty ? 0.5 : 1,
      }}
    >
      <Text style={{ fontSize: 18, fontWeight: "700", color: colors.ink }}>{SLOT_LABELS[slot.slot]}</Text>
      <Text style={{ fontSize: 22, fontWeight: "800", color: TONE[m.tone], minHeight: 26 }}>{m.mark}</Text>
    </View>
  );
}

// onChanged runs after a medicine time is saved or removed, so the caller can reload.
export function TodayStrip({ today, onChanged }: { today: Today; onChanged: () => void }) {
  const [target, setTarget] = useState<DoseTimeTarget | null>(null);
  return (
    <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }} accessibilityLabel="Today">
      {[...today.slots].sort((a, b) => Number(b.next) - Number(a.next)).map((s) => (
        <SlotCard
          key={s.slot}
          slot={s}
          onPick={(d) =>
            setTarget({
              medicineId: d.medicine_id,
              name: doseText(d).name,
              slot: s.slot,
              slotLabel: SLOT_LABELS[s.slot],
              current: d.time,
              start: s.time,
            })
          }
        />
      ))}
      <DoseTimePanel target={target} onClose={() => setTarget(null)} onSaved={onChanged} />
    </View>
  );
}

export function GuardianPanel({
  medicines,
  alerts,
  failed,
}: {
  medicines: Medicine[] | null;
  alerts: Alert[];
  failed: boolean;
}) {
  return (
    <View style={{ gap: 8 }}>
      <Text style={styles.heading}>Alerts</Text>
      {alerts.length === 0 ? <Text style={{ fontSize: 18, color: colors.muted }}>No alerts</Text> : null}
      {alerts.slice(0, 10).map((a) => {
        const urgent = isUrgentAlert(a);
        const med = (medicines ?? []).find((m) => m.id === a.payload.medicine_id);
        const name = med ? (med.brand ?? med.generic ?? med.item.name_heard) : null;
        return (
          <View
            key={a.id}
            style={{
              borderLeftWidth: 6,
              borderLeftColor: urgent ? colors.danger : colors.muted,
              paddingLeft: 10,
              ...(urgent ? { backgroundColor: "#FDECEC", paddingVertical: 6 } : {}),
            }}
          >
            <Text style={{ fontSize: 20, color: urgent ? colors.danger : colors.ink, fontWeight: urgent ? "700" : "400" }}>
              {alertLine(a, name)}
            </Text>
            <Text style={styles.muted}>{new Date(a.created_at).toLocaleString()}</Text>
          </View>
        );
      })}
      <Text style={styles.heading}>Medicines</Text>
      {failed ? <Text style={styles.error}>Could not refresh</Text> : null}
      {medicines && medicines.length === 0 ? <Text style={{ fontSize: 18, color: colors.muted }}>None yet</Text> : null}
      {(medicines ?? []).map((m) => (
        <View key={m.id} style={{ flexDirection: "row", justifyContent: "space-between", gap: 8 }}>
          <Text style={{ fontSize: 20, color: colors.ink, flexShrink: 1 }}>{m.brand ?? m.generic ?? m.item.name_heard}</Text>
          <Text style={{ fontSize: 20, fontWeight: "700", color: isLowStock(m) ? colors.danger : colors.ink }}>
            {daysLeftText(m)}
          </Text>
        </View>
      ))}
    </View>
  );
}

// A large dismissable banner for a new alert; tapping it closes it.
export function AlertBanner({ text, onDismiss }: { text: string; onDismiss: () => void }) {
  return (
    <Pressable
      accessibilityRole="alert"
      accessibilityLabel={`New alert. ${text}. Tap to close.`}
      onPress={onDismiss}
      style={{ backgroundColor: colors.danger, borderRadius: 12, padding: 14, gap: 4 }}
    >
      <Text style={{ fontSize: 22, fontWeight: "700", color: colors.primaryInk }}>New alert</Text>
      <Text style={{ fontSize: 22, color: colors.primaryInk }}>{text}</Text>
      <Text style={{ fontSize: 16, color: colors.primaryInk }}>Tap to close</Text>
    </Pressable>
  );
}
