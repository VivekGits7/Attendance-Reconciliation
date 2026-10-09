import { axiosInstance } from "@/redux/axios";
import { get } from "@/utils/api";
import type { Query, Schema } from "@/types/contracts";

export const reportApi = {
  dashboard: (query: Query<"/api/reports/dashboard">, signal?: AbortSignal) =>
    get("/api/reports/dashboard", query, signal),
  employees: (query: Query<"/api/reports/employees">, signal?: AbortSignal) =>
    get("/api/reports/employees", query, signal),
  managers: (query: Query<"/api/reports/managers">, signal?: AbortSignal) =>
    get("/api/reports/managers", query, signal),
  saved: (query: Query<"/api/reports">, signal?: AbortSignal) =>
    get("/api/reports", query, signal),
  days: async (
    employee_code: string,
    query: Query<"/api/reports/employees/{employee_code}/days">,
    signal?: AbortSignal,
  ) =>
    (
      await axiosInstance.get<Schema<"EmployeeDaysResponse">>(
        `/api/reports/employees/${encodeURIComponent(employee_code)}/days`,
        { params: query, signal },
      )
    ).data,
  save: async (body: Schema<"SaveReportRequest">) =>
    (
      await axiosInstance.post<Schema<"SavedReportResponse">>(
        "/api/reports",
        body,
      )
    ).data,
  review: async (
    report_id: string,
    employee_code: string,
    body: Schema<"ReviewUpdateRequest">,
  ) =>
    (
      await axiosInstance.patch<Schema<"ReviewUpdateResponse">>(
        `/api/reports/${encodeURIComponent(report_id)}/employees/${encodeURIComponent(employee_code)}/review`,
        body,
      )
    ).data,
  export: async (body: Schema<"ExportRequest">) =>
    (
      await axiosInstance.post<Schema<"ExportResponse">>(
        "/api/reports/export",
        body,
      )
    ).data,
};
