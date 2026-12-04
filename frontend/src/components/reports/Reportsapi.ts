import axios, { type AxiosResponse } from "axios";
import { axiosInstance } from "@/redux/axios";
import { get } from "@/utils/api";
import type { Query, Schema } from "@/types/contracts";

export type TemplateSource = Query<"/api/reports/templates">["source"];

export async function download(
  request: () => Promise<AxiosResponse<Blob>>,
  fallbackName: string,
) {
  try {
    const response = await request();
    const disposition = String(response.headers["content-disposition"] ?? "");
    const encoded = disposition.match(/filename\*=UTF-8''([^;]+)/)?.[1];
    const fileName =
      (encoded && decodeURIComponent(encoded)) ??
      disposition.match(/filename="([^"]+)"/)?.[1] ??
      fallbackName;
    const url = URL.createObjectURL(response.data);
    const link = document.createElement("a");
    link.href = url;
    link.download = fileName;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 30_000);
    return fileName;
  } catch (reason) {
    if (axios.isAxiosError(reason) && reason.response?.data instanceof Blob) {
      const content = await reason.response.data.text();
      try {
        reason.response.data = JSON.parse(content);
      } catch {
        /* The service may return a non-JSON error. */
      }
    }
    throw reason;
  }
}

export const reportApi = {
  dashboard: (query: Query<"/api/reports/dashboard">, signal?: AbortSignal) =>
    get("/api/reports/dashboard", query, signal),
  employees: (query: Query<"/api/reports/employees">, signal?: AbortSignal) =>
    get("/api/reports/employees", query, signal),
  managers: (query: Query<"/api/reports/managers">, signal?: AbortSignal) =>
    get("/api/reports/managers", query, signal),
  saved: (query: Query<"/api/reports">, signal?: AbortSignal) =>
    get("/api/reports", query, signal),
  monthlyTrend: (
    query: Query<"/api/reports/monthly-trend">,
    signal?: AbortSignal,
  ) => get("/api/reports/monthly-trend", query, signal),
  filterOptions: (
    query: Query<"/api/reports/filter-options">,
    signal?: AbortSignal,
  ) => get("/api/reports/filter-options", query, signal),
  dataErrors: (
    query: Query<"/api/reports/data-errors">,
    signal?: AbortSignal,
  ) => get("/api/reports/data-errors", query, signal),
  managerPacks: async (report_id: string) =>
    download(
      () =>
        axiosInstance.post<Blob>(
          `/api/reports/${encodeURIComponent(report_id)}/manager-packs`,
          null,
          { responseType: "blob", timeout: 90_000 },
        ),
      "manager_packs.zip",
    ),
  importActions: async (report_id: string, files: File[]) => {
    const form = new FormData();
    files.forEach((file) => form.append("files", file));
    return (
      await axiosInstance.post<Schema<"ActionImportResponse">>(
        `/api/reports/${encodeURIComponent(report_id)}/actions/import`,
        form,
        { timeout: 90_000 },
      )
    ).data;
  },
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
    download(
      () =>
        axiosInstance.post<Blob>("/api/reports/export", body, {
          responseType: "blob",
          timeout: 90_000,
        }),
      `attendance.${body.format ?? "xlsx"}`,
    ),
  template: async (source: TemplateSource) =>
    download(
      () =>
        axiosInstance.get<Blob>("/api/reports/templates", {
          params: { source },
          responseType: "blob",
        }),
      `${source}_template.xlsx`,
    ),
};
