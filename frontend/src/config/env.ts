export const frontendEnv = {
  apiBaseUrl: (import.meta.env.VITE_API_BASE_URL || '/api').replace(/\/+$/, ''),
  requestTimeoutMs: 20000,
} as const;
