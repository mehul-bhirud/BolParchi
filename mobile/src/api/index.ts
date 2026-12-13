import { File } from "expo-file-system";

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

export const api = createApi({
  baseUrl: () => serverUrl,
  getToken: () => token,
  filePart: (uri) => new File(uri) as unknown as Blob,
});
export { ApiError } from "./client.ts";
export * from "./types.ts";
