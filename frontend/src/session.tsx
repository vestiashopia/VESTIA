import { createContext, ReactNode, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, getToken, setToken, UNAUTHORIZED_EVENT } from "./api";

/* Session utilisateur : JWT émis par auth-service (sub = email, roles sans préfixe ROLE_). */

type Claims = { sub: string; roles: string[]; exp: number };

export type Session = {
  token: string;
  email: string;
  roles: string[];
};

type SessionContextValue = {
  session: Session | null;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string) => Promise<void>;
  logout: () => void;
  hasRole: (...roles: string[]) => boolean;
};

const SessionContext = createContext<SessionContextValue | null>(null);

/** Rôles qui ont accès au back-office */
export const STAFF_ROLES = ["ADMIN", "CATALOG_MANAGER", "LOGISTICS"];

function decode(token: string): Claims | null {
  try {
    const payload = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    const json = decodeURIComponent(
      atob(payload.padEnd(payload.length + ((4 - (payload.length % 4)) % 4), "="))
        .split("")
        .map((char) => `%${char.charCodeAt(0).toString(16).padStart(2, "0")}`)
        .join(""),
    );
    const claims = JSON.parse(json) as Partial<Claims>;
    if (typeof claims.sub !== "string" || typeof claims.exp !== "number") return null;
    return { sub: claims.sub, exp: claims.exp, roles: Array.isArray(claims.roles) ? claims.roles : [] };
  } catch {
    return null;
  }
}

function toSession(token: string | null): Session | null {
  if (!token) return null;
  const claims = decode(token);
  if (!claims || claims.exp * 1000 <= Date.now()) return null;
  return { token, email: claims.sub, roles: claims.roles };
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(() => {
    const restored = toSession(getToken());
    if (!restored) setToken(null);
    return restored;
  });

  const logout = useCallback(() => {
    setToken(null);
    setSession(null);
  }, []);

  // Une réponse 401 de n'importe quel service ferme la session
  useEffect(() => {
    window.addEventListener(UNAUTHORIZED_EVENT, logout);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, logout);
  }, [logout]);

  // Déconnexion automatique à l'expiration du jeton
  useEffect(() => {
    if (!session) return;
    const claims = decode(session.token);
    if (!claims) return;
    const timer = window.setTimeout(logout, Math.max(0, claims.exp * 1000 - Date.now()));
    return () => window.clearTimeout(timer);
  }, [session, logout]);

  const login = useCallback(async (email: string, password: string) => {
    const response = await api<{ accessToken: string }>("/api/v1/auth/login", {
      method: "POST",
      body: { email, password },
      auth: false,
    });
    const next = toSession(response.accessToken);
    if (!next) throw new Error("The server returned an invalid session.");
    setToken(response.accessToken);
    setSession(next);
  }, []);

  const register = useCallback(
    async (email: string, password: string) => {
      await api("/api/v1/auth/register", { method: "POST", body: { email, password }, auth: false });
      await login(email, password);
    },
    [login],
  );

  const value = useMemo<SessionContextValue>(
    () => ({
      session,
      login,
      register,
      logout,
      hasRole: (...roles: string[]) => !!session && roles.some((role) => session.roles.includes(role)),
    }),
    [session, login, register, logout],
  );

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession() {
  const context = useContext(SessionContext);
  if (!context) throw new Error("SessionContext is not available");
  return context;
}
