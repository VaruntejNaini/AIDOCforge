// src/utils/jwt.ts
import jwt, { JwtPayload } from 'jsonwebtoken';
import CONFIG from '../config';

const secret = CONFIG.JWT_SECRET || 'change_this_secret';

export const signJwt = (payload: object): string => {
  return jwt.sign(payload, secret);
};

export const verifyJwt = (token: string): JwtPayload | null => {
  try {
    const verified = jwt.verify(token, secret);
    if (typeof verified === 'string') {
      return null;
    }
    return verified as JwtPayload;
  } catch (e) {
    return null;
  }
};
