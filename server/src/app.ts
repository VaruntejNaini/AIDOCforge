import express from 'express';
import cors from 'cors';
import authRouter from './routes/auth';
import generationRouter from './routes/generation';
import projectsRouter from './routes/projects';
import CONFIG from './config';
import { errorHandler } from './middleware/errorHandler';

export function createApp() {
  const app = express();
  app.use(cors({ origin: CONFIG.CORS_ORIGIN }));
  app.use(
    express.json({
      limit: `${CONFIG.MAX_REQUEST_BODY_SIZE_MB}mb`,
    }),
  );

  app.get('/health', (_req, res) => {
    res.json({ status: 'ok', service: 'docforge-server' });
  });
  app.use('/api/auth', authRouter);
  app.use('/api/generation', generationRouter);
  app.use('/api/projects', projectsRouter);
  app.use(errorHandler);

  return app;
}

export const app = createApp();
