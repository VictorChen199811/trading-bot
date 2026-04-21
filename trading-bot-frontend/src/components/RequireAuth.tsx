import { Navigate, Outlet, useLocation } from "react-router-dom";
import { getToken } from "@/lib/authToken";
import { useAppStore } from "@/store";

export function RequireAuth() {
  const authRequired = useAppStore((s) => s.authRequired);
  const location = useLocation();

  if (authRequired === null) {
    return (
      <div className="min-h-screen flex items-center justify-center text-muted">
        載入中…
      </div>
    );
  }
  if (authRequired && !getToken()) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  return <Outlet />;
}
