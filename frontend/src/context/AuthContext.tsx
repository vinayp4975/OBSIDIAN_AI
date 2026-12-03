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
  backendAvailable: boolean;
  databaseStatus: 'healthy' | 'unhealthy' | 'unknown';
  authError: string | null;
  loggedOutManually: boolean;
  initializing: boolean;
  sessionExpired: boolean;
  login: (email: string, password: string) => Promise<AuthUser>;
  enterDevWorkspace: (workspace: 'admin' | 'client') => Promise<AuthUser>;
  logout: () => Promise<void>;
  clearSessionExpired: () => void;
  retryAuthInit: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [organizations, setOrganizations] = useState<OrganizationBrief[]>([]);
  const [activeOrgId, setActiveOrgIdState] = useState<string | null>(null);
  const [devAccessEnabled, setDevAccessEnabled] = useState<boolean>(false);
  const [backendAvailable, setBackendAvailable] = useState<boolean>(true);
  const [databaseStatus, setDatabaseStatus] = useState<'healthy' | 'unhealthy' | 'unknown'>('unknown');
  const [authError, setAuthError] = useState<string | null>(null);
  const [loggedOutManually, setLoggedOutManually] = useState<boolean>(false);
  const [initializing, setInitializing] = useState<boolean>(true);
  const [sessionExpired, setSessionExpired] = useState<boolean>(false);
  const switchingRef = useRef<boolean>(false);
  const mountedRef = useRef<boolean>(true);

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

  const initSession = useCallback(async () => {
    setInitializing(true);
    const [statusResult, meResult] = await Promise.allSettled([
      fetchSystemStatus(),
      fetchCurrentUser(),
    ]);

    if (!mountedRef.current) return;

    if (statusResult.status === 'fulfilled') {
      const sys = statusResult.value;
      setBackendAvailable(true);
      const dbStat = sys.database?.status === 'healthy' ? 'healthy' : 'unhealthy';
      setDatabaseStatus(dbStat);
      setDevAccessEnabled(Boolean(sys.devAccessEnabled));
      if (dbStat !== 'healthy') {
        setAuthError(sys.database?.message || 'PostgreSQL database is unavailable.');
      } else {
        setAuthError(null);
      }
    } else {
      setBackendAvailable(false);
      setDatabaseStatus('unknown');
      setDevAccessEnabled(false);
      setAuthError('OBSIDIAN AI backend is unreachable on port 5000.');
    }

    if (meResult.status === 'fulfilled') {
      try {
        const csrf = await fetchCsrfToken();
        if (mountedRef.current) {
          setUser(meResult.value.user);
          setOrganizations(meResult.value.organizations);
          setActiveOrgIdState(meResult.value.organizations[0]?.id ?? null);
          setApiCsrfToken(csrf.csrf_token);
          setSessionExpired(false);
        }
      } catch {
        if (mountedRef.current) {
          clearAuth(false);
        }
      }
    } else {
      clearAuth(false);
    }

    if (mountedRef.current) {
      setInitializing(false);
    }
  }, [clearAuth]);

  useEffect(() => {
    mountedRef.current = true;
    void initSession();
    return () => {
      mountedRef.current = false;
    };
  }, [initSession]);

  const login = useCallback(async (email: string, password: string): Promise<AuthUser> => {
    const res = await loginRequest(email, password);
    setLoggedOutManually(false);
    setBackendAvailable(true);
    setDatabaseStatus('healthy');
    setAuthError(null);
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
      setBackendAvailable(true);
      setDatabaseStatus('healthy');
      setAuthError(null);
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
        backendAvailable,
        databaseStatus,
        authError,
        loggedOutManually,
        initializing,
        sessionExpired,
        login,
        enterDevWorkspace,
        logout,
        clearSessionExpired,
        retryAuthInit: initSession,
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
