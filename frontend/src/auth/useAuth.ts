import type { User } from "../db";
import { useOnlineStatus } from "../lib/network";
import { useStore } from "../lib/store";
import { authStore, login, logout } from "./session";

export function useAuth(): {
  user: User | null;
  /** Logged in from the cached session without a connection: server-side features are read-only. */
  offlineSession: boolean;
  login: typeof login;
  logout: typeof logout;
} {
  const state = useStore(authStore);
  const online = useOnlineStatus();
  const user = state.status === "signedIn" ? state.user : null;
  return { user, offlineSession: user !== null && !online, login, logout };
}
