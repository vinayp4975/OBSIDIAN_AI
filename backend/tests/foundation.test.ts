import request from 'supertest';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { createApp } from '../src/app';
import { parseEnv } from '../src/config/env';
import * as prismaModule from '../src/database/prisma';

describe('OBSIDIAN AI Backend Foundation', () => {
  const app = createApp();

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('GET /api/health returns healthy backend status', async () => {
    const response = await request(app).get('/api/health');

    expect(response.status).toBe(200);
    expect(response.body.success).toBe(true);
    expect(response.body.data).toMatchObject({
      service: 'obsidian-backend',
      status: 'healthy',
      version: '0.1.0',
    });
    expect(typeof response.body.data.timestamp).toBe('string');
  });

  it('GET /api/ready returns 503 when PostgreSQL is unconfigured or unavailable', async () => {
    vi.spyOn(prismaModule, 'checkDatabaseHealth').mockResolvedValue({
      status: 'unconfigured',
      message: 'DATABASE_URL is not configured',
    });

    const response = await request(app).get('/api/ready');

    expect(response.status).toBe(503);
    expect(response.body.success).toBe(false);
    expect(response.body.error.code).toBe('SERVICE_UNAVAILABLE');
    expect(response.body.error.details.checks.database.status).toBe('unconfigured');
  });

  it('GET /api/ready returns 200 when PostgreSQL health check succeeds', async () => {
    vi.spyOn(prismaModule, 'checkDatabaseHealth').mockResolvedValue({
      status: 'healthy',
      latencyMs: 2,
      message: 'PostgreSQL connection verified',
    });

    const response = await request(app).get('/api/ready');

    expect(response.status).toBe(200);
    expect(response.body.success).toBe(true);
    expect(response.body.data.status).toBe('ready');
    expect(response.body.data.checks.database.status).toBe('healthy');
  });

  it('GET /api/v1/system/status returns platform status without exposing secrets', async () => {
    vi.spyOn(prismaModule, 'checkDatabaseHealth').mockResolvedValue({
      status: 'unhealthy',
      message: 'Connection refused',
    });

    const response = await request(app).get('/api/v1/system/status');

    expect(response.status).toBe(200);
    expect(response.body.success).toBe(true);
    expect(response.body.data).toMatchObject({
      application: 'OBSIDIAN AI',
      version: '0.1.0',
      backend: {
        status: 'healthy',
        service: 'obsidian-backend',
      },
      database: {
        status: 'unhealthy',
        provider: 'postgresql',
      },
    });
    const serialized = JSON.stringify(response.body);
    expect(serialized).not.toContain('GEMINI_API_KEY');
    expect(serialized).not.toContain('OPENAI_API_KEY');
    expect(serialized).not.toContain('DATABASE_URL');
  });

  it('returns standard 404 JSON error for unknown routes', async () => {
    const response = await request(app).get('/api/v1/non-existent');

    expect(response.status).toBe(404);
    expect(response.body).toEqual({
      success: false,
      error: {
        code: 'NOT_FOUND',
        message: 'Route not found: GET /api/v1/non-existent',
      },
    });
  });

  it('returns 400 INVALID_JSON for malformed JSON payloads', async () => {
    const response = await request(app)
      .post('/api/health')
      .set('Content-Type', 'application/json')
      .send('{bad-json');

    expect(response.status).toBe(400);
    expect(response.body.success).toBe(false);
    expect(response.body.error.code).toBe('INVALID_JSON');
  });

  it('validates DATABASE_URL format in environment parser', () => {
    expect(() =>
      parseEnv({
        NODE_ENV: 'test',
        PORT: '5000',
        FRONTEND_ORIGIN: 'http://localhost:5173',
        DATABASE_URL: 'mysql://localhost:3306/invalid',
      }),
    ).toThrow(/DATABASE_URL must be a valid PostgreSQL connection string/);
  });
});
