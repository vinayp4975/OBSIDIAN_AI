import { PrismaClient } from '@prisma/client';
import { env } from '../config/env';

export type DependencyHealthStatus = 'healthy' | 'unhealthy' | 'unconfigured';

export interface DatabaseHealthResult {
  status: DependencyHealthStatus;
  latencyMs?: number;
  message: string;
}

let prismaInstance: PrismaClient | null = null;

export function getPrismaClient(): PrismaClient | null {
  if (!env.DATABASE_URL) {
    return null;
  }

  if (!prismaInstance) {
    prismaInstance = new PrismaClient({
      log: env.NODE_ENV === 'development' ? ['warn', 'error'] : ['error'],
    });
  }

  return prismaInstance;
}

export async function checkDatabaseHealth(): Promise<DatabaseHealthResult> {
  if (!env.DATABASE_URL) {
    return {
      status: 'unconfigured',
      message: 'DATABASE_URL is not configured',
    };
  }

  const client = getPrismaClient();
  if (!client) {
    return {
      status: 'unconfigured',
      message: 'Prisma client is not initialized',
    };
  }

  const startedAt = Date.now();
  try {
    await client.$queryRaw`SELECT 1`;
    return {
      status: 'healthy',
      latencyMs: Date.now() - startedAt,
      message: 'PostgreSQL connection verified',
    };
  } catch (error) {
    const message =
      error instanceof Error ? error.message.split('\n')[0] : 'Database connectivity check failed';
    return {
      status: 'unhealthy',
      latencyMs: Date.now() - startedAt,
      message,
    };
  }
}

export async function disconnectDatabase(): Promise<void> {
  if (prismaInstance) {
    await prismaInstance.$disconnect();
    prismaInstance = null;
  }
}
