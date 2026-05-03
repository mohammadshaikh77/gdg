import { useState, useRef, useEffect } from "react";
import HorrorAutoMode from "./HorrorAutoMode";
import VideoEditor from "./VideoEditor";

const API = "/proc";

const horrorGrad = "linear-gradient(135deg, #7f0000, #1a0000)";
const bloodRed   = "#cc0000";
const darkCard: React.CSSProperties = {
  background: "rgba(10,0,0,0.7)",
  border: "1px solid rgba(180,0,0,0.35)",
  borderRadius: 20,
  padding: 32,
};

type Scene = {
  scene_number: number;
  scene_text: string;
  image_prompt: string;
};

type HorrorJob = {
  id: string;
  status: string;
  progress: number;
  message: string;
  scenes: Scene[];
  video_file: string | null;
  error: string | null;
};

const STEPS = [
  { key: "scripting",   label: "Generating horror script",     icon: "📜" },
  { key: "images",      label: "Creating AI horror images",    icon: "🎨" },
  { key: "voice",       label: "Generating voice narration",   icon: "🎙️" },
  { key: "rendering",   label: "Rendering video scenes",       icon: "🎬" },
  { key: "finalizing",  label: "Finalizing horror video",      icon: "💀" },
];

const STATUS_ORDER = ["scripting", "images", "voice", "rendering", "finalizing", "done"];

type HorrorTab = "manual" | "auto";

