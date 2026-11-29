import { NextFunction, Response } from 'express';
import { AuthenticatedRequest } from '../middleware/authMiddleware';
import { Project } from '../models/Project';

export const listProjects = async (
  req: AuthenticatedRequest,
  res: Response,
  next: NextFunction,
) => {
  try {
    const userId = req.user?.id;
    if (!userId) {
      return res.status(401).json({ message: 'Unauthenticated.' });
    }
    const projects = await Project.find({ userId }).sort({ createdAt: -1 });
    return res.json(projects);
  } catch (error) {
    return next(error);
  }
};

export const createProject = async (
  req: AuthenticatedRequest,
  res: Response,
  next: NextFunction,
) => {
  try {
    const userId = req.user?.id;
    if (!userId) {
      return res.status(401).json({ message: 'Unauthenticated.' });
    }
    const project = await Project.create({
      userId,
      name: req.body.name,
      description: req.body.description,
    });
    return res.status(201).json(project);
  } catch (error) {
    return next(error);
  }
};

export const getProject = async (
  req: AuthenticatedRequest,
  res: Response,
  next: NextFunction,
) => {
  try {
    const userId = req.user?.id;
    if (!userId) {
      return res.status(401).json({ message: 'Unauthenticated.' });
    }
    const project = await Project.findOne({
      _id: req.params.id,
      userId,
    });
    if (!project) {
      return res.status(404).json({ message: 'Project not found.' });
    }
    return res.json(project);
  } catch (error) {
    return next(error);
  }
};

export const updateProject = async (
  req: AuthenticatedRequest,
  res: Response,
  next: NextFunction,
) => {
  try {
    const userId = req.user?.id;
    if (!userId) {
      return res.status(401).json({ message: 'Unauthenticated.' });
    }
    const updates: { name?: string; description?: string } = {};
    if (typeof req.body.name === 'string') {
      updates.name = req.body.name;
    }
    if (typeof req.body.description === 'string') {
      updates.description = req.body.description;
    }
    const project = await Project.findOneAndUpdate(
      { _id: req.params.id, userId },
      { $set: updates },
      { new: true, runValidators: true },
    );
    if (!project) {
      return res.status(404).json({ message: 'Project not found.' });
    }
    return res.json(project);
  } catch (error) {
    return next(error);
  }
};

export const deleteProject = async (
  req: AuthenticatedRequest,
  res: Response,
  next: NextFunction,
) => {
  try {
    const userId = req.user?.id;
    if (!userId) {
      return res.status(401).json({ message: 'Unauthenticated.' });
    }
    const project = await Project.findOneAndDelete({
      _id: req.params.id,
      userId,
    });
    if (!project) {
      return res.status(404).json({ message: 'Project not found.' });
    }
    return res.json({ message: 'Deleted' });
  } catch (error) {
    return next(error);
  }
};
