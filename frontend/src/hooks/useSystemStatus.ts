import { useCallback, useEffect, useState } from 'react';
import { ApiClientError } from '../services/apiClient';
import { fetchMonitoringStatus, type MonitoringStatusData } from '../services/monitoringService';
import { fetchSystemStatus } from '../services/systemService';
import type { SystemStatusData } from '../types/system';

export interface SystemStatusState {
  status: SystemStatusData | null;
  monitoring: MonitoringStatusData | null;
  loading: boolean;
  error: string | null;
  errorCode: string | null;
  lastCheckedAt: string | null;
  refresh: () => Promise<void>;
}

export function useSystemStatus(pollIntervalMs = 15000): SystemStatusState {
  const [status, setStatus] = useState<SystemStatusData | null>(null);
  const [monitoring, setMonitoring] = useState<MonitoringStatusData | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [errorCode, setErrorCode] = useState<string | null>(null);
  const [lastCheckedAt, setLastCheckedAt] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const [data, monData] = await Promise.all([
        fetchSystemStatus(),
        fetchMonitoringStatus().catch(() => null),
      ]);
      setStatus(data);
      if (monData) {
        setMonitoring(monData);
      }
      setError(null);
      setErrorCode(null);
    } catch (err) {
      // Preserve last known status while marking error/stale
      if (err instanceof ApiClientError) {
        setError(err.message);
        setErrorCode(err.code);
      } else {
        setError(err instanceof Error ? err.message : 'Backend unavailable');
        setErrorCode('UNKNOWN_ERROR');
      }
    } finally {
      setLoading(false);
      setLastCheckedAt(new Date().toISOString());
    }
  }, []);

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => {
      if (typeof document !== 'undefined' && document.visibilityState === 'hidden') return;
      void refresh();
    }, pollIntervalMs);

    return () => window.clearInterval(timer);
  }, [refresh, pollIntervalMs]);

  return {
    status,
    monitoring,
    loading,
    error,
    errorCode,
    lastCheckedAt,
    refresh,
  };
}
