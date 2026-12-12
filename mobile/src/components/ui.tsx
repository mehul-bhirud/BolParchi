import type { ReactNode } from "react";
import { Pressable, StyleSheet, Text, View, type StyleProp, type ViewStyle } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import type { Language } from "../api";

export const colors = {
  bg: "#FFFFFF",
  ink: "#16202A",
  muted: "#5B6672",
  primary: "#1E6FD9",
  primaryInk: "#FFFFFF",
  border: "#C9D3DE",
  danger: "#B3261E",
};

export const LANGUAGE_NAMES: Record<Language, string> = {
  hi: "हिन्दी",
  mr: "मराठी",
  bn: "বাংলা",
  en: "English",
};

export function Screen({ children, style }: { children: ReactNode; style?: StyleProp<ViewStyle> }) {
  return (
    <SafeAreaView style={styles.screen}>
      <View style={[styles.body, style]}>{children}</View>
    </SafeAreaView>
  );
}

export function Button({
  label,
  onPress,
  disabled,
  secondary,
}: {
  label: string;
  onPress: () => void;
  disabled?: boolean;
  secondary?: boolean;
}) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      disabled={disabled}
      onPress={onPress}
      style={[styles.button, secondary && styles.buttonSecondary, disabled && styles.disabled]}
    >
      <Text style={[styles.buttonText, secondary && styles.buttonTextSecondary]}>{label}</Text>
    </Pressable>
  );
}

export function Choice({ label, selected, onPress }: { label: string; selected: boolean; onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="radio"
      accessibilityState={{ selected }}
      onPress={onPress}
      style={[styles.choice, selected && styles.choiceSelected]}
    >
      <Text style={[styles.choiceText, selected && styles.choiceTextSelected]}>{label}</Text>
    </Pressable>
  );
}

export const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.bg },
  body: { flex: 1, padding: 24, gap: 16 },
  title: { fontSize: 28, fontWeight: "700", color: colors.ink },
  heading: { fontSize: 18, fontWeight: "600", color: colors.ink, marginTop: 8 },
  text: { fontSize: 18, color: colors.ink },
  muted: { fontSize: 16, color: colors.muted },
  error: { fontSize: 15, color: colors.danger },
  input: {
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: 10,
    paddingHorizontal: 12,
    paddingVertical: 10,
    fontSize: 16,
    color: colors.ink,
  },
  row: { flexDirection: "row", flexWrap: "wrap", gap: 10 },
  button: {
    backgroundColor: colors.primary,
    borderRadius: 12,
    paddingVertical: 14,
    paddingHorizontal: 20,
    alignItems: "center",
  },
  buttonSecondary: { backgroundColor: colors.bg, borderWidth: 1, borderColor: colors.primary },
  buttonText: { color: colors.primaryInk, fontSize: 17, fontWeight: "600" },
  buttonTextSecondary: { color: colors.primary },
  disabled: { opacity: 0.5 },
  choice: {
    borderWidth: 2,
    borderColor: colors.border,
    borderRadius: 12,
    paddingVertical: 14,
    paddingHorizontal: 18,
    minWidth: 120,
    alignItems: "center",
  },
  choiceSelected: { borderColor: colors.primary, backgroundColor: "#E8F1FD" },
  choiceText: { fontSize: 18, color: colors.ink },
  choiceTextSelected: { color: colors.primary, fontWeight: "700" },
});
