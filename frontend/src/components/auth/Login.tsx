import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import {
  ArrowRight,
  CalendarCheck2,
  Eye,
  EyeOff,
  ShieldCheck,
} from "lucide-react";
import { authApi } from "@/components/auth/Authapi";
import { Button } from "@/components/ui/button";
import { ErrorNotice, Field, Input } from "@/components/ui/primitives";
import { useAppDispatch, useAppSelector } from "@/redux/hooks";
import { signedIn } from "@/redux/authSlice";
import { errorMessage } from "@/redux/axios";

export default function Login() {
  const token = useAppSelector((state) => state.auth.token);
  const dispatch = useAppDispatch();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [visible, setVisible] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  if (token) return <Navigate to="/" replace />;
  return (
    <main className="login-page">
      <section className="login-story">
        <div className="brand">
          <span className="brand-mark">
            <CalendarCheck2 size={23} />
          </span>
          <span>
            TCG <strong>Digital</strong>
          </span>
          <span className="workspace-label">HR workspace</span>
        </div>
        <div className="login-story-content">
          <span className="eyebrow">A LITTLE CLARITY. EVERY DAY.</span>
          <h1>
            The office day,
            <br />
            on record<span className="text-primary">.</span>
          </h1>
          <p>
            One place to understand attendance, review missing days, and keep
            every HR decision on record.
          </p>
          <div className="register-illustration" aria-hidden="true">
            <div className="register-top">
              <CalendarCheck2 size={18} />
              <span>Attendance register</span>
              <span className="register-pill">This week</span>
            </div>
            <div className="register-grid">
              <span>YOUR TEAM</span>
              {["M", "T", "W", "T", "F"].map((day, i) => (
                <span key={i}>{day}</span>
              ))}
              {[0, 1, 2, 3].map((row) => (
                <div className="register-row" key={row}>
                  <span className="register-name">
                    <i />
                    <b />
                  </span>
                  {[0, 1, 2, 3, 4].map((col) => (
                    <span
                      key={col}
                      className={
                        (row + col) % 3 !== 1
                          ? "register-check filled"
                          : "register-check"
                      }
                    >
                      {(row + col) % 3 !== 1 ? "✓" : ""}
                    </span>
                  ))}
                </div>
              ))}
            </div>
            <div className="register-bottom">
              <span className="status-dot" /> Every day accounted for.
            </div>
          </div>
        </div>
        <p className="login-story-footer">
          Built for your people. Designed for peace of mind.
        </p>
      </section>
      <section className="login-form-panel">
        <div className="login-form">
          <span className="eyebrow">YOUR HR WORKSPACE</span>
          <h2>Welcome back.</h2>
          <p className="login-description">
            Sign in to keep your team’s attendance in order.
          </p>
          <form
            className="space-y-5"
            onSubmit={async (event) => {
              event.preventDefault();
              setBusy(true);
              setError("");
              try {
                const response = await authApi.login({
                  username: email.trim(),
                  password,
                  scope: "",
                });
                dispatch(signedIn(response));
                navigate("/", { replace: true });
              } catch (reason) {
                setError(errorMessage(reason));
              } finally {
                setBusy(false);
              }
            }}
          >
            <Field label="Work email">
              <Input
                type="email"
                placeholder="you@tcgdigital.com"
                autoComplete="username"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
              />
            </Field>
            <div className="relative">
              <Field label="Password">
                <Input
                  className="pr-12"
                  type={visible ? "text" : "password"}
                  placeholder="Enter your password"
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                />
              </Field>
              <Button
                variant="ghost"
                className="absolute right-0 bottom-0 px-3"
                aria-label={visible ? "Hide password" : "Show password"}
                onClick={() => setVisible(!visible)}
              >
                {visible ? <EyeOff size={17} /> : <Eye size={17} />}
              </Button>
            </div>
            {error && <ErrorNotice error={error} />}
            <Button type="submit" className="w-full" busy={busy}>
              Sign in to workspace <ArrowRight size={16} />
            </Button>
          </form>
          <div className="login-access">
            <ShieldCheck size={17} />
            <p>
              Access is limited to approved HR accounts.
              <br />
              <span>Need help signing in? Contact your administrator.</span>
            </p>
          </div>
        </div>
        <span className="login-form-footer">
          TCG Digital · Kolkata workspace
        </span>
      </section>
    </main>
  );
}
