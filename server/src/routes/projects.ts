// src/routes/projects.ts
import { Router } from 'express';
import {
  listProjects,
  createProject,
  getProject,
  updateProject,
  deleteProject,
} from '../controllers/projectController';
import { body, param } from 'express-validator';
import { validateRequest } from '../middleware/validateRequest';
import { authMiddleware } from '../middleware/authMiddleware';

const router = Router();

// All routes are protected
router.use(authMiddleware);

router.get('/', listProjects);

router.post(
  '/',
  [
    body('name').isString().trim().notEmpty().isLength({ max: 120 }),
    body('description').optional().isString().isLength({ max: 2_000 }),
  ],
  validateRequest,
  createProject,
);

router.get(
  '/:id',
  [param('id').isMongoId().withMessage('Valid project ID required')],
  validateRequest,
  getProject,
);

router.put(
  '/:id',
  [
    param('id').isMongoId().withMessage('Valid project ID required'),
    body('name').optional().isString().trim().notEmpty().isLength({ max: 120 }),
    body('description').optional().isString().isLength({ max: 2_000 }),
  ],
  validateRequest,
  updateProject,
);

router.delete(
  '/:id',
  [param('id').isMongoId().withMessage('Valid project ID required')],
  validateRequest,
  deleteProject,
);

export default router;
