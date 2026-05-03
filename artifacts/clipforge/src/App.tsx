import { useState, useEffect, useRef } from "react";
import AutoMode from "./AutoMode";
import HorrorMode from "./HorrorMode";
import RedditMode from "./RedditMode";
import CustomMode from "./CustomMode";
import DocCustomMode from "./DocCustomMode";
import FootageFinder from "./FootageFinder";
import VideoEditor from "./VideoEditor";

const API = "/proc";

// ── Types ──────────────────────────────────────────────────────────────────

type JobStatus = {
  id: string;
  status: string;
  progress: number;
  message: string;
  clips: Clip[];
  error: string | null;
};

type Clip = {
  id: string;
  title: string;
  hook: string;
  description: string;
  score_pct: number;
  score_reason: string;
  start: number;
  end: number;
  duration: number;
  filename: string;
  thumbnail: string | null;
};

type DocScene = {
  scene_number: number;
  title: string;
  narration: string;
  visual_description: string;
  sound_effect: string;
  duration_seconds: number;
  image_file: string | null;
  sfx_file: string | null;
};

type DocJob = {
  id: string;
  status: string;
  progress: number;
  message: string;
  scenes: DocScene[];
  voiceover_file: string | null;
  video_file: string | null;
  zip_file: string | null;
  metadata: { title: string; description: string; hashtags: string };
  error: string | null;
};

const CLIP_STEPS = ["downloading", "transcribing", "detecting", "clipping", "done"];
const DOC_STEPS = ["scripting", "visuals", "voiceover", "sfx", "video", "zipping", "done"];

// ── Shared helpers ─────────────────────────────────────────────────────────

const grad = "linear-gradient(135deg, #a855f7, #ec4899)";
const card: React.CSSProperties = {
  background: "rgba(255,255,255,0.05)",
  border: "1px solid rgba(255,255,255,0.1)",
  borderRadius: 20,
  padding: 32,
};

// ── Root App ───────────────────────────────────────────────────────────────

