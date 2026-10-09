import { axiosInstance } from "@/redux/axios";
import { get } from "@/utils/api";
import type { Query, Schema } from "@/types/contracts";

export const punchApi = {
  preview: async (body: Schema<"PunchFileRequest">) =>
    (
      await axiosInstance.post<Schema<"PunchPreviewResponse">>(
        "/api/punches/imports/preview",
        body,
      )
    ).data,
  import: async (body: Schema<"PunchFileRequest">) =>
    (
      await axiosInstance.post<Schema<"PunchImportResponse">>(
        "/api/punches/imports",
        body,
      )
    ).data,
  imports: (query: Query<"/api/punches/imports">, signal?: AbortSignal) =>
    get("/api/punches/imports", query, signal),
  records: (query: Query<"/api/punches">, signal?: AbortSignal) =>
    get("/api/punches", query, signal),
  unmatched: (query: Query<"/api/punches/unmatched">, signal?: AbortSignal) =>
    get("/api/punches/unmatched", query, signal),
};
