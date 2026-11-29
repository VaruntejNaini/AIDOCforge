import { Router } from 'express';
import { body, param } from 'express-validator';
import {
  generate,
  getGenerationDocuments,
  getGenerationStatus,
} from '../controllers/generationController';
import { authMiddleware } from '../middleware/authMiddleware';
import { validateRequest } from '../middleware/validateRequest';
import CONFIG from '../config';
import { generationRateLimiter } from '../middleware/rateLimiters';

const router = Router();

function withinContentLimit(content: string): boolean {
  let characters = 0;
  for (const _character of content) {
    characters += 1;
    if (characters > CONFIG.MAX_GENERATION_CONTENT_CHARS) {
      return false;
    }
  }
  return content.length > 0;
}

router.post(
  '/',
  generationRateLimiter,
  authMiddleware,
  [
    body('projectId').isMongoId().withMessage('Valid project ID required'),
    body('type')
      .isIn(['data-dictionary', 'code-documentation'])
      .withMessage('Unsupported generation type'),
    body('content')
      .isString()
      .bail()
      .custom((content: unknown) => (
        typeof content === 'string' && withinContentLimit(content)
      ))
      .withMessage('Content is required and must be within the size limit'),
    body('language')
      .optional()
      .isString()
      .isLength({ max: 50 })
      .withMessage('Language must be at most 50 characters'),
    body('documentationStyle')
      .optional()
      .isString()
      .isLength({ max: 50 })
      .withMessage('Documentation style must be at most 50 characters'),
    body('fileName')
      .optional()
      .isString()
      .isLength({ max: 255 })
      .withMessage('File name must be at most 255 characters'),
  ],
  validateRequest,
  generate,
);

router.get(
  '/:id/documents',
  authMiddleware,
  [param('id').isMongoId().withMessage('Valid generation ID required')],
  validateRequest,
  getGenerationDocuments,
);

router.get(
  '/:id',
  authMiddleware,
  [param('id').isMongoId().withMessage('Valid generation ID required')],
  validateRequest,
  getGenerationStatus,
);

export default router;
