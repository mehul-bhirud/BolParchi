import { useRouter } from "expo-router";
import { Text } from "react-native";

import { Button, LANGUAGE_NAMES, Screen, styles } from "../src/components/ui";
import { useSession } from "../src/state/session";

// Placeholder home until the voice screen lands.
export default function Home() {
  const { me } = useSession();
  const router = useRouter();
  return (
    <Screen>
      <Text style={styles.title}>BolParchi</Text>
      <Text style={styles.text}>
        {me?.device.role === "guardian" ? "Guardian" : "Patient"} phone, {me ? LANGUAGE_NAMES[me.device.language] : ""}
      </Text>
      <Button label="Settings" secondary onPress={() => router.push("/settings")} />
    </Screen>
  );
}
