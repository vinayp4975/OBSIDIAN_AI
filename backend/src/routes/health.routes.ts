import { Router } from 'express';
import { checkDatabaseHealth } from '../database/prisma';
import { sendError, sendSuccess } from '../utils/apiResponse';

export const healthRouter = Router();

healthRouter.get('/health', (_req, res) => {
  sendSuccess(res, {
    service: 'obsidian-backend',
    status: 'healthy',
    version: '0.1.0',
    timestamp: new Date().toISOString(),
  });
});

healthRouter.get('/ready', async (_req, res, next) => {
  try {
    const dbHealth = await checkDatabaseHealth();

    if (dbHealth.status === 'healthy') {
      sendSuccess(res, {
        service: 'obsidian-backend',
        status: 'ready',
        checks: {
          database: dbHealth,
        },
        timestamp: new Date().toISOString(),
      });
      return;
    }

    sendError(
      res,
      'SERVICE_UNAVAILABLE',
      'Required PostgreSQL dependency is not ready',
      503,
      {
        service: 'obsidian-backend',
        status: 'not_ready',
        checks: {
          database: dbHealth,
        },
        timestamp: new Date().toISOString(),
      },
    );
  } catch (error) {
    next(error);
  }
});
