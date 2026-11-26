import { Queue } from 'bullmq';
import CONFIG from '../config';
import IORedis from 'ioredis';

const connection = new IORedis({
  host: CONFIG.REDIS_HOST,
  port: Number(CONFIG.REDIS_PORT),
  password: CONFIG.REDIS_PASSWORD || undefined,
});

export const generationQueue = new Queue('generation', { connection });
