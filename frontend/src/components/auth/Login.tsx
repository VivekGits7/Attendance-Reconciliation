import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { ArrowLeft, CalendarCheck2, ShieldCheck } from "lucide-react";
import { authApi } from "@/components/auth/Authapi";
import { Button } from "@/components/ui/button";
import { ErrorNotice, Field, Input } from "@/components/ui/primitives";
import { useAppDispatch, useAppSelector } from "@/redux/hooks";
import { signedIn } from "@/redux/authSlice";
import { errorMessage, apiUrl } from "@/redux/axios";
import { showToast } from "@/utils/toast";

export default function Login() {
  const token = useAppSelector((state) => state.auth.token);
  const dispatch = useAppDispatch();
  const navigate = useNavigate();
  const [step, setStep] = useState<"login" | "email" | "otp" | "password">(
    "login",
  );
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [otp, setOtp] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const move = (next: typeof step) => {
    setError("");
    setPassword("");
    setConfirm("");
    setStep(next);
  };
  if (token) return <Navigate to="/" replace />;
  return (
    <main className="grid min-h-screen lg:grid-cols-[1fr_1fr]">
      <div className="hidden flex-col justify-between bg-slate-950 p-12 text-white lg:flex">
        <div className="flex items-center gap-3 text-lg font-semibold">
          <CalendarCheck2 className="size-7 text-blue-300" />
          TCG Attendance
        </div>
        <div className="max-w-lg">
          <p className="mb-5 text-sm font-medium tracking-widest text-blue-300 uppercase">
            The HR workspace
          </p>
          <h1 className="text-4xl font-semibold leading-tight tracking-tight">
            A clear picture of office attendance.
          </h1>
          <p className="mt-6 text-lg leading-8 text-slate-300">
            Bring rosters, access-card records, and HR reviews into one reliable
            workspace.
          </p>
        </div>
        <p className="flex items-center gap-2 text-sm text-slate-400">
          <ShieldCheck className="size-4" />
          Admin access only
        </p>
      </div>
      <div className="flex items-center justify-center px-6 py-12">
        <div className="w-full max-w-md">
          <div className="mb-10 flex items-center gap-3 text-lg font-semibold lg:hidden">
            <CalendarCheck2 className="size-7 text-primary" />
            TCG Attendance
          </div>
          <p className="mb-2 text-sm font-medium text-primary">
            Welcome to your workspace
          </p>
          <h1 className="text-3xl font-semibold tracking-tight">
            {step === "login"
              ? "Sign in"
              : step === "email"
                ? "Reset your password"
                : step === "otp"
                  ? "Check your email"
                  : "Choose a new password"}
          </h1>
          <p className="mt-3 mb-8 text-sm leading-6 text-muted-foreground">
            {step === "login"
              ? "Use your HR admin account to continue."
              : step === "email"
                ? "We’ll send a verification code if this email has an account."
                : step === "otp"
                  ? `Enter the six-digit code sent to ${email}.`
                  : "Use at least 8 characters, including uppercase, lowercase, and a number."}
          </p>
          <form
            className="space-y-5"
            onSubmit={async (event) => {
              event.preventDefault();
              setBusy(true);
              setError("");
              try {
                if (step === "login") {
                  const response = await authApi.login({
                    username: email.trim(),
                    password,
                    scope: "",
                    grant_type: "password",
                  });
                  dispatch(signedIn(response));
                  showToast(response.message);
                  navigate("/", { replace: true });
                } else if (step === "email") {
                  const response = await authApi.sendOtp({
                    email: email.trim(),
                  });
                  showToast(response.message, "info");
                  move("otp");
                } else if (step === "otp") {
                  await authApi.verifyOtp({ email: email.trim(), otp });
                  move("password");
                } else {
                  if (password !== confirm)
                    throw new Error("The passwords don’t match.");
                  const response = await authApi.setPassword({
                    email: email.trim(),
                    password,
                  });
                  showToast(response.message);
                  move("login");
                }
              } catch (reason) {
                setError(errorMessage(reason));
              } finally {
                setBusy(false);
              }
            }}
          >
            {(step === "login" || step === "email") && (
              <Field label="Email address">
                <Input
                  type="email"
                  autoComplete="username"
                  value={email}
                  required
                  onChange={(event) => setEmail(event.target.value)}
                />
              </Field>
            )}
            {step === "otp" && (
              <Field label="Verification code">
                <Input
                  autoComplete="one-time-code"
                  inputMode="numeric"
                  pattern="[0-9]{6}"
                  minLength={6}
                  maxLength={6}
                  required
                  value={otp}
                  onChange={(event) => setOtp(event.target.value)}
                />
              </Field>
            )}
            {(step === "login" || step === "password") && (
              <Field label="Password">
                <Input
                  type="password"
                  autoComplete={
                    step === "login" ? "current-password" : "new-password"
                  }
                  minLength={step === "password" ? 8 : undefined}
                  maxLength={72}
                  pattern={
                    step === "password"
                      ? "(?=.*[a-z])(?=.*[A-Z])(?=.*[0-9]).{8,}"
                      : undefined
                  }
                  required
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                />
              </Field>
            )}
            {step === "password" && (
              <Field label="Confirm password">
                <Input
                  type="password"
                  autoComplete="new-password"
                  required
                  value={confirm}
                  onChange={(event) => setConfirm(event.target.value)}
                />
              </Field>
            )}
            {error && <ErrorNotice error={error} />}
            <Button className="w-full" type="submit" busy={busy}>
              {step === "login"
                ? "Sign in to workspace"
                : step === "email"
                  ? "Send verification code"
                  : step === "otp"
                    ? "Verify code"
                    : "Save new password"}
            </Button>
          </form>
          <div className="mt-5 flex flex-wrap items-center justify-between gap-2">
            {step === "login" ? (
              <Button variant="ghost" onClick={() => move("email")}>
                Forgot password?
              </Button>
            ) : (
              <Button
                variant="ghost"
                disabled={busy}
                onClick={() => move("login")}
              >
                <ArrowLeft className="size-4" />
                Back to sign in
              </Button>
            )}
            {step === "otp" && (
              <Button
                variant="ghost"
                busy={busy}
                onClick={async () => {
                  setBusy(true);
                  setError("");
                  try {
                    const response = await authApi.sendOtp({ email });
                    showToast(response.message, "info");
                  } catch (reason) {
                    setError(errorMessage(reason));
                  } finally {
                    setBusy(false);
                  }
                }}
              >
                Resend code
              </Button>
            )}
          </div>
          <p className="mt-10 text-xs leading-6 text-muted-foreground">
            Account access is managed by your administrator.{" "}
            {apiUrl ? "" : "The app is using the service at this origin."}
          </p>
        </div>
      </div>
    </main>
  );
}
