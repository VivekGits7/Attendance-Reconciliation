import axios from "axios";
import { store } from "@/redux/store";
import { signedOut } from "@/redux/authSlice";

export const apiUrl = (import.meta.env.VITE_API_URL ?? "").replace(/\/$/, "");
export const axiosInstance = axios.create({ baseURL: apiUrl, timeout: 30_000 });
axiosInstance.interceptors.request.use((config) => {
  const token = store.getState().auth.token;
  if (token && !String(config.url).startsWith("http"))
    config.headers.Authorization = `Bearer ${token}`;
  return config;
});
axiosInstance.interceptors.response.use(
  (response) => {
    if (
      !String(response.config.url).startsWith("http") &&
      response.status !== 204 &&
      (response.data === null || typeof response.data !== "object")
    )
      throw new Error(
        "The attendance service returned an unexpected response. Check the backend URL.",
      );
    return response;
  },
  (error: unknown) => {
    if (
      axios.isAxiosError(error) &&
      error.response?.status === 401 &&
      !String(error.config?.url).startsWith("http") &&
      !String(error.config?.url).includes("/auth/login")
    )
      store.dispatch(signedOut());
    return Promise.reject(error);
  },
);
export function errorMessage(error: unknown): string {
  if (
    axios.isAxiosError<{
      error?: {
        message?: string;
        details?: { field: string; message: string }[];
      };
    }>(error)
  ) {
    const body = error.response?.data?.error;
    if (body?.details?.length)
      return `${body.message ?? "Check your input."} ${body.details.map((item) => `${item.field}: ${item.message}`).join(" ")}`;
    return (
      body?.message ??
      (error.response
        ? `Request failed (${error.response.status}). Please try again.`
        : "Cannot reach the service. Check your connection and backend URL.")
    );
  }
  return error instanceof Error
    ? error.message
    : "Something went wrong. Please try again.";
}
