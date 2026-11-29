import IORedis from 'ioredis';
import { Queue } from 'bullmq';
import CONFIG from '../config';
import { GENERATION_QUEUE_NAME, GenerationJobData } from './generationTypes';

const connection = new IORedis({
  host: CONFIG.REDIS_HOST,
  port: CONFIG.REDIS_PORT,
  password: CONFIG.REDIS_PASSWORD,
  maxRetriesPerRequest: 1,
  enableOfflineQueue: false,
  connectTimeout: 5_000,
});

connection.on('error', () => {
  console.error('Generation queue Redis connection is unavailable.');
});

export const generationQueue = new Queue<GenerationJobData>(
  GENERATION_QUEUE_NAME,
  {
    connection,
    defaultJobOptions: {
      attempts: CONFIG.GENERATION_JOB_ATTEMPTS,
      backoff: {
        type: 'exponential',
        delay: CONFIG.GENERATION_BACKOFF_MS,
      },
      removeOnComplete: { age: 86_400, count: 1_000 },
      removeOnFail: { age: 604_800, count: 5_000 },
    },
  },
);

generationQueue.on('error', () => {
  console.error('Generation queue encountered an infrastructure error.');
});
