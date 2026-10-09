import { createSlice, type PayloadAction } from "@reduxjs/toolkit";
import { signedOut } from "@/redux/authSlice";
import type { Schema } from "@/types/contracts";

interface CommonState {
  uploads: Schema<"FileUploadData">[];
}
const initialState: CommonState = { uploads: [] };
const slice = createSlice({
  name: "common",
  initialState,
  reducers: {
    uploadRecorded: (
      state,
      { payload }: PayloadAction<Schema<"FileUploadData">>,
    ) => {
      state.uploads = [
        payload,
        ...state.uploads.filter(
          (file) => file.file_upload_id !== payload.file_upload_id,
        ),
      ];
    },
    uploadRemoved: (state, { payload }: PayloadAction<string>) => {
      state.uploads = state.uploads.filter(
        (file) => file.file_upload_id !== payload,
      );
    },
  },
  extraReducers: (builder) => {
    builder.addCase(signedOut, () => initialState);
  },
});
export const { uploadRecorded, uploadRemoved } = slice.actions;
export default slice.reducer;
