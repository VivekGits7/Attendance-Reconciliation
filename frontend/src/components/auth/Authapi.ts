import { axiosInstance } from "@/redux/axios";
import { get } from "@/utils/api";
import type { Schema } from "@/types/contracts";

export const authApi = {
  login: async (body: Schema<"Body_login_api_auth_login_post">) =>
    (
      await axiosInstance.post<Schema<"AuthResponse">>(
        "/api/auth/login",
        new URLSearchParams(
          Object.fromEntries(
            Object.entries(body)
              .filter(([, value]) => value != null)
              .map(([key, value]) => [key, String(value)]),
          ),
        ),
        { headers: { "Content-Type": "application/x-www-form-urlencoded" } },
      )
    ).data,
  logout: async () =>
    (await axiosInstance.post<Schema<"MessageResponse">>("/api/auth/logout"))
      .data,
  sendOtp: async (body: Schema<"SendOtpRequest">) =>
    (
      await axiosInstance.post<Schema<"MessageResponse">>(
        "/api/auth/send-otp",
        body,
      )
    ).data,
  verifyOtp: async (body: Schema<"VerifyOtpRequest">) =>
    (
      await axiosInstance.post<Schema<"MessageResponse">>(
        "/api/auth/verify-otp",
        body,
      )
    ).data,
  setPassword: async (body: Schema<"SetPasswordRequest">) =>
    (
      await axiosInstance.post<Schema<"MessageResponse">>(
        "/api/auth/set-password",
        body,
      )
    ).data,
  profile: (signal?: AbortSignal) =>
    get("/api/auth/profile", undefined, signal),
  updateProfile: async (body: Schema<"UpdateProfileRequest">) =>
    (
      await axiosInstance.put<Schema<"ProfileResponse">>(
        "/api/auth/profile",
        body,
      )
    ).data,
};
