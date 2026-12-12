import { useState } from "react";
import { Alert, ScrollView, Text, TextInput, View } from "react-native";

import { ApiError, getServerUrl, LANGUAGES, SLOTS, type Slot, type SlotTimes } from "../src/api";
import { Button, Choice, LANGUAGE_NAMES, styles } from "../src/components/ui";
import { useSession } from "../src/state/session";
import { SIGN_OUT_CONFIRM } from "../src/state/signout";

const HHMM = /^([01][0-9]|2[0-3]):[0-5][0-9]$/;

export default function Settings() {
  const { me, setLanguage, setSlotTimes, changeServer, signOut } = useSession();
  const patient = me?.patient ?? null;
  const [times, setTimes] = useState<SlotTimes | null>(patient?.slot_times ?? null);
  const [server, setServer] = useState(getServerUrl());
  const [message, setMessage] = useState<string | null>(null);

  const run = async (action: () => Promise<void>, done: string) => {
    setMessage(null);
    try {
      await action();
      setMessage(done);
    } catch (e) {
      setMessage(e instanceof ApiError ? e.message : "Something went wrong. Try again.");
    }
  };

  const timesValid = times !== null && SLOTS.every((s) => HHMM.test(times[s]));

  return (
    <ScrollView contentContainerStyle={[styles.body, { flexGrow: 1 }]} keyboardShouldPersistTaps="handled">
      <Text style={styles.heading}>Language</Text>
      <View style={styles.row}>
        {LANGUAGES.map((l) => (
          <Choice
            key={l}
            label={LANGUAGE_NAMES[l]}
            selected={me?.device.language === l}
            onPress={() => run(() => setLanguage(l), "Language saved")}
          />
        ))}
      </View>

      {times ? (
        <>
          <Text style={styles.heading}>Medicine times</Text>
          {SLOTS.map((slot: Slot) => (
            <View key={slot} style={[styles.row, { alignItems: "center" }]}>
              <Text style={[styles.text, { width: 110 }]}>{slot[0].toUpperCase() + slot.slice(1)}</Text>
              <TextInput
                accessibilityLabel={`${slot} time`}
                style={[styles.input, { width: 100 }]}
                value={times[slot]}
                onChangeText={(v) => setTimes({ ...times, [slot]: v })}
                placeholder="HH:MM"
                keyboardType="numbers-and-punctuation"
                maxLength={5}
              />
            </View>
          ))}
          {!timesValid ? <Text style={styles.error}>Use 24 hour times like 08:00.</Text> : null}
          <Button label="Save times" disabled={!timesValid} onPress={() => run(() => setSlotTimes(times), "Times saved")} />
        </>
      ) : null}

      {__DEV__ ? (
        <>
          <Text style={styles.heading}>Server address</Text>
          <TextInput
            accessibilityLabel="Server address"
            style={styles.input}
            value={server}
            onChangeText={setServer}
            autoCapitalize="none"
            autoCorrect={false}
            keyboardType="url"
          />
          <Button label="Use this address" secondary onPress={() => run(() => changeServer(server.trim() || null), "Address saved")} />
        </>
      ) : null}

      {message ? <Text style={styles.muted}>{message}</Text> : null}
      <Button
        label="Sign out of this phone"
        secondary
        onPress={() =>
          Alert.alert(SIGN_OUT_CONFIRM.title, SIGN_OUT_CONFIRM.message, [
            { text: "Cancel", style: "cancel" },
            { text: SIGN_OUT_CONFIRM.confirm, style: "destructive", onPress: () => void signOut() },
          ])
        }
      />
    </ScrollView>
  );
}