export default function App() {
  const [mainTab, setMainTab] = useState<"shorts" | "documentary" | "auto" | "horror" | "reddit" | "custom" | "docstudio" | "footage">("shorts");

  // Handle OAuth redirect back from Google — switch to Auto tab so AutoMode can pick up params
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    if (params.get("auth_ok") || params.get("auth_error")) {
      setMainTab("auto");
    }
  }, []);

  return (
    <div style={{ minHeight: "100vh", color: "#f9fafb", background: "radial-gradient(ellipse at top, #1a0533 0%, #0a0a0f 60%)" }}>
      <Header mainTab={mainTab} setMainTab={setMainTab} />
      <main style={{ maxWidth: 900, margin: "0 auto", padding: "3rem 1.5rem" }}>
        {mainTab === "shorts" ? <ShortsTab /> : mainTab === "documentary" ? <DocumentaryTab /> : mainTab === "auto" ? <AutoMode /> : mainTab === "reddit" ? <RedditMode /> : mainTab === "horror" ? <HorrorMode /> : mainTab === "custom" ? <CustomMode /> : mainTab === "docstudio" ? <DocCustomMode /> : <FootageFinder />}
      </main>
      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&display=swap');
        * { font-family: 'Inter', sans-serif; box-sizing: border-box; }
        @keyframes pulse { 0%,100%{opacity:1} 50%{opacity:0.4} }
        @keyframes spin { to{transform:rotate(360deg)} }
        input::placeholder,textarea::placeholder { color: #4b5563; }
        input[type="file"] { cursor: pointer; }
        select option { background: #1a0533; color: #f9fafb; }
      `}</style>
    </div>
  );
}

// ── Header ─────────────────────────────────────────────────────────────────

function Header({ mainTab, setMainTab }: { mainTab: string; setMainTab: (t: "shorts" | "documentary" | "auto" | "horror" | "reddit" | "custom" | "docstudio" | "footage") => void }) {
  return (
    <header style={{ borderBottom: "1px solid rgba(255,255,255,0.05)", padding: "1rem 1.5rem" }}>
      <div style={{ maxWidth: 900, margin: "0 auto", display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 12 }}>
        {/* Logo */}
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <div style={{ width: 32, height: 32, borderRadius: 8, background: grad, display: "flex", alignItems: "center", justifyContent: "center" }}>
            <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" fill="none" viewBox="0 0 24 24" stroke="white" strokeWidth="2.5">
              <path strokeLinecap="round" strokeLinejoin="round" d="M15 10l4.553-2.069A1 1 0 0121 8.869v6.262a1 1 0 01-1.447.894L15 14M3 8a2 2 0 012-2h8a2 2 0 012 2v8a2 2 0 01-2 2H5a2 2 0 01-2-2V8z" />
            </svg>
          </div>
          <span style={{ fontWeight: 800, fontSize: 18 }}>
            Clip<span style={{ background: grad, WebkitBackgroundClip: "text", WebkitTextFillColor: "transparent" }}>Forge</span>
          </span>
        </div>

        {/* Main tab switcher */}
        <div style={{ display: "flex", gap: 6, background: "rgba(255,255,255,0.05)", borderRadius: 12, padding: 4 }}>
          {([
            ["shorts",      "✂️ Clip Shorts"],
            ["documentary", "🎬 AI Documentary"],
            ["auto",        "⚡ Auto Mode"],
            ["reddit",      "🔥 Reddit Mode"],
            ["horror",      "💀 Horror Mode"],
            ["custom",      "🖼️ Custom Mode"],
            ["docstudio",   "🎬 Doc Studio"],
            ["footage",     "🔍 Footage Finder"],
          ] as const).map(([key, label]) => (
            <button key={key} onClick={() => setMainTab(key)} style={{
              padding: "7px 16px", borderRadius: 9, border: "none", cursor: "pointer",
              background: mainTab === key
                ? key === "auto"
                  ? "linear-gradient(135deg, #f59e0b, #ef4444)"
                  : key === "horror"
                    ? "linear-gradient(135deg, #7f0000, #1a0000)"
                    : key === "reddit"
                      ? "linear-gradient(135deg, #FF4500, #FF6534)"
                      : key === "custom"
                        ? "linear-gradient(135deg, #0ea5e9, #6366f1)"
                        : key === "docstudio"
                          ? "linear-gradient(135deg, #06b6d4, #0ea5e9)"
                          : key === "footage"
                            ? "linear-gradient(135deg, #f59e0b, #f97316)"
                            : grad
                : "transparent",
              color: mainTab === key ? "#fff" : "#6b7280",
              fontWeight: 600, fontSize: 13, transition: "all 0.2s",
              position: "relative",
              boxShadow: mainTab === key && key === "horror"    ? "0 0 12px rgba(180,0,0,0.5)"
                       : mainTab === key && key === "reddit"    ? "0 0 12px rgba(255,69,0,0.4)"
                       : mainTab === key && key === "custom"    ? "0 0 12px rgba(99,102,241,0.4)"
                       : mainTab === key && key === "docstudio" ? "0 0 12px rgba(6,182,212,0.4)"
                       : mainTab === key && key === "footage"   ? "0 0 12px rgba(245,158,11,0.4)"
                       : "none",
            }}>
              {label}
              {key === "auto" && mainTab !== "auto" && (
                <span style={{ position: "absolute", top: -4, right: -4, width: 8, height: 8, borderRadius: "50%", background: "#f59e0b" }} />
              )}
              {key === "custom" && mainTab !== "custom" && (
                <span style={{ position: "absolute", top: -4, right: -4, fontSize: 8, background: "linear-gradient(135deg,#0ea5e9,#6366f1)", color: "#fff", padding: "1px 4px", borderRadius: 4, fontWeight: 700 }}>NEW</span>
              )}
              {key === "docstudio" && mainTab !== "docstudio" && (
                <span style={{ position: "absolute", top: -4, right: -4, fontSize: 8, background: "linear-gradient(135deg,#06b6d4,#0ea5e9)", color: "#fff", padding: "1px 4px", borderRadius: 4, fontWeight: 700 }}>NEW</span>
              )}
              {key === "footage" && mainTab !== "footage" && (
                <span style={{ position: "absolute", top: -4, right: -4, fontSize: 8, background: "linear-gradient(135deg,#f59e0b,#f97316)", color: "#fff", padding: "1px 4px", borderRadius: 4, fontWeight: 700 }}>NEW</span>
              )}
            </button>
          ))}
        </div>
      </div>
    </header>
  );
}

// ══════════════════════════════════════════════════════════════════════════════
// SHORTS TAB
// ══════════════════════════════════════════════════════════════════════════════

function ShortsTab() {
  const [tab, setTab] = useState<"url" | "file">("url");
  const [youtubeUrl, setYoutubeUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [job, setJob] = useState<JobStatus | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [hasCookies, setHasCookies] = useState(false);
  const [showCookiePanel, setShowCookiePanel] = useState(false);
  const [cookieMsg, setCookieMsg] = useState<string | null>(null);
  const [cookieUploading, setCookieUploading] = useState(false);
  const [showEditor, setShowEditor] = useState(false);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    checkCookies();
    return () => { if (pollRef.current) clearInterval(pollRef.current); };
  }, []);

  const checkCookies = async () => {
    try {
      const r = await fetch(`${API}/api/cookies-status`);
      const d = await r.json();
      setHasCookies(d.has_cookies);
    } catch { /* ignore */ }
  };

  const startPolling = (id: string) => {
    if (pollRef.current) clearInterval(pollRef.current);
    pollRef.current = setInterval(async () => {
      try {
        const r = await fetch(`${API}/api/status/${id}`);
        const data: JobStatus = await r.json();
        setJob(data);
        if (data.status === "done" || data.status === "error") {
          clearInterval(pollRef.current!);
          setLoading(false);
          if (data.status === "error") {
            const msg = data.error || "Unknown error.";
            setError(msg.includes("Sign in") || msg.includes("bot")
              ? "YouTube blocked this download — upload your YouTube cookies to fix it."
              : msg);
          }
        }
      } catch { /* ignore */ }
    }, 1500);
  };

  const handleSubmit = async () => {
    setError(null);
    if (tab === "url" && !youtubeUrl.trim()) { setError("Please enter a YouTube URL."); return; }
    if (tab === "file" && !file) { setError("Please select a video file."); return; }
    setLoading(true); setJob(null); setJobId(null);
    const fd = new FormData();
    if (tab === "url") fd.append("youtube_url", youtubeUrl.trim());
    else if (file) fd.append("file", file);
    try {
      const r = await fetch(`${API}/api/process`, { method: "POST", body: fd });
      const d = await r.json();
      if (d.error) { setError(d.error); setLoading(false); return; }
      setJobId(d.job_id);
      setJob({ id: d.job_id, status: "pending", progress: 0, message: "Starting...", clips: [], error: null });
      startPolling(d.job_id);
    } catch (e: any) { setError("Failed to connect: " + e.message); setLoading(false); }
  };

  const handleCookieUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0]; if (!f) return;
    setCookieUploading(true); setCookieMsg(null);
    const fd = new FormData(); fd.append("file", f);
    try {
      const r = await fetch(`${API}/api/upload-cookies`, { method: "POST", body: fd });
      const d = await r.json();
      if (d.ok) { setCookieMsg("✓ Cookies saved!"); setHasCookies(true); }
      else setCookieMsg("✗ " + (d.error || "Upload failed."));
    } catch { setCookieMsg("✗ Server error."); }
    setCookieUploading(false); e.target.value = "";
  };

  const handleDeleteCookies = async () => {
    await fetch(`${API}/api/upload-cookies`, { method: "DELETE" });
    setHasCookies(false); setCookieMsg("Cookies removed.");
  };

  const reset = () => {
    if (pollRef.current) clearInterval(pollRef.current);
    setJobId(null); setJob(null); setError(null); setLoading(false);
    setYoutubeUrl(""); setFile(null);
  };

  const isProcessing = loading && job && job.status !== "done" && job.status !== "error";
  const isDone = job?.status === "done" && job.clips.length > 0;

  return (
    <>
      {/* Hero */}
      <div style={{ textAlign: "center", marginBottom: 48 }}>
        <h1 style={{ fontSize: "clamp(2rem,5vw,3.5rem)", fontWeight: 900, lineHeight: 1.1, marginBottom: 16 }}>
          Turn Long Videos Into<br />
          <span style={{ background: grad, WebkitBackgroundClip: "text", WebkitTextFillColor: "transparent" }}>
            Viral YouTube Shorts
          </span>
        </h1>
        <p style={{ color: "#9ca3af", fontSize: 18, maxWidth: 500, margin: "0 auto" }}>
          AI detects the best moments, cuts clips, converts to portrait format, and adds karaoke captions — automatically.
        </p>
      </div>

      {/* Cookie button inline */}
      {!isDone && (
        <div style={{ display: "flex", justifyContent: "flex-end", marginBottom: 12 }}>
          <button onClick={() => { setShowCookiePanel(p => !p); setCookieMsg(null); }}
            style={{ display: "flex", alignItems: "center", gap: 6, padding: "6px 12px", borderRadius: 999, border: "none", cursor: "pointer", background: hasCookies ? "rgba(34,197,94,0.15)" : "rgba(251,191,36,0.12)", color: hasCookies ? "#4ade80" : "#fbbf24", fontSize: 12, fontWeight: 600 }}>
            {hasCookies ? "🔓 Cookies Active" : "🔒 Add Cookies"}
          </button>
        </div>
      )}

      {/* Cookie panel */}
      {showCookiePanel && (
        <div style={{ ...card, marginBottom: 24, padding: "20px 24px" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 14 }}>
            <div>
              <p style={{ fontWeight: 700, fontSize: 14, color: "#e5e7eb", marginBottom: 4 }}>YouTube Cookies Setup</p>
              <p style={{ fontSize: 12, color: "#9ca3af", maxWidth: 520, lineHeight: 1.6 }}>Fix YouTube download blocks in 30 seconds:</p>
            </div>
            {hasCookies && (
              <button onClick={handleDeleteCookies} style={{ fontSize: 11, color: "#f87171", background: "none", border: "none", cursor: "pointer", textDecoration: "underline" }}>Remove</button>
            )}
          </div>
          <ol style={{ fontSize: 12, color: "#d1d5db", lineHeight: 2, marginBottom: 16, paddingLeft: 18 }}>
            <li>Install <strong style={{ color: "#a855f7" }}>Get cookies.txt LOCALLY</strong> in Chrome/Firefox</li>
            <li>Open <strong style={{ color: "#a855f7" }}>youtube.com</strong> while signed in</li>
            <li>Click extension → Export cookies for this tab → save as <code style={{ background: "rgba(255,255,255,0.07)", padding: "1px 5px", borderRadius: 4 }}>cookies.txt</code></li>
            <li>Upload below</li>
          </ol>
          <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
            <label style={{ padding: "9px 18px", borderRadius: 10, cursor: cookieUploading ? "not-allowed" : "pointer", background: grad, color: "#fff", fontWeight: 600, fontSize: 13, opacity: cookieUploading ? 0.5 : 1 }}>
              {cookieUploading ? "Uploading..." : hasCookies ? "Replace cookies.txt" : "Upload cookies.txt"}
              <input type="file" accept=".txt,text/plain" onChange={handleCookieUpload} disabled={cookieUploading} style={{ display: "none" }} />
            </label>
            {cookieMsg && <span style={{ fontSize: 12, color: cookieMsg.startsWith("✓") ? "#4ade80" : "#f87171" }}>{cookieMsg}</span>}
          </div>
        </div>
      )}

      {/* Input Card */}
      {!isDone && (
        <div style={{ ...card, marginBottom: 32, boxShadow: "0 0 30px rgba(168,85,247,0.15)" }}>
          <div style={{ display: "flex", gap: 8, marginBottom: 24 }}>
            {(["url", "file"] as const).map(t => (
              <button key={t} onClick={() => setTab(t)} style={{
                flex: 1, padding: "10px 16px", borderRadius: 10,
                border: `1px solid ${tab === t ? "#a855f7" : "transparent"}`,
                background: tab === t ? "rgba(168,85,247,0.2)" : "transparent",
                color: tab === t ? "#d8b4fe" : "#6b7280", fontWeight: 600, fontSize: 14, cursor: "pointer",
              }}>
                {t === "url" ? "YouTube URL" : "Upload Video"}
              </button>
            ))}
          </div>
          {tab === "url" ? (
            <div>
              <label style={{ display: "block", fontSize: 13, color: "#9ca3af", marginBottom: 8 }}>Paste a YouTube URL</label>
              <input type="url" value={youtubeUrl} onChange={e => setYoutubeUrl(e.target.value)}
                placeholder="https://www.youtube.com/watch?v=..." disabled={!!isProcessing}
                style={{ width: "100%", background: "rgba(0,0,0,0.3)", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 12, padding: "14px 16px", color: "#fff", fontSize: 14, outline: "none", boxSizing: "border-box" }} />
            </div>
          ) : (
            <div>
              <label style={{ display: "block", fontSize: 13, color: "#9ca3af", marginBottom: 8 }}>Upload an MP4 file</label>
              <input type="file" accept="video/mp4,video/*" disabled={!!isProcessing} onChange={e => setFile(e.target.files?.[0] || null)} style={{ width: "100%", color: "#d1d5db", fontSize: 14 }} />
              {file && <p style={{ fontSize: 12, color: "#a855f7", marginTop: 6 }}>Selected: {file.name} ({(file.size / 1024 / 1024).toFixed(1)} MB)</p>}
            </div>
          )}
          <button onClick={handleSubmit} disabled={!!isProcessing || loading} style={{
            width: "100%", marginTop: 20, padding: "16px", borderRadius: 14,
            background: isProcessing ? "rgba(168,85,247,0.4)" : grad,
            color: "#fff", fontWeight: 700, fontSize: 16, border: "none",
            cursor: isProcessing ? "not-allowed" : "pointer", letterSpacing: "0.02em",
          }}>
            {isProcessing ? "Processing..." : "Generate Viral Shorts"}
          </button>
          <p style={{ textAlign: "center", fontSize: 12, color: "#4b5563", marginTop: 12 }}>
            Whisper AI · ffmpeg · yt-dlp · No external APIs needed
          </p>
        </div>
      )}

      {/* Error */}
      {error && (
        <div style={{ background: "rgba(239,68,68,0.1)", border: "1px solid rgba(239,68,68,0.3)", borderRadius: 16, padding: 20, marginBottom: 24 }}>
          <p style={{ fontWeight: 600, color: "#fca5a5", marginBottom: 4 }}>Processing Failed</p>
          <p style={{ fontSize: 14, color: "#f87171" }}>{error}</p>
          <button onClick={reset} style={{ marginTop: 8, fontSize: 13, color: "#a855f7", background: "none", border: "none", cursor: "pointer", textDecoration: "underline" }}>Try Again</button>
        </div>
      )}

      {/* Progress */}
      {isProcessing && job && (
        <div style={{ ...card, marginBottom: 32 }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 20 }}>
            <h2 style={{ fontWeight: 700, fontSize: 18 }}>Processing Video</h2>
            <span style={{ fontSize: 13, color: "#c084fc", fontWeight: 500 }}>{job.status}</span>
          </div>
          <ProgressBar pct={job.progress} />
          <StepList steps={[
            { key: "downloading", label: "Download / Load Video", num: 1 },
            { key: "transcribing", label: "Transcribe with Whisper AI", num: 2 },
            { key: "detecting", label: "Detect Viral Moments", num: 3 },
            { key: "clipping", label: "Cut, Reframe & Add Captions", num: 4 },
          ]} currentStatus={job.status} order={CLIP_STEPS} />
          <p style={{ marginTop: 16, fontSize: 13, color: "#9ca3af", fontStyle: "italic" }}>{job.message}</p>
        </div>
      )}

      {/* Results */}
      {isDone && job && (
        <div>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 24 }}>
            <h2 style={{ fontSize: 24, fontWeight: 700 }}>Generated Shorts</h2>
            <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
              <button
                onClick={() => setShowEditor(true)}
                style={{ padding: "8px 18px", borderRadius: 10, border: "1px solid rgba(168,85,247,0.4)", background: "rgba(168,85,247,0.1)", color: "#d8b4fe", fontWeight: 600, fontSize: 13, cursor: "pointer" }}
              >
                ✂️ Edit &amp; Compile
              </button>
              <button onClick={reset} style={{ fontSize: 13, color: "#a855f7", background: "none", border: "none", cursor: "pointer" }}>+ Process Another</button>
            </div>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill,minmax(280px,1fr))", gap: 24 }}>
            {job.clips.map((clip, i) => <ClipCard key={clip.id} clip={clip} jobId={jobId!} index={i} />)}
          </div>
        </div>
      )}

      {showEditor && jobId && (
        <VideoEditor mode="shorts" jobId={jobId} onClose={() => setShowEditor(false)} />
      )}
    </>
  );
}

// ══════════════════════════════════════════════════════════════════════════════
// DOCUMENTARY TAB
// ══════════════════════════════════════════════════════════════════════════════

const DOC_STEP_LABELS = [
  { key: "scripting",  label: "Generate 8-scene script from Wikipedia",     num: 1 },
  { key: "visuals",    label: "Fetch footage via Pexels & Pixabay",         num: 2 },
  { key: "voiceover",  label: "Generate per-scene AI voiceover",            num: 3 },
  { key: "sfx",        label: "Download matching sound effects",            num: 4 },
  { key: "video",      label: "Assemble documentary video (FFmpeg)",        num: 5 },
  { key: "zipping",    label: "Package final ZIP",                          num: 6 },
];

function DocumentaryTab() {
  const [topic, setTopic] = useState("");
  const [tone, setTone] = useState("Dark and Cinematic");
  const [style, setStyle] = useState("Documentary");
  const [jobId, setJobId] = useState<string | null>(null);
  const [job, setJob] = useState<DocJob | null>(null);
  const [showEditor, setShowEditor] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [regenLoading, setRegenLoading] = useState(false);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => () => { if (pollRef.current) clearInterval(pollRef.current); }, []);

  const startPolling = (id: string) => {
    if (pollRef.current) clearInterval(pollRef.current);
    pollRef.current = setInterval(async () => {
      try {
        const r = await fetch(`${API}/api/documentary/status/${id}`);
        const d: DocJob = await r.json();
        setJob(d);
        if (d.status === "done" || d.status === "error") {
          clearInterval(pollRef.current!);
          setLoading(false);
          if (d.status === "error") setError(d.error || "Generation failed.");
        }
      } catch { /* ignore */ }
    }, 2000);
  };

  const handleGenerate = async () => {
    if (!topic.trim()) { setError("Please enter a topic."); return; }
    setError(null); setLoading(true); setJob(null); setJobId(null);
    const fd = new FormData();
    fd.append("topic", topic.trim());
    fd.append("tone", tone);
    fd.append("style", style);
    try {
      const r = await fetch(`${API}/api/documentary/generate`, { method: "POST", body: fd });
      const d = await r.json();
      if (d.error) { setError(d.error); setLoading(false); return; }
      setJobId(d.job_id);
      setJob({ id: d.job_id, status: "scripting", progress: 0, message: "Starting…", scenes: [], voiceover_file: null, video_file: null, zip_file: null, metadata: { title: "", description: "", hashtags: "" }, error: null });
      startPolling(d.job_id);
    } catch (e: any) { setError("Failed to connect: " + e.message); setLoading(false); }
  };

  const handleRegen = async () => {
    if (!jobId || !topic) return;
    setRegenLoading(true);
    try {
      const params = new URLSearchParams({ topic, tone, style });
      const r = await fetch(`${API}/api/documentary/regenerate-script/${jobId}?${params}`);
      const d = await r.json();
      if (d.scenes && job) setJob({ ...job, scenes: d.scenes });
    } catch { /* ignore */ }
    setRegenLoading(false);
  };

  const reset = () => {
    if (pollRef.current) clearInterval(pollRef.current);
    setJobId(null); setJob(null); setError(null); setLoading(false);
  };

  const isDone = job?.status === "done";
  const isProcessing = loading && job && !isDone && job.status !== "error";

  return (
    <>
      {/* Hero */}
      <div style={{ textAlign: "center", marginBottom: 48 }}>
        <h1 style={{ fontSize: "clamp(1.8rem,5vw,3rem)", fontWeight: 900, lineHeight: 1.1, marginBottom: 16 }}>
          AI Documentary<br />
          <span style={{ background: grad, WebkitBackgroundClip: "text", WebkitTextFillColor: "transparent" }}>
            Generator
          </span>
        </h1>
        <p style={{ color: "#9ca3af", fontSize: 16, maxWidth: 520, margin: "0 auto" }}>
          Type a topic → get a full narrated script, real footage, sound effects, and a ready-to-edit ZIP. Assemble in CapCut in under 10 minutes.
        </p>
      </div>

      {/* Input form */}
      {!isDone && (
        <div style={{ ...card, marginBottom: 32, boxShadow: "0 0 30px rgba(168,85,247,0.15)" }}>
          <label style={{ display: "block", fontSize: 13, color: "#9ca3af", marginBottom: 8 }}>Documentary topic</label>
          <textarea
            value={topic} onChange={e => setTopic(e.target.value)}
            disabled={!!isProcessing}
            placeholder="e.g. Chernobyl disaster, The Titanic sinking, Area 51 secrets"
            rows={2}
            style={{ width: "100%", background: "rgba(0,0,0,0.3)", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 12, padding: "14px 16px", color: "#fff", fontSize: 14, outline: "none", resize: "none", boxSizing: "border-box" }}
          />

          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12, marginTop: 16 }}>
            <div>
              <label style={{ display: "block", fontSize: 12, color: "#9ca3af", marginBottom: 6 }}>Tone</label>
              <select value={tone} onChange={e => setTone(e.target.value)} disabled={!!isProcessing}
                style={{ width: "100%", background: "rgba(0,0,0,0.5)", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 10, padding: "10px 12px", color: "#fff", fontSize: 13 }}>
                <option>Dark and Cinematic</option>
                <option>Educational</option>
                <option>Storytelling</option>
              </select>
            </div>
            <div>
              <label style={{ display: "block", fontSize: 12, color: "#9ca3af", marginBottom: 6 }}>Style</label>
              <select value={style} onChange={e => setStyle(e.target.value)} disabled={!!isProcessing}
                style={{ width: "100%", background: "rgba(0,0,0,0.5)", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 10, padding: "10px 12px", color: "#fff", fontSize: 13 }}>
                <option>Documentary</option>
                <option>True Crime</option>
                <option>History Mystery</option>
              </select>
            </div>
          </div>

          <button onClick={handleGenerate} disabled={!!isProcessing || loading} style={{
            width: "100%", marginTop: 20, padding: "16px", borderRadius: 14,
            background: isProcessing ? "rgba(239,68,68,0.4)" : "linear-gradient(135deg, #dc2626, #b91c1c)",
            color: "#fff", fontWeight: 700, fontSize: 16, border: "none",
            cursor: isProcessing ? "not-allowed" : "pointer", letterSpacing: "0.02em",
          }}>
            {isProcessing ? "Generating…" : "🎬 Generate Documentary"}
          </button>
          <p style={{ textAlign: "center", fontSize: 12, color: "#4b5563", marginTop: 12 }}>
            Pexels · Pixabay · Wikipedia · edge-tts · FFmpeg · No extra cost
          </p>
        </div>
      )}

      {/* Error */}
      {error && (
        <div style={{ background: "rgba(239,68,68,0.1)", border: "1px solid rgba(239,68,68,0.3)", borderRadius: 16, padding: 20, marginBottom: 24 }}>
          <p style={{ fontWeight: 600, color: "#fca5a5", marginBottom: 4 }}>Generation Failed</p>
          <p style={{ fontSize: 14, color: "#f87171" }}>{error}</p>
          <button onClick={reset} style={{ marginTop: 8, fontSize: 13, color: "#a855f7", background: "none", border: "none", cursor: "pointer", textDecoration: "underline" }}>Try Again</button>
        </div>
      )}

      {/* Progress */}
      {isProcessing && job && (
        <div style={{ ...card, marginBottom: 32 }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 20 }}>
            <h2 style={{ fontWeight: 700, fontSize: 18 }}>Generating Documentary</h2>
            <span style={{ fontSize: 13, color: "#c084fc", fontWeight: 500 }}>{job.status}</span>
          </div>
          <ProgressBar pct={job.progress} color="linear-gradient(90deg, #dc2626, #b91c1c)" />
          <StepList steps={DOC_STEP_LABELS} currentStatus={job.status} order={DOC_STEPS} />
          <p style={{ marginTop: 16, fontSize: 13, color: "#9ca3af", fontStyle: "italic" }}>{job.message}</p>
        </div>
      )}

      {/* Results */}
      {isDone && job && (
        <div>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 28 }}>
            <h2 style={{ fontSize: 22, fontWeight: 700 }}>Your Documentary</h2>
            <button onClick={reset} style={{ fontSize: 13, color: "#a855f7", background: "none", border: "none", cursor: "pointer" }}>Start Over</button>
          </div>

          {/* ── Final video player — hero ── */}
          {job.video_file && (
            <div style={{ marginBottom: 32, borderRadius: 20, overflow: "hidden", background: "#000", boxShadow: "0 0 40px rgba(220,38,38,0.25)" }}>
              <div style={{ position: "relative", paddingTop: "177.78%", background: "#000" }}>
                <video
                  controls
                  autoPlay={false}
                  style={{ position: "absolute", top: 0, left: 0, width: "100%", height: "100%", objectFit: "contain" }}
                >
                  <source src={`${API}/docs-media/${jobId}/${job.video_file}`} type="video/mp4" />
                </video>
              </div>
              <div style={{ padding: "16px 20px", display: "flex", gap: 10, background: "rgba(0,0,0,0.6)", flexWrap: "wrap" }}>
                <a
                  href={`${API}/download/documentary/${jobId}/${job.video_file}`}
                  download
                  style={{ flex: 1, minWidth: 120, padding: "12px", borderRadius: 12, background: "linear-gradient(135deg, #dc2626, #b91c1c)", color: "#fff", fontWeight: 700, fontSize: 14, textAlign: "center", textDecoration: "none", display: "block" }}
                >
                  ⬇ Download MP4
                </a>
                <button
                  onClick={() => setShowEditor(true)}
                  style={{ flex: 1, minWidth: 120, padding: "12px", borderRadius: 12, background: "rgba(168,85,247,0.15)", border: "1px solid rgba(168,85,247,0.4)", color: "#d8b4fe", fontWeight: 700, fontSize: 14, cursor: "pointer" }}
                >
                  ✂️ Edit Scenes
                </button>
                {job.zip_file && (
                  <a
                    href={`${API}/download/documentary/${jobId}/${job.zip_file}`}
                    download
                    style={{ flex: 1, minWidth: 120, padding: "12px", borderRadius: 12, background: "rgba(255,255,255,0.08)", border: "1px solid rgba(255,255,255,0.15)", color: "#d1d5db", fontWeight: 600, fontSize: 14, textAlign: "center", textDecoration: "none", display: "block" }}
                  >
                    📦 Download ZIP
                  </a>
                )}
              </div>
            </div>
          )}

          {/* Fallback ZIP if no video rendered */}
          {!job.video_file && job.zip_file && (
            <div style={{ display: "flex", gap: 12, marginBottom: 28 }}>
              <a href={`${API}/download/documentary/${jobId}/${job.zip_file}`} download
                style={{ flex: 1, padding: "14px", borderRadius: 14, background: "linear-gradient(135deg, #dc2626, #b91c1c)", color: "#fff", fontWeight: 700, fontSize: 15, textAlign: "center", textDecoration: "none", display: "block" }}>
                📦 Download ZIP
              </a>
            </div>
          )}

          {/* Storyboard strip */}
          {job.scenes.length > 0 && (
            <div style={{ marginBottom: 28 }}>
              <p style={{ fontSize: 12, color: "#6b7280", marginBottom: 10, fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.06em" }}>Storyboard</p>
              <div style={{ display: "flex", gap: 10, overflowX: "auto", paddingBottom: 8 }}>
                {job.scenes.map(scene => (
                  <div key={scene.scene_number} style={{ flexShrink: 0, width: 148, background: "rgba(255,255,255,0.05)", borderRadius: 10, overflow: "hidden", border: "1px solid rgba(255,255,255,0.08)" }}>
                    <div style={{ height: 84, background: "#0a0a0f", position: "relative", overflow: "hidden" }}>
                      {scene.image_file ? (
                        <img src={`${API}/docs-media/${jobId}/${scene.image_file}`} alt={scene.title}
                          style={{ width: "100%", height: "100%", objectFit: "cover" }}
                          onError={e => { (e.currentTarget as HTMLImageElement).style.display = "none"; }} />
                      ) : (
                        <div style={{ width: "100%", height: "100%", display: "flex", alignItems: "center", justifyContent: "center", color: "#374151", fontSize: 11 }}>Scene {scene.scene_number}</div>
                      )}
                      <span style={{ position: "absolute", top: 3, left: 3, background: "rgba(0,0,0,0.75)", color: "#fff", fontSize: 9, padding: "1px 5px", borderRadius: 4, fontWeight: 700 }}>
                        {scene.scene_number}/{job.scenes.length}
                      </span>
                    </div>
                    <div style={{ padding: "6px 8px" }}>
                      <p style={{ fontSize: 9, fontWeight: 700, color: "#d8b4fe", marginBottom: 3 }}>{scene.title}</p>
                      <p style={{ fontSize: 8, color: "#6b7280", lineHeight: 1.4, display: "-webkit-box", WebkitLineClamp: 3, WebkitBoxOrient: "vertical", overflow: "hidden" }}>
                        {scene.narration}
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Voiceover audio fallback */}
          {!job.video_file && job.voiceover_file && (
            <div style={{ ...card, padding: "16px 20px", marginBottom: 24 }}>
              <p style={{ fontSize: 12, color: "#6b7280", marginBottom: 8, fontWeight: 600, textTransform: "uppercase" }}>Voiceover</p>
              <audio controls style={{ width: "100%", accentColor: "#dc2626" }}>
                <source src={`${API}/docs-media/${jobId}/${job.voiceover_file}`} type="audio/mpeg" />
              </audio>
            </div>
          )}

          {/* Metadata */}
          {job.metadata?.title && (
            <div style={{ ...card, padding: "20px 24px", marginBottom: 24 }}>
              <p style={{ fontSize: 12, color: "#6b7280", marginBottom: 16, fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.06em" }}>YouTube Metadata</p>
              <MetaCopyField label="Title" value={job.metadata.title} />
              <MetaCopyField label="Description" value={job.metadata.description} multiline />
              <MetaCopyField label="Hashtags" value={job.metadata.hashtags} />
            </div>
          )}

          {/* Regenerate */}
          <button onClick={handleRegen} disabled={regenLoading}
            style={{ width: "100%", padding: "13px", borderRadius: 14, background: "rgba(168,85,247,0.1)", border: "1px solid rgba(168,85,247,0.25)", color: "#d8b4fe", fontWeight: 600, fontSize: 14, cursor: regenLoading ? "not-allowed" : "pointer" }}>
            {regenLoading ? "Regenerating script…" : "🔄 Regenerate Script Only (keeps footage)"}
          </button>
        </div>
      )}

      {showEditor && jobId && (
        <VideoEditor mode="documentary" jobId={jobId} onClose={() => setShowEditor(false)} />
      )}
    </>
  );
}

// ── Shared small components ────────────────────────────────────────────────

function ProgressBar({ pct, color = "linear-gradient(90deg, #a855f7, #ec4899)" }: { pct: number; color?: string }) {
  return (
    <div style={{ background: "rgba(255,255,255,0.1)", borderRadius: 999, height: 6, marginBottom: 24, overflow: "hidden" }}>
      <div style={{ height: "100%", borderRadius: 999, background: color, width: `${pct}%`, transition: "width 0.5s ease" }} />
    </div>
  );
}

function StepList({ steps, currentStatus, order }: {
  steps: { key: string; label: string; num: number }[];
  currentStatus: string;
  order: string[];
}) {
  const curIdx = order.indexOf(currentStatus);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      {steps.map(({ key, label, num }) => {
        const stepIdx = order.indexOf(key);
        const done = stepIdx < curIdx;
        const active = stepIdx === curIdx;
        return (
          <div key={key} style={{ display: "flex", alignItems: "center", gap: 12, color: done ? "#a855f7" : active ? "#f9fafb" : "#4b5563", fontWeight: active ? 600 : 400 }}>
            <div style={{ width: 24, height: 24, borderRadius: "50%", border: "1px solid currentColor", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 11, flexShrink: 0 }}>
              {done ? "✓" : num}
            </div>
            <span style={{ fontSize: 14 }}>{label}</span>
            {active && <span style={{ width: 8, height: 8, borderRadius: "50%", background: "#a855f7", display: "inline-block", animation: "pulse 1.5s infinite" }} />}
          </div>
        );
      })}
    </div>
  );
}

function MetaCopyField({ label, value, multiline }: { label: string; value: string; multiline?: boolean }) {
  const [copied, setCopied] = useState(false);
  const copy = () => { navigator.clipboard.writeText(value).catch(() => {}); setCopied(true); setTimeout(() => setCopied(false), 1500); };
  return (
    <div style={{ marginBottom: 14 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 4 }}>
        <span style={{ fontSize: 11, color: "#6b7280", fontWeight: 600, textTransform: "uppercase" }}>{label}</span>
        <button onClick={copy} style={{ fontSize: 11, color: copied ? "#4ade80" : "#a855f7", background: "none", border: "none", cursor: "pointer", fontWeight: 600 }}>
          {copied ? "Copied!" : "Copy"}
        </button>
      </div>
      {multiline ? (
        <p style={{ fontSize: 12, color: "#d1d5db", background: "rgba(0,0,0,0.2)", borderRadius: 8, padding: "10px 12px", lineHeight: 1.6, whiteSpace: "pre-line" }}>{value}</p>
      ) : (
        <p style={{ fontSize: 13, color: "#e5e7eb", fontWeight: 500 }}>{value}</p>
      )}
    </div>
  );
}

// ── Clip card ──────────────────────────────────────────────────────────────

function ClipCard({ clip, jobId, index }: { clip: Clip; jobId: string; index: number }) {
  const videoSrc = `/proc/clips/${jobId}/${clip.filename}`;
  const thumbSrc = clip.thumbnail ? `/proc/clips/${jobId}/${clip.thumbnail}` : undefined;
  const downloadUrl = `/proc/download/${jobId}/${clip.filename}`;
  const [copied, setCopied] = useState(false);
  const copyTitle = () => { navigator.clipboard.writeText(clip.title).catch(() => {}); setCopied(true); setTimeout(() => setCopied(false), 1500); };

  return (
    <div
      style={{ background: "rgba(255,255,255,0.05)", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 20, overflow: "hidden", transition: "all 0.25s ease" }}
      onMouseEnter={e => { (e.currentTarget as HTMLDivElement).style.transform = "translateY(-3px)"; (e.currentTarget as HTMLDivElement).style.boxShadow = "0 12px 40px rgba(0,0,0,0.5),0 0 20px rgba(168,85,247,0.2)"; }}
      onMouseLeave={e => { (e.currentTarget as HTMLDivElement).style.transform = ""; (e.currentTarget as HTMLDivElement).style.boxShadow = ""; }}
    >
      <div style={{ background: "#000", aspectRatio: "9/16", maxHeight: 280, position: "relative" }}>
        <video controls preload="metadata" poster={thumbSrc} style={{ width: "100%", height: "100%", objectFit: "contain", display: "block" }}>
          <source src={videoSrc} type="video/mp4" />
        </video>
        <span style={{ position: "absolute", top: 8, left: 8, background: "rgba(0,0,0,0.7)", color: "#fff", fontSize: 11, padding: "2px 8px", borderRadius: 6, fontWeight: 500 }}>
          #{index + 1} · {Math.round(clip.duration)}s
        </span>
      </div>
      <div style={{ padding: 20 }}>
        <h3 style={{ fontWeight: 700, fontSize: 14, lineHeight: 1.4, marginBottom: 6, color: "#fff" }}>{clip.title}</h3>
        <p style={{ color: "#c084fc", fontSize: 12, marginBottom: 8, fontStyle: "italic" }}>"{clip.hook}"</p>
        <p style={{ color: "#6b7280", fontSize: 12, lineHeight: 1.5, marginBottom: 10, display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical", overflow: "hidden" }}>{clip.description}</p>
        {clip.score_reason && (
          <p style={{ color: "#4b5563", fontSize: 11, marginBottom: 14, padding: "4px 8px", background: "rgba(255,255,255,0.04)", borderRadius: 6, borderLeft: "2px solid rgba(168,85,247,0.4)" }}>
            {clip.score_reason}
          </p>
        )}
        <div style={{ display: "flex", gap: 8 }}>
          <a href={downloadUrl} download style={{ flex: 1, padding: "10px", borderRadius: 12, background: grad, color: "#fff", fontWeight: 600, fontSize: 13, textAlign: "center", textDecoration: "none", display: "block" }}>
            Download
          </a>
          <button onClick={copyTitle} style={{ padding: "10px 14px", borderRadius: 12, background: copied ? "rgba(74,222,128,0.15)" : "rgba(255,255,255,0.05)", border: `1px solid ${copied ? "rgba(74,222,128,0.4)" : "rgba(255,255,255,0.1)"}`, color: copied ? "#4ade80" : "#d1d5db", fontSize: 12, cursor: "pointer" }}>
            {copied ? "Copied!" : "Copy Title"}
          </button>
        </div>
      </div>
    </div>
  );
}
