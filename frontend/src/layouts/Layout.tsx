import { useEffect, useState } from "react";
import { Outlet } from "react-router-dom";
import { CalendarCheck2, LogOut, Moon, Sun, ArrowUpRight } from "lucide-react";
import { useTheme } from "next-themes";
import { authApi } from "@/components/auth/Authapi";
import { Button } from "@/components/ui/button";
import { useAppDispatch } from "@/redux/hooks";
import { signedOut } from "@/redux/authSlice";
import { errorMessage } from "@/redux/axios";
import { showToast } from "@/utils/toast";
import { cn } from "@/utils/cn";

const navigation = [
  { id: "overview", label: "Overview" },
  { id: "attendance", label: "Employee attendance" },
  { id: "records", label: "Source records" },
  { id: "holidays", label: "Holidays" },
  { id: "activity", label: "Activity" },
];

export default function Layout() {
  const dispatch = useAppDispatch();
  const { resolvedTheme, setTheme } = useTheme();
  const [busy, setBusy] = useState(false);
  const [active, setActive] = useState("overview");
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
            href="#overview"
            className="brand"
            aria-label="TCG Digital attendance overview"
          >
            <span className="brand-mark">
              <CalendarCheck2 size={23} strokeWidth={1.7} />
            </span>
            <span>
              TCG <strong>Digital</strong>
            </span>
          </a>
          <span className="workspace-label">
            Kolkata <span className="hidden sm:inline">workspace</span>
          </span>
          <div className="ml-auto flex items-center gap-2">
            <span className="workspace-status hidden sm:inline-flex">
              <span /> HR workspace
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
                <Sun size={17} />
              ) : (
                <Moon size={17} />
              )}
            </Button>
            <Button
              variant="secondary"
              className="sign-out"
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
        <div className="nav-border">
          <nav
            className="workspace-container workspace-nav"
            aria-label="Workspace sections"
          >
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
            <span className="nav-caption">
              <ArrowUpRight size={13} /> One workspace. Every office day.
            </span>
          </nav>
        </div>
      </header>
      <main id="main" className="workspace-container workspace-main">
        <Outlet />
      </main>
      <footer className="workspace-container workspace-footer">
        <span>
          <CalendarCheck2 size={15} /> TCG Digital · Attendance workspace
        </span>
        <span>
          Kolkata, India <span className="footer-dot">·</span> Asia / Kolkata
        </span>
      </footer>
    </div>
  );
}
