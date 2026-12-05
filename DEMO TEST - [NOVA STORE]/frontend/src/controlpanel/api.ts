import type {
  ControlCenterOverview,
  ControlScenario,
  ScenarioHistoryEntry,
} from './types';

const TOKEN_STORAGE_KEY = 'nova_control_center_operator_token';

export function getStoredOperatorToken(): string | null {
  try {
    return window.sessionStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setStoredOperatorToken(token: string | null): void {
  try {
    if (token) {
      window.sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // Ignore storage errors
  }
}

async function controlFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredOperatorToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers['X-Operator-Token'] = token;
  }

  const resp = await fetch(`/api/control-center${path}`, {
    ...options,
    headers,
  });

  if (!resp.ok) {
    if (resp.status === 401) {
      setStoredOperatorToken(null);
    }
    const body = await resp.json().catch(() => ({}));
    const msg =
      typeof body?.detail === 'string'
        ? body.detail
        : body?.detail?.message || `Request failed (HTTP ${resp.status})`;
    throw new Error(msg);
  }

  return (await resp.json()) as T;
}

export async function authenticateOperator(passcode: string): Promise<string> {
  const res = await controlFetch<{ operator_token: string }>('/auth', {
    method: 'POST',
    body: JSON.stringify({ passcode }),
  });
  setStoredOperatorToken(res.operator_token);
  return res.operator_token;
}

export async function logoutOperator(): Promise<void> {
  try {
    await controlFetch('/logout', { method: 'POST' });
  } finally {
    setStoredOperatorToken(null);
  }
}

export function fetchOverview(): Promise<ControlCenterOverview> {
  return controlFetch<ControlCenterOverview>('/overview');
}

export function fetchScenarios(): Promise<{ scenarios: ControlScenario[] }> {
  return controlFetch<{ scenarios: ControlScenario[] }>('/scenarios');
}

export function fetchHistory(): Promise<{ items: ScenarioHistoryEntry[] }> {
  return controlFetch<{ items: ScenarioHistoryEntry[] }>('/history');
}

export function activateScenario(scenarioId: string, durationSeconds = 300): Promise<unknown> {
  return controlFetch(`/scenarios/${encodeURIComponent(scenarioId)}/activate`, {
    method: 'POST',
    body: JSON.stringify({ duration_seconds: durationSeconds }),
  });
}

export function recoverScenario(scenarioId: string): Promise<unknown> {
  return controlFetch(`/scenarios/${encodeURIComponent(scenarioId)}/recover`, {
    method: 'POST',
  });
}

export function resetAllScenarios(): Promise<unknown> {
  return controlFetch('/scenarios/reset-all', {
    method: 'POST',
  });
}
