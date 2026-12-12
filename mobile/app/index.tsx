import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Pressable, ScrollView, Text, TextInput, View } from "react-native";

import { Button, colors, Screen, styles } from "../src/components/ui";
import { onNotificationTurn, takeNotificationTurn } from "../src/notify/tapBus";
import { useSession } from "../src/state/session";
import { useVoiceButton, type Exchange } from "../src/voice/useVoiceButton";

const SLOT_LABELS = { morning: "Morning", afternoon: "Afternoon", evening: "Evening", night: "Night" } as const;

export default function Home() {
  const { me } = useSession();
  const router = useRouter();
  const [exchange, setExchange] = useState<Exchange | null>(null);
  const [typed, setTyped] = useState("");
  const [error, setError] = useState<string | null>(null);

  const voice = useVoiceButton({
    language: me?.device.language ?? "en",
    onExchange: (e) => {
      setError(null);
      setExchange(e);
    },
    onError: setError,
  });

  const { sendEvent } = voice;
  useEffect(() => {
    const fire = () => {
      if (takeNotificationTurn()) void sendEvent("notification");
    };
    fire();
    return onNotificationTurn(fire);
  }, [sendEvent]);

  const isGuardian = me?.device.role === "guardian";
  const unpaired = isGuardian && !me?.device.patient_id;
  const slotTimes = me?.patient?.slot_times;

  return (
    <Screen>
      <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
        <Text style={styles.title}>BolParchi</Text>
        <Button label="Settings" secondary onPress={() => router.push("/settings")} />
      </View>

      {slotTimes && !isGuardian ? (
        <View style={styles.row}>
          {(Object.keys(SLOT_LABELS) as (keyof typeof SLOT_LABELS)[]).map((slot) => (
            <View key={slot} style={{ minWidth: 70 }}>
              <Text style={styles.muted}>{SLOT_LABELS[slot]}</Text>
              <Text style={styles.text}>{slotTimes[slot]}</Text>
            </View>
          ))}
        </View>
      ) : null}

      <ScrollView style={{ flex: 1 }} contentContainerStyle={{ gap: 12 }}>
        {exchange ? (
          <>
            {exchange.said ? <Bubble text={exchange.said} mine /> : null}
            {exchange.response.lines.map((line) => (
              <Bubble key={line.key} text={line.text} />
            ))}
          </>
        ) : (
          <Text style={styles.muted}>Hold the button and speak, or type below.</Text>
        )}
        {voice.listening && voice.interim ? <Bubble text={voice.interim} mine /> : null}
        {error ? <Text style={styles.error}>{error}</Text> : null}
      </ScrollView>

      {unpaired ? (
        <Button label="Pair with a patient" onPress={() => router.push("/pair")} />
      ) : (
        <>
          <View style={{ alignItems: "center" }}>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Speak"
              disabled={voice.busy}
              onPressIn={voice.press}
              onPressOut={voice.release}
              style={{
                width: 140,
                height: 140,
                borderRadius: 70,
                backgroundColor: voice.listening ? colors.danger : colors.primary,
                alignItems: "center",
                justifyContent: "center",
                opacity: voice.busy ? 0.5 : 1,
              }}
            >
              <Text style={{ color: colors.primaryInk, fontSize: 20, fontWeight: "700" }}>
                {voice.busy ? "..." : voice.listening ? "Listening" : "Speak"}
              </Text>
            </Pressable>
          </View>
          <View style={{ flexDirection: "row", gap: 8 }}>
            <TextInput
              style={[styles.input, { flex: 1 }]}
              placeholder="Type instead"
              value={typed}
              onChangeText={setTyped}
              onSubmitEditing={() => {
                void voice.sendTyped(typed);
                setTyped("");
              }}
              returnKeyType="send"
            />
          </View>
          <Button label="Pairing" secondary onPress={() => router.push("/pair")} />
        </>
      )}
    </Screen>
  );
}

function Bubble({ text, mine }: { text: string; mine?: boolean }) {
  return (
    <View
      style={{
        alignSelf: mine ? "flex-end" : "flex-start",
        maxWidth: "90%",
        backgroundColor: mine ? "#E8F1FD" : "#F1F3F5",
        borderRadius: 16,
        padding: 14,
      }}
    >
      <Text style={{ fontSize: 22, color: colors.ink }}>{text}</Text>
    </View>
  );
}
