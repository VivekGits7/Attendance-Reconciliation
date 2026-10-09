import { createSlice, type PayloadAction } from "@reduxjs/toolkit";
import type { Schema, User } from "@/types/contracts";

interface AuthState {
  token: string | null;
  user: User | null;
}
const initialState: AuthState = { token: null, user: null };
const slice = createSlice({
  name: "auth",
  initialState,
  reducers: {
    signedIn: (state, { payload }: PayloadAction<Schema<"AuthResponse">>) => {
      state.token = payload.access_token;
      state.user = payload.user;
    },
    profileUpdated: (state, { payload }: PayloadAction<User>) => {
      state.user = payload;
    },
    signedOut: () => initialState,
    sessionSynced: (_state, { payload }: PayloadAction<AuthState>) => payload,
  },
});
export const { signedIn, signedOut, profileUpdated, sessionSynced } =
  slice.actions;
export default slice.reducer;
