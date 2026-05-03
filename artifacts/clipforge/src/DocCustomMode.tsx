import { useState, useRef, useCallback, useEffect } from "react";
import VideoEditor from "./VideoEditor";

const API = "/proc";
const grad = "linear-gradient(135deg, #06b6d4, #0ea5e9)";
const card: React.CSSProperties = {
  background: "rgba(255,255,255,0.05)",
  border: "1px solid rgba(255,255,255,0.1)",
  borderRadius: 20,
  padding: 32,
};

const VIDEO_EXTS = ["mp4", "mov", "avi", "mkv", "webm", "m4v", "wmv"];

type MediaItem = {
  id: string;
  file: File;
  preview: string | null;   // URL for images, null for videos
  type: "image" | "video";
};

type JobState = {
  status: string;
  progress: number;
  message: string;
  video_file: string | null;
  duration: number | null;
  error: string | null;
};

const VOICE_OPTIONS = [
  { value: "narrator",      label: "🎙️ Documentary Narrator",  desc: "Deep American male, classic doc style" },
  { value: "deep_male",     label: "🔊 Deep Male",             desc: "Rich & authoritative (Christopher)" },
  { value: "female",        label: "👩 Female",                desc: "Clear & engaging (Jenny)" },
  { value: "british",       label: "🇬🇧 British Male",          desc: "Polished BBC accent (Ryan)" },
  { value: "indian_male",   label: "🇮🇳 Indian Male",           desc: "Natural Indian accent, Hinglish ready (Prabhat)" },
  { value: "indian_female", label: "🇮🇳 Indian Female",         desc: "Warm Indian accent, Hinglish ready (Neerja)" },
];

const STATUS_STEPS = [
  { key: "voice",     label: "Generating voiceover",         pct: 5  },
  { key: "media",     label: "Processing segments",          pct: 20 },
  { key: "merging",   label: "Cinematic transitions",        pct: 60 },
  { key: "music",     label: "Synthesising background music",pct: 74 },
  { key: "audio",     label: "Color grade + audio mix",      pct: 72 },
  { key: "subtitles", label: "Burning subtitles",            pct: 85 },
  { key: "cards",     label: "Intro & outro title cards",    pct: 90 },
];

const MUSIC_STYLES = [
  { value: "none",        emoji: "🔇", label: "No Music",     desc: "Narration only, no background" },
  { value: "dramatic",    emoji: "🎻", label: "Dramatic",     desc: "Deep orchestral drone with reverb" },
  { value: "uplifting",   emoji: "🌅", label: "Uplifting",    desc: "Bright major-key, inspiring feel" },
  { value: "suspenseful", emoji: "😰", label: "Suspenseful",  desc: "Dissonant tones, building tension" },
  { value: "ambient",     emoji: "🌊", label: "Ambient",      desc: "Soft peaceful pad, calm & minimal" },
  { value: "epic",        emoji: "⚡", label: "Epic",         desc: "Powerful multi-layer orchestral" },
  { value: "mysterious",  emoji: "🌌", label: "Mysterious",   desc: "Dark wavering, enigmatic atmosphere" },
];

function isVideo(file: File): boolean {
  const ext = file.name.split(".").pop()?.toLowerCase() || "";
  return VIDEO_EXTS.includes(ext);
}

