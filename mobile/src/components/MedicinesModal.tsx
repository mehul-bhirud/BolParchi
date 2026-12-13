// A pop-up listing every medicine with its dose, times, stock and course, plus family alerts.

import { useState } from "react";
import { Modal, Pressable, ScrollView, Text, View } from "react-native";

import type { Alert, Medicine, Slot, SlotTimes } from "../api";
import { timeLabel } from "../home/doseTime";
import { alertLine, daysLeftText, isLowStock, isUrgentAlert } from "../home/view";
import { DoseTimePanel, type DoseTimeTarget } from "./DoseTimePanel";
import { Button, colors, styles } from "./ui";

const SLOT_LABELS: Record<Slot, string> = { morning: "Morning", afternoon: "Afternoon", evening: "Evening", night: "Night" };
const FOOD: Record<string, string> = {
  before: "Before food",
  after: "After food",
  with: "With food",
  empty_stomach: "Empty stomach",
};

const nameOf = (m: Medicine) => {
  const name = m.brand ?? m.generic ?? m.item.name_heard;
  return m.item.strength && !name.includes(m.item.strength) ? `${name} ${m.item.strength}` : name;
};

function doseLine(m: Medicine): string {
  const { amount, unit, food } = m.item;
  const parts = [amount ? `${amount} ${unit ?? ""}`.trim() : "Dose not set", food ? FOOD[food] : null];
  return parts.filter(Boolean).join(", ");
}

function courseLine(m: Medicine): string {
  if (m.as_needed) return "When needed";
  if (m.item.continue || !m.end_date) return "Ongoing";
  return `Until ${new Date(`${m.end_date}T00:00:00`).toLocaleDateString()}`;
}

function MedicineCard({ m, onPickSlot }: { m: Medicine; onPickSlot: (slot: Slot) => void }) {
  const slots = (Object.keys(SLOT_LABELS) as Slot[]).filter((s) => m.item.slots[s]);
  const low = isLowStock(m);
  return (
    <View style={{ borderWidth: 2, borderColor: colors.border, borderRadius: 12, padding: 12, gap: 6 }}>
      <Text style={{ fontSize: 24, fontWeight: "800", color: colors.ink }}>{nameOf(m)}</Text>
      <Text style={{ fontSize: 20, color: colors.ink }}>{doseLine(m)}</Text>
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
        {slots.map((s) => {
          const own = m.times?.[s];
          return (
            <Pressable
              key={s}
              accessibilityRole="button"
              accessibilityLabel={`${SLOT_LABELS[s]}${own ? ` at ${timeLabel(own)}` : ""}. Tap to set a time`}
              onPress={() => onPickSlot(s)}
              style={{ borderRadius: 10, borderWidth: 2, borderColor: colors.primary, paddingHorizontal: 10, paddingVertical: 6 }}
            >
              <Text style={{ fontSize: 18, fontWeight: "700", color: colors.primary }}>
                {SLOT_LABELS[s]}
                {own ? ` ${timeLabel(own)}` : ""}
              </Text>
            </Pressable>
          );
        })}
      </View>
      <View style={{ flexDirection: "row", justifyContent: "space-between", gap: 8 }}>
        <Text style={{ fontSize: 20, fontWeight: "700", color: low ? colors.danger : colors.ink }}>
          {daysLeftText(m)}
          {m.countable && m.stock_added && m.units !== null ? ` (${Math.round(m.units)} at home)` : ""}
        </Text>
        <Text style={{ fontSize: 18, color: colors.muted }}>{courseLine(m)}</Text>
      </View>
    </View>
  );
}

export function MedicinesModal({
  visible,
  onClose,
  medicines,
  alerts,
  slotTimes,
  onChanged,
}: {
  visible: boolean;
  onClose: () => void;
  medicines: Medicine[] | null;
  alerts: Alert[];
  slotTimes: SlotTimes | null;
  onChanged: () => void;
}) {
  const [target, setTarget] = useState<DoseTimeTarget | null>(null);
  const active = (medicines ?? []).filter((m) => m.end_date === null || new Date(`${m.end_date}T23:59:59`) >= new Date());
  return (
    <Modal visible={visible} animationType="slide" onRequestClose={onClose}>
      <View style={{ flex: 1, padding: 16, gap: 12, backgroundColor: colors.bg }}>
        <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
          <Text style={styles.title}>Medicines</Text>
          <Button label="Close" secondary onPress={onClose} />
        </View>
        <ScrollView contentContainerStyle={{ gap: 12, paddingBottom: 24 }}>
          {medicines === null ? <Text style={styles.muted}>Loading</Text> : null}
          {medicines && active.length === 0 ? (
            <Text style={{ fontSize: 20, color: colors.muted }}>No medicines yet. Tap Speak and say "new prescription".</Text>
          ) : null}
          {active.map((m) => (
            <MedicineCard
              key={m.id}
              m={m}
              onPickSlot={(slot) =>
                setTarget({
                  medicineId: m.id,
                  name: nameOf(m),
                  slot,
                  slotLabel: SLOT_LABELS[slot],
                  current: m.times?.[slot] ?? null,
                  start: slotTimes?.[slot] ?? "08:00",
                })
              }
            />
          ))}
          {alerts.length > 0 ? <Text style={styles.heading}>Family alerts</Text> : null}
          {alerts.slice(0, 10).map((a) => {
            const urgent = isUrgentAlert(a);
            const med = (medicines ?? []).find((m) => m.id === a.payload.medicine_id);
            return (
              <View key={a.id} style={{ borderLeftWidth: 6, borderLeftColor: urgent ? colors.danger : colors.muted, paddingLeft: 10 }}>
                <Text style={{ fontSize: 20, color: urgent ? colors.danger : colors.ink, fontWeight: urgent ? "700" : "400" }}>
                  {alertLine(a, med ? nameOf(med) : null)}
                </Text>
                <Text style={styles.muted}>{new Date(a.created_at).toLocaleString()}</Text>
              </View>
            );
          })}
        </ScrollView>
      </View>
      <DoseTimePanel target={target} onClose={() => setTarget(null)} onSaved={onChanged} />
    </Modal>
  );
}
