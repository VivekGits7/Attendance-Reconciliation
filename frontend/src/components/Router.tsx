import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { useAppSelector } from "@/redux/hooks";
import { Loading } from "@/components/ui/primitives";

const Login = lazy(() => import("@/components/auth/Login"));
const Layout = lazy(() => import("@/layouts/Layout"));
const Dashboard = lazy(() => import("@/components/dashboard/Dashboard"));

export default function Router() {
  const token = useAppSelector((state) => state.auth.token);
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-4xl px-6">
          <Loading />
        </div>
      }
    >
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route element={token ? <Layout /> : <Navigate to="/login" replace />}>
          <Route index element={<Dashboard />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </Suspense>
  );
}
