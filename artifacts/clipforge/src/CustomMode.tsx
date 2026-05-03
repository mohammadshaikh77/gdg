import { useState, useRef, useCallback } from "react";
import VideoEditor from "./VideoEditor";

const API = "/proc";
const grad = "linear-gradient(135deg, #a855f7, #ec4899)";
const card: React.CSSProperties = {
  background: "rgba(255,255,255,0.05)",
  border: "1px solid rgba(255,255,255,0.1)",
  borderRadius: 20,
  padding: 32,
};

type ImageItem = { id: string; file: File; preview: string };
type JobState = { status: string; progress: number; message: string; video_file: string | null; duration: number | null; error: string | null };

const VOICE_OPTIONS = [
  { value: "deep_male", label: "🎙️ Deep Male (Dark narrator)" },
  { value: "female",    label: "👩 Female (Smooth & clear)" },
  { value: "british",   label: "🇬🇧 British Male (Authoritative)" },
  { value: "child",     label: "👧 Child Voice (Eerie horror)" },
];

export default function CustomMode() {
  const [images, setImages]   = useState<ImageItem[]>([]);
  const [script, setScript]   = useState("");
  const [voice, setVoice]     = useState("deep_male");
  const [jobId, setJobId]     = useState<string | null>(null);
  const [job, setJob]         = useState<JobState | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError]     = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const [showEditor, setShowEditor] = useState(false);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const addFiles = useCallback((files: FileList | File[]) => {
    const arr = Array.from(files).filter(f => f.type.startsWith("image/"));
    if (!arr.length) return;
    const items: ImageItem[] = arr.map(f => ({
      id: Math.random().toString(36).slice(2),
      file: f,
      preview: URL.createObjectURL(f),
    }));
    setImages(prev => [...prev, ...items]);
  }, []);

  const removeImage = (id: string) =>
    setImages(prev => prev.filter(img => img.id !== id));

  const moveUp = (idx: number) => {
    if (idx === 0) return;
    setImages(prev => {
      const a = [...prev];
      [a[idx - 1], a[idx]] = [a[idx], a[idx - 1]];
      return a;
    });
  };

  const moveDown = (idx: number) => {
    setImages(prev => {
      if (idx >= prev.length - 1) return prev;
      const a = [...prev];
      [a[idx], a[idx + 1]] = [a[idx + 1], a[idx]];
      return a;
    });
  };

  const startPolling = (id: string) => {
    if (pollRef.current) clearInterval(pollRef.current);
    pollRef.current = setInterval(async () => {
      try {
        const r = await fetch(`${API}/api/custom/status/${id}`);
        const d: JobState = await r.json();
        setJob(d);
        if (d.status === "done" || d.status === "error") {
          clearInterval(pollRef.current!);
          setLoading(false);
          if (d.status === "error") setError(d.error || "Generation failed.");
        }
      } catch { /* ignore */ }
    }, 1500);
  };

  const handleGenerate = async () => {
    if (!images.length) { setError("Upload at least one image."); return; }
    if (!script.trim()) { setError("Enter your narration script."); return; }
    setError(null); setLoading(true); setJob(null); setJobId(null);

    const fd = new FormData();
    fd.append("script", script.trim());
    fd.append("voice", voice);
    images.forEach(img => fd.append("images", img.file));

    try {
      const r = await fetch(`${API}/api/custom/generate`, { method: "POST", body: fd });
      const d = await r.json();
      if (d.error) { setError(d.error); setLoading(false); return; }
      setJobId(d.job_id);
      setJob({ status: "pending", progress: 0, message: "Starting…", video_file: null, duration: null, error: null });
      startPolling(d.job_id);
    } catch (e: any) { setError("Failed to connect: " + e.message); setLoading(false); }
  };

  const reset = () => {
    if (pollRef.current) clearInterval(pollRef.current);
    setImages([]); setScript(""); setJobId(null); setJob(null); setError(null); setLoading(false);
  };

  const isDone = job?.status === "done" && !!job.video_file;
  const isProcessing = loading && job && !isDone && job?.status !== "error";

  const statusLabel: Record<string, string> = {
    voice: "Generating voiceover",
    images: "Processing images",
    clips: "Building clips",
    merging: "Merging with transitions",
    audio: "Adding audio",
    subtitles: "Burning subtitles",
    done: "Complete",
  };

  return (
    <>
      {/* Hero */}
      <div style={{ textAlign: "center", marginBottom: 48 }}>
        <div style={{ display: "inline-block", padding: "6px 18px", borderRadius: 999, background: "rgba(168,85,247,0.15)", border: "1px solid rgba(168,85,247,0.3)", fontSize: 13, color: "#c084fc", marginBottom: 16, fontWeight: 600 }}>
          NEW MODE
        </div>
        <h1 style={{ fontSize: "clamp(1.8rem,5vw,3rem)", fontWeight: 900, lineHeight: 1.1, marginBottom: 16 }}>
          Bring Your Own Images<br />
          <span style={{ background: grad, WebkitBackgroundClip: "text", WebkitTextFillColor: "transparent" }}>
            We Do the Rest
          </span>
        </h1>
        <p style={{ color: "#9ca3af", fontSize: 16, maxWidth: 540, margin: "0 auto", lineHeight: 1.7 }}>
          Upload your images in order, type your narration, pick a voice — and get back a polished Short with voiceover, subtitles, and fade transitions.
        </p>
      </div>

      {!isDone && (
        <>
          {/* Step 1: Images */}
          <div style={{ ...card, marginBottom: 24 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 20 }}>
              <div style={{ width: 28, height: 28, borderRadius: "50%", background: grad, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 13, fontWeight: 700 }}>1</div>
              <h2 style={{ fontSize: 17, fontWeight: 700 }}>Upload Images <span style={{ color: "#6b7280", fontWeight: 400, fontSize: 14 }}>— in the order they should appear</span></h2>
            </div>

            {/* Drop zone */}
            <div
              onClick={() => fileRef.current?.click()}
              onDragOver={e => { e.preventDefault(); setDragging(true); }}
              onDragLeave={() => setDragging(false)}
              onDrop={e => { e.preventDefault(); setDragging(false); addFiles(e.dataTransfer.files); }}
              style={{
                border: `2px dashed ${dragging ? "#a855f7" : "rgba(255,255,255,0.15)"}`,
                borderRadius: 14, padding: "32px 20px", textAlign: "center",
                cursor: "pointer", transition: "all 0.2s",
                background: dragging ? "rgba(168,85,247,0.08)" : "transparent",
                marginBottom: images.length ? 20 : 0,
              }}
            >
              <div style={{ fontSize: 36, marginBottom: 8 }}>🖼️</div>
              <p style={{ color: "#9ca3af", fontSize: 14, marginBottom: 4 }}>
                <span style={{ color: "#c084fc", fontWeight: 600 }}>Click to browse</span> or drag & drop images here
              </p>
              <p style={{ color: "#4b5563", fontSize: 12 }}>JPG, PNG, WebP — upload as many as your story needs</p>
              <input
                ref={fileRef} type="file" accept="image/*" multiple style={{ display: "none" }}
                onChange={e => { addFiles(e.target.files!); e.target.value = ""; }}
              />
            </div>

            {/* Image thumbnails */}
            {images.length > 0 && (
              <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                {images.map((img, idx) => (
                  <div key={img.id} style={{ display: "flex", alignItems: "center", gap: 12, background: "rgba(255,255,255,0.04)", borderRadius: 12, padding: "10px 14px" }}>
                    {/* Order badge */}
                    <div style={{ width: 28, height: 28, borderRadius: "50%", background: "rgba(168,85,247,0.3)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 12, fontWeight: 700, color: "#c084fc", flexShrink: 0 }}>
                      {idx + 1}
                    </div>
                    {/* Thumbnail */}
                    <img src={img.preview} alt="" style={{ width: 56, height: 56, objectFit: "cover", borderRadius: 8, flexShrink: 0 }} />
                    {/* Filename */}
                    <span style={{ flex: 1, fontSize: 13, color: "#d1d5db", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {img.file.name}
                    </span>
                    <span style={{ fontSize: 11, color: "#6b7280", flexShrink: 0 }}>
                      {(img.file.size / 1024).toFixed(0)} KB
                    </span>
                    {/* Reorder buttons */}
                    <div style={{ display: "flex", flexDirection: "column", gap: 2, flexShrink: 0 }}>
                      <button onClick={() => moveUp(idx)} disabled={idx === 0}
                        style={{ width: 24, height: 20, border: "none", borderRadius: 4, cursor: idx === 0 ? "not-allowed" : "pointer", background: "rgba(255,255,255,0.08)", color: idx === 0 ? "#374151" : "#9ca3af", fontSize: 10 }}>▲</button>
                      <button onClick={() => moveDown(idx)} disabled={idx === images.length - 1}
                        style={{ width: 24, height: 20, border: "none", borderRadius: 4, cursor: idx === images.length - 1 ? "not-allowed" : "pointer", background: "rgba(255,255,255,0.08)", color: idx === images.length - 1 ? "#374151" : "#9ca3af", fontSize: 10 }}>▼</button>
                    </div>
                    {/* Remove */}
                    <button onClick={() => removeImage(img.id)}
                      style={{ width: 28, height: 28, border: "none", borderRadius: 6, cursor: "pointer", background: "rgba(239,68,68,0.15)", color: "#f87171", fontSize: 14, flexShrink: 0 }}>✕</button>
                  </div>
                ))}
                <button onClick={() => fileRef.current?.click()}
                  style={{ padding: "10px", borderRadius: 10, border: "1px dashed rgba(168,85,247,0.4)", background: "transparent", color: "#a855f7", cursor: "pointer", fontSize: 13, fontWeight: 600 }}>
                  + Add More Images
                </button>
              </div>
            )}
          </div>

          {/* Step 2: Script */}
          <div style={{ ...card, marginBottom: 24 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 16 }}>
              <div style={{ width: 28, height: 28, borderRadius: "50%", background: grad, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 13, fontWeight: 700 }}>2</div>
              <h2 style={{ fontSize: 17, fontWeight: 700 }}>Your Narration Script</h2>
            </div>
            <textarea
              value={script}
              onChange={e => setScript(e.target.value)}
              placeholder="Type the full narration for your video here. The voice will read this aloud while your images play in order.&#10;&#10;Example: 'It started in 1972, when three hikers vanished without a trace. The only thing left behind was a single boot…'"
              rows={8}
              style={{
                width: "100%", background: "rgba(0,0,0,0.3)", border: "1px solid rgba(255,255,255,0.1)",
                borderRadius: 12, padding: "14px 16px", color: "#fff", fontSize: 14, outline: "none",
                resize: "vertical", lineHeight: 1.7, boxSizing: "border-box",
              }}
            />
            <p style={{ fontSize: 12, color: "#4b5563", marginTop: 8 }}>
              {script.trim().split(/\s+/).filter(Boolean).length} words
              {script.trim().split(/\s+/).filter(Boolean).length > 0 && (
                <span> · ~{Math.round(script.trim().split(/\s+/).filter(Boolean).length / 2.3)}s read time</span>
              )}
            </p>
          </div>

          {/* Step 3: Voice */}
          <div style={{ ...card, marginBottom: 32 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 16 }}>
              <div style={{ width: 28, height: 28, borderRadius: "50%", background: grad, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 13, fontWeight: 700 }}>3</div>
              <h2 style={{ fontSize: 17, fontWeight: 700 }}>Voice Style</h2>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill,minmax(220px,1fr))", gap: 10 }}>
              {VOICE_OPTIONS.map(opt => (
                <button key={opt.value} onClick={() => setVoice(opt.value)} style={{
                  padding: "12px 16px", borderRadius: 12, border: `1px solid ${voice === opt.value ? "#a855f7" : "rgba(255,255,255,0.08)"}`,
                  background: voice === opt.value ? "rgba(168,85,247,0.2)" : "transparent",
                  color: voice === opt.value ? "#d8b4fe" : "#9ca3af", cursor: "pointer",
                  fontWeight: 600, fontSize: 13, textAlign: "left", transition: "all 0.15s",
                }}>
                  {opt.label}
                </button>
              ))}
            </div>
          </div>
        </>
      )}

      {/* Error */}
      {error && (
        <div style={{ background: "rgba(239,68,68,0.1)", border: "1px solid rgba(239,68,68,0.3)", borderRadius: 16, padding: 20, marginBottom: 24 }}>
          <p style={{ fontWeight: 600, color: "#fca5a5", marginBottom: 4 }}>Error</p>
          <p style={{ fontSize: 14, color: "#f87171" }}>{error}</p>
          <button onClick={() => setError(null)} style={{ marginTop: 8, fontSize: 13, color: "#a855f7", background: "none", border: "none", cursor: "pointer", textDecoration: "underline" }}>Dismiss</button>
        </div>
      )}

      {/* Generate button */}
      {!isDone && (
        <button
          onClick={handleGenerate}
          disabled={!!isProcessing}
          style={{
            width: "100%", padding: "18px", borderRadius: 16, border: "none",
            background: isProcessing ? "rgba(168,85,247,0.4)" : grad,
            color: "#fff", fontWeight: 700, fontSize: 17, cursor: isProcessing ? "not-allowed" : "pointer",
            marginBottom: 32, letterSpacing: "0.02em", boxShadow: isProcessing ? "none" : "0 0 30px rgba(168,85,247,0.4)",
          }}
        >
          {isProcessing ? "⏳ Generating your video…" : "🎬 Generate Video"}
        </button>
      )}

      {/* Progress */}
      {isProcessing && job && (
        <div style={{ ...card, marginBottom: 32 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 20 }}>
            <h2 style={{ fontWeight: 700, fontSize: 18 }}>Building Your Video</h2>
            <span style={{ fontSize: 13, color: "#c084fc", fontWeight: 600 }}>{job.progress}%</span>
          </div>

          {/* Progress bar */}
          <div style={{ height: 8, borderRadius: 99, background: "rgba(255,255,255,0.08)", overflow: "hidden", marginBottom: 20 }}>
            <div style={{ height: "100%", borderRadius: 99, background: grad, width: `${job.progress}%`, transition: "width 0.5s ease" }} />
          </div>

          {/* Steps */}
          {(["voice","images","clips","merging","audio","subtitles"] as const).map(step => {
            const idx = ["voice","images","clips","merging","audio","subtitles"].indexOf(step);
            const progressMap: Record<string,number> = { voice:5, images:20, clips:35, merging:55, audio:70, subtitles:82 };
            const done = job.progress > progressMap[step];
            const active = job.status === step;
            return (
              <div key={step} style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 10, opacity: done || active ? 1 : 0.35 }}>
                <div style={{ width: 22, height: 22, borderRadius: "50%", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 11, fontWeight: 700, background: done ? "rgba(74,222,128,0.2)" : active ? "rgba(168,85,247,0.3)" : "rgba(255,255,255,0.06)", color: done ? "#4ade80" : active ? "#c084fc" : "#6b7280", flexShrink: 0 }}>
                  {done ? "✓" : idx + 1}
                </div>
                <span style={{ fontSize: 13, color: done ? "#4ade80" : active ? "#e5e7eb" : "#6b7280", fontWeight: active ? 600 : 400 }}>
                  {statusLabel[step]}
                </span>
                {active && <span style={{ fontSize: 11, color: "#a855f7", animation: "pulse 1.5s infinite" }}>●</span>}
              </div>
            );
          })}

          <p style={{ fontSize: 13, color: "#9ca3af", fontStyle: "italic", marginTop: 12 }}>{job.message}</p>
        </div>
      )}

      {/* Result */}
      {isDone && job && jobId && (
        <div style={{ ...card }}>
          <div style={{ textAlign: "center", marginBottom: 28 }}>
            <div style={{ fontSize: 48, marginBottom: 8 }}>🎉</div>
            <h2 style={{ fontSize: 22, fontWeight: 800, marginBottom: 6 }}>Your Video is Ready!</h2>
            <p style={{ color: "#9ca3af", fontSize: 14 }}>
              {images.length} image{images.length > 1 ? "s" : ""} · {job.duration}s · {VOICE_OPTIONS.find(v => v.value === voice)?.label}
            </p>
          </div>

          <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
            <a
              href={`${API}/custom-media/${job.video_file}`}
              download={`clipforge_custom_${jobId}.mp4`}
              style={{
                flex: 1, minWidth: 200, display: "block", padding: "16px", borderRadius: 14,
                background: grad, color: "#fff", fontWeight: 700, fontSize: 15,
                textAlign: "center", textDecoration: "none", boxShadow: "0 0 24px rgba(168,85,247,0.4)",
              }}
            >
              ⬇️ Download MP4
            </a>
            <button onClick={() => setShowEditor(true)} style={{
              flex: 1, minWidth: 160, padding: "16px", borderRadius: 14, border: "1px solid rgba(168,85,247,0.4)",
              background: "rgba(168,85,247,0.12)", color: "#d8b4fe", fontWeight: 600, fontSize: 15, cursor: "pointer",
            }}>
              ✂️ Edit Clips
            </button>
            <button onClick={reset} style={{
              flex: 1, minWidth: 160, padding: "16px", borderRadius: 14, border: "1px solid rgba(255,255,255,0.1)",
              background: "transparent", color: "#9ca3af", fontWeight: 600, fontSize: 15, cursor: "pointer",
            }}>
              + Make Another
            </button>
          </div>
        </div>
      )}

      {showEditor && jobId && (
        <VideoEditor mode="custom" jobId={jobId} onClose={() => setShowEditor(false)} />
      )}
    </>
  );
}
