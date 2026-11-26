// src/worker/generationWorker.ts
import { Worker } from 'bullmq';
import axios from 'axios';
import CONFIG from '../config';
import GenerationResult from '../models/GenerationResult';
import { generationQueue } from '../queues/generationQueue';

// Reuse the same Redis connection settings as the queue
const worker = new Worker(
  generationQueue.name,
  async (job) => {
    const { userId, prompt } = job.data as { userId: string; prompt: string };
    // Call GROK API
    const response = await axios.post(
      CONFIG.GROK_API_URL,
      { prompt },
      {
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${CONFIG.GROK_API_KEY}`,
        },
      }
    );

    const resultText = response.data?.output || response.data?.result || '';

    // Persist result
    const generationResult = await GenerationResult.create({
      userId,
      prompt,
      result: resultText,
    });

    console.log(`Job ${job.id} processed, result saved`);
    return generationResult;
  },
  {
    connection: {
      host: CONFIG.REDIS_HOST,
      port: Number(CONFIG.REDIS_PORT),
      password: CONFIG.REDIS_PASSWORD,
    },
  }
);

worker.on('completed', (job) => {
  console.log(`Job ${job.id} completed`);
});

worker.on('failed', (job, err) => {
  console.error(`Job ${job?.id} failed:`, err);
});

console.log('Generation worker started');
