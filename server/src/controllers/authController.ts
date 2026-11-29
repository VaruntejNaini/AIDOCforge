import { NextFunction, Request, Response } from 'express';
import { User } from '../models/User';
import { hashPassword, comparePassword } from '../utils/passwordHash';
import { signJwt } from '../utils/jwt';
import { AuthenticatedRequest } from '../middleware/authMiddleware';

export const signup = async (
  req: Request,
  res: Response,
  next: NextFunction,
) => {
  const { name, password } = req.body;
  const email =
    typeof req.body.email === 'string'
      ? req.body.email.trim().toLowerCase()
      : '';
  try {
    const existing = await User.findOne({ email });
    if (existing) {
      return res.status(409).json({ message: 'User already exists.' });
    }

    const passwordHash = await hashPassword(password);
    const user = await User.create({
      name: name.trim(),
      email,
      passwordHash,
    });
    const token = signJwt({ id: user._id.toString(), email: user.email });
    return res.status(201).json({ token });
  } catch (error) {
    if (
      typeof error === 'object' &&
      error !== null &&
      'code' in error &&
      error.code === 11000
    ) {
      return res.status(409).json({ message: 'User already exists.' });
    }
    return next(error);
  }
};

export const login = async (
  req: Request,
  res: Response,
  next: NextFunction,
) => {
  const email =
    typeof req.body.email === 'string'
      ? req.body.email.trim().toLowerCase()
      : '';
  try {
    const user = await User.findOne({ email });
    if (!user || !(await comparePassword(req.body.password, user.passwordHash))) {
      return res.status(401).json({ message: 'Invalid credentials.' });
    }
    const token = signJwt({ id: user._id.toString(), email: user.email });
    return res.json({ token });
  } catch (error) {
    return next(error);
  }
};

export const me = async (
  req: AuthenticatedRequest,
  res: Response,
  next: NextFunction,
) => {
  const userId = req.user?.id;
  if (!userId) {
    return res.status(401).json({ message: 'Unauthenticated.' });
  }
  try {
    const user = await User.findById(userId).select('-passwordHash');
    if (!user) {
      return res.status(404).json({ message: 'User not found.' });
    }
    return res.json(user);
  } catch (error) {
    return next(error);
  }
};
