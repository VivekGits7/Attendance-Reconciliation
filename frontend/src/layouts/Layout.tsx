import { useEffect, useState } from "react";
import { Outlet } from "react-router-dom";
import { LogOut, Moon, Sun } from "lucide-react";
import { useTheme } from "next-themes";
import { authApi } from "@/components/auth/Authapi";
import { Button } from "@/components/ui/button";
import { useAppDispatch, useAppSelector } from "@/redux/hooks";
import { signedOut } from "@/redux/authSlice";
import { errorMessage } from "@/redux/axios";
import { showToast } from "@/utils/toast";
import { cn } from "@/utils/cn";

const navigation = [
  { id: "attendance", label: "Non-compliance" },
  { id: "review", label: "HR review" },
  { id: "records", label: "Source records" },
  { id: "holidays", label: "Holidays" },
  { id: "activity", label: "Activity" },
];

export default function Layout() {
  const dispatch = useAppDispatch();
  const user = useAppSelector((state) => state.auth.user);
  const name = user?.full_name?.trim();
  const email = user?.email;
  const { resolvedTheme, setTheme } = useTheme();
  const [busy, setBusy] = useState(false);
  const [active, setActive] = useState("attendance");
  useEffect(() => {
    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries.filter((entry) => entry.isIntersecting);
        if (visible[0]) setActive(visible[0].target.id);
      },
      { rootMargin: "-15% 0px -65% 0px" },
    );
    const timer = window.setTimeout(
      () =>
        navigation.forEach(({ id }) => {
          const element = document.getElementById(id);
          if (element) observer.observe(element);
        }),
      100,
    );
    return () => {
      window.clearTimeout(timer);
      observer.disconnect();
    };
  }, []);
  return (
    <div className="workspace min-h-screen">
      <a href="#main" className="skip-link">
        Skip to content
      </a>
      <header className="workspace-header">
        <div className="workspace-container brand-row">
          <a
            href="#attendance"
            className="brand"
            aria-label="TCG Digital attendance overview"
          >
            <span>
              TCG <strong>Digital</strong>
            </span>
          </a>
          <span className="workspace-label">
            Kolkata <span className="hidden sm:inline">workspace</span>
          </span>
          <nav className="workspace-nav" aria-label="Workspace sections">
            {navigation.map(({ id, label }) => (
              <a
                key={id}
                href={`#${id}`}
                onClick={() => setActive(id)}
                aria-current={active === id ? "location" : undefined}
                className={cn("workspace-nav-link", active === id && "active")}
              >
                {label}
              </a>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <span className="workspace-status hidden sm:inline-flex">
              {name && (
                <span
                  className="max-w-[200px] truncate font-medium text-white"
                  title={name}
                >
                  {name}
                </span>
              )}
              {name && email && (
                <span className="workspace-status-divider" aria-hidden />
              )}
              {email && (
                <span className="max-w-[240px] truncate" title={email}>
                  {email}
                </span>
              )}
            </span>
            <Button
              variant="ghost"
              className="min-h-9 px-2.5 text-white/85 hover:bg-white/10 hover:text-white max-md:min-h-11"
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
                <Sun size={17} />
              ) : (
                <Moon size={17} />
              )}
            </Button>
            <Button
              variant="secondary"
              className="sign-out min-h-9 border-white/40 bg-transparent px-3 text-xs text-white hover:bg-white/10 max-md:min-h-11"
              busy={busy}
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
              <LogOut size={15} />
              <span className="hidden sm:inline">Sign out</span>
            </Button>
          </div>
        </div>
      </header>
      <main id="main" className="workspace-container workspace-main">
        <Outlet />
      </main>
    </div>
  );
}
