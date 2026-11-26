"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.deleteProject = exports.updateProject = exports.getProject = exports.createProject = exports.listProjects = void 0;
const Project_1 = require("../models/Project");
const listProjects = async (req, res, next) => {
    try {
        const userId = req.user?.id;
        const projects = await Project_1.Project.find({ userId });
        res.json(projects);
    }
    catch (err) {
        next(err);
    }
};
exports.listProjects = listProjects;
const createProject = async (req, res, next) => {
    try {
        const userId = req.user?.id;
        const { name, description } = req.body;
        const project = await Project_1.Project.create({ userId, name, description });
        res.status(201).json(project);
    }
    catch (err) {
        next(err);
    }
};
exports.createProject = createProject;
const getProject = async (req, res, next) => {
    try {
        const userId = req.user?.id;
        const { id } = req.params;
        const project = await Project_1.Project.findOne({ _id: id, userId });
        if (!project)
            return res.status(404).json({ message: 'Project not found' });
        res.json(project);
    }
    catch (err) {
        next(err);
    }
};
exports.getProject = getProject;
const updateProject = async (req, res, next) => {
    try {
        const userId = req.user?.id;
        const { id } = req.params;
        const updates = req.body;
        const project = await Project_1.Project.findOneAndUpdate({ _id: id, userId }, updates, { new: true });
        if (!project)
            return res.status(404).json({ message: 'Project not found' });
        res.json(project);
    }
    catch (err) {
        next(err);
    }
};
exports.updateProject = updateProject;
const deleteProject = async (req, res, next) => {
    try {
        const userId = req.user?.id;
        const { id } = req.params;
        const project = await Project_1.Project.findOneAndDelete({ _id: id, userId });
        if (!project)
            return res.status(404).json({ message: 'Project not found' });
        res.json({ message: 'Deleted' });
    }
    catch (err) {
        next(err);
    }
};
exports.deleteProject = deleteProject;
