# Implementation Plan – Phases 3 & 4

## Goal Description

Build the **Node.js/Express backend** (Phase 3) and the **React/Vite frontend** (Phase 4) for the DocForge AI application.

- The backend will expose the public REST API, handle authentication, project/file management, generation‑job orchestration, and communicate with the Python AI microservice.
- The frontend will provide a polished SaaS‑style UI for user registration, dashboard, project workspace, file upload, generation control, and document viewing/editing.

Both layers must follow clean‑layered architecture, use JWT authentication, enforce strict authorization, and provide a smooth, responsive experience.

---

## User Review Required

> [!IMPORTANT]
> The following design decisions require your confirmation before any code is generated:
>
> 1. **Authentication strategy** – Use cookie‑based JWT (httpOnly) *or* Bearer token in `Authorization` header?
> 2. **Job queue** – Simple in‑process async worker *or* Redis + BullMQ (recommended for scalability).
> 3. **File upload handling** – `multer` storing to local disk *or* a pluggable storage service abstraction now (with future S3 support).
>
> Please approve or suggest alternatives.

---

## Open Questions

> [!WARNING]
> - **Rate limiting**: Desired limits per IP / per user?
> - **Password policy**: Minimum length / complexity?
> - **Frontend UI framework**: Tailwind CSS only, or also incorporate a component library (e.g., Headless UI, Shadcn UI)?
> - **Document export**: PDF generation will be server‑side (Node) using `pdf-lib` or delegated to a separate microservice?

---

## Proposed Changes

### Backend (`server/`)

#### Directory Structure
```
server/
├─ src/
│   ├─ config/
│   │   └─ index.ts               # env loading, constants
│   ├─ models/
│   │   ├─ User.ts
│   │   ├─ Project.ts
│   │   ├─ UploadedFile.ts
│   │   ├─ GenerationJob.ts
│   │   ├─ Document.ts
│   │   └─ DocumentVersion.ts
│   ├─ repositories/
│   │   └─ <model>Repository.ts   # thin Mongoose wrappers
│   ├─ services/
│   │   ├─ authService.ts        # JWT issuance, password hashing
│   │   ├─ projectService.ts
│   │   ├─ fileService.ts
│   │   ├─ generationService.ts  # job creation, status tracking
│   │   ├─ documentService.ts
│   │   └─ aiClient.ts            # HTTP client for Python AI service
│   ├─ controllers/
│   │   ├─ authController.ts
│   │   ├─ projectController.ts
│   │   ├─ fileController.ts
│   │   ├─ generationController.ts
│   │   └─ documentController.ts
│   ├─ routes/
│   │   ├─ authRoutes.ts
│   │   ├─ projectRoutes.ts
│   │   ├─ fileRoutes.ts
│   │   ├─ generationRoutes.ts
│   │   └─ documentRoutes.ts
│   ├─ middleware/
│   │   ├─ errorHandler.ts
│   │   ├─ authMiddleware.ts
│   │   └─ rateLimiter.ts
│   ├─ validators/
│   │   └─ zodSchemas.ts        # request validation with Zod
│   ├─ utils/
│   │   ├─ storageService.ts     # abstraction for local / future S3 storage
│   │   └─ logger.ts
│   ├─ app.ts                     # Express app creation
│   └─ server.ts                  # http.listen
├─ .env.example
├─ package.json
└─ tsconfig.json
```

#### New Files (to be created)
- `server/src/config/index.ts`
- `server/src/models/*.ts` (User, Project, UploadedFile, GenerationJob, Document, DocumentVersion)
- `server/src/repositories/*Repository.ts`
- `server/src/services/authService.ts`
- `server/src/services/aiClient.ts`
- `server/src/services/generationService.ts`
- `server/src/controllers/*Controller.ts`
- `server/src/routes/*Routes.ts`
- `server/src/middleware/authMiddleware.ts`
- `server/src/middleware/errorHandler.ts`
- `server/src/middleware/rateLimiter.ts`
- `server/src/validators/zodSchemas.ts`
- `server/src/utils/storageService.ts`
- `server/src/utils/logger.ts`
- `server/src/app.ts`
- `server/src/server.ts`
- `server/.env.example`
- `server/package.json` (Express, Typescript, Mongoose, bcryptjs, jsonwebtoken, multer, zod, dotenv, helmet, cors, express‑rate‑limit, bullmq, ioredis (optional))

### Frontend (`client/`)

