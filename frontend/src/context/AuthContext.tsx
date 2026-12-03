import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import { setApiCsrfToken, setUnauthorizedHandler } from '../services/apiClient';
import {
  enterDevWorkspaceRequest,
  fetchCsrfToken,
  fetchCurrentUser,
  loginRequest,
  logoutRequest,
} from '../services/authService';
import { fetchSystemStatus } from '../services/systemService';
import type { AuthUser, OrganizationBrief } from '../types/auth';

export interface AuthContextValue {
  user: AuthUser | null;
  organizations: OrganizationBrief[];
  activeOrgId: string | null;
  setActiveOrgId: (orgId: string) => void;
  devAccessEnabled: boolean;
  loggedOutManually: boolean;
  initializing: boolean;
  sessionExpired: boolean;
  login: (email: string, password: string) => Promise<AuthUser>;
  enterDevWorkspace: (workspace: 'admin' | 'client') => Promise<AuthUser>;
  logout: () => Promise<void>;
  clearSessionExpired: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [organizations, setOrganizations] = useState<OrganizationBrief[]>([]);
  const [activeOrgId, setActiveOrgIdState] = useState<string | null>(null);
  const [devAccessEnabled, setDevAccessEnabled] = useState<boolean>(false);
  const [loggedOutManually, setLoggedOutManually] = useState<boolean>(false);
  const [initializing, setInitializing] = useState<boolean>(true);
  const [sessionExpired, setSessionExpired] = useState<boolean>(false);
  const switchingRef = useRef<boolean>(false);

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
      if (!switchingRef.current) {
        clearAuth(true);
      }
    });
    return () => setUnauthorizedHandler(null);
  }, [clearAuth]);

  useEffect(() => {
    let active = true;
    const initSession = async () => {
      const [statusResult, meResult] = await Promise.allSettled([
        fetchSystemStatus(),
        fetchCurrentUser(),
      ]);

      if (!active) return;

      if (statusResult.status === 'fulfilled') {
        setDevAccessEnabled(Boolean(statusResult.value.devAccessEnabled));
      } else {
        setDevAccessEnabled(false);
      }

      if (meResult.status === 'fulfilled') {
        try {
          const csrf = await fetchCsrfToken();
          if (active) {
            setUser(meResult.value.user);
            setOrganizations(meResult.value.organizations);
            setActiveOrgIdState(meResult.value.organizations[0]?.id ?? null);
            setApiCsrfToken(csrf.csrf_token);
            setSessionExpired(false);
          }
        } catch {
          if (active) {
            clearAuth(false);
          }
        }
      } else {
        clearAuth(false);
      }

      if (active) {
        setInitializing(false);
      }
    };
    void initSession();
    return () => {
      active = false;
    };
  }, [clearAuth]);

  const login = useCallback(async (email: string, password: string): Promise<AuthUser> => {
    const res = await loginRequest(email, password);
    setLoggedOutManually(false);
    setUser(res.user);
    setOrganizations(res.organizations);
    setActiveOrgIdState(res.organizations[0]?.id ?? null);
    setApiCsrfToken(res.csrf_token);
    setSessionExpired(false);
    return res.user;
  }, []);

  const enterDevWorkspace = useCallback(async (workspace: 'admin' | 'client'): Promise<AuthUser> => {
    switchingRef.current = true;
    try {
      const res = await enterDevWorkspaceRequest(workspace);
      setLoggedOutManually(false);
      setUser(res.user);
      setOrganizations(res.organizations);
      setActiveOrgIdState(res.organizations[0]?.id ?? null);
      setApiCsrfToken(res.csrf_token);
      setSessionExpired(false);
      return res.user;
    } finally {
      switchingRef.current = false;
    }
  }, []);

  const logout = useCallback(async () => {
    setLoggedOutManually(true);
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
        devAccessEnabled,
        loggedOutManually,
        initializing,
        sessionExpired,
        login,
        enterDevWorkspace,
        logout,
        clearSessionExpired,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return ctx;
}
