import { useState } from "react";
import { Text, TextInput } from "react-native";

import { getServerUrl } from "../api";
import { useSession } from "../state/session";
import { Button, Screen, styles } from "./ui";

// Shown whenever the backend cannot be reached. The address can be changed in development.
export function ServerDown() {
  const { refresh, changeServer } = useSession();
  const [url, setUrl] = useState(getServerUrl());
  const [busy, setBusy] = useState(false);

  const retry = async () => {
    setBusy(true);
    try {
      await refresh();
    } finally {
      setBusy(false);
    }
  };

  return (
    <Screen>
      <Text style={styles.title}>Server not reachable</Text>
      <Text style={styles.text}>The app could not reach the BolParchi server. Check that it is running and that this phone is online.</Text>
      <Text style={styles.muted}>Trying {getServerUrl()}</Text>
      <Button label={busy ? "Trying again" : "Try again"} onPress={retry} disabled={busy} />
      {__DEV__ ? (
        <>
          <Text style={styles.heading}>Server address</Text>
          <TextInput
            accessibilityLabel="Server address"
            style={styles.input}
            value={url}
            onChangeText={setUrl}
            autoCapitalize="none"
            autoCorrect={false}
            keyboardType="url"
          />
          <Button label="Use this address" secondary onPress={() => changeServer(url.trim() || null)} />
        </>
      ) : null}
    </Screen>
  );
}
