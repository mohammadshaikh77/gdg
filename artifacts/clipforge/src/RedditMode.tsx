import { useState, useRef, useEffect } from "react";

const API = "/proc";

const grad    = "linear-gradient(135deg, #a855f7, #ec4899)";
const redGrad = "linear-gradient(135deg, #FF4500, #FF6534)";

const card: React.CSSProperties = {
  background: "rgba(255,255,255,0.05)",
  border: "1px solid rgba(255,255,255,0.1)",
  borderRadius: 20,
  padding: 32,
};

const BG_OPTIONS = [
  { value: "minecraft",  label: "⛏ Minecraft Parkour",    desc: "Classic" },
  { value: "subway",     label: "🏃 Subway Surfers",       desc: "Trending" },
  { value: "cooking",    label: "🍳 Satisfying Cooking",   desc: "ASMR" },
  { value: "satisfying", label: "✨ Oddly Satisfying",     desc: "Viral" },
  { value: "nature",     label: "🌊 Nature & Waterfall",   desc: "Chill" },
  { value: "space",      label: "🌌 Space & Galaxy",       desc: "Cinematic" },
  { value: "city",       label: "🌃 City Timelapse",       desc: "Urban" },
  { value: "sand",       label: "🏖 Sand Art",             desc: "Hypnotic" },
];

const STEPS = [
  { key: "fetching",    label: "Fetch Reddit Post",           num: 1 },
  { key: "scripting",   label: "AI Narrator Script",          num: 2 },
  { key: "voice",       label: "Generate Voiceover",          num: 3 },
  { key: "background",  label: "Download Background Footage", num: 4 },
  { key: "composing",   label: "Compose Final Short",         num: 5 },
];
const STEP_ORDER = STEPS.map(s => s.key).concat(["done"]);

type Job = {
  id: string;
  status: string;
  progress: number;
  message: string;
  script: string;
  post_title: string;
  subreddit: string;
  video_file: string | null;
  duration: number | null;
  error: string | null;
};

function ProgressBar({ pct }: { pct: number }) {
  return (
    <div style={{ background: "rgba(255,255,255,0.07)", borderRadius: 999, height: 8, overflow: "hidden", marginBottom: 24 }}>
      <div style={{
        height: "100%", borderRadius: 999,
        background: redGrad,
        width: `${Math.max(2, pct)}%`,
        transition: "width 0.4s ease",
      }} />
    </div>
  );
}

function StepList({ currentStatus }: { currentStatus: string }) {
  const currentIdx = STEP_ORDER.indexOf(currentStatus);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      {STEPS.map((step, i) => {
        const done    = i < currentIdx;
        const active  = STEP_ORDER[currentIdx] === step.key;
        const pending = i > currentIdx;
        return (
          <div key={step.key} style={{ display: "flex", alignItems: "center", gap: 12, opacity: pending ? 0.4 : 1 }}>
            <div style={{
              width: 28, height: 28, borderRadius: "50%", flexShrink: 0,
              display: "flex", alignItems: "center", justifyContent: "center",
              background: done ? redGrad : active ? "rgba(255,69,0,0.25)" : "rgba(255,255,255,0.07)",
              border: active ? "2px solid #FF4500" : "none",
              fontSize: 12, fontWeight: 700, color: done ? "#fff" : active ? "#FF4500" : "#6b7280",
              animation: active ? "pulse 1.5s infinite" : "none",
            }}>
              {done ? "✓" : step.num}
            </div>
            <span style={{ fontSize: 14, color: done ? "#e5e7eb" : active ? "#FF4500" : "#6b7280", fontWeight: active ? 600 : 400 }}>
              {step.label}
            </span>
          </div>
        );
      })}
    </div>
  );
}

