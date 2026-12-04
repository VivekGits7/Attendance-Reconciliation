import { axiosInstance } from "@/redux/axios";
import { get } from "@/utils/api";
import { download } from "@/components/reports/Reportsapi";
import type { Query, Schema } from "@/types/contracts";

export const rosterApi = {
  preview: async (body: FormData) =>
    (
      await axiosInstance.post<Schema<"RosterPreviewResponse">>(
        "/api/roster/preview",
        body,
      )
    ).data,
  save: async (body: FormData) =>
    (
      await axiosInstance.post<Schema<"RosterVersionResponse">>(
        "/api/roster/versions",
        body,
      )
    ).data,
  versions: (query: Query<"/api/roster/versions">, signal?: AbortSignal) =>
    get("/api/roster/versions", query, signal),
  employees: (query: Query<"/api/roster/employees">, signal?: AbortSignal) =>
    get("/api/roster/employees", query, signal),
  managers: (query: Query<"/api/roster/managers">, signal?: AbortSignal) =>
    get("/api/roster/managers", query, signal),
  file: (roster_version_id: string) =>
    download(
      () =>
        axiosInstance.get<Blob>(
          `/api/roster/versions/${encodeURIComponent(roster_version_id)}/file`,
          { responseType: "blob" },
        ),
      "roster.xlsx",
    ),
};
