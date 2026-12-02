# ProfitLens – Retail Profit & Loss Analytics: Project Rules

> **Important:** Read and follow these mandatory rules before every development phase.

---

## Verified Folder Structure

```text
ProfitLens/
├── backend/
│   └── data/
│       └── Sample - Superstore.csv
├── docs/
│   └── project-rules.md
└── frontend/
```

---

## Mandatory Core Rules

1. **Frontend Isolation**: Store all frontend-related code, React components, pages, styles (CSS), JavaScript, assets, API client files, and frontend dependencies exclusively inside `frontend/`. Never place frontend code inside `backend/`.
2. **Backend Isolation**: Store all backend-related code, Python modules, FastAPI routes, APIs, business/analytics logic, database connections, backend dependencies, and backend tests exclusively inside `backend/`. Never place backend code inside `frontend/`.
3. **Datasets Location**: Store all datasets inside `backend/data/`.
4. **Documentation Location**: Store all project planning, requirements, architecture, API design, database design, testing plans, and development roadmaps inside `docs/`.
5. **No Duplicate Folders**: Maintain the existing folder structure. Do not create duplicate `frontend/`, `backend/`, or `ProfitLens/` folders.
6. **Unified Root Dev Runner**: Maintain shared project configuration at the root. During development, configure `concurrently` at the root so both the frontend and backend servers can be started from a single terminal using `npm run dev`.
7. **Windows Compatibility**: Ensure all scripts, commands, file paths, and tooling configurations are fully compatible with Windows.
8. **Preserve Original Dataset**: Never modify the original dataset (`backend/data/Sample - Superstore.csv`).
9. **Step-by-Step Development Process**: Follow a professional, step-by-step software development process:
   - Do not start coding or installing dependencies without explicit user approval.
   - Explain important technical decisions before implementation.
   - Maintain clean, modular, and maintainable code.
10. **Pre-Phase Rule Check**: Read and follow `docs/project-rules.md` before starting every development phase.
