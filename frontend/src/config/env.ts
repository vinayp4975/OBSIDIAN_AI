export const frontendEnv = {
  apiBaseUrl: (import.meta.env.VITE_API_BASE_URL || 'http://localhost:5000/api').replace(/\/+$/, ''),
  requestTimeoutMs: 5000,
} as const;
