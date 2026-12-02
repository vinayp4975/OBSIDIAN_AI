/**
 * Target-system integration contract for the future independent Demo IT Environment.
 * Target system failures must remain isolated and must not affect OBSIDIAN AI availability.
 */
export interface TargetServiceDescriptor {
  id: string;
  name: string;
  type: string;
  endpoint: string;
}

export interface TargetHealthSnapshot {
  serviceId: string;
  status: 'healthy' | 'degraded' | 'unhealthy' | 'unknown';
  checkedAt: string;
  details?: Record<string, unknown>;
}

export interface TargetSystemAdapter {
  registerEnvironment(baseUrl: string): Promise<void>;
  discoverServices(): Promise<TargetServiceDescriptor[]>;
  fetchServiceHealth(serviceId: string): Promise<TargetHealthSnapshot>;
}
