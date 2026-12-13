import { useRouter } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { AppState, Pressable, ScrollView, Text, TextInput, View } from "react-native";
import type { ScrollViewInstance } from "react-native";

import { api, type Config } from "../src/api";
import { AlertBanner, TodayStrip } from "../src/components/HomePanels";
import { MedicinesModal } from "../src/components/MedicinesModal";
import { Button, colors, Screen, styles } from "../src/components/ui";
import { bannerText, BANNER_MS, newAlerts } from "../src/home/alertBanner";
import { addPhotos as queuePhotos, asksStock, photoCountText, queueForAction, roomLeft } from "../src/home/photoQueue";
import { asksPhoto, homeHint, languageChanged, shouldSendAppOpen, submittedText } from "../src/home/view";
import { syncReminders } from "../src/notify/reminders";
import { onNotificationTurn, takeNotificationTurn } from "../src/notify/tapBus";
import { useGuardianData, useToday } from "../src/state/homeData";
import { useSession } from "../src/state/session";
import { useVoiceButton, type Exchange } from "../src/voice/useVoiceButton";

const REFRESH_MS = 30_000;
const CHAT_KEEP = 50;

export default function Home() {
  const { me, reloadMe } = useSession();
  const router = useRouter();
  const [exchange, setExchange] = useState<Exchange | null>(null);
  // The whole conversation stays on screen while the app is open, newest last.
  const [history, setHistory] = useState<Exchange[]>([]);
  const [medsOpen, setMedsOpen] = useState(false);
  const chat = useRef<ScrollViewInstance>(null);
  const [typed, setTyped] = useState("");
  const [error, setError] = useState<string | null>(null);
  // Photos waiting to be sent together while the stock step is open.
  const [queue, setQueue] = useState<string[]>([]);
  // Counts answered turns so the family panel reloads after each one.
  const [turns, setTurns] = useState(0);
  const [banner, setBanner] = useState<string | null>(null);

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
      setHistory((h) => [...h, e].slice(-CHAT_KEEP));
      setTurns((n) => n + 1);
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
  const { today, reload: reloadToday } = useToday(!!me && !isGuardian, version);
  // The patient phone shows the family panel too, so one phone shows everything.
  const showFamily = isPatient || (isGuardian && paired);
  const guardian = useGuardianData(showFamily, version, turns);

  const action = exchange?.response.action.type;
  useEffect(() => {
    setQueue((q) => (q.length === 0 ? q : queueForAction(q, action)));
  }, [action]);

  // A new alert that was not in the previous list shows a banner for a few seconds.
  const seenAlerts = useRef<number[] | null>(null);
  useEffect(() => {
    if (guardian.medicines === null) return;
    const fresh = newAlerts(seenAlerts.current, guardian.alerts);
    seenAlerts.current = guardian.alerts.map((a) => a.id);
    const text = bannerText(fresh, (a) => {
      const med = guardian.medicines?.find((m) => m.id === a.payload.medicine_id);
      return med ? (med.brand ?? med.generic ?? med.item.name_heard) : null;
    });
    if (text) setBanner(text);
  }, [guardian.alerts, guardian.medicines]);
  useEffect(() => {
    if (!banner) return;
    const timer = setTimeout(() => setBanner(null), BANNER_MS);
    return () => clearTimeout(timer);
  }, [banner]);

  const addToQueue = async (source: "camera" | "gallery") => {
    const room = roomLeft(queue);
    if (room === 0 || voice.busy) return;
    const uris = await voice.capturePhotos(source, room);
    if (uris.length > 0) setQueue((q) => queuePhotos(q, uris).queue);
  };
  const sendQueue = async () => {
    if (await voice.sendPhotos(queue)) setQueue([]);
  };

  // Picks up changes made elsewhere, such as a guardian's alert or a dose logged on another phone.
  useEffect(() => {
    const timer = setInterval(() => void reloadMe(), REFRESH_MS);
    return () => clearInterval(timer);
  }, [reloadMe]);

  return (
    <Screen>
      <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
        <Text style={[styles.title, { flexShrink: 1 }]} numberOfLines={1} adjustsFontSizeToFit>BolParchi</Text>
        <View style={{ flexDirection: "row", gap: 6 }}>
          {showFamily ? <Pill label="Medicines" onPress={() => setMedsOpen(true)} /> : null}
          <Pill label="Settings" onPress={() => router.push("/settings")} />
        </View>
      </View>

      {banner ? <AlertBanner text={banner} onDismiss={() => setBanner(null)} /> : null}

      {today && !isGuardian ? <TodayStrip
          today={today}
          onChanged={() => {
            void reloadToday();
            if (me?.patient) void syncReminders(me.patient).catch(() => undefined);
          }}
        /> : null}

      <ScrollView
        ref={chat}
        style={{ flex: 1 }}
        contentContainerStyle={{ gap: 12 }}
        onContentSizeChange={() => chat.current?.scrollToEnd({ animated: true })}
      >
        {history.length > 0 ? (
          history.map((e, i) => (
            <View key={i} style={{ gap: 8 }}>
              {e.said ? <Bubble text={e.said} mine /> : null}
              {e.response.lines.map((line, j) => (
                <Bubble key={`${i}-${j}-${line.key}`} text={line.text} />
              ))}
            </View>
          ))
        ) : (
          <Text style={{ fontSize: 20, color: colors.muted }}>{homeHint({ isGuardian, paired })}</Text>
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
              onPress={voice.toggle}
              style={{
                width: 116,
                height: 116,
                borderRadius: 58,
                backgroundColor: voice.listening ? colors.danger : colors.primary,
                alignItems: "center",
                justifyContent: "center",
                opacity: voice.busy ? 0.5 : 1,
              }}
            >
              <Text style={{ color: colors.primaryInk, fontSize: voice.listening ? 20 : 24, fontWeight: "800", textAlign: "center", paddingHorizontal: 10 }}>
                {voice.busy ? "..." : voice.listening ? "Tap to\nsend" : "Speak"}
              </Text>
            </Pressable>
          </View>
          {asksPhoto(exchange?.response.action.type) ? (
            <View style={{ flexDirection: "row", gap: 8 }}>
              <Button label="Camera" onPress={() => void voice.takePhoto("camera")} />
              <Button label="Upload" secondary onPress={() => void voice.takePhoto("gallery")} />
            </View>
          ) : null}
          {asksStock(action) ? (
            <View style={{ gap: 8 }}>
              <View style={{ flexDirection: "row", gap: 8 }}>
                <View style={{ flex: 1 }}>
                  <Button label="Camera" disabled={voice.busy || roomLeft(queue) === 0} onPress={() => void addToQueue("camera")} />
                </View>
                <View style={{ flex: 1 }}>
                  <Button label="Upload" secondary disabled={voice.busy || roomLeft(queue) === 0} onPress={() => void addToQueue("gallery")} />
                </View>
              </View>
              <View style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
                <Text style={{ fontSize: 24, fontWeight: "700", color: colors.ink, flex: 1 }}>{photoCountText(queue.length)}</Text>
                {queue.length > 0 ? <Button label="Clear" secondary disabled={voice.busy} onPress={() => setQueue([])} /> : null}
                <Button label="Send" disabled={voice.busy || queue.length === 0} onPress={() => void sendQueue()} />
              </View>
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
        </>
      )}
      <MedicinesModal
        visible={medsOpen}
        onClose={() => setMedsOpen(false)}
        medicines={guardian.medicines}
        alerts={guardian.alerts}
        slotTimes={me?.patient?.slot_times ?? null}
        onChanged={() => {
          setTurns((n) => n + 1);
          void reloadToday();
          if (me?.patient) void syncReminders(me.patient).catch(() => undefined);
        }}
      />
    </Screen>
  );
}

// A small header button, so the title and both buttons fit on one line.
function Pill({ label, onPress }: { label: string; onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      onPress={onPress}
      style={{ borderWidth: 2, borderColor: colors.primary, borderRadius: 20, paddingHorizontal: 12, paddingVertical: 8 }}
    >
      <Text style={{ fontSize: 17, fontWeight: "700", color: colors.primary }}>{label}</Text>
    </Pressable>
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
