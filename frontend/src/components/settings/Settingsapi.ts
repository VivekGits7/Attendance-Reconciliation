import { get } from "@/utils/api";

export const settingsApi = {
  info: (signal?: AbortSignal) => get("/", undefined, signal),
  health: (signal?: AbortSignal) => get("/health", undefined, signal),
};
