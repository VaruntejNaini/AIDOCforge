// src/middleware/authMiddleware.ts
import { Request, Response, NextFunction } from 'express';
import { verifyJwt } from '../utils/jwt';
import CONFIG from '../config';

export interface AuthRequest extends Request {
  user?: any;
}

export const authMiddleware = (req: AuthRequest, res: Response, next: NextFunction) => {
  const authHeader = req.headers.authorization;
  if (!authHeader || !authHeader.startsWith('Bearer ')) {
    return res.status(401).json({ message: 'Missing or invalid Authorization header' });
  }
  const token = authHeader.split(' ')[1];
  const payload = verifyJwt(token);
  if (!payload) {
    return res.status(401).json({ message: 'Invalid or expired token' });
  }
  // Attach payload (which contains user id etc.) to request
  req.user = payload;
  next();
};
