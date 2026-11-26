import express from 'express';
import mongoose from 'mongoose';
import dotenv from 'dotenv';

dotenv.config();

import authRouter from './routes/auth';
import generationRouter from './routes/generation';
import projectsRouter from './routes/projects';
import { errorHandler } from './middleware/errorHandler';
const app = express();
app.use(express.json());

app.use('/api/auth', authRouter);
app.use('/api/generation', generationRouter);
app.use('/api/projects', projectsRouter);
app.use(errorHandler);

const PORT = process.env.PORT || 3000;
const MONGODB_URI = process.env.MONGODB_URI || 'mongodb://localhost:27017/aidoc';

async function start() {
  try {
    await mongoose.connect(MONGODB_URI);
    console.log('Connected to MongoDB');
    app.listen(PORT, () => console.log(`Server listening on port ${PORT}`));
  } catch (err) {
    console.error('Failed to start server:', err);
    process.exit(1);
  }
}
start().catch(console.error);