export default function RedditMode() {
  const [inputTab, setInputTab] = useState<"url" | "paste">("url");
  const [url, setUrl]           = useState("");
  const [pasteText, setPasteText] = useState("");
  const [bgStyle, setBgStyle]   = useState("minecraft");
  const [jobId, setJobId]       = useState<string | null>(null);
  const [job, setJob]           = useState<Job | null>(null);
  const [loading, setLoading]   = useState(false);
  const [error, setError]       = useState<string | null>(null);
  const pollRef                 = useRef<ReturnType<typeof setInterval> | null>(null);
  const videoRef                = useRef<HTMLVideoElement | null>(null);

  useEffect(() => () => { if (pollRef.current) clearInterval(pollRef.current); }, []);

  const startPolling = (id: string) => {
    if (pollRef.current) clearInterval(pollRef.current);
    pollRef.current = setInterval(async () => {
      try {
        const r = await fetch(`${API}/api/reddit/status/${id}`);
        const d: Job = await r.json();
        setJob(d);
        if (d.status === "done" || d.status === "error") {
          clearInterval(pollRef.current!);
          setLoading(false);
          if (d.status === "error") setError(d.error || "Generation failed.");
        }
      } catch { /* ignore */ }
    }, 1800);
  };

  const handleGenerate = async () => {
    setError(null);
    const fd = new FormData();
    if (inputTab === "url") {
      if (!url.trim()) { setError("Paste a Reddit post URL first."); return; }
      if (!url.includes("reddit.com") && !url.includes("redd.it")) {
        setError("Doesn't look like a Reddit URL. Example: https://www.reddit.com/r/AskReddit/comments/...");
        return;
      }
      fd.append("url", url.trim());
    } else {
      if (!pasteText.trim() || pasteText.trim().length < 20) {
        setError("Paste the Reddit post text (title + story). Must be at least 20 characters.");
        return;
      }
      fd.append("manual_text", pasteText.trim());
    }
    fd.append("bg_style", bgStyle);
    setLoading(true); setJob(null); setJobId(null);
    try {
      const r = await fetch(`${API}/api/reddit/generate`, { method: "POST", body: fd });
      const d = await r.json();
      if (d.error) { setError(d.error); setLoading(false); return; }
      setJobId(d.job_id);
      setJob({
        id: d.job_id, status: "fetching", progress: 0, message: "Starting…",
        script: "", post_title: "", subreddit: "", video_file: null, duration: null, error: null,
      });
      startPolling(d.job_id);
    } catch (e: any) { setError("Failed to connect: " + e.message); setLoading(false); }
  };

  const reset = () => {
    if (pollRef.current) clearInterval(pollRef.current);
    setJobId(null); setJob(null); setError(null); setLoading(false); setUrl("");
  };

  const isDone  = job?.status === "done";
  const isRunning = loading && job && !isDone && job?.status !== "error";

  return (
    <>
      {/* Hero */}
      <div style={{ textAlign: "center", marginBottom: 48 }}>
        <div style={{
          display: "inline-block", padding: "6px 18px", borderRadius: 999,
          background: "rgba(255,69,0,0.15)", border: "1px solid rgba(255,69,0,0.3)",
          color: "#FF6534", fontSize: 13, fontWeight: 600, marginBottom: 20,
        }}>
          🔥 Highest ROI Format on YouTube Shorts
        </div>
        <h1 style={{ fontSize: "clamp(1.8rem,5vw,3rem)", fontWeight: 900, lineHeight: 1.1, marginBottom: 16 }}>
          Reddit Story Mode<br />
          <span style={{ background: redGrad, WebkitBackgroundClip: "text", WebkitTextFillColor: "transparent" }}>
            Paste URL → Get a Short
          </span>
        </h1>
        <p style={{ color: "#9ca3af", fontSize: 16, maxWidth: 520, margin: "0 auto", lineHeight: 1.7 }}>
          Paste any Reddit post. AI rewrites it as a punchy narrator script,
          reads it aloud over satisfying background footage, and adds karaoke captions — ready to post.
        </p>
      </div>

      {/* Input Card */}
      {!isDone && (
        <div style={{ ...card, marginBottom: 32, boxShadow: "0 0 30px rgba(255,69,0,0.12)" }}>
          {/* URL / Paste toggle */}
          <div style={{ display: "flex", gap: 8, marginBottom: 20 }}>
            {(["url", "paste"] as const).map(t => (
              <button key={t} onClick={() => setInputTab(t)} disabled={!!isRunning} style={{
                flex: 1, padding: "10px 16px", borderRadius: 10,
                border: `1px solid ${inputTab === t ? "#FF4500" : "transparent"}`,
                background: inputTab === t ? "rgba(255,69,0,0.15)" : "transparent",
                color: inputTab === t ? "#FF6534" : "#6b7280",
                fontWeight: 600, fontSize: 14, cursor: "pointer",
              }}>
                {t === "url" ? "🔗 Reddit URL" : "📋 Paste Text"}
              </button>
            ))}
          </div>

          {inputTab === "url" ? (
            <>
              <label style={{ display: "block", fontSize: 13, color: "#9ca3af", marginBottom: 8 }}>
                Reddit post URL
              </label>
              <input
                type="url" value={url} onChange={e => setUrl(e.target.value)}
                disabled={!!isRunning}
                placeholder="https://www.reddit.com/r/AskReddit/comments/..."
                style={{
                  width: "100%", background: "rgba(0,0,0,0.3)",
                  border: "1px solid rgba(255,255,255,0.1)", borderRadius: 12,
                  padding: "14px 16px", color: "#fff", fontSize: 14,
                  outline: "none", boxSizing: "border-box", marginBottom: 24,
                }}
              />
            </>
          ) : (
            <>
              <label style={{ display: "block", fontSize: 13, color: "#9ca3af", marginBottom: 8 }}>
                Paste the Reddit post (title + story text)
              </label>
              <textarea
                value={pasteText} onChange={e => setPasteText(e.target.value)}
                disabled={!!isRunning} rows={6}
                placeholder={"TIFU by telling my boss I loved him\n\nSo this happened last Friday at our team call..."}
                style={{
                  width: "100%", background: "rgba(0,0,0,0.3)",
                  border: "1px solid rgba(255,255,255,0.1)", borderRadius: 12,
                  padding: "14px 16px", color: "#fff", fontSize: 14,
                  outline: "none", boxSizing: "border-box", marginBottom: 24,
                  resize: "vertical", lineHeight: 1.6,
                }}
              />
            </>
          )}

          {/* Background selector */}
          <label style={{ display: "block", fontSize: 13, color: "#9ca3af", marginBottom: 12 }}>
            Background footage style
          </label>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(150px, 1fr))", gap: 10, marginBottom: 28 }}>
            {BG_OPTIONS.map(opt => (
              <button
                key={opt.value}
                onClick={() => setBgStyle(opt.value)}
                disabled={!!isRunning}
                style={{
                  padding: "10px 12px", borderRadius: 12, border: "none",
                  background: bgStyle === opt.value
                    ? "rgba(255,69,0,0.2)" : "rgba(255,255,255,0.05)",
                  border: bgStyle === opt.value
                    ? "1px solid #FF4500" : "1px solid rgba(255,255,255,0.08)",
                  color: bgStyle === opt.value ? "#FF6534" : "#9ca3af",
                  cursor: "pointer", textAlign: "left", transition: "all 0.15s",
                  display: "flex", flexDirection: "column", gap: 2,
                }}
              >
                <span style={{ fontSize: 13, fontWeight: 600 }}>{opt.label}</span>
                <span style={{ fontSize: 11, opacity: 0.7 }}>{opt.desc}</span>
              </button>
            ))}
          </div>

          {/* Subreddit quick picks */}
          <div style={{ marginBottom: 24 }}>
            <p style={{ fontSize: 12, color: "#6b7280", marginBottom: 10 }}>
              Best subreddits for viral Shorts:
            </p>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              {[
                ["r/AskReddit", "https://www.reddit.com/r/AskReddit/top/?t=week"],
                ["r/tifu",      "https://www.reddit.com/r/tifu/top/?t=week"],
                ["r/NoSleep",   "https://www.reddit.com/r/nosleep/top/?t=week"],
                ["r/pettyrevenge", "https://www.reddit.com/r/pettyrevenge/top/?t=week"],
                ["r/AmItheAsshole", "https://www.reddit.com/r/AmItheAsshole/top/?t=week"],
              ].map(([label, link]) => (
                <a key={label} href={link} target="_blank" rel="noopener noreferrer"
                  style={{
                    padding: "4px 10px", borderRadius: 999,
                    background: "rgba(255,255,255,0.06)",
                    border: "1px solid rgba(255,255,255,0.1)",
                    color: "#FF6534", fontSize: 12, fontWeight: 500,
                    textDecoration: "none",
                  }}>
                  {label} ↗
                </a>
              ))}
            </div>
          </div>

          <button
            onClick={handleGenerate}
            disabled={!!isRunning}
            style={{
              width: "100%", padding: "16px", borderRadius: 14,
              background: isRunning ? "rgba(255,69,0,0.3)" : redGrad,
              color: "#fff", fontWeight: 700, fontSize: 16,
              border: "none", cursor: isRunning ? "not-allowed" : "pointer",
              letterSpacing: "0.02em",
            }}
          >
            {isRunning ? "Generating…" : "🎬 Generate Reddit Short"}
          </button>
          <p style={{ textAlign: "center", fontSize: 12, color: "#4b5563", marginTop: 12 }}>
            Reddit API · Gemini AI · Pexels footage · gTTS · FFmpeg karaoke
          </p>
        </div>
      )}

      {/* Error */}
      {error && (
        <div style={{ background: "rgba(239,68,68,0.1)", border: "1px solid rgba(239,68,68,0.3)", borderRadius: 16, padding: 20, marginBottom: 24 }}>
          <p style={{ fontWeight: 600, color: "#fca5a5", marginBottom: 4 }}>Generation Failed</p>
          <p style={{ fontSize: 14, color: "#f87171" }}>{error}</p>
          <button onClick={reset} style={{ marginTop: 8, fontSize: 13, color: "#FF4500", background: "none", border: "none", cursor: "pointer", textDecoration: "underline" }}>Try Again</button>
        </div>
      )}

      {/* Progress */}
      {isRunning && job && (
        <div style={{ ...card, marginBottom: 32 }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 20 }}>
            <h2 style={{ fontWeight: 700, fontSize: 18 }}>Generating Reddit Short</h2>
            <span style={{ fontSize: 13, color: "#FF4500", fontWeight: 500 }}>{job.progress}%</span>
          </div>
          <ProgressBar pct={job.progress} />

          {/* Post info once fetched */}
          {job.subreddit && (
            <div style={{
              background: "rgba(255,69,0,0.08)", border: "1px solid rgba(255,69,0,0.2)",
              borderRadius: 12, padding: "12px 16px", marginBottom: 20,
            }}>
              <span style={{ fontSize: 12, color: "#FF6534", fontWeight: 600 }}>r/{job.subreddit}</span>
              <p style={{ fontSize: 13, color: "#e5e7eb", marginTop: 4, lineHeight: 1.4 }}>{job.post_title}</p>
            </div>
          )}

          <StepList currentStatus={job.status} />
          <p style={{ marginTop: 16, fontSize: 13, color: "#9ca3af", fontStyle: "italic" }}>{job.message}</p>
        </div>
      )}

      {/* Done */}
      {isDone && job && (
        <div>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 24 }}>
            <div>
              <h2 style={{ fontSize: 22, fontWeight: 700, marginBottom: 4 }}>Your Reddit Short is Ready!</h2>
              {job.duration && (
                <span style={{ fontSize: 13, color: "#FF4500", fontWeight: 600 }}>
                  ⏱ {job.duration}s · YouTube Shorts format (9:16 · 720×1280)
                </span>
              )}
            </div>
            <button onClick={reset} style={{ fontSize: 13, color: "#FF4500", background: "none", border: "none", cursor: "pointer" }}>
              + New Short
            </button>
          </div>

          {/* Post info */}
          {job.subreddit && (
            <div style={{
              background: "rgba(255,69,0,0.08)", border: "1px solid rgba(255,69,0,0.2)",
              borderRadius: 12, padding: "12px 16px", marginBottom: 20,
            }}>
              <span style={{ fontSize: 12, color: "#FF6534", fontWeight: 600 }}>r/{job.subreddit}</span>
              <p style={{ fontSize: 13, color: "#e5e7eb", marginTop: 4, lineHeight: 1.4 }}>{job.post_title}</p>
            </div>
          )}

          {/* Video player */}
          {job.video_file && (
            <div style={{ ...card, marginBottom: 24, display: "flex", flexDirection: "column", alignItems: "center" }}>
              <video
                ref={videoRef}
                src={`/proc/${job.video_file}`}
                controls
                autoPlay
                loop
                style={{
                  width: "100%", maxWidth: 340, borderRadius: 16,
                  aspectRatio: "9/16", background: "#000",
                  boxShadow: "0 0 40px rgba(255,69,0,0.25)",
                }}
              />
            </div>
          )}

          {/* AI Script panel */}
          {job.script && (
            <div style={{ ...card, marginBottom: 24 }}>
              <p style={{ fontSize: 13, color: "#9ca3af", marginBottom: 10, fontWeight: 600 }}>AI NARRATOR SCRIPT</p>
              <p style={{ fontSize: 14, color: "#d1d5db", lineHeight: 1.8, whiteSpace: "pre-wrap" }}>{job.script}</p>
            </div>
          )}

          {/* Action buttons */}
          <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
            {job.video_file && (
              <a
                href={`/proc/${job.video_file}`}
                download="reddit_short.mp4"
                style={{
                  flex: 1, minWidth: 180, padding: "14px 20px", borderRadius: 12,
                  background: redGrad, color: "#fff", fontWeight: 700,
                  fontSize: 14, textAlign: "center", textDecoration: "none",
                  display: "block",
                }}
              >
                ⬇ Download Short
              </a>
            )}
            <button
              onClick={reset}
              style={{
                flex: 1, minWidth: 180, padding: "14px 20px", borderRadius: 12,
                background: "rgba(255,255,255,0.07)",
                border: "1px solid rgba(255,255,255,0.1)",
                color: "#e5e7eb", fontWeight: 600, fontSize: 14, cursor: "pointer",
              }}
            >
              🔄 Generate Another
            </button>
          </div>

          {/* Tips */}
          <div style={{
            marginTop: 24, background: "rgba(255,69,0,0.06)",
            border: "1px solid rgba(255,69,0,0.15)", borderRadius: 14, padding: 20,
          }}>
            <p style={{ fontSize: 13, fontWeight: 700, color: "#FF6534", marginBottom: 12 }}>
              📈 Tips to maximize views
            </p>
            <ul style={{ fontSize: 13, color: "#9ca3af", lineHeight: 2, paddingLeft: 18, margin: 0 }}>
              <li>Post between <strong style={{ color: "#e5e7eb" }}>3–9pm EST</strong> when Shorts traffic peaks</li>
              <li>Use title like: <strong style={{ color: "#e5e7eb" }}>"Reddit story that broke the internet... 💀"</strong></li>
              <li>Add 3-5 hashtags: <strong style={{ color: "#e5e7eb" }}>#reddit #storytime #askreddit #shorts</strong></li>
              <li>Post <strong style={{ color: "#e5e7eb" }}>1-2 Shorts per day</strong> — consistency beats virality</li>
              <li>Use <strong style={{ color: "#e5e7eb" }}>Auto Mode</strong> to schedule posts automatically</li>
            </ul>
          </div>
        </div>
      )}
    </>
  );
}
