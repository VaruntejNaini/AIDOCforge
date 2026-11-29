// src/routes/auth.ts
import { Router } from 'express';
import { signup, login, me } from '../controllers/authController';
import { body } from 'express-validator';
import { validateRequest } from '../middleware/validateRequest';
import { authMiddleware } from '../middleware/authMiddleware';
import { authRateLimiter } from '../middleware/rateLimiters';

const router = Router();

router.post(
  '/signup',
  authRateLimiter,
  [
    body('name')
      .isString()
      .trim()
      .notEmpty()
      .isLength({ max: 100 })
      .withMessage('A valid name is required'),
    body('email')
      .isString()
      .isEmail()
      .withMessage('Valid email required'),
    body('password')
      .isString()
      .isLength({ min: 6, max: 128 })
      .withMessage('Password must contain 6 to 128 characters'),
  ],
  validateRequest,
  signup,
);

router.post(
  '/login',
  authRateLimiter,
  [
    body('email').isString().isEmail().withMessage('Valid email required'),
    body('password')
      .isString()
      .notEmpty()
      .withMessage('Password required'),
  ],
  validateRequest,
  login,
);

router.get('/me', authMiddleware, me);

export default router;
