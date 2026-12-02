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

export async function apiGet<T>(path: string, timeoutMs = frontendEnv.requestTimeoutMs): Promise<T> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  const url = `${frontendEnv.apiBaseUrl}${normalizedPath}`;

  try {
    const response = await fetch(url, {
      method: 'GET',
      headers: {
        Accept: 'application/json',
      },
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
      throw new ApiClientError(
        errorEnvelope.error?.message || `Backend request failed with status ${response.status}`,
        errorEnvelope.error?.code || 'HTTP_ERROR',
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
