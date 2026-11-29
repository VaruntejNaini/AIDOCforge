import dotenv from 'dotenv';
import path from 'path';

dotenv.config({ path: path.resolve(__dirname, '../../.env') });

function positiveInteger(name: string, defaultValue: number): number {
  const rawValue = process.env[name];
  if (rawValue === undefined || rawValue.trim() === '') {
    return defaultValue;
  }

  const value = Number(rawValue);
  if (!Number.isSafeInteger(value) || value <= 0) {
    throw new Error(`${name} must be a positive integer.`);
  }
  return value;
}

const aiServiceUrl =
  process.env.AI_SERVICE_URL?.trim() || 'http://127.0.0.1:8000';
try {
  const parsedUrl = new URL(aiServiceUrl);
  if (parsedUrl.protocol !== 'http:' && parsedUrl.protocol !== 'https:') {
    throw new Error();
  }
} catch {
  throw new Error('AI_SERVICE_URL must be a valid HTTP or HTTPS URL.');
}

const CONFIG = {
  PORT: positiveInteger('PORT', 5000),
  MONGODB_URI:
    process.env.MONGODB_URI?.trim() || 'mongodb://127.0.0.1:27017/docforge',
  JWT_SECRET: process.env.JWT_SECRET?.trim() || '',
  REDIS_HOST: process.env.REDIS_HOST?.trim() || '127.0.0.1',
  REDIS_PORT: positiveInteger('REDIS_PORT', 6379),
  REDIS_PASSWORD: process.env.REDIS_PASSWORD || undefined,
  CORS_ORIGIN: process.env.CORS_ORIGIN?.trim() || 'http://localhost:5173',
  AI_SERVICE_URL: aiServiceUrl.replace(/\/+$/, ''),
  AI_SERVICE_TIMEOUT_MS: positiveInteger('AI_SERVICE_TIMEOUT_MS', 300_000),
  MAX_GENERATION_CONTENT_CHARS: positiveInteger(
    'MAX_GENERATION_CONTENT_CHARS',
    2_000_000,
  ),
  MAX_REQUEST_BODY_SIZE_MB: positiveInteger('MAX_REQUEST_BODY_SIZE_MB', 12),
  GENERATION_JOB_ATTEMPTS: positiveInteger('GENERATION_JOB_ATTEMPTS', 3),
  GENERATION_BACKOFF_MS: positiveInteger('GENERATION_BACKOFF_MS', 1_000),
  RATE_LIMIT_WINDOW_MS: positiveInteger(
    'RATE_LIMIT_WINDOW_MS',
    15 * 60 * 1_000,
  ),
  AUTH_RATE_LIMIT_MAX: positiveInteger('AUTH_RATE_LIMIT_MAX', 10),
  GENERATION_RATE_LIMIT_MAX: positiveInteger(
    'GENERATION_RATE_LIMIT_MAX',
    10,
  ),
};

export function validateServerConfig(): void {
  if (
    CONFIG.JWT_SECRET.length < 32 ||
    CONFIG.JWT_SECRET.includes('replace_with')
  ) {
    throw new Error(
      'JWT_SECRET must be set to a non-placeholder value of at least 32 characters.',
    );
  }
}

export default CONFIG;
