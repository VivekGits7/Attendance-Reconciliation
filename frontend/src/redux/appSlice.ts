import { createSlice, type PayloadAction } from "@reduxjs/toolkit";

const slice = createSlice({
  name: "app",
  initialState: { sidebarOpen: false },
  reducers: {
    setSidebarOpen: (state, { payload }: PayloadAction<boolean>) => {
      state.sidebarOpen = payload;
    },
  },
});
export const { setSidebarOpen } = slice.actions;
export default slice.reducer;
