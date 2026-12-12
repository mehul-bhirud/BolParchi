import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Text, TextInput } from "react-native";

import { api, ApiError } from "../src/api";
import { Button, Screen, styles } from "../src/components/ui";
import { digitsOnly, submittedText } from "../src/home/view";
import { useSession } from "../src/state/session";
import { useVoiceButton } from "../src/voice/useVoiceButton";

export default function Pair() {
  const { me, refresh } = useSession();
  const router = useRouter();
  const isGuardian = me?.device.role === "guardian";

  return (
    <Screen>
      {isGuardian ? <GuardianPair onDone={() => refresh().then(() => router.back())} /> : <PatientCode />}
    </Screen>
  );
}

function PatientCode() {
  const [code, setCode] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    setError(null);
    api
      .createPairingCode()
      .then((c) => setCode(c.code))
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Could not get a code"));
  };
  useEffect(load, []);

  return (
    <>
      <Text style={styles.text}>Give this code to the family member. It works for a few minutes.</Text>
      <Text style={{ fontSize: 56, fontWeight: "700", letterSpacing: 8 }}>{code ?? "......"}</Text>
      {error ? <Text style={styles.error}>{error}</Text> : null}
      <Button label="New code" secondary onPress={load} />
    </>
  );
}

function GuardianPair({ onDone }: { onDone: () => void }) {
  const { me } = useSession();
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const voice = useVoiceButton({
    language: me?.device.language ?? "en",
    onTranscript: (text) => setCode(digitsOnly(text)),
    onError: setError,
  });

  const submit = async (value: string) => {
    if (value.length !== 6) return;
    setBusy(true);
    setError(null);
    try {
      await api.pair(value);
      onDone();
    } catch (e) {
      setError(e instanceof ApiError && e.code === "code_invalid" ? "That code is not valid or has expired" : "Could not pair");
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <Text style={styles.text}>Enter the 6 digit code shown on the patient phone, or say it.</Text>
      <TextInput
        style={[styles.input, { fontSize: 32, letterSpacing: 6 }]}
        keyboardType="number-pad"
        maxLength={6}
        value={code}
        onChangeText={(t) => setCode(digitsOnly(t))}
        onSubmitEditing={(e) => void submit(digitsOnly(submittedText(e.nativeEvent.text, code)))}
        autoCapitalize="none"
        autoCorrect={false}
        placeholder="000000"
      />
      <Button
        label={voice.listening ? "Listening, tap to stop" : "Say the code"}
        secondary
        onPress={() => (voice.listening ? voice.release() : void voice.press())}
      />
      {error ? <Text style={styles.error}>{error}</Text> : null}
      <Button label="Pair" onPress={() => void submit(code)} disabled={busy || code.length !== 6} />
    </>
  );
}
