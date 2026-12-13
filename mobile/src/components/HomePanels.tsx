// Today strip for the patient and medicines plus alerts for the guardian.

import { Pressable, Text, View } from "react-native";

import type { Alert, Medicine, Today } from "../api";
import { alertLine, daysLeftText, isLowStock, isUrgentAlert, slotMark } from "../home/view";
import { colors, styles } from "./ui";

const SLOT_LABELS = { morning: "Morning", afternoon: "Afternoon", evening: "Evening", night: "Night" } as const;
const TONE = { ok: "#1B6B34", due: colors.primary, alert: colors.danger, quiet: colors.muted };

export function TodayStrip({ today }: { today: Today }) {
  return (
    <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }} accessibilityLabel="Today">
      {today.slots.map((s) => {
        const m = slotMark(s.state);
        return (
          <View
            key={s.slot}
            accessible
            accessibilityLabel={`${SLOT_LABELS[s.slot]} ${s.time}, ${m.label}`}
            style={{
              flexBasis: "47%",
              flexGrow: 1,
              alignItems: "center",
              paddingVertical: 8,
              borderRadius: 12,
              borderWidth: 2,
              borderColor: s.state === "empty" ? colors.border : TONE[m.tone],
            }}
          >
            <Text style={{ fontSize: 20, color: colors.ink }}>{SLOT_LABELS[s.slot]}</Text>
            <Text style={{ fontSize: 18, color: colors.muted }}>{s.time}</Text>
            <Text style={{ fontSize: 28, fontWeight: "800", color: TONE[m.tone], minHeight: 36 }}>{m.mark}</Text>
          </View>
        );
      })}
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
