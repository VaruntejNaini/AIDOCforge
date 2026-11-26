# Audit Fix Manual Guide and Root Cause Analysis

This guide explains the dependency mismatch, TypeScript compile errors, and the remediation workflow that brought the server workspace from an audit and type-check failure state to a clean build.

## What Was Broken

The repository server package manifest and source tree were carrying an inconsistent dependency and API contract:

- `express` was pinned to the 4.x line, pulling in a transitive `qs` advisory chain.
- `multer` was still pinned to the deprecated 1.x line instead of the supported 2.x runtime.
- `express-validator` had a 7.x runtime installed while the source code was still using the older import shape (`body`, `param`, `validationResult`) through a broken default middleware import pattern and a missing middleware helper.
- The server source imported `authMiddleware` as a default export, but the actual file only exported named `authMiddleware`.
- The route files were using `validateRequest` import without an implementation file.
- `CONFIG` was imported as a named object from a default-exported config module.
- The JWT helper used an incompatible option object style for `jsonwebtoken` and emitted a TypeScript overload mismatch.
- `@types/express-validator` was still attached despite `express-validator` 7 providing its own type declarations.

## Root Cause Analysis

The failure was a dependency API contract drift:

1. The runtime dependency graph did not match the repository source import theory.
2. The lockfile and package manifest had been manually or semi-automatically updated in a way that left stale packages in the tree.
3. The TypeScript compile path was reading declaration files for the `@types` package layout that did not reflect the code’s real runtime contract.
4. `npm audit fix` could not complete because the `express` 4 dependency chain still depended on the vulnerable `qs` range and `multer` 1.x was deprecated.

## Remediation

The remediation was applied in the server workspace, not at the root workspace:

1. Install and normalize production runtime dependencies:

   ```bash
   cd server
   npm uninstall @types/express-validator
   npm install express@^5.2.1 multer@^2.3.0 qs@^6.16.0 --save
   npm install jsonwebtoken@^9.0.2 --save
   npm install --save-dev @types/node@22.18.2
   ```

2. Add the missing validation file:

   ```ts
   import { Request, Response, NextFunction } from 'express';
   import { validationResult } from 'express-validator';

   export const validateRequest = (req: Request, res: Response, next: NextFunction) => {
     const errors = validationResult(req);
     if (!errors.isEmpty()) {
       return res.status(400).json({ errors: errors.array() });
     }
     return next();
   };
   ```

3. Correct source import contracts:

   - Use the named auth middleware export.
   - Use the default config export.
   - Use the proper `express-validator` 7 named exports (`body`, `param`, `validationResult`) and remove the stale type package.

4. Simplify the JWT helper to the compiler-safe overload that is accepted by the installed runtime and typings:

   ```ts
   import jwt, { JwtPayload } from 'jsonwebtoken';
   import CONFIG from '../config';

   const secret = CONFIG.JWT_SECRET || 'change_this_secret';

   export const signJwt = (payload: object): string => {
     return jwt.sign(payload, secret);
   };

   export const verifyJwt = (token: string): JwtPayload | null => {
     try {
       const verified = jwt.verify(token, secret);
       if (typeof verified === 'string') {
         return null;
       }
       return verified as JwtPayload;
     } catch (e) {
       return null;
     }
   };
   ```

## Verification

The final verification commands were run from the server workspace:

```bash
cd server
npm run build
npm audit --json
```

The fresh audit output shows:

```json
"vulnerabilities": {}
"total": 0
```

The server TypeScript build succeeded after the source import and helper corrections.

## Implementation Plan

### Phase 1: Dependency and Lockfile Reconciliation

- Pin package metadata in [server/package.json](server/package.json).
- Install the corrected dependency set and regenerate the lockfile.
- Remove orphaned type packages and transitive stale package pins.

### Phase 2: Runtime API Contract Correction

- Ensure `express` is on `^5.2.1` and `multer` on `^2.3.0`.
- Ensure `qs` is direct-safe at `^6.16.0`.
- Remove stale `@types/express-validator` declarations.

### Phase 3: Source Import Normalization

- Create or keep the `validateRequest` middleware implementation.
- Use the named import from the auth middleware module.
- Use the default export from the config module.
- Use `express-validator` 7’s actual named validation APIs (`body`, `param`, `validationResult`).

### Phase 4: TypeScript Safety

- Normalize all source route imports and type return annotation declarations.
- Validate that `jwt.verify` return values are narrowed correctly.
- Eliminate `any` regressions and unsafe dependency responses.

### Phase 5: Regression Gate

- Run `npm run build` inside the server workspace.
- Run `npm audit` and ensure `total: 0`.
- Run `npm install` after every manifest change.

## Manual User Guide

If the user wants to reproduce a clean setup from scratch:

```bash
cd server
npm uninstall @types/express-validator
npm install express@^5.2.1 multer@^2.3.0 qs@^6.16.0 --save
npm install jsonwebtoken@^9.0.2 --save
npm install --save-dev @types/node@22.18.2
npm install
npm run build
npm audit
```

If any route file still imports `authMiddleware` as a default import, use the named export:

```ts
import { authMiddleware } from '../middleware/authMiddleware';
```

If a route file imports `validateRequest`, make sure the file exists:

```ts
src/middleware/validateRequest.ts
```

If the config object is default-exported, import the config as default:

```ts
import CONFIG from '../config';
```

If JWT signing is needed, use the stable compiler-safe helper:

```ts
return jwt.sign(payload, secret);
```
