import { Router } from 'express';
import {
  env,
  getAiConfigurationStatus,
  getTargetSystemConfigurationStatus,
} from '../config/env';
import { checkDatabaseHealth } from '../database/prisma';
import { SystemStatusPayload } from '../types/system';
import { sendSuccess } from '../utils/apiResponse';

export const systemRouter = Router();

systemRouter.get('/status', async (_req, res, next) => {
  try {
    const dbHealth = await checkDatabaseHealth();
    const aiProvider = getAiConfigurationStatus();
    const targetEnvironment = getTargetSystemConfigurationStatus();

    const payload: SystemStatusPayload = {
      application: 'OBSIDIAN AI',
      version: '0.1.0',
      environment: env.NODE_ENV,
      backend: {
        status: 'healthy',
        service: 'obsidian-backend',
        uptimeSeconds: Math.floor(process.uptime()),
      },
      database: {
        status: dbHealth.status,
        provider: 'postgresql',
        ...(dbHealth.latencyMs !== undefined ? { latencyMs: dbHealth.latencyMs } : {}),
        message: dbHealth.message,
      },
      aiProvider,
      targetEnvironment,
      timestamp: new Date().toISOString(),
    };

    sendSuccess(res, payload);
  } catch (error) {
    next(error);
  }
});
