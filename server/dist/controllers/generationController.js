"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.generate = void 0;
const generationQueue_1 = require("../queues/generationQueue");
const generate = async (req, res, next) => {
    try {
        const userId = req.user?.id;
        const { prompt } = req.body;
        const job = await generationQueue_1.generationQueue.add('generate', { userId, prompt });
        res.json({ jobId: job.id });
    }
    catch (err) {
        next(err);
    }
};
exports.generate = generate;
