import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { setApiCsrfToken, setUnauthorizedHandler } from '../services/apiClient';
import {
  fetchCsrfToken,
  fetchCurrentUser,
  loginRequest,
  logoutRequest,
} from '../services/authService';
import type { AuthUser, OrganizationBrief } from '../types/auth';

export interface AuthContextValue {
  user: AuthUser | null;
  organizations: OrganizationBrief[];
  activeOrgId: string | null;
  setActiveOrgId: (orgId: string) => void;
  initializing: boolean;
  sessionExpired: boolean;
  login: (email: string, password: string) => Promise<AuthUser>;
  logout: () => Promise<void>;
  clearSessionExpired: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [organizations, setOrganizations] = useState<OrganizationBrief[]>([]);
  const [activeOrgId, setActiveOrgIdState] = useState<string | null>(null);
  const [initializing, setInitializing] = useState<boolean>(true);
  const [sessionExpired, setSessionExpired] = useState<boolean>(false);

  const clearAuth = useCallback((expired = false) => {
    setUser(null);
    setOrganizations([]);
    setActiveOrgIdState(null);
    setApiCsrfToken(null);
    setSessionExpired(expired);
  }, []);

  const setActiveOrgId = useCallback(
    (orgId: string) => {
      if (organizations.some((org) => org.id === orgId)) {
        setActiveOrgIdState(orgId);
      }
    },
    [organizations],
  );

  useEffect(() => {
    setUnauthorizedHandler(() => {
      clearAuth(true);
    });
    return () => setUnauthorizedHandler(null);
  }, [clearAuth]);

  useEffect(() => {
    let active = true;
    const initSession = async () => {
      try {
        const me = await fetchCurrentUser();
        const csrf = await fetchCsrfToken();
        if (active) {
          setUser(me.user);
          setOrganizations(me.organizations);
          setActiveOrgIdState(me.organizations[0]?.id ?? null);
          setApiCsrfToken(csrf.csrf_token);
          setSessionExpired(false);
        }
      } catch {
        if (active) {
          clearAuth(false);
        }
      } finally {
        if (active) {
          setInitializing(false);
        }
      }
    };
    void initSession();
    return () => {
      active = false;
    };
  }, [clearAuth]);

  const login = useCallback(async (email: string, password: string): Promise<AuthUser> => {
    const res = await loginRequest(email, password);
    setUser(res.user);
    setOrganizations(res.organizations);
    setActiveOrgIdState(res.organizations[0]?.id ?? null);
    setApiCsrfToken(res.csrf_token);
    setSessionExpired(false);
    return res.user;
  }, []);

  const logout = useCallback(async () => {
    try {
      await logoutRequest();
    } finally {
      clearAuth(false);
    }
  }, [clearAuth]);

  const clearSessionExpired = useCallback(() => {
    setSessionExpired(false);
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        organizations,
        activeOrgId,
        setActiveOrgId,
        initializing,
        sessionExpired,
        login,
        logout,
        clearSessionExpired,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return ctx;
}
