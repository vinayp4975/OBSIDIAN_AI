export type ComponentStatus =
  | 'healthy'
  | 'unhealthy'
  | 'unconfigured'
  | 'not_connected'
  | 'not_checked';

export interface SystemStatusPayload {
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
