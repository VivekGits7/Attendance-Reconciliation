import { axiosInstance } from "@/redux/axios";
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
};
