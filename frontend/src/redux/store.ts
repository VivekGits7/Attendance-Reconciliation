import { combineReducers, configureStore } from "@reduxjs/toolkit";
import {
  persistReducer,
  persistStore,
  FLUSH,
  REHYDRATE,
  PAUSE,
  PERSIST,
  PURGE,
  REGISTER,
} from "redux-persist";
import { storage } from "@/redux/storage";
import auth from "@/redux/authSlice";
import app from "@/redux/appSlice";
import common from "@/redux/commonSlice";

const reducer = persistReducer(
  { key: "attendance-react", version: 1, storage, whitelist: ["auth", "app"] },
  combineReducers({ auth, app, common }),
);
export const store = configureStore({
  reducer,
  middleware: (defaults) =>
    defaults({
      serializableCheck: {
        ignoredActions: [FLUSH, REHYDRATE, PAUSE, PERSIST, PURGE, REGISTER],
      },
    }),
});
export const persistor = persistStore(store);
export type RootState = ReturnType<typeof store.getState>;
export type AppDispatch = typeof store.dispatch;
