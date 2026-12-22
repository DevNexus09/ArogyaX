import { useTranslation } from "react-i18next";
import { Navigate, Outlet, useLocation } from "react-router";

import type { User } from "../db";
import { EmptyState } from "../components/ui";
import { useAuth } from "./useAuth";

/** Layout route: only for logged-in users (a cached offline session counts). */
export function RequireAuth() {
  const { user } = useAuth();
  const location = useLocation();
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  return <Outlet />;
}

/** Hides pages the role has no use for. The API enforces the real permission. */
export function RequireRole({ roles }: { roles: User["role"][] }) {
  const { t } = useTranslation();
  const { user } = useAuth();
  if (!user || !roles.includes(user.role)) {
    return <EmptyState title={t("auth.noAccess")} />;
  }
  return <Outlet />;
}
