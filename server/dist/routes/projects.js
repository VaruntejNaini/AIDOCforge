"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
// src/routes/projects.ts
const express_1 = require("express");
const projectController_1 = require("../controllers/projectController");
const express_validator_1 = require("express-validator");
const validateRequest_1 = require("../middleware/validateRequest");
const authMiddleware_1 = require("../middleware/authMiddleware");
const router = (0, express_1.Router)();
// All routes are protected
router.use(authMiddleware_1.authMiddleware);
router.get('/', projectController_1.listProjects);
router.post('/', [
    (0, express_validator_1.body)('name').notEmpty().withMessage('Name required'),
    (0, express_validator_1.body)('description').optional().isString(),
], validateRequest_1.validateRequest, projectController_1.createProject);
router.get('/:id', [(0, express_validator_1.param)('id').isMongoId().withMessage('Valid project ID required')], validateRequest_1.validateRequest, projectController_1.getProject);
router.put('/:id', [
    (0, express_validator_1.param)('id').isMongoId().withMessage('Valid project ID required'),
    (0, express_validator_1.body)('name').optional().isString(),
    (0, express_validator_1.body)('description').optional().isString(),
], validateRequest_1.validateRequest, projectController_1.updateProject);
router.delete('/:id', [(0, express_validator_1.param)('id').isMongoId().withMessage('Valid project ID required')], validateRequest_1.validateRequest, projectController_1.deleteProject);
exports.default = router;
