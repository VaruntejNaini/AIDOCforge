import jwt, { JwtPayload } from 'jsonwebtoken';
import CONFIG from '../config';

export interface AuthTokenPayload extends JwtPayload {
  id: string;
  email?: string;
}

export const signJwt = (payload: object): string => {
  if (!CONFIG.JWT_SECRET) {
    throw new Error('JWT_SECRET is not configured.');
  }
  return jwt.sign(payload, CONFIG.JWT_SECRET);
};

export const verifyJwt = (token: string): AuthTokenPayload | null => {
  if (!CONFIG.JWT_SECRET) {
    return null;
  }

  try {
    const verified = jwt.verify(token, CONFIG.JWT_SECRET);
    if (
      typeof verified === 'string' ||
      typeof verified.id !== 'string' ||
      verified.id.length === 0
    ) {
      return null;
    }
    return verified as AuthTokenPayload;
  } catch {
    return null;
  }
};
