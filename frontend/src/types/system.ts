export type DependencyStatus =
  | 'healthy'
  | 'unhealthy'
  | 'unconfigured'
  | 'not_connected'
  | 'not_checked';

export interface ApiSuccessEnvelope<T> {
  success: true;
  data: T;
}

export interface ApiErrorEnvelope {
  success: false;
  error: {
    code: string;
    message: string;
    details?: unknown;
  };
}

export interface BackendHealthData {
  service: string;
  status: 'healthy';
  version: string;
  timestamp: string;
}

export interface SystemStatusData {
  application: string;
  version: string;
  environment: string;
  backend: {
    status: 'healthy';
    service: string;
    uptimeSeconds: number;
  };
  database: {
    status: 'healthy' | 'unhealthy' | 'unconfigured';
    provider: 'postgresql';
    latencyMs?: number;
    message: string;
  };
  aiProvider: {
    status: 'configured' | 'unconfigured';
    provider: string | null;
    model: string | null;
  };
  targetEnvironment: {
    status: 'not_connected' | 'unconfigured';
    configured: boolean;
  };
  timestamp: string;
}
