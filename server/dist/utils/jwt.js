"use strict";
var __importDefault = (this && this.__importDefault) || function (mod) {
    return (mod && mod.__esModule) ? mod : { "default": mod };
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.verifyJwt = exports.signJwt = void 0;
// src/utils/jwt.ts
const jsonwebtoken_1 = __importDefault(require("jsonwebtoken"));
const config_1 = __importDefault(require("../config"));
const secret = config_1.default.JWT_SECRET || 'change_this_secret';
const signJwt = (payload) => {
    return jsonwebtoken_1.default.sign(payload, secret);
};
exports.signJwt = signJwt;
const verifyJwt = (token) => {
    try {
        const verified = jsonwebtoken_1.default.verify(token, secret);
        if (typeof verified === 'string') {
            return null;
        }
        return verified;
    }
    catch (e) {
        return null;
    }
};
exports.verifyJwt = verifyJwt;
