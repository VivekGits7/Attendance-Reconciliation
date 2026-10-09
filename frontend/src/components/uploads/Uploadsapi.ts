import { axiosInstance } from "@/redux/axios";
import { get } from "@/utils/api";
import type { Query, Schema } from "@/types/contracts";

export const uploadApi = {
  presign: (query: Query<"/api/uploads/presigned-url">) =>
    get("/api/uploads/presigned-url", query),
  complete: async (id: string) =>
    (
      await axiosInstance.post<Schema<"FileUploadResponse">>(
        `/api/uploads/${encodeURIComponent(id)}/complete`,
      )
    ).data,
  download: async (id: string) =>
    (
      await axiosInstance.get<Schema<"DownloadUrlResponse">>(
        `/api/uploads/${encodeURIComponent(id)}/download-url`,
      )
    ).data,
  remove: async (id: string) =>
    (
      await axiosInstance.delete<Schema<"DeleteFileResponse">>(
        `/api/uploads/${encodeURIComponent(id)}`,
      )
    ).data,
  upload: async (
    file: File,
    folder: Schema<"UploadFolder">,
    onProgress?: (value: number) => void,
  ) => {
    const types: Record<string, string> = {
      xlsx: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      csv: "text/csv",
      pdf: "application/pdf",
      png: "image/png",
      jpg: "image/jpeg",
      jpeg: "image/jpeg",
      webp: "image/webp",
      mp3: "audio/mpeg",
      wav: "audio/wav",
      m4a: "audio/mp4",
      txt: "text/plain",
      md: "text/markdown",
      doc: "application/msword",
      docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      xls: "application/vnd.ms-excel",
      webm: "audio/webm",
      ogg: "audio/ogg",
      flac: "audio/flac",
      aac: "audio/aac",
    };
    const mime =
      types[file.name.split(".").at(-1)?.toLowerCase() ?? ""] ?? file.type;
    const signed = (
      await uploadApi.presign({ file_name: file.name, file_type: mime, folder })
    ).data;
    if (file.size > signed.max_file_size)
      throw new Error(
        `File must be smaller than ${Math.round(signed.max_file_size / 1024 / 1024)} MB.`,
      );
    const form = new FormData();
    Object.entries(signed.fields).forEach(([key, value]) =>
      form.append(key, value),
    );
    form.append("file", file);
    await axiosInstance.post(signed.upload_url, form, {
      baseURL: "",
      timeout: 120_000,
      onUploadProgress: (event) =>
        onProgress?.(
          Math.round((event.loaded / (event.total ?? file.size)) * 100),
        ),
    });
    const completed = await uploadApi.complete(signed.file_upload_id);
    return { file: completed.data, signed };
  },
};