#### Directory Structure
```
client/
├─ src/
│   ├─ assets/                # static images, icons
│   ├─ components/
│   │   ├─ Layout/
│   │   │   ├─ Sidebar.tsx
│   │   │   └─ Header.tsx
│   │   ├─ Auth/
│   │   │   ├─ LoginForm.tsx
│   │   │   └─ RegisterForm.tsx
│   │   ├─ Dashboard/
│   │   │   └─ Dashboard.tsx
│   │   ├─ Project/
│   │   │   ├─ ProjectList.tsx
│   │   │   └─ ProjectDetail.tsx
│   │   ├─ Workspace/
│   │   │   ├─ FileUploader.tsx
│   │   │   ├─ GenerationPanel.tsx
│   │   │   └─ DocumentViewer.tsx
│   │   └─ UI/
│   │       ├─ Button.tsx
│   │       ├─ Modal.tsx
│   │       └─ Toast.tsx
│   ├─ hooks/
│   │   └─ useAuth.ts
│   ├─ pages/
│   │   ├─ Landing.tsx
│   │   ├─ Login.tsx
│   │   ├─ Register.tsx
│   │   ├─ Dashboard.tsx
│   │   └─ ProjectWorkspace.tsx
│   ├─ services/
│   │   └─ api.ts               # Axios instance with interceptor for JWT
│   ├─ context/
│   │   └─ AuthContext.tsx
│   ├─ routes/
│   │   └─ AppRouter.tsx
│   ├─ utils/
│   │   └─ formatDate.ts
│   ├─ App.tsx
│   └─ main.tsx
├─ public/
│   └─ index.html
├─ vite.config.ts
├─ tailwind.config.cjs
├─ postcss.config.cjs
└─ package.json
```

#### New Files (to be created)
- `client/src/components/Layout/Sidebar.tsx`
- `client/src/components/Layout/Header.tsx`
- `client/src/components/Auth/LoginForm.tsx`
- `client/src/components/Auth/RegisterForm.tsx`
- `client/src/components/Dashboard/Dashboard.tsx`
- `client/src/components/Project/ProjectList.tsx`
- `client/src/components/Project/ProjectDetail.tsx`
- `client/src/components/Workspace/FileUploader.tsx`
- `client/src/components/Workspace/GenerationPanel.tsx`
- `client/src/components/Workspace/DocumentViewer.tsx`
- `client/src/components/UI/Button.tsx`
- `client/src/components/UI/Modal.tsx`
- `client/src/components/UI/Toast.tsx`
- `client/src/hooks/useAuth.ts`
- `client/src/pages/Landing.tsx`
- `client/src/pages/Login.tsx`
- `client/src/pages/Register.tsx`
- `client/src/pages/Dashboard.tsx`
- `client/src/pages/ProjectWorkspace.tsx`
- `client/src/services/api.ts` (Axios with baseURL from `VITE_API_URL`, auth interceptor)
- `client/src/context/AuthContext.tsx`
- `client/src/routes/AppRouter.tsx`
- `client/src/utils/formatDate.ts`
- `client/vite.config.ts`, `tailwind.config.cjs`, `postcss.config.cjs`
- `client/.env.example` (VITE_API_URL, VITE_CLIENT_URL)
- `client/package.json` (react, react‑router‑dom, axios, tailwindcss, zustand or recoil optional, classnames, react‑markdown, remark‑gfm, etc.)

### Shared Concerns
- **Error handling**: Backend returns `{ success: false, message, error:{code} }`. Frontend displays toast notifications.
- **Loading states**: UI skeletons while awaiting API calls (e.g., generation status polling).
- **Polling**: Frontend will poll `/api/generations/:jobId` every 3‑5 seconds until status is `completed` or `failed`.
- **Security**: All API calls include `Authorization: Bearer <jwt>` header (or httpOnly cookie if chosen). CSRF protection via same‑site cookie if using cookies.
- **Testing**: Backend – Jest + Supertest for each route; Frontend – React Testing Library + Jest for component rendering and API mocking.

---

## Verification Plan

### Automated Tests
- **Backend** (`server`)
  - Unit tests for services (auth, generation, storage) using Jest.
  - Integration tests for routes using Supertest, covering auth flow, project CRUD, file upload validation, generation job lifecycle, and error cases.
  - Mock the AI client to return deterministic payloads.
- **Frontend** (`client`)
  - Component tests for forms, protected routes, dashboard statistics, file uploader, generation panel, document viewer.
  - End‑to‑end style tests using Playwright or Cypress to simulate a full user flow (register → login → create project → upload file → start generation → poll → view document).

### Manual Verification
- Spin up Docker Compose (client, server, ai-service, mongodb).
- Access the UI at `http://localhost:5173` and perform the full flow:
  1. Register a new user.
  2. Login → Dashboard shows empty state.
  3. Create a project.
  4. Upload a small CSV and a Python file.
  5. Start **Full Documentation** generation.
  6. Observe progress spinner/polling.
  7. When completed, verify the document viewer renders markdown correctly, can be edited, and download buttons work.
- Confirm that JWT is stored securely (httpOnly cookie or localStorage per chosen strategy) and that protected APIs reject unauthenticated requests.

---

**Next steps**:
1. Approve the authentication strategy, job‑queue choice, and storage abstraction.
2. Once approved, I will generate the concrete file scaffolding for Phase 3 and Phase 4.

*Please review and confirm or provide adjustments.*
