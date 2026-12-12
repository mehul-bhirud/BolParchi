import { Stack } from "expo-router";
import { ActivityIndicator } from "react-native";

import { ServerDown } from "../src/components/ServerDown";
import { Screen } from "../src/components/ui";
import { SessionProvider, useSession } from "../src/state/session";

function Gate() {
  const { status } = useSession();

  if (status === "loading") {
    return (
      <Screen style={{ justifyContent: "center" }}>
        <ActivityIndicator size="large" />
      </Screen>
    );
  }
  if (status === "unreachable") return <ServerDown />;

  return (
    <Stack screenOptions={{ headerShown: false }}>
      <Stack.Protected guard={status === "ready"}>
        <Stack.Screen name="index" />
        <Stack.Screen name="pair" options={{ headerShown: true, title: "Pairing" }} />
        <Stack.Screen name="settings" options={{ headerShown: true, title: "Settings" }} />
      </Stack.Protected>
      <Stack.Protected guard={status === "unregistered"}>
        <Stack.Screen name="onboarding" />
      </Stack.Protected>
    </Stack>
  );
}

export default function RootLayout() {
  return (
    <SessionProvider>
      <Gate />
    </SessionProvider>
  );
}
