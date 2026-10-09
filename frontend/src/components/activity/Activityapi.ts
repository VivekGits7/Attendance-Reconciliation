import { get } from "@/utils/api";
import type { Query } from "@/types/contracts";

export const activityApi = {
  list: (query: Query<"/api/activity">, signal?: AbortSignal) =>
    get("/api/activity", query, signal),
};
