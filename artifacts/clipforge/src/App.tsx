import { useState, useEffect, useRef } from "react";

const API = "/proc";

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
  start: number;
  end: number;
  duration: number;
  filename: string;
  thumbnail: string | null;
};

const STEP_ORDER = ["downloading", "transcribing", "detecting", "clipping", "done"];

function escHtml(str: string) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export default function App() {
  const [tab, setTab] = useState<"url" | "file">("url");
  const [youtubeUrl, setYoutubeUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [job, setJob] = useState<JobStatus | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, []);

  const startPolling = (id: string) => {
    if (pollRef.current) clearInterval(pollRef.current);
    pollRef.current = setInterval(async () => {
      try {
        const res = await fetch(`${API}/api/status/${id}`);
        const data: JobStatus = await res.json();
        setJob(data);
        if (data.status === "done" || data.status === "error") {
          clearInterval(pollRef.current!);
          setLoading(false);
          if (data.status === "error") setError(data.error || "Unknown error.");
        }
      } catch {
        // ignore transient errors
      }
    }, 1500);
  };

  const handleSubmit = async () => {
    setError(null);
    if (tab === "url" && !youtubeUrl.trim()) {
      setError("Please enter a YouTube URL.");
      return;
    }
    if (tab === "file" && !file) {
      setError("Please select a video file.");
      return;
    }

    setLoading(true);
    setJob(null);
    setJobId(null);

    const formData = new FormData();
    if (tab === "url") {
      formData.append("youtube_url", youtubeUrl.trim());
    } else if (file) {
      formData.append("file", file);
    }

    try {
      const res = await fetch(`${API}/api/process`, { method: "POST", body: formData });
      const data = await res.json();
      if (data.error) {
        setError(data.error);
        setLoading(false);
        return;
      }
      setJobId(data.job_id);
      setJob({ id: data.job_id, status: "pending", progress: 0, message: "Starting...", clips: [], error: null });
      startPolling(data.job_id);
    } catch (e: any) {
      setError("Failed to connect to server: " + e.message);
      setLoading(false);
    }
  };

  const reset = () => {
    if (pollRef.current) clearInterval(pollRef.current);
    setJobId(null);
    setJob(null);
    setError(null);
    setLoading(false);
    setYoutubeUrl("");
    setFile(null);
  };

  const isProcessing = loading && job && job.status !== "done" && job.status !== "error";
  const isDone = job?.status === "done" && job.clips.length > 0;

  return (
    <div className="min-h-screen text-gray-100" style={{ background: "radial-gradient(ellipse at top, #1a0533 0%, #0a0a0f 60%)", fontFamily: "'Inter', sans-serif" }}>
      {/* Header */}
      <header style={{ borderBottom: "1px solid rgba(255,255,255,0.05)", padding: "1rem 1.5rem" }}>
        <div style={{ maxWidth: 900, margin: "0 auto", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <div style={{ width: 32, height: 32, borderRadius: 8, background: "linear-gradient(135deg, #a855f7, #ec4899)", display: "flex", alignItems: "center", justifyContent: "center" }}>
              <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" fill="none" viewBox="0 0 24 24" stroke="white" strokeWidth="2.5">
                <path strokeLinecap="round" strokeLinejoin="round" d="M15 10l4.553-2.069A1 1 0 0121 8.869v6.262a1 1 0 01-1.447.894L15 14M3 8a2 2 0 012-2h8a2 2 0 012 2v8a2 2 0 01-2 2H5a2 2 0 01-2-2V8z" />
              </svg>
            </div>
            <span style={{ fontWeight: 800, fontSize: 18 }}>
              Clip<span style={{ background: "linear-gradient(135deg, #a855f7, #ec4899, #f97316)", WebkitBackgroundClip: "text", WebkitTextFillColor: "transparent" }}>Forge</span>
            </span>
          </div>
          <span style={{ fontSize: 12, color: "#6b7280", background: "rgba(255,255,255,0.05)", padding: "4px 12px", borderRadius: 999 }}>AI-Powered Shorts Generator</span>
        </div>
      </header>

      <main style={{ maxWidth: 900, margin: "0 auto", padding: "3rem 1.5rem" }}>
        {/* Hero */}
        <div style={{ textAlign: "center", marginBottom: 48 }}>
          <h1 style={{ fontSize: "clamp(2rem, 5vw, 3.5rem)", fontWeight: 900, lineHeight: 1.1, marginBottom: 16 }}>
            Turn Long Videos Into<br />
            <span style={{ background: "linear-gradient(135deg, #a855f7, #ec4899, #f97316)", WebkitBackgroundClip: "text", WebkitTextFillColor: "transparent" }}>
              Viral YouTube Shorts
            </span>
          </h1>
          <p style={{ color: "#9ca3af", fontSize: 18, maxWidth: 500, margin: "0 auto" }}>
            AI detects the best moments, cuts clips, converts to portrait format, and adds captions — automatically.
          </p>
        </div>

        {/* Input Card */}
        {!isDone && (
          <div style={{ background: "rgba(255,255,255,0.05)", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 20, padding: 32, marginBottom: 32, boxShadow: "0 0 30px rgba(168,85,247,0.15)" }}>
            {/* Tabs */}
            <div style={{ display: "flex", gap: 8, marginBottom: 24 }}>
              {(["url", "file"] as const).map((t) => (
                <button
                  key={t}
                  onClick={() => setTab(t)}
                  style={{
                    flex: 1, padding: "10px 16px", borderRadius: 10,
                    border: `1px solid ${tab === t ? "#a855f7" : "transparent"}`,
                    background: tab === t ? "rgba(168,85,247,0.2)" : "transparent",
                    color: tab === t ? "#d8b4fe" : "#6b7280",
                    fontWeight: 600, fontSize: 14, cursor: "pointer", transition: "all 0.2s"
                  }}
                >
                  {t === "url" ? "YouTube URL" : "Upload Video"}
                </button>
              ))}
            </div>

            {tab === "url" && (
              <div>
                <label style={{ display: "block", fontSize: 13, color: "#9ca3af", marginBottom: 8 }}>Paste a YouTube URL</label>
                <input
                  type="url"
                  value={youtubeUrl}
                  onChange={(e) => setYoutubeUrl(e.target.value)}
                  placeholder="https://www.youtube.com/watch?v=..."
                  disabled={isProcessing}
                  style={{
                    width: "100%", background: "rgba(0,0,0,0.3)", border: "1px solid rgba(255,255,255,0.1)",
                    borderRadius: 12, padding: "14px 16px", color: "#fff", fontSize: 14,
                    outline: "none", boxSizing: "border-box",
                    opacity: isProcessing ? 0.5 : 1
                  }}
                />
              </div>
            )}

            {tab === "file" && (
              <div>
                <label style={{ display: "block", fontSize: 13, color: "#9ca3af", marginBottom: 8 }}>Upload an MP4 file</label>
                <input
                  type="file"
                  accept="video/mp4,video/*"
                  disabled={isProcessing}
                  onChange={(e) => setFile(e.target.files?.[0] || null)}
                  style={{ width: "100%", color: "#d1d5db", fontSize: 14, opacity: isProcessing ? 0.5 : 1 }}
                />
                {file && <p style={{ fontSize: 12, color: "#a855f7", marginTop: 6 }}>Selected: {file.name} ({(file.size / 1024 / 1024).toFixed(1)} MB)</p>}
              </div>
            )}

            <button
              onClick={handleSubmit}
              disabled={isProcessing || loading}
              style={{
                width: "100%", marginTop: 20, padding: "16px", borderRadius: 14,
                background: isProcessing ? "rgba(168,85,247,0.4)" : "linear-gradient(135deg, #a855f7, #ec4899)",
                color: "#fff", fontWeight: 700, fontSize: 16, border: "none",
                cursor: isProcessing ? "not-allowed" : "pointer",
                transition: "all 0.2s", letterSpacing: "0.02em"
              }}
            >
              {isProcessing ? "Processing..." : "Generate Viral Shorts"}
            </button>

            <p style={{ textAlign: "center", fontSize: 12, color: "#4b5563", marginTop: 12 }}>
              Uses Whisper AI locally · ffmpeg · yt-dlp · No external APIs needed
            </p>
          </div>
        )}

        {/* Error */}
        {error && (
          <div style={{ background: "rgba(239,68,68,0.1)", border: "1px solid rgba(239,68,68,0.3)", borderRadius: 16, padding: 20, marginBottom: 24 }}>
            <div style={{ display: "flex", gap: 12, alignItems: "flex-start" }}>
              <svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" fill="none" viewBox="0 0 24 24" stroke="#f87171" strokeWidth="2" style={{ flexShrink: 0, marginTop: 2 }}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
              <div>
                <p style={{ fontWeight: 600, color: "#fca5a5", marginBottom: 4 }}>Processing Failed</p>
                <p style={{ fontSize: 14, color: "#f87171" }}>{error}</p>
                <button onClick={reset} style={{ marginTop: 10, fontSize: 13, color: "#a855f7", background: "none", border: "none", cursor: "pointer", textDecoration: "underline" }}>Try Again</button>
              </div>
            </div>
          </div>
        )}

        {/* Progress */}
        {isProcessing && job && (
          <div style={{ background: "rgba(255,255,255,0.05)", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 20, padding: 32, marginBottom: 32 }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 20 }}>
              <h2 style={{ fontWeight: 700, fontSize: 18 }}>Processing Video</h2>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <span style={{ width: 8, height: 8, borderRadius: "50%", background: "#a855f7", display: "inline-block", animation: "pulse 1.5s infinite" }}></span>
                <span style={{ fontSize: 13, color: "#c084fc", fontWeight: 500 }}>{job.status}</span>
              </div>
            </div>

            {/* Progress bar */}
            <div style={{ background: "rgba(255,255,255,0.1)", borderRadius: 999, height: 6, marginBottom: 24, overflow: "hidden" }}>
              <div style={{ height: "100%", borderRadius: 999, background: "linear-gradient(90deg, #a855f7, #ec4899)", width: `${job.progress}%`, transition: "width 0.5s ease" }}></div>
            </div>

            {/* Steps */}
            <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              {[
                { key: "downloading", label: "Download / Load Video", num: 1 },
                { key: "transcribing", label: "Transcribe with Whisper AI", num: 2 },
                { key: "detecting", label: "Detect Viral Moments", num: 3 },
                { key: "clipping", label: "Cut, Reframe & Add Captions", num: 4 },
              ].map(({ key, label, num }) => {
                const currentIdx = STEP_ORDER.indexOf(job.status);
                const stepIdx = STEP_ORDER.indexOf(key);
                const isDone2 = stepIdx < currentIdx;
                const isActive = stepIdx === currentIdx;
                return (
                  <div key={key} style={{ display: "flex", alignItems: "center", gap: 12, color: isDone2 ? "#a855f7" : isActive ? "#f9fafb" : "#4b5563", fontWeight: isActive ? 600 : 400 }}>
                    <div style={{ width: 24, height: 24, borderRadius: "50%", border: `1px solid currentColor`, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 11, flexShrink: 0 }}>
                      {isDone2 ? "✓" : num}
                    </div>
                    <span style={{ fontSize: 14 }}>{label}</span>
                  </div>
                );
              })}
            </div>

            <p style={{ marginTop: 16, fontSize: 13, color: "#9ca3af", fontStyle: "italic" }}>{job.message}</p>
          </div>
        )}

        {/* Results */}
        {isDone && job && (
          <div>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 24 }}>
              <h2 style={{ fontSize: 24, fontWeight: 700 }}>Generated Shorts</h2>
              <button onClick={reset} style={{ fontSize: 13, color: "#a855f7", background: "none", border: "none", cursor: "pointer", display: "flex", alignItems: "center", gap: 6 }}>
                + Process Another Video
              </button>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(280px, 1fr))", gap: 24 }}>
              {job.clips.map((clip, i) => (
                <ClipCard key={clip.id} clip={clip} jobId={jobId!} index={i} />
              ))}
            </div>
          </div>
        )}
      </main>

      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&display=swap');
        * { font-family: 'Inter', sans-serif; box-sizing: border-box; }
        @keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.4; } }
        input::placeholder { color: #4b5563; }
        input[type="file"] { cursor: pointer; }
      `}</style>
    </div>
  );
}

function ClipCard({ clip, jobId, index }: { clip: Clip; jobId: string; index: number }) {
  const videoSrc = `/proc/clips/${jobId}/${clip.filename}`;
  const thumbSrc = clip.thumbnail ? `/proc/clips/${jobId}/${clip.thumbnail}` : undefined;
  const downloadUrl = `/proc/download/${jobId}/${clip.filename}`;

  const copyTitle = () => {
    navigator.clipboard.writeText(clip.title).catch(() => {});
  };

  return (
    <div style={{ background: "rgba(255,255,255,0.05)", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 20, overflow: "hidden", transition: "all 0.25s ease" }}
      onMouseEnter={e => { (e.currentTarget as HTMLDivElement).style.transform = "translateY(-3px)"; (e.currentTarget as HTMLDivElement).style.boxShadow = "0 12px 40px rgba(0,0,0,0.5), 0 0 20px rgba(168,85,247,0.2)"; }}
      onMouseLeave={e => { (e.currentTarget as HTMLDivElement).style.transform = ""; (e.currentTarget as HTMLDivElement).style.boxShadow = ""; }}
    >
      {/* Video preview */}
      <div style={{ background: "#000", aspectRatio: "9/16", maxHeight: 280, position: "relative" }}>
        <video controls preload="metadata" poster={thumbSrc} style={{ width: "100%", height: "100%", objectFit: "contain", display: "block" }}>
          <source src={videoSrc} type="video/mp4" />
        </video>
        <span style={{ position: "absolute", top: 8, left: 8, background: "rgba(0,0,0,0.7)", color: "#fff", fontSize: 11, padding: "2px 8px", borderRadius: 6, fontWeight: 500 }}>
          #{index + 1} · {Math.round(clip.duration)}s
        </span>
      </div>

      {/* Info */}
      <div style={{ padding: 20 }}>
        <h3 style={{ fontWeight: 700, fontSize: 14, lineHeight: 1.4, marginBottom: 6, color: "#fff" }}>{clip.title}</h3>
        <p style={{ color: "#c084fc", fontSize: 12, marginBottom: 8, fontStyle: "italic" }}>"{clip.hook}"</p>
        <p style={{ color: "#6b7280", fontSize: 12, lineHeight: 1.5, marginBottom: 16, display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical", overflow: "hidden" }}>{clip.description}</p>

        <div style={{ display: "flex", gap: 8 }}>
          <a
            href={downloadUrl}
            download
            style={{ flex: 1, padding: "10px", borderRadius: 12, background: "linear-gradient(135deg, #a855f7, #ec4899)", color: "#fff", fontWeight: 600, fontSize: 13, textAlign: "center", textDecoration: "none", display: "block" }}
          >
            Download
          </a>
          <button
            onClick={copyTitle}
            title="Copy title"
            style={{ padding: "10px 14px", borderRadius: 12, background: "rgba(255,255,255,0.05)", border: "1px solid rgba(255,255,255,0.1)", color: "#d1d5db", fontSize: 12, cursor: "pointer" }}
          >
            Copy Title
          </button>
        </div>
      </div>
    </div>
  );
}
