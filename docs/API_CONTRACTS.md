# OBSIDIAN AI — API Contracts (Stage 1A)

Base URL (local development): `http://localhost:5000/api`

All responses use a consistent JSON envelope:
- Success: `{ "success": true, "data": ... }`
- Error: `{ "success": false, "error": { "code": "...", "message": "...", "details"?: ... } }`

---

## 1. `GET /api/health`

Returns backend process liveness.

**Response `200 OK`:**
```json
{
  "success": true,
  "data": {
    "service": "obsidian-backend",
    "status": "healthy",
    "version": "0.1.0",
    "timestamp": "2026-12-02T16:00:00.000Z"
  }
}
```

---

## 2. `GET /api/ready`

Verifies PostgreSQL readiness using `SELECT 1`.

**Response `200 OK`** (when PostgreSQL is reachable):
```json
{
  "success": true,
  "data": {
    "service": "obsidian-backend",
    "status": "ready",
    "checks": {
      "database": {
        "status": "healthy",
        "latencyMs": 3,
        "message": "PostgreSQL connection verified"
      }
    },
    "timestamp": "2026-12-02T16:00:00.000Z"
  }
}
```

**Response `503 Service Unavailable`** (when `DATABASE_URL` is unconfigured or PostgreSQL is unreachable):
```json
{
  "success": false,
  "error": {
    "code": "SERVICE_UNAVAILABLE",
    "message": "Required PostgreSQL dependency is not ready",
    "details": {
      "service": "obsidian-backend",
      "status": "not_ready",
      "checks": {
        "database": {
          "status": "unconfigured",
          "message": "DATABASE_URL is not configured"
        }
      }
    }
  }
}
```

---

## 3. `GET /api/v1/system/status`

Returns platform configuration and dependency availability without exposing secrets.

**Response `200 OK`:**
```json
{
  "success": true,
  "data": {
    "application": "OBSIDIAN AI",
    "version": "0.1.0",
    "environment": "development",
    "backend": {
      "status": "healthy",
      "service": "obsidian-backend",
      "uptimeSeconds": 42
    },
    "database": {
      "status": "unconfigured",
      "provider": "postgresql",
      "message": "DATABASE_URL is not configured"
    },
    "aiProvider": {
      "status": "unconfigured",
      "provider": null,
      "model": null
    },
    "targetEnvironment": {
      "status": "unconfigured",
      "configured": false
    },
    "timestamp": "2026-12-02T16:00:00.000Z"
  }
}
```
