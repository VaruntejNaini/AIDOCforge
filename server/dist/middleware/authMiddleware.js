"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.authMiddleware = void 0;
const jwt_1 = require("../utils/jwt");
const authMiddleware = (req, res, next) => {
    const authHeader = req.headers.authorization;
    if (!authHeader || !authHeader.startsWith('Bearer ')) {
        return res.status(401).json({ message: 'Missing or invalid Authorization header' });
    }
    const token = authHeader.split(' ')[1];
    const payload = (0, jwt_1.verifyJwt)(token);
    if (!payload) {
        return res.status(401).json({ message: 'Invalid or expired token' });
    }
    // Attach payload (which contains user id etc.) to request
    req.user = payload;
    next();
};
exports.authMiddleware = authMiddleware;
