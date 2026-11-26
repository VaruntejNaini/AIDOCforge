"use strict";
var __importDefault = (this && this.__importDefault) || function (mod) {
    return (mod && mod.__esModule) ? mod : { "default": mod };
};
Object.defineProperty(exports, "__esModule", { value: true });
// src/worker/generationWorker.ts
const bullmq_1 = require("bullmq");
const axios_1 = __importDefault(require("axios"));
const config_1 = __importDefault(require("../config"));
const GenerationResult_1 = __importDefault(require("../models/GenerationResult"));
const generationQueue_1 = require("../queues/generationQueue");
// Reuse the same Redis connection settings as the queue
const worker = new bullmq_1.Worker(generationQueue_1.generationQueue.name, async (job) => {
    const { userId, prompt } = job.data;
    // Call GROK API
    const response = await axios_1.default.post(config_1.default.GROK_API_URL, { prompt }, {
        headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${config_1.default.GROK_API_KEY}`,
        },
    });
    const resultText = response.data?.output || response.data?.result || '';
    // Persist result
    const generationResult = await GenerationResult_1.default.create({
        userId,
        prompt,
        result: resultText,
    });
    console.log(`Job ${job.id} processed, result saved`);
    return generationResult;
}, {
    connection: {
        host: config_1.default.REDIS_HOST,
        port: Number(config_1.default.REDIS_PORT),
        password: config_1.default.REDIS_PASSWORD,
    },
});
worker.on('completed', (job) => {
    console.log(`Job ${job.id} completed`);
});
worker.on('failed', (job, err) => {
    console.error(`Job ${job?.id} failed:`, err);
});
console.log('Generation worker started');
