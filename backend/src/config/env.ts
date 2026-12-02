import dotenv from 'dotenv';
import { z } from 'zod';

dotenv.config();

const optionalNonEmptyString = z
  .string()
  .trim()
  .optional()
  .transform((val) => (val && val.length > 0 ? val : undefined));

const envSchema = z.object({
  NODE_ENV: z.enum(['development', 'test', 'production']).default('development'),
  PORT: z.coerce.number().int().min(1).max(65535).default(5000),
  FRONTEND_ORIGIN: z.string().trim().min(1).default('http://localhost:5173'),
  DATABASE_URL: optionalNonEmptyString.refine(
    (val) => !val || val.startsWith('postgresql://') || val.startsWith('postgres://'),
    { message: 'DATABASE_URL must be a valid PostgreSQL connection string' },
  ),
  AI_PROVIDER: optionalNonEmptyString,
  AI_MODEL: optionalNonEmptyString,
  GEMINI_API_KEY: optionalNonEmptyString,
  OPENAI_API_KEY: optionalNonEmptyString,
  TARGET_SYSTEM_URL: optionalNonEmptyString,
  TARGET_SYSTEM_API_TOKEN: optionalNonEmptyString,
});

export type AppEnv = z.infer<typeof envSchema>;

export function parseEnv(rawEnv: NodeJS.ProcessEnv = process.env): AppEnv {
  const result = envSchema.safeParse(rawEnv);
  if (!result.success) {
    const issues = result.error.issues
      .map((issue) => `${issue.path.join('.') || 'env'}: ${issue.message}`)
      .join('; ');
    throw new Error(`Invalid environment configuration: ${issues}`);
  }
  return result.data;
}

export const env: AppEnv = parseEnv();

export function getAiConfigurationStatus(config: AppEnv = env): {
  status: 'configured' | 'unconfigured';
  provider: string | null;
  model: string | null;
} {
  const provider = config.AI_PROVIDER?.toLowerCase() ?? null;
  const hasGeminiKey = Boolean(config.GEMINI_API_KEY);
  const hasOpenAiKey = Boolean(config.OPENAI_API_KEY);

  const isConfigured =
    (provider === 'gemini' && hasGeminiKey) ||
    (provider === 'openai' && hasOpenAiKey) ||
    (!provider && (hasGeminiKey || hasOpenAiKey));

  return {
    status: isConfigured ? 'configured' : 'unconfigured',
    provider,
    model: config.AI_MODEL ?? null,
  };
}

export function getTargetSystemConfigurationStatus(config: AppEnv = env): {
  status: 'not_connected' | 'unconfigured';
  configured: boolean;
} {
  const configured = Boolean(config.TARGET_SYSTEM_URL);
  return {
    status: configured ? 'not_connected' : 'unconfigured',
    configured,
  };
}
