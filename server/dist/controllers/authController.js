"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.me = exports.login = exports.signup = void 0;
const User_1 = require("../models/User");
const passwordHash_1 = require("../utils/passwordHash");
const jwt_1 = require("../utils/jwt");
// Signup - creates a new user and returns a JWT
const signup = async (req, res) => {
    const { name, email, password } = req.body;
    if (!name || !email || !password) {
        return res.status(400).json({ message: 'Name, email and password are required' });
    }
    try {
        const existing = await User_1.User.findOne({ email });
        if (existing) {
            return res.status(409).json({ message: 'User already exists' });
        }
        const passwordHash = await (0, passwordHash_1.hashPassword)(password);
        const user = await User_1.User.create({ name, email, passwordHash });
        const token = (0, jwt_1.signJwt)({ id: user._id, email: user.email });
        res.status(201).json({ token });
    }
    catch (err) {
        console.error(err);
        res.status(500).json({ message: 'Internal server error' });
    }
};
exports.signup = signup;
// Login - verifies credentials and returns a JWT
const login = async (req, res) => {
    const { email, password } = req.body;
    if (!email || !password) {
        return res.status(400).json({ message: 'Email and password are required' });
    }
    try {
        const user = await User_1.User.findOne({ email });
        if (!user) {
            return res.status(401).json({ message: 'Invalid credentials' });
        }
        const valid = await (0, passwordHash_1.comparePassword)(password, user.passwordHash);
        if (!valid) {
            return res.status(401).json({ message: 'Invalid credentials' });
        }
        const token = (0, jwt_1.signJwt)({ id: user._id, email: user.email });
        res.json({ token });
    }
    catch (err) {
        console.error(err);
        res.status(500).json({ message: 'Internal server error' });
    }
};
exports.login = login;
// Me - returns the authenticated user's info (excluding passwordHash)
const me = async (req, res) => {
    // @ts-ignore – auth middleware adds user payload
    const userId = req.user?.id;
    if (!userId) {
        return res.status(401).json({ message: 'Unauthenticated' });
    }
    try {
        const user = await User_1.User.findById(userId).select('-passwordHash');
        if (!user) {
            return res.status(404).json({ message: 'User not found' });
        }
        res.json(user);
    }
    catch (err) {
        console.error(err);
        res.status(500).json({ message: 'Internal server error' });
    }
};
exports.me = me;
