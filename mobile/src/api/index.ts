import { DEFAULT_API_URL } from "../config";
import { createApi } from "./client.ts";

let token: string | null = null;
let serverUrl: string = DEFAULT_API_URL;

export const setToken = (value: string | null) => {
  token = value;
};
export const setServerUrl = (value: string | null) => {
  serverUrl = value || DEFAULT_API_URL;
};
export const getServerUrl = () => serverUrl;

export const api = createApi({ baseUrl: () => serverUrl, getToken: () => token });
export { ApiError } from "./client.ts";
export * from "./types.ts";
