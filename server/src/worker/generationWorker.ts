import { Job, UnrecoverableError, Worker } from 'bullmq';
import IORedis from 'ioredis';
import mongoose from 'mongoose';
import CONFIG from '../config';
import GenerationResult from '../models/GenerationResult';
import { generateWithAIService, AIServiceError } from '../services/aiServiceClient';
import {
  GENERATION_QUEUE_NAME,
  GenerationJobData,
} from '../queues/generationTypes';

function failureDetails(error: unknown): {
  code: string;
  message: string;
  retryable: boolean;
  httpStatus?: number;
} {
  if (error instanceof AIServiceError) {
    return {
      code: error.code,
      message: error.message,
      retryable: error.retryable,
      httpStatus: error.httpStatus,
    };
  }
  return {
    code: 'GENERATION_PROCESSING_FAILED',
    message: 'Generation could not be completed due to a temporary service failure.',
    retryable: true,
  };
}

export async function processGenerationJob(
  job: Job<GenerationJobData>,
): Promise<{ generationId: string }> {
  let generation;
  try {
    generation = await GenerationResult.findById(
      job.data.generationId,
    ).select('+sourceContent');
  } catch {
    throw new Error('Generation state is temporarily unavailable.');
  }

  if (!generation) {
    throw new UnrecoverableError('Generation record was not found.');
  }
  if (generation.status === 'completed') {
    return { generationId: generation.id };
  }
  if (generation.status === 'failed') {
    throw new UnrecoverableError('Generation has already failed.');
  }

  try {
    await GenerationResult.updateOne(
      { _id: generation._id, status: { $ne: 'completed' } },
      {
        $set: { status: 'processing', error: null },
        $inc: { attempts: 1 },
      },
    );

    const result = await generateWithAIService(generation);
    await GenerationResult.updateOne(
      { _id: generation._id, status: { $ne: 'completed' } },
      {
        $set: {
          status: 'completed',
          result,
          error: null,
        },
      },
    );
    return { generationId: generation.id };
  } catch (error) {
    const failure = failureDetails(error);
    console.error(
      JSON.stringify({
        event: 'generation_attempt_failed',
        jobId: job.id,
        exceptionClass:
          error instanceof Error ? error.constructor.name : 'UnknownError',
        errorCode: failure.code,
        httpStatus: failure.httpStatus,
      }),
    );
    const attemptNumber = job.attemptsMade + 1;
    const maxAttempts = job.opts.attempts ?? CONFIG.GENERATION_JOB_ATTEMPTS;
    const terminal = !failure.retryable || attemptNumber >= maxAttempts;

    try {
      await GenerationResult.updateOne(
        { _id: generation._id, status: { $ne: 'completed' } },
        {
          $set: terminal
            ? {
                status: 'failed',
                error: { code: failure.code, message: failure.message },
              }
            : { status: 'queued', error: null },
        },
      );
    } catch {
      throw new Error('Generation state could not be saved.');
    }

    if (terminal) {
      throw new UnrecoverableError(failure.message);
    }
    throw new Error(failure.message);
  }
}

export async function startGenerationWorker(): Promise<Worker<GenerationJobData>> {
  await mongoose.connect(CONFIG.MONGODB_URI, {
    serverSelectionTimeoutMS: 10_000,
  });

  const worker = new Worker<GenerationJobData>(
    GENERATION_QUEUE_NAME,
    processGenerationJob,
    {
      connection: {
        host: CONFIG.REDIS_HOST,
        port: CONFIG.REDIS_PORT,
        password: CONFIG.REDIS_PASSWORD,
        maxRetriesPerRequest: null,
        connectTimeout: 5_000,
      },
      concurrency: 2,
      lockDuration: CONFIG.AI_SERVICE_TIMEOUT_MS + 30_000,
    },
  );

  worker.on('completed', (job) => {
    console.log(`Generation job ${job.id} completed.`);
  });
  worker.on('error', () => {
    console.error('Generation worker encountered an infrastructure error.');
  });
  worker.on('failed', async (job, error) => {
    if (job) {
      const terminal =
        error instanceof UnrecoverableError ||
        job.attemptsMade >=
          (job.opts.attempts ?? CONFIG.GENERATION_JOB_ATTEMPTS);
      if (terminal) {
        try {
          await GenerationResult.updateOne(
            {
              _id: job.data.generationId,
              status: { $nin: ['completed', 'failed'] },
            },
            {
              $set: {
                status: 'failed',
                error: {
                  code: 'GENERATION_PROCESSING_FAILED',
                  message: 'Generation could not be completed.',
                },
              },
            },
          );
        } catch {
          console.error('Could not persist the terminal generation status.');
        }
      }
    }
    console.error(`Generation job ${job?.id ?? 'unknown'} failed.`);
  });
  return worker;
}

if (require.main === module) {
  startGenerationWorker()
    .then((worker) => {
      const shutdown = async () => {
        await worker.close();
        await mongoose.disconnect();
        process.exit(0);
      };
      process.once('SIGINT', shutdown);
      process.once('SIGTERM', shutdown);
      console.log('Generation worker started.');
    })
    .catch(() => {
      console.error(
        'Generation worker failed to start. Check backend configuration and dependencies.',
      );
      process.exitCode = 1;
    });
}
