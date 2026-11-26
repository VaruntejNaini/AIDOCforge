import { Router } from 'express';
import { generate } from '../controllers/generationController';
import { body, validationResult } from 'express-validator';
import { authMiddleware } from '../middleware/authMiddleware';

const router = Router();

router.post(
  '/',
  authMiddleware,
  body('prompt').isString().isLength({ min: 1 }).withMessage('Prompt is required'),
  (req, res, next) => {
    const errors = validationResult(req);
    if (!errors.isEmpty()) {
      return res.status(400).json({ errors: errors.array() });
    }
    return generate(req, res, next);
  }
);

export default router;
