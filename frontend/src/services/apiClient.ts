import { frontendEnv } from '../config/env';
import type { ApiErrorEnvelope, ApiSuccessEnvelope } from '../types/system';

export class ApiClientError extends Error {
  public readonly code: string;
  public readonly statusCode?: number;

  constructor(message: string, code = 'API_ERROR', statusCode?: number) {
    super(message);
    this.name = 'ApiClientError';
    this.code = code;
    this.statusCode = statusCode;
  }
}

let currentCsrfToken: string | null = null;
let onUnauthorizedCallback: (() => void) | null = null;

export function setApiCsrfToken(token: string | null): void {
  currentCsrfToken = token;
}

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  onUnauthorizedCallback = handler;
}

async function request<T>(
  method: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE',
  path: string,
  body?: unknown,
  timeoutMs = frontendEnv.requestTimeoutMs,
): Promise<T> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  const url = `${frontendEnv.apiBaseUrl}${normalizedPath}`;

  const headers: Record<string, string> = {
    Accept: 'application/json',
  };
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
  }
  if (method !== 'GET' && currentCsrfToken) {
    headers['X-CSRF-Token'] = currentCsrfToken;
  }

  try {
    const response = await fetch(url, {
      method,
      credentials: 'include',
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });

    let parsed: unknown;
    try {
      parsed = await response.json();
    } catch {
      throw new ApiClientError(
        `Invalid JSON response from backend (${response.status})`,
        'INVALID_RESPONSE',
        response.status,
      );
    }

    if (!response.ok) {
      const errorEnvelope = parsed as Partial<ApiErrorEnvelope>;
      const code = errorEnvelope.error?.code || 'HTTP_ERROR';
      if (response.status === 401 && code === 'SESSION_EXPIRED' && onUnauthorizedCallback) {
        onUnauthorizedCallback();
      }
      throw new ApiClientError(
        errorEnvelope.error?.message || `Backend request failed with status ${response.status}`,
        code,
        response.status,
      );
    }

    const successEnvelope = parsed as Partial<ApiSuccessEnvelope<T>>;
    if (successEnvelope.success !== true || successEnvelope.data === undefined) {
      throw new ApiClientError('Unexpected API response structure', 'INVALID_RESPONSE', response.status);
    }

    return successEnvelope.data;
  } catch (error) {
    if (error instanceof ApiClientError) {
      throw error;
    }
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw new ApiClientError('Backend request timed out', 'REQUEST_TIMEOUT');
    }
    throw new ApiClientError(
      error instanceof Error ? error.message : 'Unable to reach OBSIDIAN AI backend',
      'NETWORK_ERROR',
    );
  } finally {
    window.clearTimeout(timer);
  }
}

export function apiGet<T>(path: string, timeoutMs = frontendEnv.requestTimeoutMs): Promise<T> {
  return request<T>('GET', path, undefined, timeoutMs);
}

export function apiPost<T>(path: string, body?: unknown, timeoutMs = frontendEnv.requestTimeoutMs): Promise<T> {
  return request<T>('POST', path, body, timeoutMs);
}

export function apiPatch<T>(path: string, body?: unknown, timeoutMs = frontendEnv.requestTimeoutMs): Promise<T> {
  return request<T>('PATCH', path, body, timeoutMs);
}

export function apiPut<T>(path: string, body?: unknown, timeoutMs = frontendEnv.requestTimeoutMs): Promise<T> {
  return request<T>('PUT', path, body, timeoutMs);
}
