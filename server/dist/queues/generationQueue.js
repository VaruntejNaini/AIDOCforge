"use strict";
var __importDefault = (this && this.__importDefault) || function (mod) {
    return (mod && mod.__esModule) ? mod : { "default": mod };
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.generationQueue = void 0;
const bullmq_1 = require("bullmq");
const config_1 = __importDefault(require("../config"));
const ioredis_1 = __importDefault(require("ioredis"));
const connection = new ioredis_1.default({
    host: config_1.default.REDIS_HOST,
    port: Number(config_1.default.REDIS_PORT),
    password: config_1.default.REDIS_PASSWORD || undefined,
});
exports.generationQueue = new bullmq_1.Queue('generation', { connection });
