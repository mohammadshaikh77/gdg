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

### Clip Shorts (Tab 1)
- YouTube URL download via yt-dlp (android_vr client bypasses restrictions)
- Video file upload (mp4)
- AI transcription via faster-whisper (tiny model, CPU)
- Viral moment detection (emotion keywords, hooks, questions, 5-signal scorer)
- ffmpeg-based clip cutting → 9:16 portrait conversion
- Karaoke-style ASS captions burned into clips
- Auto-generated titles, hooks, descriptions

### AI Documentary (Tab 2)
- Wikipedia script generation (8 scenes, tone/style variants)
- Per-scene voiceover via edge-tts
- Pexels/Pixabay/Pollinations.ai image fetching (scene-unique queries)
- Ken Burns zoompan + vignette + scene title overlays
- Rolling 5-word caption groups burned via FFmpeg drawtext
- Title card + outro card with silent audio (fixes concat)
- Audio normalized to stereo before concat (fixes 27-channel edge-tts bug)
- Final portrait MP4 + ZIP download

### Auto Mode (Tab 3) — Automation Pipeline
- Monitor source YouTube channels for new videos (yt-dlp flat extraction)
- Download + auto-clip videos through the existing Shorts pipeline
- Upload resulting Shorts to user's YouTube channel via YouTube Data API v3
- OAuth2 web flow (Google Cloud → GOOGLE_CLIENT_ID + GOOGLE_CLIENT_SECRET secrets)
- APScheduler cron-based scheduling (configurable hour/minute/days)
- SQLite DB tracking (processed videos, tokens, config) at `python-backend/clipforge_auto.db`
- Live log streaming in UI, upload history tab
- Test mode (clip without uploading) for safe testing

### Python Backend Files
- `python-backend/main.py` — FastAPI app, all routes, scheduler startup
- `python-backend/processor.py` — Shorts pipeline
- `python-backend/documentary.py` — Documentary pipeline
- `python-backend/auto_db.py` — SQLite persistence layer
- `python-backend/auto_uploader.py` — YouTube OAuth2 + upload
- `python-backend/auto_monitor.py` — Channel monitor + clip + upload runner
- `python-backend/auto_scheduler.py` — APScheduler wrapper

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
