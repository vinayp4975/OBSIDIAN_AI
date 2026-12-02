import http from 'http';
import { createApp } from './app';
import { env } from './config/env';
import { disconnectDatabase } from './database/prisma';

const app = createApp();
const server = http.createServer(app);

server.listen(env.PORT, () => {
  console.info(`OBSIDIAN AI backend listening on http://localhost:${env.PORT} (${env.NODE_ENV})`);
});

let isShuttingDown = false;

async function shutdown(signal: string): Promise<void> {
  if (isShuttingDown) {
    return;
  }
  isShuttingDown = true;
  console.info(`Received ${signal}. Gracefully shutting down OBSIDIAN AI backend...`);

  server.close(async (closeError) => {
    if (closeError) {
      console.error('Error closing HTTP server:', closeError);
    }

    try {
      await disconnectDatabase();
    } catch (dbError) {
      console.error('Error disconnecting PostgreSQL client:', dbError);
    }

    process.exit(closeError ? 1 : 0);
  });
}

process.on('SIGINT', () => void shutdown('SIGINT'));
process.on('SIGTERM', () => void shutdown('SIGTERM'));
