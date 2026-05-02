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
- **Port**: 5000 (proxied at `/proc`)
- **Workflow**: "ClipForge: Python API" + "ClipForge: web"
- **Dependencies**: fastapi, uvicorn, yt-dlp, faster-whisper, aiofiles, python-multipart, gtts, requests, apscheduler

## ClipForge Features — 5 Modes

### 1. Clip Shorts (Tab 1)
- YouTube URL download via yt-dlp
- Video file upload (mp4)
- AI transcription via faster-whisper (tiny model, CPU)
- Viral moment detection (emotion keywords, hooks, questions, 5-signal scorer)
- ffmpeg-based clip cutting → 9:16 portrait conversion
- Karaoke-style ASS captions burned into clips

### 2. AI Documentary (Tab 2)
- Wikipedia script generation (8 scenes, tone/style variants)
- Per-scene voiceover via edge-tts
- Pexels/Pixabay/Pollinations.ai image fetching
- Ken Burns zoompan + vignette + scene title overlays
- Rolling 5-word caption groups burned via FFmpeg drawtext
- Final portrait MP4 + ZIP download

### 3. Auto Mode (Tab 3)
- Monitor source YouTube channels for new videos
- Auto-clip + upload to user's YouTube channel via YouTube Data API v3
- OAuth2 web flow (GOOGLE_CLIENT_ID + GOOGLE_CLIENT_SECRET)
- APScheduler cron-based scheduling
- SQLite DB: `python-backend/clipforge_auto.db`
- 1-hour max video duration filter; per-video try/except; 90-min thread timeout

### 4. Reddit Story Mode (Tab 4) — `python-backend/reddit_mode/`
- Input: Reddit URL (browser-like headers, 4 endpoint fallbacks) OR manual text paste
- Gemini AI rewrites post as 90-130 word punchy narrator script
- gTTS voice generation
- Pexels API portrait background footage (8 styles: minecraft, subway, cooking, satisfying, nature, space, city, sand)
- FFmpeg: loop BG + karaoke caption cards (4-word chunks, timed with `enable='between(t,...)'`) + mix audio
- Static mount: `/reddit-media` → `/tmp/clipforge_reddit/`
- Output: 720×1280 9:16 MP4, typically 40-60s

### 5. Horror Mode (Tab 5) — `python-backend/horror_mode/`
- Input: topic string (e.g. "The Rake", "Slender Man")
- Gemini 2.5 Flash: 6-scene horror script
- Pollinations.ai Flux images (720×1280, sequential to avoid rate limits, 5 retries with backoff)
- gTTS + FFmpeg possessed voice chain (asetrate + aresample + atempo + aecho + tremolo + lowpass)
- FFmpeg: zoompan ken burns (d=total_frames fix) + horror grade + vignette + 2-line stacked drawtext captions
- Static mount: `/horror-media` → `/tmp/clipforge_horror/`
- Output: <60s 720×1280 portrait MP4

## Python Backend Files
- `python-backend/main.py` — FastAPI app, all routes, static mounts, scheduler startup
- `python-backend/processor.py` — Shorts pipeline
- `python-backend/documentary.py` — Documentary pipeline
- `python-backend/auto_db.py` — SQLite persistence layer
- `python-backend/auto_uploader.py` — YouTube OAuth2 + upload
- `python-backend/auto_monitor.py` — Channel monitor + clip + upload runner
- `python-backend/auto_scheduler.py` — APScheduler wrapper
- `python-backend/horror_mode/horror_pipeline.py` — Horror Mode full pipeline
- `python-backend/reddit_mode/reddit_pipeline.py` — Reddit Story Mode full pipeline

## AI Integrations
- `AI_INTEGRATIONS_GEMINI_BASE_URL` + `AI_INTEGRATIONS_GEMINI_API_KEY` — Replit proxy
- Endpoint: `{base_url}/models/gemini-2.5-flash:generateContent` (NO `/v1beta/` prefix)
- Used by: Horror Mode (script), Reddit Mode (narrator script)

## External APIs
- `PEXELS_API_KEY` — background footage for Reddit Mode + Documentary visuals
- `PIXABAY_API_KEY` — Documentary visuals fallback
- `GOOGLE_CLIENT_ID` + `GOOGLE_CLIENT_SECRET` — YouTube OAuth for Auto Mode

## Key Notes
- Reddit API: uses browser User-Agent + 4 endpoint fallbacks due to Reddit API restrictions
- Pollinations.ai: sequential requests (3s gap) to avoid rate limiting; 5 retries with seed variation
- Horror captions: two separate drawtext filters stacked (not multiline \n — it renders as literal n)
- zoompan: always set d=total_frames not d=1 (d=1 causes black frames)

## Key Commands

### Python / ClipForge
- Restart Python API: workflow "artifacts/clipforge: Python API"
- Restart web: workflow "artifacts/clipforge: web"
- Test horror: `curl -X POST http://localhost:80/proc/api/horror/generate -F "topic=The Rake"`
- Test reddit: `curl -X POST http://localhost:80/proc/api/reddit/generate -F 'manual_text=...' -F "bg_style=minecraft"`

See the `pnpm-workspace` skill for workspace structure, TypeScript setup, and package details.
