"use strict";
var __importDefault = (this && this.__importDefault) || function (mod) {
    return (mod && mod.__esModule) ? mod : { "default": mod };
};
Object.defineProperty(exports, "__esModule", { value: true });
const dotenv_1 = __importDefault(require("dotenv"));
const path_1 = __importDefault(require("path"));
dotenv_1.default.config({ path: path_1.default.resolve(process.cwd(), '.env') });
const CONFIG = {
    PORT: Number(process.env.PORT) || 5000,
    MONGODB_URI: process.env.MONGODB_URI || 'mongodb://localhost:27017/aidoc',
    JWT_SECRET: process.env.JWT_SECRET || 'change_this_secret',
    REDIS_HOST: process.env.REDIS_HOST || '127.0.0.1',
    REDIS_PORT: Number(process.env.REDIS_PORT) || 6379,
    REDIS_PASSWORD: process.env.REDIS_PASSWORD || undefined,
    GROK_API_URL: process.env.GROK_API_URL || 'https://api.grok.com/v1/generate',
    GROK_API_KEY: process.env.GROK_API_KEY || '',
    MAX_FILE_SIZE_MB: Number(process.env.MAX_FILE_SIZE_MB) || 10,
    RATE_LIMIT_WINDOW_MS: Number(process.env.RATE_LIMIT_WINDOW_MS) || 15 * 60 * 1000,
    RATE_LIMIT_MAX: Number(process.env.RATE_LIMIT_MAX) || 100,
    AUTH_RATE_LIMIT_MAX: Number(process.env.AUTH_RATE_LIMIT_MAX) || 10,
    GENERATION_RATE_LIMIT_MAX: Number(process.env.GENERATION_RATE_LIMIT_MAX) || 10,
};
exports.default = CONFIG;
