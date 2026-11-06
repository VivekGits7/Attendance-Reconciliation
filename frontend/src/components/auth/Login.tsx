import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { Eye, EyeOff, LockKeyhole, Mail } from "lucide-react";
import { authApi } from "@/components/auth/Authapi";
import { Button } from "@/components/ui/button";
import { ErrorNotice } from "@/components/ui/primitives";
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
      <section className="login-card" aria-labelledby="login-title">
        <p className="login-kicker">Kolkata HR workspace</p>
        <h1 id="login-title" className="login-title">
          TCG Digital
        </h1>
        <p className="login-subtitle">Sign in to review office attendance.</p>
        <form
          className="login-fields"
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
          <label className="login-line">
            <Mail size={17} aria-hidden />
            <span className="sr-only">Work email</span>
            <input
              type="email"
              placeholder="Work email"
              autoComplete="username"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </label>
          <label className="login-line">
            <LockKeyhole size={17} aria-hidden />
            <span className="sr-only">Password</span>
            <input
              type={visible ? "text" : "password"}
              placeholder="Password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
            <button
              type="button"
              className="login-eye"
              aria-label={visible ? "Hide password" : "Show password"}
              onClick={() => setVisible(!visible)}
            >
              {visible ? <EyeOff size={17} /> : <Eye size={17} />}
            </button>
          </label>
          {error && <ErrorNotice error={error} />}
          <Button type="submit" className="login-submit" busy={busy}>
            Sign in
          </Button>
        </form>
        <p className="login-note">
          Access is limited to approved TCG HR accounts. Need help? Contact your
          administrator.
        </p>
      </section>
    </main>
  );
}
