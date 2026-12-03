import { apiGet, apiPost } from './apiClient';
import type { AuthMeData, LoginResponseData } from '../types/auth';

export function loginRequest(email: string, password: string): Promise<LoginResponseData> {
  return apiPost<LoginResponseData>('/v1/auth/login', { email, password });
}

export function enterDevWorkspaceRequest(workspace: 'admin' | 'client'): Promise<LoginResponseData> {
  return apiPost<LoginResponseData>('/v1/auth/dev-session', { workspace });
}

export function logoutRequest(): Promise<{ logged_out: boolean }> {
  return apiPost<{ logged_out: boolean }>('/v1/auth/logout');
}

export function fetchCurrentUser(): Promise<AuthMeData> {
  return apiGet<AuthMeData>('/v1/auth/me');
}

export function fetchCsrfToken(): Promise<{ csrf_token: string }> {
  return apiGet<{ csrf_token: string }>('/v1/auth/csrf');
}
