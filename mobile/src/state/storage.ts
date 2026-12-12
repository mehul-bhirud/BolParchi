import * as SecureStore from "expo-secure-store";

const TOKEN_KEY = "bolparchi.token";
const SERVER_KEY = "bolparchi.server_url";

export const loadToken = () => SecureStore.getItemAsync(TOKEN_KEY);
export const saveToken = (token: string) => SecureStore.setItemAsync(TOKEN_KEY, token);
export const clearToken = () => SecureStore.deleteItemAsync(TOKEN_KEY);

export const loadServerUrl = () => SecureStore.getItemAsync(SERVER_KEY);
export const saveServerUrl = (url: string) => SecureStore.setItemAsync(SERVER_KEY, url);
export const clearServerUrl = () => SecureStore.deleteItemAsync(SERVER_KEY);
