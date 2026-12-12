import * as SecureStore from "expo-secure-store";

const TOKEN_KEY = "bolparchi.token";
const SERVER_KEY = "bolparchi.server_url";

export const loadToken = () => SecureStore.getItemAsync(TOKEN_KEY);
export const saveToken = (token: string) => SecureStore.setItemAsync(TOKEN_KEY, token);
export const clearToken = () => SecureStore.deleteItemAsync(TOKEN_KEY);

const ALERT_CURSOR_KEY = "bolparchi.alert_cursor";
export const loadAlertCursor = () => SecureStore.getItemAsync(ALERT_CURSOR_KEY);
export const saveAlertCursor = (value: string) => SecureStore.setItemAsync(ALERT_CURSOR_KEY, value);
export const clearAlertCursor = () => SecureStore.deleteItemAsync(ALERT_CURSOR_KEY);

export const loadServerUrl = () => SecureStore.getItemAsync(SERVER_KEY);
export const saveServerUrl = (url: string) => SecureStore.setItemAsync(SERVER_KEY, url);
export const clearServerUrl = () => SecureStore.deleteItemAsync(SERVER_KEY);
