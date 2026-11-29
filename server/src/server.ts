import mongoose from 'mongoose';
import { app } from './app';
import CONFIG, { validateServerConfig } from './config';
import { generationQueue } from './queues/generationQueue';

async function startServer(): Promise<void> {
  validateServerConfig();
  await mongoose.connect(CONFIG.MONGODB_URI, {
    serverSelectionTimeoutMS: 10_000,
  });

  const server = app.listen(CONFIG.PORT, () => {
    console.log(`Server listening on port ${CONFIG.PORT}`);
  });

  const shutdown = async () => {
    server.close(async () => {
      await generationQueue.close();
      await mongoose.disconnect();
      process.exit(0);
    });
  };
  process.once('SIGINT', shutdown);
  process.once('SIGTERM', shutdown);
}

if (require.main === module) {
  startServer().catch(async () => {
    await generationQueue.close().catch(() => undefined);
    await mongoose.disconnect().catch(() => undefined);
    console.error('Server startup failed. Check backend configuration and dependencies.');
    process.exitCode = 1;
  });
}

export { startServer };
