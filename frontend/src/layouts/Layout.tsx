import { useEffect, useRef, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import {
  Activity,
  CalendarCheck2,
  CalendarDays,
  FileBarChart2,
  FolderUp,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Settings,
  Sun,
  Users,
  X,
  Fingerprint,
} from "lucide-react";
import { LazyMotion, domAnimation, m, useReducedMotion } from "motion/react";
import { useTheme } from "next-themes";
import { authApi } from "@/components/auth/Authapi";
import { Button } from "@/components/ui/button";
import { useAppDispatch, useAppSelector } from "@/redux/hooks";
import { signedOut } from "@/redux/authSlice";
import { setSidebarOpen } from "@/redux/appSlice";
import { errorMessage } from "@/redux/axios";
import { showToast } from "@/utils/toast";
import { cn } from "@/utils/cn";

const navigation = [
  { to: "/", label: "Overview", icon: LayoutDashboard },
  { to: "/reports", label: "Attendance reports", icon: FileBarChart2 },
  { to: "/roster", label: "Employee roster", icon: Users },
  { to: "/punches", label: "Access-card records", icon: Fingerprint },
  { to: "/holidays", label: "Holidays", icon: CalendarDays },
  { to: "/activity", label: "Activity", icon: Activity },
  { to: "/uploads", label: "Files", icon: FolderUp },
];
export default function Layout() {
  const dispatch = useAppDispatch();
  const user = useAppSelector((state) => state.auth.user);
  const open = useAppSelector((state) => state.app.sidebarOpen);
  const location = useLocation();
  const reducedMotion = useReducedMotion();
  const { resolvedTheme, setTheme } = useTheme();
  const [busy, setBusy] = useState(false);
  const close = () => dispatch(setSidebarOpen(false));
  useEffect(() => {
    const desktop = window.matchMedia("(min-width: 1024px)");
    const update = () => {
      if (desktop.matches) dispatch(setSidebarOpen(false));
    };
    update();
    desktop.addEventListener("change", update);
    return () => desktop.removeEventListener("change", update);
  }, [dispatch]);
  const menuButtonRef = useRef<HTMLButtonElement>(null);
  const sidebar = (
    <>
      <NavLink
        to="/"
        onClick={close}
        className="flex h-20 items-center gap-3 px-6 text-lg font-semibold"
      >
        <span className="grid size-10 place-items-center rounded-xl bg-primary text-white dark:text-slate-950">
          <CalendarCheck2 className="size-6" />
        </span>
        TCG Attendance
      </NavLink>
      <Button
        variant="ghost"
        className="absolute top-4 right-2 lg:hidden"
        onClick={close}
        aria-label="Close navigation"
      >
        <X className="size-5" />
      </Button>
      <div className="px-6 pt-3 pb-4 text-xs font-medium tracking-widest text-muted-foreground uppercase">
        Workspace
      </div>
      <nav aria-label="Main navigation" className="flex-1 space-y-1 px-3">
        {navigation.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            onClick={close}
            className={({ isActive }) =>
              cn(
                "flex min-h-12 items-center gap-3 rounded-lg px-3 text-sm font-medium",
                isActive
                  ? "bg-primary/10 text-primary"
                  : "text-muted-foreground hover:bg-muted hover:text-foreground",
              )
            }
          >
            <Icon className="size-5" />
            {label}
          </NavLink>
        ))}
      </nav>
      <div className="space-y-2 border-t border-border p-3">
        <NavLink
          to="/settings"
          onClick={close}
          className={({ isActive }) =>
            cn(
              "flex min-h-12 items-center gap-3 rounded-lg px-3 text-sm font-medium",
              isActive
                ? "bg-primary/10 text-primary"
                : "text-muted-foreground hover:bg-muted",
            )
          }
        >
          <Settings className="size-5" />
          Profile & service
        </NavLink>
        <div className="flex items-center gap-3 rounded-lg bg-muted/50 px-3 py-3">
          <span className="grid size-9 shrink-0 place-items-center rounded-full bg-primary/10 text-sm font-semibold text-primary">
            {user?.full_name.slice(0, 1).toUpperCase()}
          </span>
          <div className="min-w-0">
            <p className="truncate text-sm font-medium">{user?.full_name}</p>
            <p className="truncate text-xs text-muted-foreground">
              HR administrator
            </p>
          </div>
          <Button
            variant="ghost"
            className="ml-auto px-2"
            busy={busy}
            aria-label="Sign out"
            onClick={async () => {
              setBusy(true);
              try {
                await authApi.logout();
                dispatch(signedOut());
              } catch (reason) {
                showToast(errorMessage(reason), "error");
              } finally {
                setBusy(false);
              }
            }}
          >
            <LogOut className="size-4" />
          </Button>
        </div>
      </div>
    </>
  );
  return (
    <div className="min-h-screen bg-background">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-lg focus:bg-primary focus:p-3 focus:text-white"
      >
        Skip to content
      </a>
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col overflow-y-auto border-r border-border bg-surface lg:flex">
        {sidebar}
      </aside>
      <Dialog.Root
        open={open}
        onOpenChange={(value) => dispatch(setSidebarOpen(value))}
      >
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-20 bg-slate-950/40 lg:hidden" />
          <Dialog.Content
            className="fixed inset-y-0 left-0 z-30 flex w-64 max-w-[90vw] flex-col overflow-y-auto border-r border-border bg-surface focus:outline-none lg:hidden"
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              menuButtonRef.current?.focus();
            }}
          >
            <Dialog.Title className="sr-only">
              Workspace navigation
            </Dialog.Title>
            <Dialog.Description className="sr-only">
              Navigate to attendance sections and manage your session.
            </Dialog.Description>
            {sidebar}
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
      <div className="lg:pl-64">
        <header className="sticky top-0 z-10 flex min-h-16 items-center justify-between gap-3 border-b border-border bg-surface/95 px-4 backdrop-blur-sm sm:px-8">
          <div className="flex items-center gap-3">
            <Button
              variant="ghost"
              className="px-2 lg:hidden"
              aria-label="Open navigation"
              ref={menuButtonRef}
              onClick={() => dispatch(setSidebarOpen(true))}
            >
              <Menu className="size-5" />
            </Button>
            <span className="text-sm text-muted-foreground">
              Attendance reconciliation
            </span>
          </div>
          <div className="flex items-center gap-3">
            <span className="hidden text-xs text-muted-foreground sm:block">
              HR workspace
            </span>
            <Button
              variant="ghost"
              className="px-3"
              aria-label={
                resolvedTheme === "dark"
                  ? "Switch to light theme"
                  : "Switch to dark theme"
              }
              onClick={() =>
                setTheme(resolvedTheme === "dark" ? "light" : "dark")
              }
            >
              {resolvedTheme === "dark" ? (
                <Sun className="size-5" />
              ) : (
                <Moon className="size-5" />
              )}
            </Button>
          </div>
        </header>
        <main
          id="main"
          className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6 lg:px-8"
        >
          <LazyMotion features={domAnimation}>
            <m.div
              key={location.pathname}
              initial={reducedMotion ? false : { opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.16 }}
              className="space-y-6"
            >
              <Outlet />
            </m.div>
          </LazyMotion>
        </main>
      </div>
    </div>
  );
}
