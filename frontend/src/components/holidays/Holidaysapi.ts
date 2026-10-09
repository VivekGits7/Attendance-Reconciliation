import { axiosInstance } from "@/redux/axios";
import { get } from "@/utils/api";
import type { Query, Schema } from "@/types/contracts";

export const holidayApi = {
  list: (query: Query<"/api/holidays">, signal?: AbortSignal) =>
    get("/api/holidays", query, signal),
  create: async (body: Schema<"HolidayCreateRequest">) =>
    (await axiosInstance.post<Schema<"HolidayResponse">>("/api/holidays", body))
      .data,
  remove: async (id: string) => {
    await axiosInstance.delete(`/api/holidays/${encodeURIComponent(id)}`);
  },
};
