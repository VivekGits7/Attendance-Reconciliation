import { useEffect } from "react";
import { ThemeProvider, useTheme } from "next-themes";
import { Toaster } from "sonner";
import Router from "@/components/Router";
import { ErrorBoundary } from "@/components/ui/ErrorBoundary";
import { useAppDispatch } from "@/redux/hooks";
import { sessionSynced, signedOut } from "@/redux/authSlice";
import { store } from "@/redux/store";
import type { User } from "@/types/contracts";

function Notifications() {
  const { resolvedTheme } = useTheme();
  return (
    <Toaster
      position="bottom-center"
      theme={resolvedTheme === "dark" ? "dark" : "light"}
      toastOptions={{
        unstyled: true,
        classNames: {
          toast:
            "flex w-full max-w-[380px] items-center gap-2 rounded-lg border border-border bg-surface px-3 py-2 text-xs text-foreground shadow-lg",
          icon: "flex shrink-0 [&_svg]:size-4",
          success: "[&_[data-icon]]:text-[var(--green)]",
          error: "[&_[data-icon]]:text-[var(--red)]",
          info: "[&_[data-icon]]:text-[var(--primary)]",
        },
      }}
    />
  );
}
export default function App() {
  const dispatch = useAppDispatch();
  useEffect(() => {
    const sync = (event: StorageEvent) => {
      if (event.key !== "persist:attendance-react") return;
      try {
        if (!event.newValue) {
          dispatch(signedOut());
          return;
        }
        const persisted = JSON.parse(event.newValue) as { auth: string };
        const auth = JSON.parse(persisted.auth) as {
          token: string | null;
          user: User | null;
        };
        if (auth.token) {
          if (auth.token !== store.getState().auth.token) dispatch(signedOut());
          dispatch(sessionSynced(auth));
        } else dispatch(signedOut());
      } catch {
        dispatch(signedOut());
      }
    };
    window.addEventListener("storage", sync);
    return () => window.removeEventListener("storage", sync);
  }, [dispatch]);
  return (
    <ThemeProvider attribute="class" defaultTheme="light" enableSystem>
      <ErrorBoundary>
        <Router />
      </ErrorBoundary>
      <Notifications />
    </ThemeProvider>
  );
}
