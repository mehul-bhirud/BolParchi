import type { ConfigContext, ExpoConfig } from "expo/config";

// Plain HTTP to the dev server is allowed unless APP_ENV is "production".
const allowCleartext = process.env.APP_ENV !== "production";

export default ({ config }: ConfigContext): ExpoConfig => ({
  ...(config as ExpoConfig),
  ios: {
    ...config.ios,
    infoPlist: {
      ...config.ios?.infoPlist,
      ...(allowCleartext ? { NSAppTransportSecurity: { NSAllowsLocalNetworking: true } } : {}),
    },
  },
  plugins: [
    ...(config.plugins ?? []),
    ["expo-build-properties", { android: { usesCleartextTraffic: allowCleartext } }],
  ],
});
