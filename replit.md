# Workspace

## Overview

pnpm workspace monorepo using TypeScript for backend/libs, plus a standalone Python FastAPI app (ClipForge).

## Stack

### TypeScript Monorepo
- **Monorepo tool**: pnpm workspaces
- **Node.js version**: 24
- **Package manager**: pnpm
- **TypeScript version**: 5.9
- **API framework**: Express 5
- **Database**: PostgreSQL + Drizzle ORM
- **Validation**: Zod (`zod/v4`), `drizzle-zod`
- **API codegen**: Orval (from OpenAPI spec)
- **Build**: esbuild (CJS bundle)

### ClipForge App (Python)
- **Location**: `artifacts/clipforge/`
- **Framework**: FastAPI + Uvicorn
- **Port**: 5000
- **Workflow**: "ClipForge"
- **Dependencies**: fastapi, uvicorn, yt-dlp, faster-whisper, aiofiles, python-multipart
- **System**: ffmpeg (installed via Nix)

## ClipForge Features
- YouTube URL download via yt-dlp
- Video file upload (mp4)
- AI transcription via faster-whisper (tiny model, CPU)
- Viral moment detection (emotion keywords, hooks, questions)
- ffmpeg-based clip cutting → 9:16 portrait conversion
- Word-by-word SRT captions burned into clips
- Auto-generated titles, hooks, descriptions
- Clean Tailwind CSS UI with progress tracking and video preview

## Key Commands

### TypeScript
- `pnpm run typecheck` — full typecheck across all packages
- `pnpm run build` — typecheck + build all packages
- `pnpm --filter @workspace/api-spec run codegen` — regenerate API hooks and Zod schemas
- `pnpm --filter @workspace/db run push` — push DB schema changes (dev only)

### Python / ClipForge
- Workflow: "ClipForge" — runs `python main.py` on port 5000
- `cd artifacts/clipforge && python main.py` — run locally

See the `pnpm-workspace` skill for workspace structure, TypeScript setup, and package details.
