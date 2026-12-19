import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";

import {
  apiRequest,
  getStoredToken,
  setStoredToken,
  type AuthResponse,
  type User,
  type UserRole,
} from "../api/client";

interface AuthContextValue {
  user: User | null;
  isLoading: boolean;
  setSession: (auth: AuthResponse) => void;
  refreshUser: () => Promise<void>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function roleHomePath(role: UserRole): string {
  switch (role) {
    case "super_admin":
      return "/admin";
    case "hod":
      return "/hod";
    case "teacher":
      return "/teacher";
  }
}

export function roleLabel(role: UserRole): string {
  switch (role) {
    case "super_admin":
      return "Super Admin";
    case "hod":
      return "Head of Department";
    case "teacher":
      return "Faculty";
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(() => Boolean(getStoredToken()));

  const refreshUser = useCallback(async () => {
    const token = getStoredToken();
    if (!token) {
      setUser(null);
      setIsLoading(false);
      return;
    }
    try {
      const me = await apiRequest<User>("/auth/me");
      setUser(me);
    } catch {
      setStoredToken(null);
      setUser(null);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshUser();
  }, [refreshUser]);

  const setSession = useCallback((auth: AuthResponse) => {
    setStoredToken(auth.access_token);
    setUser(auth.user);
    setIsLoading(false);
  }, []);

  const signOut = useCallback(async () => {
    try {
      if (getStoredToken()) {
        await apiRequest("/auth/logout", { method: "POST" });
      }
    } catch {
      // Ignore sign-out network errors and clear local session.
    } finally {
      setStoredToken(null);
      setUser(null);
    }
  }, []);

  return (
    <AuthContext.Provider value={{ user, isLoading, setSession, refreshUser, signOut }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}

