import { axiosInstance } from "@/redux/axios";
import { get } from "@/utils/api";
import { download } from "@/components/reports/Reportsapi";
import type { Query, Schema } from "@/types/contracts";

export const punchApi = {
  preview: async (body: FormData) =>
    (
      await axiosInstance.post<Schema<"PunchPreviewResponse">>(
        "/api/punches/imports/preview",
        body,
      )
    ).data,
  import: async (body: FormData) =>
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
  coverage: async (query: Query<"/api/punches">, signal?: AbortSignal) => {
    const [first, last] = await Promise.all([
      get(
        "/api/punches",
        {
          ...query,
          limit: 1,
          sort_by: "attendance_date",
          sort_order: "a_to_z",
        },
        signal,
      ),
      get(
        "/api/punches",
        {
          ...query,
          limit: 1,
          sort_by: "attendance_date",
          sort_order: "z_to_a",
        },
        signal,
      ),
    ]);
    return {
      total: first.total,
      date_from: first.data[0]?.attendance_date,
      date_to: last.data[0]?.attendance_date,
    };
  },
  unmatched: (query: Query<"/api/punches/unmatched">, signal?: AbortSignal) =>
    get("/api/punches/unmatched", query, signal),
  file: (punch_import_id: string) =>
    download(
      () =>
        axiosInstance.get<Blob>(
          `/api/punches/imports/${encodeURIComponent(punch_import_id)}/file`,
          { responseType: "blob" },
        ),
      "swipes.xlsx",
    ),
};
