import { axiosInstance } from "@/redux/axios";
import { get } from "@/utils/api";
import type { Query, Schema } from "@/types/contracts";

export const remarkApi = {
  list: (query: Query<"/api/remarks">, signal?: AbortSignal) =>
    get("/api/remarks", query, signal),
  saveOverride: async (body: Schema<"RemarkOverrideRequest">) =>
    (
      await axiosInstance.put<Schema<"RemarkItemResponse">>(
        "/api/remarks/overrides",
        body,
      )
    ).data,
  keywords: (signal?: AbortSignal) =>
    get("/api/remarks/keywords", undefined, signal),
  addKeyword: async (body: Schema<"RemarkKeywordCreateRequest">) =>
    (
      await axiosInstance.post<Schema<"RemarkKeywordResponse">>(
        "/api/remarks/keywords",
        body,
      )
    ).data,
  editKeyword: async (
    keywordId: string,
    body: Schema<"RemarkKeywordUpdateRequest">,
  ) =>
    (
      await axiosInstance.patch<Schema<"RemarkKeywordResponse">>(
        `/api/remarks/keywords/${encodeURIComponent(keywordId)}`,
        body,
      )
    ).data,
  removeKeyword: async (keywordId: string) => {
    await axiosInstance.delete(
      `/api/remarks/keywords/${encodeURIComponent(keywordId)}`,
    );
  },
};
