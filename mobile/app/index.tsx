import { useRouter } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { AppState, Pressable, ScrollView, Text, TextInput, View } from "react-native";

import { api, type Config } from "../src/api";
import { GuardianPanel, TodayStrip } from "../src/components/HomePanels";
import { Button, colors, Screen, styles } from "../src/components/ui";
import { asksPhoto, homeHint, languageChanged, shouldSendAppOpen, submittedText } from "../src/home/view";
import { onNotificationTurn, takeNotificationTurn } from "../src/notify/tapBus";
import { useGuardianData, useToday } from "../src/state/homeData";
import { useSession } from "../src/state/session";
import { useVoiceButton, type Exchange } from "../src/voice/useVoiceButton";

const REFRESH_MS = 30_000;

export default function Home() {
  const { me, reloadMe } = useSession();
  const router = useRouter();
  const [exchange, setExchange] = useState<Exchange | null>(null);
  const [typed, setTyped] = useState("");
  const [error, setError] = useState<string | null>(null);

  const [stt, setStt] = useState<Config["stt"]>("device");
  useEffect(() => {
    api.config().then((c) => setStt(c.stt), () => undefined);
  }, []);

  const voice = useVoiceButton({
    language: me?.device.language ?? "en",
    serverStt: stt,
    onExchange: (e) => {
      setError(null);
      setExchange(e);
      // The server switched languages: reload so the recognizer and voice follow it next turn.
      if (languageChanged(me?.device.language, e.response.language)) void reloadMe();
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

  // Tells the server the patient opened the app, so it can ask about unconfirmed doses.
  const isPatient = me?.device.role === "patient";
  const sendEventRef = useRef(sendEvent);
  sendEventRef.current = sendEvent;
  const lastOpen = useRef<number | null>(null);
  useEffect(() => {
    if (!isPatient) return;
    const open = async () => {
      if (!shouldSendAppOpen(lastOpen.current, Date.now())) return;
      if (await sendEventRef.current("app_open")) lastOpen.current = Date.now();
    };
    if (AppState.currentState === "active") void open();
    const sub = AppState.addEventListener("change", (s) => {
      if (s === "active") void open();
    });
    return () => sub.remove();
  }, [isPatient]);

  const isGuardian = me?.device.role === "guardian";
  const paired = !!me?.device.patient_id;
  const unpaired = isGuardian && !paired;
  const version = Math.max(me?.state_version ?? 0, exchange?.response.state_version ?? 0);
  const today = useToday(!!me && !isGuardian, version);
  const guardian = useGuardianData(isGuardian && paired, version);

  // Picks up changes made elsewhere, such as a guardian's alert or a dose logged on another phone.
  useEffect(() => {
    const timer = setInterval(() => void reloadMe(), REFRESH_MS);
    return () => clearInterval(timer);
  }, [reloadMe]);

  return (
    <Screen>
      <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
        <Text style={styles.title}>BolParchi</Text>
        <Button label="Settings" secondary onPress={() => router.push("/settings")} />
      </View>

      {today && !isGuardian ? <TodayStrip today={today} /> : null}

      <ScrollView style={{ flex: 1 }} contentContainerStyle={{ gap: 12 }}>
        {exchange ? (
          <>
            {exchange.said ? <Bubble text={exchange.said} mine /> : null}
            {exchange.response.lines.map((line) => (
              <Bubble key={line.key} text={line.text} />
            ))}
          </>
        ) : (
          <Text style={{ fontSize: 20, color: colors.muted }}>{homeHint({ isGuardian, paired })}</Text>
        )}
        {isGuardian && paired ? (
          <GuardianPanel medicines={guardian.medicines} alerts={guardian.alerts} failed={guardian.failed} />
        ) : null}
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
              onPress={voice.toggle}
              style={{
                width: 160,
                height: 160,
                borderRadius: 80,
                backgroundColor: voice.listening ? colors.danger : colors.primary,
                alignItems: "center",
                justifyContent: "center",
                opacity: voice.busy ? 0.5 : 1,
              }}
            >
              <Text style={{ color: colors.primaryInk, fontSize: 24, fontWeight: "800" }}>
                {voice.busy ? "..." : voice.listening ? "Tap to send" : "Speak"}
              </Text>
            </Pressable>
          </View>
          {asksPhoto(exchange?.response.action.type) ? (
            <View style={{ flexDirection: "row", gap: 8 }}>
              <Button label="Camera" onPress={() => void voice.takePhoto("camera")} />
              <Button label="Upload" secondary onPress={() => void voice.takePhoto("gallery")} />
            </View>
          ) : null}
          <View style={{ flexDirection: "row", gap: 8 }}>
            <TextInput
              style={[styles.input, { flex: 1 }]}
              placeholder="Type instead"
              value={typed}
              onChangeText={setTyped}
              onSubmitEditing={(e) => {
                const text = submittedText(e.nativeEvent.text, typed);
                if (voice.busy || !text.trim()) return;
                void voice.sendTyped(text);
                setTyped("");
              }}
              returnKeyType="send"
              autoCapitalize="none"
              autoCorrect={false}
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
        backgroundColor: mine ? "#D6E6FB" : "#E9ECEF",
        borderRadius: 16,
        padding: 14,
      }}
    >
      <Text style={{ fontSize: 24, color: colors.ink }}>{text}</Text>
    </View>
  );
}
