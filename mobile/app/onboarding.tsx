import { useState } from "react";
import { Text, View } from "react-native";

import { ApiError, LANGUAGES, type Language, type Role } from "../src/api";
import { Button, Choice, LANGUAGE_NAMES, Screen, styles } from "../src/components/ui";
import { useSession } from "../src/state/session";

export default function Onboarding() {
  const { register, refresh } = useSession();
  const [role, setRole] = useState<Role | null>(null);
  const [language, setLanguage] = useState<Language | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async () => {
    if (!role || !language) return;
    setBusy(true);
    setError(null);
    try {
      await register(role, language);
    } catch (e) {
      if (e instanceof ApiError && e.code === "network_error") {
        await refresh();
      } else {
        setError(e instanceof ApiError ? e.message : "Something went wrong. Try again.");
      }
    } finally {
      setBusy(false);
    }
  };

  return (
    <Screen>
      <Text style={styles.title}>Welcome to BolParchi</Text>
      <Text style={styles.heading}>Who is using this phone?</Text>
      <View style={styles.row}>
        <Choice label="Patient" selected={role === "patient"} onPress={() => setRole("patient")} />
        <Choice label="Guardian" selected={role === "guardian"} onPress={() => setRole("guardian")} />
      </View>
      <Text style={styles.heading}>Language</Text>
      <View style={styles.row}>
        {LANGUAGES.map((l) => (
          <Choice key={l} label={LANGUAGE_NAMES[l]} selected={language === l} onPress={() => setLanguage(l)} />
        ))}
      </View>
      {error ? <Text style={styles.error}>{error}</Text> : null}
      <Button label="Continue" onPress={submit} disabled={!role || !language || busy} />
    </Screen>
  );
}
