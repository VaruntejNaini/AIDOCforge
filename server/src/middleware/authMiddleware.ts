import { NextFunction, Request, Response } from 'express';
import { verifyJwt, AuthTokenPayload } from '../utils/jwt';
import CONFIG from '../config';

export interface AuthenticatedRequest extends Request {
  user?: AuthTokenPayload;
}

export const authMiddleware = (
  req: AuthenticatedRequest,
  res: Response,
  next: NextFunction,
) => {
  if (!CONFIG.JWT_SECRET) {
    return res.status(503).json({ message: 'Authentication is unavailable.' });
  }

  const authorization = req.headers.authorization;
  const token = authorization?.match(/^Bearer\s+(.+)$/i)?.[1];
  if (!token) {
    return res
      .status(401)
      .json({ message: 'Missing or invalid Authorization header.' });
  }

  const payload = verifyJwt(token);
  if (!payload) {
    return res.status(401).json({ message: 'Invalid or expired token.' });
  }

  req.user = payload;
  return next();
};
