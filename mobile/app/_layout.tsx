import { Stack } from "expo-router";
import { useEffect } from "react";
import { ActivityIndicator } from "react-native";

import { ServerDown } from "../src/components/ServerDown";
import { Screen } from "../src/components/ui";
import { useNotifications } from "../src/notify/useNotifications";
import { SessionProvider, useSession } from "../src/state/session";
import { applyAudioMode } from "../src/voice/speak";

// Mounted only once signed in, so notification taps always find a navigator.
function NotificationsHost() {
  const { me } = useSession();
  useNotifications(me);
  return null;
}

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
    <>
    {status === "ready" ? <NotificationsHost /> : null}
    <Stack screenOptions={{ headerShown: false, headerBackTitle: "Home" }}>
      <Stack.Protected guard={status === "ready"}>
        <Stack.Screen name="index" options={{ title: "Home" }} />
        <Stack.Screen name="pair" options={{ headerShown: true, title: "Pairing" }} />
        <Stack.Screen name="settings" options={{ headerShown: true, title: "Settings" }} />
      </Stack.Protected>
      <Stack.Protected guard={status === "unregistered"}>
        <Stack.Screen name="onboarding" />
      </Stack.Protected>
    </Stack>
    </>
  );
}

export default function RootLayout() {
  useEffect(() => {
    void applyAudioMode();
  }, []);
  return (
    <SessionProvider>
      <Gate />
    </SessionProvider>
  );
}