export default function DocCustomMode() {
  const [media, setMedia]           = useState<MediaItem[]>([]);
  const [script, setScript]         = useState("");
  const [voice, setVoice]           = useState("narrator");
  const [chaptersOn, setChaptersOn] = useState(false);
  const [chapterTitles, setChapterTitles] = useState<Record<string, string>>({});
  const [musicStyle, setMusicStyle]     = useState("none");
  const [musicVolume, setMusicVolume]   = useState(0.28);
  const [previewPlaying, setPreviewPlaying]     = useState<string | null>(null);
  const [previewLoading, setPreviewLoading]     = useState<string | null>(null);
  const [voicePlaying, setVoicePlaying]         = useState<string | null>(null);
  const [voiceLoading, setVoiceLoading]         = useState<string | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  useEffect(() => () => { audioRef.current?.pause(); }, []);

  const _playAudio = useCallback((
    url: string,
    id: string,
    setPlaying: (v: string | null) => void,
    setLoading: (v: string | null) => void,
    currentPlaying: string | null,
    clearOther: () => void,
  ) => {
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current = null;
      if (currentPlaying === id) { setPlaying(null); return; }
    }
    clearOther();
    setLoading(id);
    const audio = new Audio(url);
    audioRef.current = audio;
    audio.volume = 0.85;
    audio.oncanplaythrough = () => { setLoading(null); setPlaying(id); };
    audio.onended = () => setPlaying(null);
    audio.onerror = () => { setLoading(null); setPlaying(null); };
    audio.play().catch(() => { setLoading(null); setPlaying(null); });
  }, []);

  const playMusicPreview = useCallback((style: string) => {
    _playAudio(
      `${API}/api/doc-custom/music-preview/${style}`,
      style,
      setPreviewPlaying,
      setPreviewLoading,
      previewPlaying,
      () => setVoicePlaying(null),
    );
  }, [_playAudio, previewPlaying]);

  const playVoicePreview = useCallback((voiceId: string) => {
    _playAudio(
      `${API}/api/doc-custom/voice-preview/${voiceId}`,
      voiceId,
      setVoicePlaying,
      setVoiceLoading,
      voicePlaying,
      () => setPreviewPlaying(null),
    );
  }, [_playAudio, voicePlaying]);

  const stopAll = useCallback(() => {
    audioRef.current?.pause();
    audioRef.current = null;
    setPreviewPlaying(null);
    setVoicePlaying(null);
  }, []);
  const [showIntro, setShowIntro]     = useState(false);
  const [introTitle, setIntroTitle]   = useState("");
  const [introSub, setIntroSub]       = useState("");
  const [showOutro, setShowOutro]     = useState(false);
  const [outroText, setOutroText]     = useState("");
  const [jobId, setJobId]           = useState<string | null>(null);
  const [job, setJob]               = useState<JobState | null>(null);
  const [loading, setLoading]       = useState(false);
  const [error, setError]           = useState<string | null>(null);
  const [dragging, setDragging]     = useState(false);
  const [showEditor, setShowEditor] = useState(false);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const addFiles = useCallback((files: FileList | File[]) => {
    const arr = Array.from(files).filter(f =>
      f.type.startsWith("image/") || f.type.startsWith("video/") ||
      VIDEO_EXTS.includes(f.name.split(".").pop()?.toLowerCase() || "")
    );
    if (!arr.length) return;
    const items: MediaItem[] = arr.map(f => {
      const vid = isVideo(f);
      return {
        id: Math.random().toString(36).slice(2),
        file: f,
        preview: vid ? null : URL.createObjectURL(f),
        type: vid ? "video" : "image",
      };
    });
    setMedia(prev => [...prev, ...items]);
  }, []);

  const remove = (id: string) => setMedia(prev => prev.filter(m => m.id !== id));

  const moveUp = (idx: number) => {
    if (idx === 0) return;
    setMedia(prev => { const a = [...prev]; [a[idx-1], a[idx]] = [a[idx], a[idx-1]]; return a; });
  };
  const moveDown = (idx: number) => {
    setMedia(prev => {
      if (idx >= prev.length - 1) return prev;
      const a = [...prev]; [a[idx], a[idx+1]] = [a[idx+1], a[idx]]; return a;
    });
  };

  const startPolling = (id: string) => {
    if (pollRef.current) clearInterval(pollRef.current);
    pollRef.current = setInterval(async () => {
      try {
        const r = await fetch(`${API}/api/doc-custom/status/${id}`);
        const d: JobState = await r.json();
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
    if (!media.length) { setError("Upload at least one image or video clip."); return; }
    if (!script.trim()) { setError("Enter your narration script."); return; }
    setError(null); setLoading(true); setJob(null); setJobId(null);

    // Build chapter titles array aligned to media order
    const titlesArray = chaptersOn
      ? media.map(m => chapterTitles[m.id] || "")
      : media.map(() => "");

    const fd = new FormData();
    fd.append("script", script.trim());
    fd.append("voice", voice);
    fd.append("chapter_titles", JSON.stringify(titlesArray));
    fd.append("music_style", musicStyle);
    fd.append("music_volume", String(musicVolume));
    fd.append("intro_title",    showIntro ? introTitle.trim()  : "");
    fd.append("intro_subtitle", showIntro ? introSub.trim()    : "");
    fd.append("outro_text",     showOutro ? outroText.trim()   : "");
    media.forEach(m => fd.append("files", m.file));

    try {
      const r = await fetch(`${API}/api/doc-custom/generate`, { method: "POST", body: fd });
      const d = await r.json();
      if (d.error) { setError(d.error); setLoading(false); return; }
      setJobId(d.job_id);
      setJob({ status: "pending", progress: 0, message: "Starting…", video_file: null, duration: null, error: null });
      startPolling(d.job_id);
    } catch (e: any) { setError("Failed: " + e.message); setLoading(false); }
  };

  const reset = () => {
    if (pollRef.current) clearInterval(pollRef.current);
    setMedia([]); setScript(""); setChapterTitles({});
    setJobId(null); setJob(null); setError(null); setLoading(false);
  };

  const isDone = job?.status === "done" && !!job.video_file;
  const isProcessing = loading && job && !isDone && job?.status !== "error";

  const wordCount = script.trim().split(/\s+/).filter(Boolean).length;
  const estSecs = Math.round(wordCount / 2.3);
  const estMin = (estSecs / 60).toFixed(1);

  return (
    <>
      {/* Hero */}
      <div style={{ textAlign: "center", marginBottom: 48 }}>
        <div style={{ display: "inline-flex", alignItems: "center", gap: 8, padding: "6px 18px", borderRadius: 999, background: "rgba(6,182,212,0.15)", border: "1px solid rgba(6,182,212,0.3)", fontSize: 13, color: "#22d3ee", marginBottom: 16, fontWeight: 600 }}>
          🎬 DOC STUDIO
        </div>
        <h1 style={{ fontSize: "clamp(1.8rem,5vw,3rem)", fontWeight: 900, lineHeight: 1.1, marginBottom: 16 }}>
          Your Footage + Your Script<br />
          <span style={{ background: grad, WebkitBackgroundClip: "text", WebkitTextFillColor: "transparent" }}>
            Professional Documentary
          </span>
        </h1>
        <p style={{ color: "#9ca3af", fontSize: 16, maxWidth: 560, margin: "0 auto", lineHeight: 1.7 }}>
          Upload your images and video clips in order, write your narration — get back a landscape 1280×720 documentary with voiceover, cinematic transitions, color grade, and subtitles.
        </p>
        <div style={{ display: "flex", gap: 12, justifyContent: "center", marginTop: 16, flexWrap: "wrap" }}>
          {["🖼️ Images", "🎥 Video Clips", "🎙️ AI Voiceover", "🏷️ Chapter Titles", "🎞️ Cinematic Grade", "📝 Subtitles"].map(f => (
            <span key={f} style={{ padding: "4px 12px", borderRadius: 999, background: "rgba(6,182,212,0.1)", border: "1px solid rgba(6,182,212,0.2)", color: "#67e8f9", fontSize: 12, fontWeight: 600 }}>{f}</span>
          ))}
        </div>
      </div>

      {!isDone && (
        <>
          {/* Step 1: Upload media */}
          <div style={{ ...card, marginBottom: 24 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 20 }}>
              <div style={{ width: 28, height: 28, borderRadius: "50%", background: grad, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 13, fontWeight: 700 }}>1</div>
              <h2 style={{ fontSize: 17, fontWeight: 700 }}>Upload Footage & Images <span style={{ color: "#6b7280", fontWeight: 400, fontSize: 14 }}>— in scene order</span></h2>
            </div>

            {/* Drop zone */}
            <div
              onClick={() => fileRef.current?.click()}
              onDragOver={e => { e.preventDefault(); setDragging(true); }}
              onDragLeave={() => setDragging(false)}
              onDrop={e => { e.preventDefault(); setDragging(false); addFiles(e.dataTransfer.files); }}
              style={{
                border: `2px dashed ${dragging ? "#06b6d4" : "rgba(255,255,255,0.15)"}`,
                borderRadius: 14, padding: "32px 20px", textAlign: "center", cursor: "pointer",
                transition: "all 0.2s", background: dragging ? "rgba(6,182,212,0.06)" : "transparent",
                marginBottom: media.length ? 20 : 0,
              }}
            >
              <div style={{ fontSize: 36, marginBottom: 8 }}>🎬</div>
              <p style={{ color: "#9ca3af", fontSize: 14, marginBottom: 4 }}>
                <span style={{ color: "#22d3ee", fontWeight: 600 }}>Click to browse</span> or drag & drop here
              </p>
              <p style={{ color: "#4b5563", fontSize: 12 }}>Images (JPG/PNG/WebP) + Video clips (MP4/MOV/AVI/MKV) — mix freely</p>
              <input
                ref={fileRef} type="file"
                accept="image/*,video/*,.mp4,.mov,.avi,.mkv,.webm,.m4v"
                multiple style={{ display: "none" }}
                onChange={e => { addFiles(e.target.files!); e.target.value = ""; }}
              />
            </div>

            {/* Media list */}
            {media.length > 0 && (
              <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                {media.map((item, idx) => (
                  <div key={item.id} style={{ display: "flex", alignItems: "center", gap: 12, background: "rgba(255,255,255,0.04)", borderRadius: 12, padding: "10px 14px" }}>
                    {/* Scene number */}
                    <div style={{ width: 28, height: 28, borderRadius: "50%", background: item.type === "video" ? "rgba(6,182,212,0.3)" : "rgba(168,85,247,0.3)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 12, fontWeight: 700, color: item.type === "video" ? "#22d3ee" : "#c084fc", flexShrink: 0 }}>
                      {idx + 1}
                    </div>

                    {/* Thumbnail / icon */}
                    {item.type === "image" && item.preview ? (
                      <img src={item.preview} alt="" style={{ width: 72, height: 40, objectFit: "cover", borderRadius: 6, flexShrink: 0 }} />
                    ) : (
                      <div style={{ width: 72, height: 40, borderRadius: 6, background: "rgba(6,182,212,0.15)", display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0, fontSize: 20 }}>🎥</div>
                    )}

                    {/* File info */}
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <p style={{ fontSize: 13, color: "#d1d5db", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", marginBottom: 2 }}>{item.file.name}</p>
                      <span style={{ fontSize: 11, padding: "1px 8px", borderRadius: 999, fontWeight: 600, background: item.type === "video" ? "rgba(6,182,212,0.15)" : "rgba(168,85,247,0.15)", color: item.type === "video" ? "#22d3ee" : "#c084fc" }}>
                        {item.type === "video" ? "VIDEO" : "IMAGE"}
                      </span>
                      <span style={{ fontSize: 11, color: "#4b5563", marginLeft: 8 }}>{(item.file.size / 1024 / 1024).toFixed(1)} MB</span>
                    </div>

                    {/* Reorder */}
                    <div style={{ display: "flex", flexDirection: "column", gap: 2, flexShrink: 0 }}>
                      <button onClick={() => moveUp(idx)} disabled={idx === 0} style={{ width: 24, height: 20, border: "none", borderRadius: 4, cursor: idx === 0 ? "not-allowed" : "pointer", background: "rgba(255,255,255,0.08)", color: idx === 0 ? "#374151" : "#9ca3af", fontSize: 10 }}>▲</button>
                      <button onClick={() => moveDown(idx)} disabled={idx === media.length - 1} style={{ width: 24, height: 20, border: "none", borderRadius: 4, cursor: idx === media.length - 1 ? "not-allowed" : "pointer", background: "rgba(255,255,255,0.08)", color: idx === media.length - 1 ? "#374151" : "#9ca3af", fontSize: 10 }}>▼</button>
                    </div>

                    {/* Remove */}
                    <button onClick={() => remove(item.id)} style={{ width: 28, height: 28, border: "none", borderRadius: 6, cursor: "pointer", background: "rgba(239,68,68,0.15)", color: "#f87171", fontSize: 14, flexShrink: 0 }}>✕</button>
                  </div>
                ))}
                <button onClick={() => fileRef.current?.click()} style={{ padding: "10px", borderRadius: 10, border: "1px dashed rgba(6,182,212,0.4)", background: "transparent", color: "#06b6d4", cursor: "pointer", fontSize: 13, fontWeight: 600 }}>
                  + Add More Footage
                </button>
              </div>
            )}
          </div>

          {/* Step 2: Script */}
          <div style={{ ...card, marginBottom: 24 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 16 }}>
              <div style={{ width: 28, height: 28, borderRadius: "50%", background: grad, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 13, fontWeight: 700 }}>2</div>
              <h2 style={{ fontSize: 17, fontWeight: 700 }}>Narration Script</h2>
            </div>
            <textarea
              value={script}
              onChange={e => setScript(e.target.value)}
              placeholder={"Write your full documentary narration here. The voice will read this while your footage plays.\n\nThe script length determines the video duration — more words = longer video.\n\nExample: 'In the summer of 1969, humanity accomplished what many thought impossible. The Apollo 11 mission carried three astronauts toward the Moon, a journey that would change history forever...'"}
              rows={10}
              style={{ width: "100%", background: "rgba(0,0,0,0.3)", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 12, padding: "14px 16px", color: "#fff", fontSize: 14, outline: "none", resize: "vertical", lineHeight: 1.8, boxSizing: "border-box" }}
            />
            {wordCount > 0 && (
              <div style={{ display: "flex", gap: 20, marginTop: 10 }}>
                <span style={{ fontSize: 12, color: "#6b7280" }}>{wordCount} words</span>
                <span style={{ fontSize: 12, color: "#22d3ee", fontWeight: 600 }}>~{estSecs}s ({estMin} min) video</span>
                <span style={{ fontSize: 12, color: "#6b7280" }}>÷ {media.length || "?"} segments = ~{media.length ? Math.round(estSecs / media.length) : "?"}s each</span>
              </div>
            )}
          </div>

          {/* Step 3: Voice */}
          <div style={{ ...card, marginBottom: 24 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 16 }}>
              <div style={{ width: 28, height: 28, borderRadius: "50%", background: grad, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 13, fontWeight: 700 }}>3</div>
              <div>
                <h2 style={{ fontSize: 17, fontWeight: 700 }}>Narrator Voice</h2>
                <p style={{ fontSize: 12, color: "#6b7280", marginTop: 2 }}>Click ▶ to hear a sample before choosing</p>
              </div>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill,minmax(240px,1fr))", gap: 10 }}>
              {VOICE_OPTIONS.map(opt => {
                const isSelected = voice === opt.value;
                const isPlaying  = voicePlaying === opt.value;
                const isLoading  = voiceLoading === opt.value;
                return (
                  <div key={opt.value} style={{
                    borderRadius: 12,
                    border: `1px solid ${isSelected ? "#06b6d4" : "rgba(255,255,255,0.08)"}`,
                    background: isSelected ? "rgba(6,182,212,0.15)" : "transparent",
                    transition: "all 0.15s",
                    overflow: "hidden",
                  }}>
                    {/* Top row — click to select */}
                    <button onClick={() => setVoice(opt.value)} style={{
                      width: "100%", padding: "12px 16px",
                      background: "none", border: "none", cursor: "pointer",
                      textAlign: "left",
                    }}>
                      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 3 }}>
                        <span style={{ color: isSelected ? "#22d3ee" : "#e5e7eb", fontWeight: 700, fontSize: 13 }}>{opt.label}</span>
                        {isSelected && <span style={{ fontSize: 10, color: "#06b6d4", fontWeight: 700 }}>✓</span>}
                      </div>
                      <p style={{ fontSize: 11, color: "#6b7280", margin: 0, lineHeight: 1.4 }}>{opt.desc}</p>
                    </button>

                    {/* Bottom row — preview button */}
                    <button
                      onClick={() => playVoicePreview(opt.value)}
                      style={{
                        width: "100%", padding: "7px 16px",
                        background: isPlaying ? "rgba(239,68,68,0.08)" : "rgba(6,182,212,0.05)",
                        border: "none",
                        borderTop: `1px solid ${isPlaying ? "rgba(239,68,68,0.25)" : "rgba(255,255,255,0.05)"}`,
                        color: isPlaying ? "#f87171" : "#4b9eba",
                        fontSize: 12, fontWeight: 600, cursor: "pointer",
                        display: "flex", alignItems: "center", gap: 6,
                        transition: "all 0.15s",
                      }}
                    >
                      {isLoading ? (
                        <>
                          <span style={{ display: "inline-block", width: 9, height: 9, borderRadius: "50%", border: "2px solid #22d3ee", borderTopColor: "transparent", animation: "spin 0.7s linear infinite" }} />
                          Generating sample…
                        </>
                      ) : isPlaying ? (
                        <>■ Stop preview</>
                      ) : (
                        <>▶ Hear this voice</>
                      )}
                    </button>
                  </div>
                );
              })}
            </div>

            {/* Voice now-playing banner */}
            {voicePlaying && (
              <div style={{ display: "flex", alignItems: "center", gap: 10, background: "rgba(6,182,212,0.06)", border: "1px solid rgba(6,182,212,0.18)", borderRadius: 10, padding: "9px 14px", marginTop: 12 }}>
                <div style={{ display: "flex", alignItems: "flex-end", gap: 2, height: 16 }}>
                  {[0.6,1,0.7,0.9,0.5,0.8,0.65].map((h, i) => (
                    <div key={i} style={{ width: 3, borderRadius: 2, background: "#06b6d4", height: `${h * 100}%`, animation: `eq${i % 3} 0.6s ease-in-out infinite alternate` }} />
                  ))}
                </div>
                <span style={{ fontSize: 13, color: "#22d3ee", fontWeight: 600 }}>
                  Now playing: {VOICE_OPTIONS.find(v => v.value === voicePlaying)?.label}
                </span>
                <button onClick={stopAll} style={{ marginLeft: "auto", background: "none", border: "none", color: "#f87171", cursor: "pointer", fontSize: 12, fontWeight: 700 }}>■ Stop</button>
              </div>
            )}
          </div>

          {/* Step 4: Chapter Titles (optional) */}
          <div style={{ ...card, marginBottom: 32 }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, marginBottom: chaptersOn && media.length ? 20 : 0 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                <div style={{ width: 28, height: 28, borderRadius: "50%", background: grad, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 13, fontWeight: 700 }}>4</div>
                <div>
                  <h2 style={{ fontSize: 17, fontWeight: 700 }}>Chapter Titles <span style={{ color: "#4b5563", fontWeight: 400, fontSize: 13 }}>— optional</span></h2>
                  {!chaptersOn && <p style={{ fontSize: 13, color: "#6b7280", marginTop: 2 }}>Big bold title cards appear on screen for the first 3 seconds of each scene</p>}
                </div>
              </div>
              {/* Toggle switch */}
              <button
                onClick={() => setChaptersOn(v => !v)}
                style={{
                  width: 52, height: 28, borderRadius: 99, border: "none", cursor: "pointer", flexShrink: 0,
                  background: chaptersOn ? "linear-gradient(135deg,#06b6d4,#0ea5e9)" : "rgba(255,255,255,0.1)",
                  position: "relative", transition: "background 0.2s",
                }}
                aria-label="Toggle chapter titles"
              >
                <span style={{
                  position: "absolute", top: 4, left: chaptersOn ? 28 : 4,
                  width: 20, height: 20, borderRadius: "50%", background: "#fff",
                  transition: "left 0.2s", display: "block",
                  boxShadow: "0 1px 4px rgba(0,0,0,0.4)",
                }} />
              </button>
            </div>

            {chaptersOn && media.length > 0 && (
              <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                <p style={{ fontSize: 13, color: "#6b7280", marginBottom: 4 }}>
                  Leave any title blank to skip the overlay for that segment.
                </p>
                {media.map((item, idx) => (
                  <div key={item.id} style={{ display: "flex", alignItems: "center", gap: 12 }}>
                    {/* Segment badge */}
                    <div style={{
                      width: 52, height: 30, borderRadius: 8, flexShrink: 0,
                      background: item.type === "video" ? "rgba(6,182,212,0.15)" : "rgba(168,85,247,0.15)",
                      display: "flex", alignItems: "center", justifyContent: "center",
                      fontSize: 11, fontWeight: 700,
                      color: item.type === "video" ? "#22d3ee" : "#c084fc",
                    }}>
                      {idx + 1} {item.type === "video" ? "🎥" : "🖼️"}
                    </div>
                    {/* Thumbnail */}
                    {item.type === "image" && item.preview
                      ? <img src={item.preview} alt="" style={{ width: 56, height: 32, objectFit: "cover", borderRadius: 6, flexShrink: 0 }} />
                      : <div style={{ width: 56, height: 32, borderRadius: 6, background: "rgba(6,182,212,0.1)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 14, flexShrink: 0 }}>🎥</div>
                    }
                    {/* Title input */}
                    <input
                      type="text"
                      value={chapterTitles[item.id] || ""}
                      onChange={e => setChapterTitles(prev => ({ ...prev, [item.id]: e.target.value }))}
                      placeholder={`Chapter ${idx + 1} title… (e.g. "The Beginning")`}
                      maxLength={60}
                      style={{
                        flex: 1, background: "rgba(0,0,0,0.3)",
                        border: `1px solid ${chapterTitles[item.id] ? "rgba(6,182,212,0.4)" : "rgba(255,255,255,0.08)"}`,
                        borderRadius: 10, padding: "9px 14px",
                        color: "#fff", fontSize: 14, outline: "none",
                      }}
                    />
                    {chapterTitles[item.id] && (
                      <div style={{
                        padding: "4px 10px", borderRadius: 8,
                        background: "rgba(6,182,212,0.1)", border: "1px solid rgba(6,182,212,0.2)",
                        color: "#22d3ee", fontSize: 11, fontWeight: 600, flexShrink: 0,
                      }}>
                        ✓
                      </div>
                    )}
                  </div>
                ))}

                {/* Preview example */}
                <div style={{ marginTop: 8, borderRadius: 12, overflow: "hidden", border: "1px solid rgba(6,182,212,0.2)", position: "relative" }}>
                  <div style={{ background: "#0f172a", padding: "16px 20px", position: "relative", aspectRatio: "16/4", display: "flex", alignItems: "center", justifyContent: "center" }}>
                    <div style={{ position: "absolute", inset: 0, background: "rgba(0,0,0,0.72)", display: "flex", alignItems: "center", justifyContent: "center" }}>
                      <div style={{ textAlign: "center" }}>
                        <div style={{ width: "100%", height: 3, background: "#06b6d4", marginBottom: 10 }} />
                        <p style={{ fontSize: 18, fontWeight: 800, color: "#fff", textShadow: "2px 2px 6px rgba(0,0,0,0.9)", letterSpacing: "0.02em" }}>
                          {Object.values(chapterTitles).find(t => t) || "Chapter Title Preview"}
                        </p>
                      </div>
                    </div>
                    <p style={{ position: "absolute", bottom: 6, right: 10, fontSize: 10, color: "#4b5563" }}>preview — appears first 3s of scene</p>
                  </div>
                </div>
              </div>
            )}

            {chaptersOn && media.length === 0 && (
              <p style={{ fontSize: 13, color: "#6b7280", marginTop: 12 }}>Upload your footage above first, then come back to name each chapter.</p>
            )}
          </div>

          {/* Step 5: Background Music */}
          <div style={{ ...card, marginBottom: 32 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 20 }}>
              <div style={{ width: 28, height: 28, borderRadius: "50%", background: grad, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 13, fontWeight: 700 }}>5</div>
              <div>
                <h2 style={{ fontSize: 17, fontWeight: 700 }}>Background Music <span style={{ color: "#4b5563", fontWeight: 400, fontSize: 13 }}>— optional</span></h2>
                <p style={{ fontSize: 13, color: "#6b7280", marginTop: 2 }}>Synthesised cinematic music plays softly under your narration</p>
              </div>
            </div>

            {/* Style grid */}
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill,minmax(170px,1fr))", gap: 10, marginBottom: 20 }}>
              {MUSIC_STYLES.map(opt => {
                const isSelected = musicStyle === opt.value;
                const isPlaying  = previewPlaying === opt.value;
                const isLoading  = previewLoading === opt.value;
                const canPreview = opt.value !== "none";
                return (
                  <div key={opt.value} style={{
                    padding: "14px 12px", borderRadius: 14,
                    border: `1px solid ${isSelected ? "#06b6d4" : "rgba(255,255,255,0.07)"}`,
                    background: isSelected ? "rgba(6,182,212,0.12)" : "rgba(255,255,255,0.03)",
                    transition: "all 0.15s",
                    boxShadow: isSelected ? "0 0 0 1px rgba(6,182,212,0.4)" : "none",
                    display: "flex", flexDirection: "column",
                  }}>
                    {/* Clickable main area selects the style */}
                    <button onClick={() => setMusicStyle(opt.value)} style={{ background: "none", border: "none", cursor: "pointer", textAlign: "left", padding: 0, flex: 1 }}>
                      <div style={{ fontSize: 24, marginBottom: 6 }}>{opt.emoji}</div>
                      <div style={{ fontSize: 13, fontWeight: 700, color: isSelected ? "#22d3ee" : "#e5e7eb", marginBottom: 3 }}>{opt.label}</div>
                      <div style={{ fontSize: 11, color: "#6b7280", lineHeight: 1.4 }}>{opt.desc}</div>
                      {isSelected && canPreview && (
                        <div style={{ marginTop: 6, fontSize: 10, color: "#06b6d4", fontWeight: 600 }}>✓ SELECTED</div>
                      )}
                    </button>

                    {/* Preview button — only for music styles, not "No Music" */}
                    {canPreview && (
                      <button
                        onClick={e => { e.stopPropagation(); playMusicPreview(opt.value); }}
                        title={isPlaying ? "Stop preview" : "Preview 15 seconds"}
                        style={{
                          marginTop: 10, width: "100%", padding: "6px 0", borderRadius: 8,
                          border: `1px solid ${isPlaying ? "rgba(239,68,68,0.4)" : "rgba(6,182,212,0.25)"}`,
                          background: isPlaying ? "rgba(239,68,68,0.1)" : "rgba(6,182,212,0.07)",
                          color: isPlaying ? "#f87171" : "#22d3ee",
                          fontSize: 12, fontWeight: 600, cursor: "pointer",
                          display: "flex", alignItems: "center", justifyContent: "center", gap: 5,
                          transition: "all 0.15s",
                        }}
                      >
                        {isLoading ? (
                          <>
                            <span style={{ display: "inline-block", width: 10, height: 10, borderRadius: "50%", border: "2px solid #22d3ee", borderTopColor: "transparent", animation: "spin 0.7s linear infinite" }} />
                            Loading…
                          </>
                        ) : isPlaying ? (
                          <>■ Stop</>
                        ) : (
                          <>▶ Preview</>
                        )}
                      </button>
                    )}
                  </div>
                );
              })}
            </div>

            {/* Now-playing banner */}
            {previewPlaying && (
              <div style={{ display: "flex", alignItems: "center", gap: 10, background: "rgba(6,182,212,0.08)", border: "1px solid rgba(6,182,212,0.2)", borderRadius: 12, padding: "10px 16px", marginBottom: 16 }}>
                <div style={{ display: "flex", alignItems: "flex-end", gap: 2, height: 18 }}>
                  {[0.5,1,0.7,0.9,0.6,0.8,0.55].map((h, i) => (
                    <div key={i} style={{ width: 3, borderRadius: 2, background: "#06b6d4", height: `${h * 100}%`, animation: `eq${i % 3} 0.6s ease-in-out infinite alternate` }} />
                  ))}
                </div>
                <span style={{ fontSize: 13, color: "#22d3ee", fontWeight: 600 }}>
                  Now previewing: {MUSIC_STYLES.find(s => s.value === previewPlaying)?.label}
                </span>
                <span style={{ fontSize: 12, color: "#6b7280", marginLeft: "auto" }}>15 sec sample</span>
                <button onClick={() => { audioRef.current?.pause(); audioRef.current = null; setPreviewPlaying(null); }}
                  style={{ background: "none", border: "none", color: "#f87171", cursor: "pointer", fontSize: 13, fontWeight: 700 }}>■ Stop</button>
              </div>
            )}

            {/* Volume slider — only show when a music style is chosen */}
            {musicStyle !== "none" && (
              <div style={{ background: "rgba(6,182,212,0.06)", border: "1px solid rgba(6,182,212,0.15)", borderRadius: 14, padding: "18px 20px" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
                  <span style={{ fontSize: 13, fontWeight: 600, color: "#e5e7eb" }}>Music Volume</span>
                  <span style={{ fontSize: 13, color: "#22d3ee", fontWeight: 700 }}>{Math.round(musicVolume * 100)}%</span>
                </div>
                <input
                  type="range" min={5} max={65} step={5}
                  value={Math.round(musicVolume * 100)}
                  onChange={e => setMusicVolume(Number(e.target.value) / 100)}
                  style={{ width: "100%", accentColor: "#06b6d4", cursor: "pointer" }}
                />
                <div style={{ display: "flex", justifyContent: "space-between", marginTop: 6 }}>
                  <span style={{ fontSize: 11, color: "#4b5563" }}>5% (barely audible)</span>
                  <span style={{ fontSize: 11, color: "#4b5563" }}>65% (prominent)</span>
                </div>
                <p style={{ fontSize: 12, color: "#6b7280", marginTop: 10, fontStyle: "italic" }}>
                  Recommended 20–35% so narration always stays clearly audible on top.
                </p>

                {/* Visual equaliser preview bars */}
                <div style={{ display: "flex", alignItems: "flex-end", gap: 3, height: 32, marginTop: 14 }}>
                  {[0.4,0.7,0.5,0.9,0.6,0.8,0.45,0.75,0.55,0.85,0.5,0.65,0.4,0.7,0.6,0.8].map((h, i) => (
                    <div key={i} style={{
                      flex: 1, borderRadius: 2,
                      height: `${h * musicVolume * 2.5 * 100}%`,
                      background: `rgba(6,182,212,${0.4 + musicVolume * 0.6})`,
                      transition: "all 0.15s",
                      minHeight: 2,
                    }} />
                  ))}
                </div>
                <p style={{ fontSize: 10, color: "#4b5563", marginTop: 4, textAlign: "center" }}>visualised music level</p>
              </div>
            )}
          </div>

          {/* Step 6: Intro & Outro */}
          <div style={{ ...card, marginBottom: 32 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 24 }}>
              <div style={{ width: 28, height: 28, borderRadius: "50%", background: grad, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 13, fontWeight: 700 }}>6</div>
              <div>
                <h2 style={{ fontSize: 17, fontWeight: 700 }}>Intro & Outro Title Cards <span style={{ color: "#4b5563", fontWeight: 400, fontSize: 13 }}>— optional</span></h2>
                <p style={{ fontSize: 13, color: "#6b7280", marginTop: 2 }}>Cinematic black title screens at the start and end of your documentary</p>
              </div>
            </div>

            {/* INTRO */}
            <div style={{ background: "rgba(255,255,255,0.03)", borderRadius: 14, border: "1px solid rgba(255,255,255,0.07)", padding: "18px 20px", marginBottom: 14 }}>
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: showIntro ? 18 : 0 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  <span style={{ fontSize: 20 }}>🎬</span>
                  <div>
                    <p style={{ fontWeight: 700, fontSize: 14, color: "#e5e7eb" }}>Opening Title Card</p>
                    <p style={{ fontSize: 12, color: "#6b7280" }}>4-second black title screen before your footage</p>
                  </div>
                </div>
                <button onClick={() => setShowIntro(v => !v)} style={{ width: 52, height: 28, borderRadius: 99, border: "none", cursor: "pointer", flexShrink: 0, background: showIntro ? "linear-gradient(135deg,#06b6d4,#0ea5e9)" : "rgba(255,255,255,0.1)", position: "relative", transition: "background 0.2s" }}>
                  <span style={{ position: "absolute", top: 4, left: showIntro ? 28 : 4, width: 20, height: 20, borderRadius: "50%", background: "#fff", transition: "left 0.2s", display: "block", boxShadow: "0 1px 4px rgba(0,0,0,0.4)" }} />
                </button>
              </div>

              {showIntro && (
                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  <div>
                    <label style={{ fontSize: 12, color: "#9ca3af", fontWeight: 600, display: "block", marginBottom: 6 }}>DOCUMENTARY TITLE *</label>
                    <input
                      type="text" value={introTitle} onChange={e => setIntroTitle(e.target.value)}
                      placeholder='e.g. "The Lost City" or "NATURE UNTAMED"'
                      maxLength={50}
                      style={{ width: "100%", background: "rgba(0,0,0,0.35)", border: `1px solid ${introTitle ? "rgba(6,182,212,0.5)" : "rgba(255,255,255,0.1)"}`, borderRadius: 10, padding: "10px 14px", color: "#fff", fontSize: 15, fontWeight: 700, outline: "none", boxSizing: "border-box", letterSpacing: "0.04em" }}
                    />
                  </div>
                  <div>
                    <label style={{ fontSize: 12, color: "#9ca3af", fontWeight: 600, display: "block", marginBottom: 6 }}>SUBTITLE / TAGLINE <span style={{ color: "#4b5563", fontWeight: 400 }}>(optional)</span></label>
                    <input
                      type="text" value={introSub} onChange={e => setIntroSub(e.target.value)}
                      placeholder='e.g. "A story of survival" or "2024"'
                      maxLength={60}
                      style={{ width: "100%", background: "rgba(0,0,0,0.3)", border: "1px solid rgba(255,255,255,0.08)", borderRadius: 10, padding: "10px 14px", color: "#9ca3af", fontSize: 14, outline: "none", boxSizing: "border-box" }}
                    />
                  </div>

                  {/* Live preview of intro card */}
                  {introTitle && (
                    <div style={{ borderRadius: 10, overflow: "hidden", border: "1px solid rgba(6,182,212,0.2)", background: "#000", aspectRatio: "16/5", position: "relative", display: "flex", alignItems: "center", justifyContent: "center", marginTop: 4 }}>
                      <div style={{ width: "100%", position: "absolute", top: "50%", transform: "translateY(-50%)", textAlign: "center", padding: "0 20px" }}>
                        <div style={{ height: 2, background: "#06b6d4", marginBottom: 10 }} />
                        <p style={{ fontSize: "clamp(14px,3vw,22px)", fontWeight: 900, color: "#fff", letterSpacing: "0.04em", textShadow: "2px 2px 8px rgba(0,0,0,0.9)", marginBottom: 6 }}>{introTitle}</p>
                        {introSub && <p style={{ fontSize: "clamp(10px,2vw,14px)", color: "#9ca3af" }}>{introSub}</p>}
                      </div>
                      <p style={{ position: "absolute", bottom: 4, right: 8, fontSize: 9, color: "#374151" }}>intro preview (4s)</p>
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* OUTRO */}
            <div style={{ background: "rgba(255,255,255,0.03)", borderRadius: 14, border: "1px solid rgba(255,255,255,0.07)", padding: "18px 20px" }}>
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: showOutro ? 18 : 0 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  <span style={{ fontSize: 20 }}>🏁</span>
                  <div>
                    <p style={{ fontWeight: 700, fontSize: 14, color: "#e5e7eb" }}>Closing Credits Card</p>
                    <p style={{ fontSize: 12, color: "#6b7280" }}>5-second credits screen after your footage ends</p>
                  </div>
                </div>
                <button onClick={() => setShowOutro(v => !v)} style={{ width: 52, height: 28, borderRadius: 99, border: "none", cursor: "pointer", flexShrink: 0, background: showOutro ? "linear-gradient(135deg,#06b6d4,#0ea5e9)" : "rgba(255,255,255,0.1)", position: "relative", transition: "background 0.2s" }}>
                  <span style={{ position: "absolute", top: 4, left: showOutro ? 28 : 4, width: 20, height: 20, borderRadius: "50%", background: "#fff", transition: "left 0.2s", display: "block", boxShadow: "0 1px 4px rgba(0,0,0,0.4)" }} />
                </button>
              </div>

              {showOutro && (
                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  <div>
                    <label style={{ fontSize: 12, color: "#9ca3af", fontWeight: 600, display: "block", marginBottom: 6 }}>CREDITS TEXT *</label>
                    <input
                      type="text" value={outroText} onChange={e => setOutroText(e.target.value)}
                      placeholder='e.g. "Produced by John Doe · 2024" or "Thank you for watching"'
                      maxLength={70}
                      style={{ width: "100%", background: "rgba(0,0,0,0.3)", border: `1px solid ${outroText ? "rgba(6,182,212,0.5)" : "rgba(255,255,255,0.08)"}`, borderRadius: 10, padding: "10px 14px", color: "#fff", fontSize: 14, outline: "none", boxSizing: "border-box" }}
                    />
                  </div>

                  {/* Live preview of outro card */}
                  {outroText && (
                    <div style={{ borderRadius: 10, overflow: "hidden", border: "1px solid rgba(6,182,212,0.2)", background: "#000", aspectRatio: "16/5", position: "relative", display: "flex", alignItems: "center", justifyContent: "center", marginTop: 4 }}>
                      <div style={{ width: "100%", textAlign: "center", padding: "0 20px" }}>
                        <p style={{ fontSize: "clamp(11px,2vw,16px)", color: "#fff", letterSpacing: "0.02em", textShadow: "1px 1px 6px rgba(0,0,0,0.9)", marginBottom: 8 }}>{outroText}</p>
                        <div style={{ height: 2, background: "#06b6d4", width: 60, margin: "0 auto" }} />
                      </div>
                      <p style={{ position: "absolute", bottom: 4, right: 8, fontSize: 9, color: "#374151" }}>outro preview (5s)</p>
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        </>
      )}

      {/* Error */}
      {error && (
        <div style={{ background: "rgba(239,68,68,0.1)", border: "1px solid rgba(239,68,68,0.3)", borderRadius: 16, padding: 20, marginBottom: 24 }}>
          <p style={{ fontWeight: 600, color: "#fca5a5", marginBottom: 4 }}>Error</p>
          <p style={{ fontSize: 14, color: "#f87171" }}>{error}</p>
          <button onClick={() => setError(null)} style={{ marginTop: 8, fontSize: 13, color: "#22d3ee", background: "none", border: "none", cursor: "pointer", textDecoration: "underline" }}>Dismiss</button>
        </div>
      )}

      {/* Generate button */}
      {!isDone && (
        <button
          onClick={handleGenerate}
          disabled={!!isProcessing}
          style={{
            width: "100%", padding: "18px", borderRadius: 16, border: "none",
            background: isProcessing ? "rgba(6,182,212,0.35)" : grad,
            color: "#fff", fontWeight: 700, fontSize: 17,
            cursor: isProcessing ? "not-allowed" : "pointer",
            marginBottom: 32, letterSpacing: "0.02em",
            boxShadow: isProcessing ? "none" : "0 0 30px rgba(6,182,212,0.35)",
          }}
        >
          {isProcessing ? "⏳ Producing your documentary…" : "🎬 Produce Documentary"}
        </button>
      )}

      {/* Progress */}
      {isProcessing && job && (
        <div style={{ ...card, marginBottom: 32 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 20 }}>
            <h2 style={{ fontWeight: 700, fontSize: 18 }}>Producing Your Documentary</h2>
            <span style={{ fontSize: 13, color: "#22d3ee", fontWeight: 600 }}>{job.progress}%</span>
          </div>

          <div style={{ height: 8, borderRadius: 99, background: "rgba(255,255,255,0.08)", overflow: "hidden", marginBottom: 20 }}>
            <div style={{ height: "100%", borderRadius: 99, background: grad, width: `${job.progress}%`, transition: "width 0.5s ease" }} />
          </div>

          {STATUS_STEPS.map((step, i) => {
            const done = job.progress > step.pct;
            const active = job.status === step.key;
            return (
              <div key={step.key} style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 10, opacity: done || active ? 1 : 0.35 }}>
                <div style={{ width: 22, height: 22, borderRadius: "50%", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 11, fontWeight: 700, background: done ? "rgba(74,222,128,0.2)" : active ? "rgba(6,182,212,0.3)" : "rgba(255,255,255,0.06)", color: done ? "#4ade80" : active ? "#22d3ee" : "#6b7280", flexShrink: 0 }}>
                  {done ? "✓" : i + 1}
                </div>
                <span style={{ fontSize: 13, color: done ? "#4ade80" : active ? "#e5e7eb" : "#6b7280", fontWeight: active ? 600 : 400 }}>{step.label}</span>
                {active && <span style={{ fontSize: 11, color: "#06b6d4", animation: "pulse 1.5s infinite" }}>●</span>}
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
            <div style={{ fontSize: 48, marginBottom: 8 }}>🎬</div>
            <h2 style={{ fontSize: 22, fontWeight: 800, marginBottom: 6 }}>Documentary Complete!</h2>
            <p style={{ color: "#9ca3af", fontSize: 14 }}>
              {media.length} segment{media.length > 1 ? "s" : ""} · {job.duration}s ({((job.duration || 0) / 60).toFixed(1)} min) · 1280×720 landscape
            </p>
            <div style={{ display: "flex", gap: 8, justifyContent: "center", marginTop: 12, flexWrap: "wrap" }}>
              {["Cinematic Grade", "AI Voiceover", "Subtitles", "Fade Transitions"].map(f => (
                <span key={f} style={{ padding: "3px 10px", borderRadius: 999, background: "rgba(6,182,212,0.1)", border: "1px solid rgba(6,182,212,0.2)", color: "#67e8f9", fontSize: 11 }}>✓ {f}</span>
              ))}
            </div>
          </div>

          <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
            <a
              href={`${API}/doc-custom-media/${job.video_file}`}
              download={`clipforge_doc_${jobId}.mp4`}
              style={{
                flex: 1, minWidth: 200, display: "block", padding: "16px",
                borderRadius: 14, background: grad, color: "#fff",
                fontWeight: 700, fontSize: 15, textAlign: "center",
                textDecoration: "none", boxShadow: "0 0 24px rgba(6,182,212,0.35)",
              }}
            >
              ⬇️ Download Documentary MP4
            </a>
            <button onClick={() => setShowEditor(true)} style={{ flex: 1, minWidth: 160, padding: "16px", borderRadius: 14, border: "1px solid rgba(6,182,212,0.4)", background: "rgba(6,182,212,0.12)", color: "#67e8f9", fontWeight: 600, fontSize: 15, cursor: "pointer" }}>
              ✂️ Edit Segments
            </button>
            <button onClick={reset} style={{ flex: 1, minWidth: 160, padding: "16px", borderRadius: 14, border: "1px solid rgba(255,255,255,0.1)", background: "transparent", color: "#9ca3af", fontWeight: 600, fontSize: 15, cursor: "pointer" }}>
              + New Documentary
            </button>
          </div>
        </div>
      )}

      {showEditor && jobId && (
        <VideoEditor mode="docstudio" jobId={jobId} onClose={() => setShowEditor(false)} />
      )}
    </>
  );
}
