import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { useAppSelector } from "@/redux/hooks";
import { Loading } from "@/components/ui/primitives";

const Login = lazy(() => import("@/components/auth/Login"));
const Layout = lazy(() => import("@/layouts/Layout"));
const Dashboard = lazy(() => import("@/components/dashboard/Dashboard"));
const Reports = lazy(() => import("@/components/reports/Reports"));
const Roster = lazy(() => import("@/components/roster/Roster"));
const Punches = lazy(() => import("@/components/punches/Punches"));
const Holidays = lazy(() => import("@/components/holidays/Holidays"));
const Activity = lazy(() => import("@/components/activity/Activity"));
const Uploads = lazy(() => import("@/components/uploads/Uploads"));
const Settings = lazy(() => import("@/components/settings/Settings"));
const NoMatch = lazy(() => import("@/components/NoMatch"));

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
          <Route path="reports" element={<Reports />} />
          <Route path="roster" element={<Roster />} />
          <Route path="punches" element={<Punches />} />
          <Route path="holidays" element={<Holidays />} />
          <Route path="activity" element={<Activity />} />
          <Route path="uploads" element={<Uploads />} />
          <Route path="settings" element={<Settings />} />
          <Route path="*" element={<NoMatch />} />
        </Route>
      </Routes>
    </Suspense>
  );
}
