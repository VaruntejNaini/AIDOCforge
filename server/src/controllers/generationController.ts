import { NextFunction, Response } from 'express';
import { AuthenticatedRequest } from '../middleware/authMiddleware';
import { Project } from '../models/Project';
import GenerationResult from '../models/GenerationResult';
import CONFIG from '../config';
import { generationQueue } from '../queues/generationQueue';

function generationSummary(generation: {
  id?: string;
  _id?: unknown;
  projectId: unknown;
  type: string;
  status: string;
  attempts: number;
  createdAt: Date;
  updatedAt: Date;
  error?: { code: string; message: string } | null;
  result?: Record<string, unknown> | string;
}) {
  return {
    generationId: generation.id ?? String(generation._id),
    projectId: generation.projectId,
    type: generation.type,
    status: generation.status,
    attempts: generation.attempts,
    createdAt: generation.createdAt,
    updatedAt: generation.updatedAt,
    error: generation.error ?? null,
    documents:
      generation.status === 'completed' ? generation.result ?? null : null,
  };
}

export const generate = async (
  req: AuthenticatedRequest,
  res: Response,
  next: NextFunction,
) => {
  const userId = req.user?.id;
  if (!userId) {
    return res.status(401).json({ message: 'Unauthenticated.' });
  }

  try {
    const project = await Project.exists({
      _id: req.body.projectId,
      userId,
    });
    if (!project) {
      return res.status(404).json({ message: 'Project not found.' });
    }

    const generation = await GenerationResult.create({
      userId,
      projectId: req.body.projectId,
      type: req.body.type,
      sourceContent: req.body.content,
      language: req.body.language,
      documentationStyle: req.body.documentationStyle,
      fileName: req.body.fileName,
      status: 'queued',
    });
    const generationId = generation.id;

    try {
      const job = await generationQueue.add(
        'generate',
        { generationId },
        {
          jobId: generationId,
          attempts: CONFIG.GENERATION_JOB_ATTEMPTS,
          backoff: {
            type: 'exponential',
            delay: CONFIG.GENERATION_BACKOFF_MS,
          },
        },
      );
      return res.status(202).json({
        generationId,
        jobId: job.id,
        status: 'queued',
      });
    } catch {
      await GenerationResult.updateOne(
        { _id: generation._id, status: 'queued' },
        {
          $set: {
            status: 'failed',
            error: {
              code: 'QUEUE_UNAVAILABLE',
              message: 'The generation queue is temporarily unavailable.',
            },
          },
        },
      );
      return res.status(503).json({
        generationId,
        status: 'failed',
        error: {
          code: 'QUEUE_UNAVAILABLE',
          message: 'The generation queue is temporarily unavailable.',
        },
      });
    }
  } catch (error) {
    return next(error);
  }
};

export const getGenerationStatus = async (
  req: AuthenticatedRequest,
  res: Response,
  next: NextFunction,
) => {
  const userId = req.user?.id;
  if (!userId) {
    return res.status(401).json({ message: 'Unauthenticated.' });
  }

  try {
    const generation = await GenerationResult.findOne({
      _id: req.params.id,
      userId,
    });
    if (!generation) {
      return res.status(404).json({ message: 'Generation not found.' });
    }
    return res.json(generationSummary(generation));
  } catch (error) {
    return next(error);
  }
};

export const getGenerationDocuments = async (
  req: AuthenticatedRequest,
  res: Response,
  next: NextFunction,
) => {
  const userId = req.user?.id;
  if (!userId) {
    return res.status(401).json({ message: 'Unauthenticated.' });
  }

  try {
    const generation = await GenerationResult.findOne({
      _id: req.params.id,
      userId,
    });
    if (!generation) {
      return res.status(404).json({ message: 'Generation not found.' });
    }
    if (generation.status !== 'completed') {
      return res.status(409).json({
        generationId: generation.id,
        status: generation.status,
        message: 'Generated documents are not available yet.',
      });
    }
    return res.json({
      generationId: generation.id,
      projectId: generation.projectId,
      type: generation.type,
      documents: generation.result ?? null,
    });
  } catch (error) {
    return next(error);
  }
};
