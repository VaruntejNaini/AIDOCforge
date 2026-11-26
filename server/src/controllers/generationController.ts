import { Request, Response, NextFunction } from 'express';
import { generationQueue } from '../queues/generationQueue';

export const generate = async (req: Request, res: Response, next: NextFunction) => {
  try {
    const userId = (req as any).user?.id;
    const { prompt } = req.body;
    const job = await generationQueue.add('generate', { userId, prompt });
    res.json({ jobId: job.id });
  } catch (err) {
    next(err);
  }
};

// Get generation status
export const getGenerationStatus = async (req, res, next) => {
  try {
    const jobId = req.params.id;
    const job = await generationQueue.getJob(jobId);
    if (!job) {
      return res.status(404).json({ error: 'Job not found' });
    }
    const state = await job.getState();
    const response = { status: state, jobId };
    if (state === 'completed') {
      // The worker returns the GenerationResult document
      const resultValue = job.returnvalue;
      // If only the document ID is stored, fetch from DB
      const resultDoc = resultValue && resultValue._id ? await GenerationResult.findById(resultValue._id) : null;
      if (resultDoc) {
        response.result = resultDoc.result;
      } else if (resultValue && resultValue.result) {
        response.result = resultValue.result;
      }
    }
    return res.json(response);
  } catch (err) {
    next(err);
  }
};