export default function HorrorMode() {
  const [activeTab, setActiveTab] = useState<HorrorTab>("manual");

  // ── Manual mode state ──
  const [topic, setTopic]   = useState("");
  const [jobId, setJobId]   = useState<string | null>(null);
  const [job, setJob]       = useState<HorrorJob | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError]   = useState<string | null>(null);
  const [showEditor, setShowEditor] = useState(false);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);

  useEffect(() => () => { if (pollRef.current) clearInterval(pollRef.current); }, []);

  const startPolling = (id: string) => {
    if (pollRef.current) clearInterval(pollRef.current);
    pollRef.current = setInterval(async () => {
      try {
        const r = await fetch(`${API}/api/horror/status/${id}`);
        const d: HorrorJob = await r.json();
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
    if (!topic.trim()) { setError("Enter a horror topic first."); return; }
    setError(null); setLoading(true); setJob(null); setJobId(null);
    const fd = new FormData();
    fd.append("topic", topic.trim());
    try {
      const r = await fetch(`${API}/api/horror/generate`, { method: "POST", body: fd });
      const d = await r.json();
      if (d.error) { setError(d.error); setLoading(false); return; }
      setJobId(d.job_id);
      setJob({ id: d.job_id, status: "scripting", progress: 5, message: "Starting…", scenes: [], video_file: null, error: null });
      startPolling(d.job_id);
    } catch (e: any) { setError("Connection failed: " + e.message); setLoading(false); }
  };

  const reset = () => {
    if (pollRef.current) clearInterval(pollRef.current);
    setJobId(null); setJob(null); setError(null); setLoading(false); setTopic("");
  };

  const isDone      = job?.status === "done" && !!job.video_file;
  const isProcessing = loading && job && !isDone && job?.status !== "error";
  const videoUrl    = isDone && job.video_file ? `${API}/${job.video_file}` : null;
  const currentStepIdx = STATUS_ORDER.indexOf(job?.status || "scripting");

  return (
    <>
      {/* ── Ambient glow ── */}
      <div style={{ position: "fixed", top: 0, left: 0, right: 0, bottom: 0, pointerEvents: "none", zIndex: 0,
        background: "radial-gradient(ellipse at 50% 0%, rgba(100,0,0,0.18) 0%, transparent 70%)" }} />

      <div style={{ position: "relative", zIndex: 1 }}>

        {/* ── Hero ── */}
        <div style={{ textAlign: "center", marginBottom: 32 }}>
          <div style={{ fontSize: 52, marginBottom: 12, filter: "drop-shadow(0 0 16px #cc000088)" }}>💀</div>
          <h1 style={{ fontSize: "clamp(2rem,5vw,3.2rem)", fontWeight: 900, lineHeight: 1.1, marginBottom: 14 }}>
            AI Horror<br />
            <span style={{ background: "linear-gradient(135deg, #ff2020, #800000)", WebkitBackgroundClip: "text", WebkitTextFillColor: "transparent" }}>
              Video Generator
            </span>
          </h1>
          <p style={{ color: "#9ca3af", fontSize: 16, maxWidth: 480, margin: "0 auto", lineHeight: 1.6 }}>
            Generate terrifying horror shorts on demand — or put it on autopilot and post daily.
          </p>
        </div>

        {/* ── Mode tabs ── */}
        <div style={{
          display: "flex", gap: 0, marginBottom: 32,
          background: "rgba(10,0,0,0.6)",
          border: "1px solid rgba(180,0,0,0.25)",
          borderRadius: 16, padding: 6,
          maxWidth: 420, margin: "0 auto 32px",
        }}>
          {([
            ["manual", "🎬 Manual"],
            ["auto",   "🤖 Auto Mode"],
          ] as const).map(([t, label]) => (
            <button
              key={t}
              onClick={() => setActiveTab(t)}
              style={{
                flex: 1, padding: "12px 20px", borderRadius: 12, border: "none",
                cursor: "pointer", fontWeight: 800, fontSize: 14,
                transition: "all 0.2s",
                background: activeTab === t
                  ? "linear-gradient(135deg, #7f0000, #cc0000)"
                  : "transparent",
                color: activeTab === t ? "#fff" : "#6b7280",
                boxShadow: activeTab === t ? "0 2px 16px rgba(180,0,0,0.4)" : "none",
                position: "relative",
              }}
            >
              {label}
              {t === "auto" && (
                <span style={{
                  position: "absolute", top: 4, right: 6,
                  fontSize: 9, fontWeight: 800, color: "#fca5a5",
                  background: "rgba(180,0,0,0.35)", borderRadius: 999, padding: "1px 5px",
                  letterSpacing: "0.05em",
                }}>NEW</span>
              )}
            </button>
          ))}
        </div>

        {/* ══════════════ MANUAL TAB ══════════════ */}
        {activeTab === "manual" && (
          <>
            {/* Feature pills */}
            <div style={{ display: "flex", gap: 8, justifyContent: "center", marginBottom: 28, flexWrap: "wrap" }}>
              {["Gemini AI Script", "Pollinations Images", "Voice Narration", "FFmpeg Video"].map(tag => (
                <span key={tag} style={{ fontSize: 11, padding: "4px 10px", borderRadius: 999, background: "rgba(180,0,0,0.15)", border: "1px solid rgba(180,0,0,0.3)", color: "#f87171" }}>
                  {tag}
                </span>
              ))}
            </div>

            {/* ── Input card ── */}
            {!isDone && (
              <div style={{ ...darkCard, marginBottom: 32, boxShadow: "0 0 40px rgba(180,0,0,0.2)" }}>
                <label style={{ display: "block", fontSize: 13, color: "#9ca3af", marginBottom: 8 }}>
                  Horror topic or legend
                </label>
                <div style={{ position: "relative" }}>
                  <textarea
                    value={topic}
                    onChange={e => setTopic(e.target.value)}
                    disabled={!!isProcessing}
                    placeholder="e.g. The Bunny Man, Slender Man, Haunted asylum, Abandoned hospital…"
                    rows={2}
                    onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); handleGenerate(); }}}
                    style={{
                      width: "100%", boxSizing: "border-box",
                      background: "rgba(0,0,0,0.5)", border: "1px solid rgba(180,0,0,0.35)",
                      borderRadius: 12, padding: "14px 16px", color: "#f9fafb",
                      fontSize: 15, outline: "none", resize: "none", lineHeight: 1.5,
                    }}
                  />
                </div>

                {/* Suggestion chips */}
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 10, marginBottom: 20 }}>
                  {["The Bunny Man","Slender Man","Haunted Hospital","The Black Eyed Kids","Room 1408","The Rake","Jeff the Killer"].map(s => (
                    <button key={s} onClick={() => setTopic(s)} disabled={!!isProcessing}
                      style={{ fontSize: 11, padding: "4px 10px", borderRadius: 999, border: "1px solid rgba(255,255,255,0.1)",
                        background: "rgba(255,255,255,0.05)", color: "#9ca3af", cursor: "pointer" }}>
                      {s}
                    </button>
                  ))}
                </div>

                <button
                  onClick={handleGenerate}
                  disabled={!!isProcessing || loading}
                  style={{
                    width: "100%", padding: "16px", borderRadius: 14,
                    background: isProcessing ? "rgba(120,0,0,0.5)" : horrorGrad,
                    color: "#fff", fontWeight: 800, fontSize: 16, border: "none",
                    cursor: isProcessing ? "not-allowed" : "pointer",
                    letterSpacing: "0.03em",
                    boxShadow: isProcessing ? "none" : "0 4px 24px rgba(180,0,0,0.4)",
                    transition: "all 0.2s",
                  }}
                >
                  {isProcessing ? "🩸 Generating…" : "💀 Generate Horror Video"}
                </button>
              </div>
            )}

            {/* ── Error ── */}
            {error && (
              <div style={{ background: "rgba(180,0,0,0.12)", border: "1px solid rgba(180,0,0,0.4)", borderRadius: 16, padding: 20, marginBottom: 24 }}>
                <p style={{ fontWeight: 600, color: "#fca5a5", marginBottom: 4 }}>Generation Failed</p>
                <p style={{ fontSize: 14, color: "#f87171" }}>{error}</p>
                <button onClick={reset} style={{ marginTop: 8, fontSize: 13, color: bloodRed, background: "none", border: "none", cursor: "pointer", textDecoration: "underline" }}>
                  Try Again
                </button>
              </div>
            )}

            {/* ── Progress ── */}
            {isProcessing && job && (
              <div style={{ ...darkCard, marginBottom: 32 }}>
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 20 }}>
                  <h2 style={{ fontWeight: 700, fontSize: 18 }}>🩸 Crafting Your Horror</h2>
                  <span style={{ fontSize: 13, color: "#f87171", fontWeight: 600 }}>{job.progress}%</span>
                </div>

                <div style={{ height: 6, background: "rgba(255,255,255,0.07)", borderRadius: 999, marginBottom: 24, overflow: "hidden" }}>
                  <div style={{ height: "100%", width: `${job.progress}%`, background: "linear-gradient(90deg,#7f0000,#cc0000)", borderRadius: 999, transition: "width 0.6s ease" }} />
                </div>

                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  {STEPS.map((step, i) => {
                    const stepIdx = STATUS_ORDER.indexOf(step.key);
                    const done    = currentStepIdx > stepIdx;
                    const active  = STATUS_ORDER[currentStepIdx] === step.key;
                    return (
                      <div key={step.key} style={{ display: "flex", alignItems: "center", gap: 12,
                        opacity: done || active ? 1 : 0.35, transition: "opacity 0.3s" }}>
                        <div style={{
                          width: 28, height: 28, borderRadius: "50%", flexShrink: 0,
                          display: "flex", alignItems: "center", justifyContent: "center", fontSize: 13,
                          background: done ? "rgba(180,0,0,0.6)" : active ? "rgba(180,0,0,0.25)" : "rgba(255,255,255,0.05)",
                          border: `1px solid ${done || active ? "rgba(180,0,0,0.6)" : "rgba(255,255,255,0.1)"}`,
                        }}>
                          {done ? "✓" : step.icon}
                        </div>
                        <span style={{ fontSize: 14, color: active ? "#fca5a5" : done ? "#4ade80" : "#6b7280", fontWeight: active ? 600 : 400 }}>
                          {step.label}
                          {active && <span style={{ animation: "pulse 1.2s infinite", marginLeft: 6, opacity: 0.7 }}>…</span>}
                        </span>
                      </div>
                    );
                  })}
                </div>

                <p style={{ marginTop: 18, fontSize: 13, color: "#9ca3af", fontStyle: "italic" }}>{job.message}</p>

                {job.scenes.length > 0 && (
                  <div style={{ marginTop: 20 }}>
                    <p style={{ fontSize: 12, color: "#6b7280", marginBottom: 8 }}>Script preview</p>
                    <div style={{ display: "flex", flexDirection: "column", gap: 6, maxHeight: 180, overflowY: "auto" }}>
                      {job.scenes.slice(0, 5).map((s, i) => (
                        <div key={i} style={{ fontSize: 12, color: "#d1d5db", background: "rgba(255,255,255,0.03)", borderRadius: 8, padding: "8px 12px", borderLeft: "2px solid rgba(180,0,0,0.4)" }}>
                          <span style={{ color: "#f87171", fontWeight: 600, marginRight: 6 }}>{i + 1}.</span>
                          {s.scene_text}
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* ── Result ── */}
            {isDone && job && videoUrl && (
              <div>
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 24 }}>
                  <h2 style={{ fontSize: 22, fontWeight: 800 }}>
                    💀 Your Horror Short is Ready
                  </h2>
                  <button onClick={reset} style={{ fontSize: 13, color: "#f87171", background: "none", border: "none", cursor: "pointer" }}>
                    + Generate Another
                  </button>
                </div>

                <div style={{ ...darkCard, boxShadow: "0 0 50px rgba(180,0,0,0.25)" }}>
                  <div style={{ borderRadius: 14, overflow: "hidden", background: "#000", marginBottom: 20, maxWidth: 360, margin: "0 auto 20px" }}>
                    <video
                      ref={videoRef}
                      src={videoUrl}
                      controls
                      playsInline
                      style={{ width: "100%", display: "block", borderRadius: 14, maxHeight: 600 }}
                    />
                  </div>

                  <div style={{ display: "flex", gap: 12, justifyContent: "center", flexWrap: "wrap", marginBottom: 12 }}>
                    <a
                      href={videoUrl}
                      download={`horror_${topic.replace(/\s+/g,"_").toLowerCase()}.mp4`}
                      style={{
                        padding: "12px 28px", borderRadius: 12,
                        background: horrorGrad, color: "#fff", fontWeight: 700, fontSize: 15,
                        textDecoration: "none", display: "inline-flex", alignItems: "center", gap: 8,
                        boxShadow: "0 4px 20px rgba(180,0,0,0.35)",
                      }}
                    >
                      ⬇ Download MP4
                    </a>
                    <button
                      onClick={() => setShowEditor(true)}
                      style={{
                        padding: "12px 28px", borderRadius: 12, border: "1px solid rgba(168,85,247,0.4)",
                        background: "rgba(168,85,247,0.12)", color: "#d8b4fe", fontWeight: 700, fontSize: 15,
                        cursor: "pointer", display: "inline-flex", alignItems: "center", gap: 8,
                      }}
                    >
                      ✂️ Edit Video
                    </button>
                    <button
                      onClick={() => setActiveTab("auto")}
                      style={{
                        padding: "12px 28px", borderRadius: 12, border: "1px solid rgba(180,0,0,0.35)",
                        background: "rgba(180,0,0,0.1)", color: "#fca5a5", fontWeight: 700, fontSize: 15,
                        cursor: "pointer",
                      }}
                    >
                      🤖 Set Up Auto Mode
                    </button>
                  </div>

                  {job.scenes.length > 0 && (
                    <div style={{ marginTop: 28 }}>
                      <p style={{ fontSize: 13, fontWeight: 600, color: "#9ca3af", marginBottom: 12 }}>
                        📜 Script — {job.scenes.length} scenes
                      </p>
                      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                        {job.scenes.map((s, i) => (
                          <div key={i} style={{ display: "flex", gap: 12, fontSize: 13, padding: "10px 14px",
                            background: "rgba(255,255,255,0.03)", borderRadius: 10, borderLeft: "2px solid rgba(180,0,0,0.5)" }}>
                            <span style={{ color: bloodRed, fontWeight: 700, flexShrink: 0 }}>
                              {String(i + 1).padStart(2, "0")}
                            </span>
                            <span style={{ color: "#d1d5db", lineHeight: 1.5 }}>{s.scene_text}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            )}
          </>
        )}

        {/* ══════════════ AUTO MODE TAB ══════════════ */}
        {activeTab === "auto" && <HorrorAutoMode />}

      </div>

      {/* ══════════════ VIDEO EDITOR OVERLAY ══════════════ */}
      {showEditor && jobId && (
        <VideoEditor mode="horror" jobId={jobId} onClose={() => setShowEditor(false)} />
      )}
    </>
  );
}
