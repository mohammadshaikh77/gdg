import { useState, useRef, useEffect } from "react";

const API = "/proc";

type EditorClip = {
  index: number;
  filename: string;
  url: string;
  thumb: string | null;
  duration: number;
  size: number;
  label: string;
  trimStart?: number;
  trimEnd?: number;
  transition?: string;
  transitionDuration?: number;
  narration?: string;
  audioOverlay?: { filename: string; startTime: number; volume: number };
};

type RenderStatus = {
  running: boolean;
  progress: number;
  url: string | null;
  error: string | null;
};

const D = {
  bg:          "#0a0a0a",
  surface:     "#111111",
  elevated:    "#1a1a1a",
  card:        "#202020",
  border:      "rgba(255,255,255,0.06)",
  borderHover: "rgba(255,255,255,0.12)",
  accent:      "#3b82f6",
  accentDim:   "rgba(59,130,246,0.18)",
  accentGlow:  "rgba(59,130,246,0.35)",
  danger:      "#ef4444",
  dangerDim:   "rgba(239,68,68,0.12)",
  success:     "#22c55e",
  successDim:  "rgba(34,197,94,0.12)",
  text:        "#e5e7eb",
  textMuted:   "#6b7280",
  textDim:     "#374151",
};

export default function VideoEditor({
  mode, jobId, onClose,
}: {
  mode: string;
  jobId: string;
  onClose: () => void;
}) {
  const [clips, setClips]                   = useState<EditorClip[]>([]);
  const [loading, setLoading]               = useState(true);
  const [fetchError, setFetchError]         = useState<string | null>(null);
  const [selectedIdx, setSelectedIdx]       = useState(-1);
  const [viewMode, setViewMode]             = useState<"full" | "clip">("full");
  const [dragIdx, setDragIdx]               = useState<number | null>(null);
  const [dragOverIdx, setDragOverIdx]       = useState<number | null>(null);
  const [rendering, setRendering]           = useState(false);
  const [renderStatus, setRenderStatus]     = useState<RenderStatus | null>(null);
  const [finalUrl, setFinalUrl]             = useState<string | null>(null);
  const [replacing, setReplacing]           = useState(false);
  const [addingScene, setAddingScene]       = useState(false);
  const [addingAudio, setAddingAudio]       = useState(false);
  const [replaceIdx, setReplaceIdx]         = useState<number | null>(null);
  const pollRef        = useRef<ReturnType<typeof setInterval> | null>(null);
  const replaceRef     = useRef<HTMLInputElement | null>(null);
  const addSceneRef    = useRef<HTMLInputElement | null>(null);
  const audioRef       = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    fetchClips();
    return () => { if (pollRef.current) clearInterval(pollRef.current); };
  }, []);

  const fetchClips = async () => {
    setLoading(true); setFetchError(null);
    try {
      const r = await fetch(`${API}/api/editor/${mode}/${jobId}/clips`);
      const d = await r.json();
      if (Array.isArray(d.clips)) { setClips(d.clips); setSelectedIdx(-1); setViewMode("full"); }
      else setFetchError(d.error || "Failed to load clips");
    } catch (e: any) {
      setFetchError("Connection error: " + e.message);
    } finally { setLoading(false); }
  };

  const removeClip = (idx: number) => {
    setClips(prev => {
      const next = prev.filter((_, i) => i !== idx);
      setSelectedIdx(s => Math.min(s, Math.max(0, next.length - 1)));
      return next;
    });
    setFinalUrl(null);
  };

  const moveClip = (from: number, to: number) => {
    if (to < 0 || to >= clips.length) return;
    setClips(prev => {
      const arr = [...prev];
      const [r] = arr.splice(from, 1);
      arr.splice(to, 0, r);
      return arr;
    });
    setSelectedIdx(to);
    setFinalUrl(null);
  };

  const handleDragStart = (i: number) => setDragIdx(i);
  const handleDragOver  = (e: React.DragEvent, i: number) => { e.preventDefault(); setDragOverIdx(i); };
  const handleDragEnd   = () => { setDragIdx(null); setDragOverIdx(null); };
  const handleDrop      = (e: React.DragEvent, i: number) => {
    e.preventDefault();
    if (dragIdx !== null && dragIdx !== i) {
      setClips(prev => {
        const arr = [...prev];
        const [r] = arr.splice(dragIdx, 1);
        arr.splice(i, 0, r);
        return arr;
      });
      setSelectedIdx(i);
      setFinalUrl(null);
    }
    setDragIdx(null); setDragOverIdx(null);
  };

  const updateTrim = (field: "trimStart" | "trimEnd", val: number) => {
    setClips(prev => prev.map((c, i) => {
      if (i !== selectedIdx) return c;
      if (field === "trimStart") return { ...c, trimStart: Math.min(val, (c.trimEnd ?? c.duration) - 0.1) };
      return { ...c, trimEnd: Math.max(val, (c.trimStart ?? 0) + 0.1) };
    }));
    setFinalUrl(null);
  };

  const updateClip = (field: string, val: any) => {
    setClips(prev => prev.map((c, i) => i === selectedIdx ? { ...c, [field]: val } : c));
    setFinalUrl(null);
  };

  const handleExport = async () => {
    if (clips.length === 0 || rendering) return;
    setRendering(true); setFinalUrl(null);
    setRenderStatus({ running: true, progress: 0, url: null, error: null });
    try {
      await fetch(`${API}/api/editor/${mode}/${jobId}/render`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          clip_order: clips.map(c => ({
            index: c.index,
            trim_start: c.trimStart ?? 0,
            trim_end: c.trimEnd ?? c.duration,
            transition: c.transition ?? "none",
            transition_duration: c.transitionDuration ?? 0.5,
            narration: c.narration ?? "",
            audio_overlay: c.audioOverlay ? {
              filename: c.audioOverlay.filename,
              start_time: c.audioOverlay.startTime,
              volume: c.audioOverlay.volume,
            } : null,
          })),
        }),
      });
      if (pollRef.current) clearInterval(pollRef.current);
      pollRef.current = setInterval(async () => {
        try {
          const r = await fetch(`${API}/api/editor/${mode}/${jobId}/render-status`);
          const d: RenderStatus = await r.json();
          setRenderStatus(d);
          if (!d.running) {
            clearInterval(pollRef.current!);
            setRendering(false);
            if (d.url) setFinalUrl(`${API}${d.url}`);
          }
        } catch { /* ignore */ }
      }, 1000);
    } catch (e: any) {
      setRenderStatus({ running: false, progress: 0, url: null, error: e.message });
      setRendering(false);
    }
  };

  const handleReplaceFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || replaceIdx === null) return;
    setReplacing(true);
    const fd = new FormData(); fd.append("file", file);
    try {
      await fetch(`${API}/api/editor/${mode}/${jobId}/replace/${clips[replaceIdx].filename}`, { method: "POST", body: fd });
      await fetchClips();
    } finally { setReplacing(false); setReplaceIdx(null); e.target.value = ""; }
  };

  const handleAddScene = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setAddingScene(true);
    const fd = new FormData(); fd.append("file", file);
    try {
      await fetch(`${API}/api/editor/${mode}/${jobId}/add-clip`, { method: "POST", body: fd });
      await fetchClips();
      setSelectedIdx(clips.length);
    } finally { setAddingScene(false); e.target.value = ""; }
  };

  const handleAddAudio = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || selectedIdx === undefined) return;
    setAddingAudio(true);
    const fd = new FormData(); fd.append("file", file);
    try {
      const r = await fetch(`${API}/api/editor/${mode}/${jobId}/upload-audio`, { method: "POST", body: fd });
      const d = await r.json();
      if (d.filename) {
        updateClip("audioOverlay", { filename: d.filename, startTime: 0, volume: 1 });
      }
    } finally { setAddingAudio(false); e.target.value = ""; }
  };

  const removeAudio = () => {
    updateClip("audioOverlay", undefined);
  };

  const selectedClip = selectedIdx >= 0 ? clips[selectedIdx] : null;
  const previewSrc   = finalUrl ?? (viewMode === "full" ? null : (selectedClip ? `${API}${selectedClip.url}` : null));
  // Use provided duration, default to 10s if 0 (ffprobe may fail)
  const clipDurations = clips.map(c => {
    const d = (c.trimEnd ?? c.duration) - (c.trimStart ?? 0);
    return Math.max(d, 10); // Min 10s per clip if duration is 0
  });
  const totalDur     = clipDurations.reduce((s, d) => s + d, 0);
  const fmt          = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
  
  const handleClipSelect = (idx: number) => {
    setSelectedIdx(idx);
    setViewMode("clip");
  };

  const modeLabel: Record<string, string> = {
    horror: "Horror Mode", shorts: "Clip Shorts", documentary: "Documentary",
    reddit: "Reddit Mode", custom: "Custom Mode", docstudio: "Doc Studio",
  };

  return (
    <div style={{
      position: "fixed", inset: 0, zIndex: 9999,
      background: D.bg, display: "flex", flexDirection: "column",
      fontFamily: "'Inter', system-ui, sans-serif", color: D.text,
    }}>

      {/* ══════════════════ TOP BAR ══════════════════ */}
      <div style={{
        height: 52, background: D.surface, borderBottom: `1px solid ${D.border}`,
        display: "flex", alignItems: "center", padding: "0 16px", gap: 12, flexShrink: 0,
      }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <div style={{
            width: 28, height: 28, borderRadius: 6,
            background: "linear-gradient(135deg,#a855f7,#ec4899)",
            display: "flex", alignItems: "center", justifyContent: "center", fontSize: 13, flexShrink: 0,
          }}>✂️</div>
          <div>
            <p style={{ margin: 0, fontSize: 13, fontWeight: 800, lineHeight: 1 }}>ClipForge Editor</p>
            <p style={{ margin: 0, fontSize: 10, color: D.textMuted, lineHeight: 1, marginTop: 2 }}>{modeLabel[mode] ?? mode}</p>
          </div>
        </div>

        <div style={{ width: 1, height: 24, background: D.border, flexShrink: 0 }} />

        <div style={{ display: "flex", alignItems: "center", gap: 10, fontSize: 11, color: D.textMuted }}>
          <span>{clips.length} clips</span>
          <span>·</span>
          <span>{fmt(totalDur)}</span>
        </div>

        <div style={{ flex: 1 }} />

        {(replacing || addingScene) && (
          <div style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 11, color: D.accent }}>
            <SpinnerInline /> {replacing ? "Replacing…" : "Adding scene…"}
          </div>
        )}

        {/* Export button */}
        <button
          onClick={handleExport}
          disabled={rendering || clips.length === 0}
          style={{
            padding: "8px 18px", borderRadius: 8, border: "none",
            background: rendering ? "rgba(59,130,246,0.3)" : D.accent,
            color: "#fff", fontWeight: 700, fontSize: 13,
            cursor: rendering ? "not-allowed" : "pointer",
            display: "flex", alignItems: "center", gap: 7,
            boxShadow: rendering ? "none" : "0 0 18px rgba(59,130,246,0.4)",
          }}
        >
          {rendering ? (
            <><SpinnerInline />{renderStatus?.progress ?? 0}%</>
          ) : finalUrl ? "🎬 Re-export" : "🎬 Export"}
        </button>

        {finalUrl && !rendering && (
          <a
            href={finalUrl} download={`edited_${mode}_${jobId}.mp4`}
            style={{
              padding: "8px 16px", borderRadius: 8,
              background: D.successDim, border: "1px solid rgba(34,197,94,0.3)",
              color: D.success, fontWeight: 600, fontSize: 13, textDecoration: "none",
              display: "flex", alignItems: "center", gap: 5,
            }}
          >⬇ Download</a>
        )}

        <button
          onClick={onClose}
          style={{
            width: 30, height: 30, borderRadius: 6, border: `1px solid ${D.border}`,
            background: D.elevated, color: D.textMuted, cursor: "pointer", fontSize: 14,
            display: "flex", alignItems: "center", justifyContent: "center",
          }}
        >✕</button>
      </div>

      {/* ══════════════════ MAIN AREA ══════════════════ */}
      <div style={{ flex: 1, display: "flex", overflow: "hidden" }}>

        {/* Preview pane */}
        <div style={{
          flex: 1, display: "flex", flexDirection: "column",
          alignItems: "center", justifyContent: "center",
          padding: "24px 20px", background: D.bg, minWidth: 0, gap: 12, overflowY: "auto",
        }}>
          {loading ? (
            <div style={{ textAlign: "center" }}>
              <Spinner />
              <p style={{ color: D.textMuted, fontSize: 12, marginTop: 12 }}>Loading clips…</p>
            </div>
          ) : fetchError ? (
            <div style={{ textAlign: "center" }}>
              <p style={{ color: D.danger, fontSize: 13, marginBottom: 10 }}>{fetchError}</p>
              <button onClick={fetchClips} style={{ color: D.accent, background: "none", border: "none", cursor: "pointer", textDecoration: "underline", fontSize: 12 }}>Retry</button>
            </div>
          ) : previewSrc ? (
            <div style={{
              width: "100%", maxWidth: 700, borderRadius: 12, overflow: "hidden",
              background: "#000",
              boxShadow: finalUrl ? `0 0 50px ${D.accentGlow}` : "0 8px 40px rgba(0,0,0,0.8)",
              position: "relative",
            }}>
              {finalUrl && (
                <div style={{
                  position: "absolute", top: 10, left: 10, zIndex: 10,
                  background: "rgba(34,197,94,0.92)", backdropFilter: "blur(4px)",
                  color: "#fff", fontSize: 11, fontWeight: 700,
                  padding: "4px 10px", borderRadius: 6, display: "flex", alignItems: "center", gap: 5,
                }}>✓ Compiled Video</div>
              )}
              <video
                key={previewSrc}
                src={previewSrc}
                controls playsInline
                style={{ width: "100%", display: "block", maxHeight: "52vh" }}
              />
              <button
                onClick={() => { setSelectedIdx(-1); setViewMode("full"); }}
                style={{
                  position: "absolute", bottom: 10, right: 10, zIndex: 10,
                  padding: "6px 12px", borderRadius: 6, background: "rgba(0,0,0,0.8)", border: "1px solid rgba(255,255,255,0.2)",
                  color: "#fff", fontSize: 11, cursor: "pointer", fontWeight: 600,
                }}
              >← Back to Full Timeline</button>
            </div>
          ) : viewMode === "full" && clips.length > 0 ? (
            <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", background: D.bg }}>
              {/* Timeline header */}
              <div style={{ padding: "12px 16px", borderBottom: `1px solid ${D.border}`, background: D.surface }}>
                <h3 style={{ margin: 0, fontSize: 13, fontWeight: 700, color: D.text }}>📹 Professional Timeline • {fmt(totalDur)} total</h3>
              </div>

              {/* Main timeline area */}
              <div style={{ flex: 1, display: "flex", overflow: "hidden", minHeight: 0 }}>
                {/* Track names panel (left sidebar) */}
                <div style={{
                  width: 120, flexShrink: 0, borderRight: `1px solid ${D.border}`,
                  background: D.surface, display: "flex", flexDirection: "column", fontSize: 10,
                }}>
                  <div style={{ height: 32, display: "flex", alignItems: "center", padding: "0 8px", borderBottom: `1px solid ${D.border}`, fontWeight: 700, color: D.textMuted }}>TIME</div>
                  <div style={{ flex: 1, overflowY: "auto" }}>
                    {/* Video track header */}
                    <div style={{
                      height: 80, display: "flex", alignItems: "center", padding: "0 8px",
                      borderBottom: `1px solid ${D.border}`, fontWeight: 600, color: D.accent,
                      background: "rgba(59,130,246,0.08)",
                    }}>🎬 V1</div>
                    {/* Narration track header */}
                    <div style={{
                      height: 60, display: "flex", alignItems: "center", padding: "0 8px",
                      borderBottom: `1px solid ${D.border}`, fontWeight: 600, color: "#d8b4fe",
                      background: "rgba(168,85,247,0.08)",
                    }}>🎙️ A1</div>
                    {/* Audio overlay track header */}
                    <div style={{
                      height: 60, display: "flex", alignItems: "center", padding: "0 8px",
                      fontWeight: 600, color: "#fb923c",
                      background: "rgba(249,115,22,0.08)",
                    }}>🔊 A2</div>
                  </div>
                </div>

                {/* Scrollable timeline content */}
                <div style={{ flex: 1, display: "flex", flexDirection: "column", overflow: "hidden", minWidth: 0 }}>
                  {/* Time ruler */}
                  <div style={{
                    height: 32, display: "flex", alignItems: "flex-end",
                    borderBottom: `1px solid ${D.border}`, background: D.card,
                    fontSize: 8, color: D.textMuted, fontWeight: 600, padding: "0 8px",
                    overflow: "hidden", position: "relative",
                  }}>
                    <div style={{ display: "flex", minWidth: totalDur > 0 ? `${Math.max(400, (totalDur / 5) * 100)}px` : "800px" }}>
                      {Array.from({ length: Math.max(8, Math.ceil((totalDur || 30) / 5) + 1) }).map((_, i) => (
                        <div key={i} style={{ width: "100px", textAlign: "center", borderRight: `1px solid ${D.border}`, padding: "4px 0" }}>
                          {fmt(i * 5)}
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Timeline tracks (scrollable) */}
                  <div style={{ flex: 1, overflowX: "auto", overflowY: "hidden", display: "flex", minHeight: 0 }}>
                    <div style={{
                      display: "flex", flexDirection: "column",
                      minWidth: "100%",
                      minHeight: "100%",
                    }}>
                      <div style={{
                        height: 80, background: D.card, borderBottom: `1px solid ${D.border}`,
                        display: "flex", position: "relative", overflow: "visible",
                      }}>
                        {clips.map((clip, i) => {
                          const dur = Math.max((clip.trimEnd ?? clip.duration) - (clip.trimStart ?? 0), 10);
                          const pixelsPerSecond = totalDur > 0 ? (800 / totalDur) : 100;
                          const w = Math.max(120, dur * pixelsPerSecond);
                          const frameCount = Math.max(4, Math.floor(w / 30));
                          return (
                            <div
                              key={i}
                              onClick={() => handleClipSelect(i)}
                              style={{
                                flex: `0 0 ${w}px`, height: "100%",
                                background: selectedIdx === i && viewMode === "clip" ? "rgba(59,130,246,0.7)" : "rgba(20,40,60,0.8)",
                                border: selectedIdx === i && viewMode === "clip" ? `2px solid rgba(59,130,246,1)` : `1px solid rgba(59,130,246,0.4)`,
                                display: "flex", flexDirection: "column", alignItems: "stretch", justifyContent: "flex-start",
                                cursor: "pointer", position: "relative", overflow: "hidden",
                                transition: "all 0.15s",
                              }}
                            >
                              <div style={{ background: "rgba(0,0,0,0.6)", padding: "3px 4px", fontSize: 8, color: "#e0e0e0", fontWeight: 600, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                                {clip.filename.split(".")[0].substring(0, 20)}
                              </div>
                              <div style={{ display: "flex", flex: 1, overflow: "hidden", background: "rgba(0,0,0,0.3)" }}>
                                {Array.from({ length: frameCount }).map((_, fi) => (
                                  <div key={fi} style={{ flex: 1, overflow: "hidden", borderRight: "1px solid rgba(59,130,246,0.2)", position: "relative" }}>
                                    {clip.thumb && (
                                      <img
                                        src={`${API}${clip.thumb}`}
                                        style={{ width: "100%", height: "100%", objectFit: "cover", opacity: 0.85 }}
                                        onError={() => {}}
                                      />
                                    )}
                                  </div>
                                ))}
                              </div>
                              <div style={{ background: "rgba(0,0,0,0.6)", padding: "2px 4px", fontSize: 7, color: "#aaa", fontWeight: 500, textAlign: "center" }}>
                                {fmt(dur)}
                              </div>
                            </div>
                          );
                        })}
                      </div>

                      <div style={{
                        height: 60, background: "rgba(168,85,247,0.08)", borderBottom: `1px solid ${D.border}`,
                        display: "flex", position: "relative",
                      }}>
                        {clips.map((clip, i) => {
                          const dur = Math.max((clip.trimEnd ?? clip.duration) - (clip.trimStart ?? 0), 10);
                          const pixelsPerSecond = totalDur > 0 ? (800 / totalDur) : 100;
                          const w = Math.max(80, dur * pixelsPerSecond);
                          return (
                            <div
                              key={i}
                              style={{
                                flex: `0 0 ${w}px`, height: "100%", borderRight: `1px solid rgba(168,85,247,0.3)`,
                                display: "flex", alignItems: "center", padding: "4px", position: "relative",
                              }}
                            >
                              {clip.narration && (
                                <div style={{
                                  background: "linear-gradient(90deg, rgba(168,85,247,0.5), rgba(168,85,247,0.2))",
                                  padding: "4px 6px", borderRadius: 4, width: "100%",
                                  overflow: "hidden",
                                }}>
                                  <span style={{ fontSize: 7, color: "#d8b4fe", fontWeight: 600, whiteSpace: "nowrap", textOverflow: "ellipsis", overflow: "hidden", display: "block" }}>
                                    {clip.narration.substring(0, 40)}
                                  </span>
                                </div>
                              )}
                            </div>
                          );
                        })}
                      </div>

                      <div style={{
                        height: 60, background: "rgba(249,115,22,0.08)", 
                        display: "flex", position: "relative",
                      }}>
                        {clips.map((clip, i) => {
                          const dur = Math.max((clip.trimEnd ?? clip.duration) - (clip.trimStart ?? 0), 10);
                          const pixelsPerSecond = totalDur > 0 ? (800 / totalDur) : 100;
                          const w = Math.max(80, dur * pixelsPerSecond);
                          return (
                            <div
                              key={i}
                              style={{
                                flex: `0 0 ${w}px`, height: "100%", borderRight: `1px solid rgba(249,115,22,0.3)`,
                                display: "flex", alignItems: "center", padding: "4px", position: "relative",
                              }}
                            >
                              {clip.audioOverlay && (
                                <div style={{
                                  background: "linear-gradient(90deg, #f97316, #fb923c)",
                                  padding: "4px 6px", borderRadius: 4, width: "100%",
                                  overflow: "hidden", opacity: 0.8,
                                }}>
                                  <span style={{ fontSize: 7, color: "#fff", fontWeight: 600, whiteSpace: "nowrap", overflow: "hidden", display: "block" }}>
                                    🔊 {clip.audioOverlay.filename.substring(0, 30)}
                                  </span>
                                </div>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  </div>
                </div>
              </div>

              <div style={{ padding: "10px 16px", borderTop: `1px solid ${D.border}`, background: D.surface, fontSize: 10, color: D.textMuted }}>
                Click a clip to edit • Scroll horizontally to pan timeline
              </div>
            </div>
          ) : clips.length === 0 && !loading ? (
            <div style={{ textAlign: "center" }}>
              <p style={{ color: D.textMuted, fontSize: 32, marginBottom: 10 }}>🎬</p>
              <p style={{ color: D.textMuted, fontSize: 13 }}>No clips found for this job</p>
            </div>
          ) : null}

          {/* Progress bar */}
          {renderStatus?.running && (
            <div style={{ width: "100%", maxWidth: 400 }}>
              <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 5, fontSize: 11 }}>
                <span style={{ color: D.textMuted }}>Exporting video…</span>
                <span style={{ color: D.accent, fontWeight: 700 }}>{renderStatus.progress}%</span>
              </div>
              <div style={{ height: 3, background: D.elevated, borderRadius: 999, overflow: "hidden" }}>
                <div style={{ height: "100%", background: D.accent, width: `${renderStatus.progress}%`, transition: "width 0.4s ease", borderRadius: 999 }} />
              </div>
            </div>
          )}
          {renderStatus?.error && !renderStatus.running && (
            <div style={{ background: D.dangerDim, border: "1px solid rgba(239,68,68,0.3)", borderRadius: 8, padding: "10px 14px", maxWidth: 400, width: "100%" }}>
              <p style={{ color: D.danger, fontSize: 12, margin: 0 }}>⚠ {renderStatus.error}</p>
            </div>
          )}
          {finalUrl && !rendering && (
            <p style={{ color: D.success, fontSize: 13, fontWeight: 600 }}>✓ Edited video is ready — preview above or download</p>
          )}
        </div>

        {/* ══ Properties panel ══ */}
        <div style={{
          width: 248, flexShrink: 0, background: D.surface,
          borderLeft: `1px solid ${D.border}`, display: "flex", flexDirection: "column",
        }}>
          <div style={{ padding: "12px 14px", borderBottom: `1px solid ${D.border}` }}>
            <p style={{ margin: 0, fontSize: 10, fontWeight: 700, color: D.textMuted, textTransform: "uppercase", letterSpacing: "0.08em" }}>Properties</p>
          </div>

          <div style={{ flex: 1, overflowY: "auto", padding: "14px" }}>
            {selectedClip ? (
              <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
                {/* Info */}
                <div style={{ background: D.elevated, borderRadius: 8, padding: "10px 12px" }}>
                  <p style={{ margin: "0 0 4px", fontSize: 14, fontWeight: 700 }}>{selectedClip.label}</p>
                  <p style={{ margin: 0, fontSize: 11, color: D.textMuted }}>
                    {selectedClip.duration.toFixed(1)}s original
                    {selectedClip.size > 0 ? ` · ${(selectedClip.size / 1024 / 1024).toFixed(1)} MB` : ""}
                  </p>
                </div>

                {/* Trim controls */}
                <div>
                  <p style={{ margin: "0 0 10px", fontSize: 10, fontWeight: 700, color: D.textMuted, textTransform: "uppercase", letterSpacing: "0.07em" }}>✂️ Trim</p>
                  
                  <div style={{ marginBottom: 12 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 5 }}>
                      <label style={{ fontSize: 11, color: D.textMuted }}>Start</label>
                      <span style={{ fontSize: 11, color: D.accent, fontWeight: 600 }}>{(selectedClip.trimStart ?? 0).toFixed(1)}s</span>
                    </div>
                    <input
                      type="range" min="0" max={selectedClip.duration} step="0.1"
                      value={selectedClip.trimStart ?? 0}
                      onChange={e => updateTrim("trimStart", parseFloat(e.target.value))}
                      style={{ width: "100%", accentColor: D.accent }}
                    />
                  </div>

                  <div style={{ marginBottom: 10 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 5 }}>
                      <label style={{ fontSize: 11, color: D.textMuted }}>End</label>
                      <span style={{ fontSize: 11, color: D.accent, fontWeight: 600 }}>{(selectedClip.trimEnd ?? selectedClip.duration).toFixed(1)}s</span>
                    </div>
                    <input
                      type="range" min="0" max={selectedClip.duration} step="0.1"
                      value={selectedClip.trimEnd ?? selectedClip.duration}
                      onChange={e => updateTrim("trimEnd", parseFloat(e.target.value))}
                      style={{ width: "100%", accentColor: D.accent }}
                    />
                  </div>

                  <div style={{ background: D.accentDim, border: `1px solid rgba(59,130,246,0.2)`, borderRadius: 7, padding: "7px 10px", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <span style={{ fontSize: 11, color: D.textMuted }}>Trimmed</span>
                    <span style={{ fontSize: 13, color: D.accent, fontWeight: 700 }}>
                      {((selectedClip.trimEnd ?? selectedClip.duration) - (selectedClip.trimStart ?? 0)).toFixed(1)}s
                    </span>
                  </div>
                </div>

                {/* Reorder */}
                <div>
                  <p style={{ margin: "0 0 8px", fontSize: 10, fontWeight: 700, color: D.textMuted, textTransform: "uppercase", letterSpacing: "0.07em" }}>Reorder</p>
                  <div style={{ display: "flex", gap: 6 }}>
                    <button
                      onClick={() => moveClip(selectedIdx, selectedIdx - 1)}
                      disabled={selectedIdx <= 0}
                      style={btnStyle(selectedIdx <= 0)}
                    >↑ Move Up</button>
                    <button
                      onClick={() => moveClip(selectedIdx, selectedIdx + 1)}
                      disabled={selectedIdx >= clips.length - 1}
                      style={btnStyle(selectedIdx >= clips.length - 1)}
                    >↓ Move Down</button>
                  </div>
                </div>

                {/* Transitions */}
                <div>
                  <p style={{ margin: "0 0 8px", fontSize: 10, fontWeight: 700, color: D.textMuted, textTransform: "uppercase", letterSpacing: "0.07em" }}>✨ Transition</p>
                  <select
                    value={selectedClip.transition ?? "none"}
                    onChange={e => updateClip("transition", e.target.value)}
                    style={{
                      width: "100%", padding: "7px 9px", borderRadius: 6, border: `1px solid ${D.border}`,
                      background: D.elevated, color: D.text, fontSize: 11, fontWeight: 500,
                    }}
                  >
                    <option value="none">None</option>
                    <option value="fade">Fade</option>
                    <option value="dissolve">Dissolve</option>
                    <option value="slideright">Slide Right</option>
                    <option value="slideleft">Slide Left</option>
                    <option value="wipeleft">Wipe Left</option>
                    <option value="circleopen">Circle Open</option>
                  </select>
                  {selectedClip.transition && selectedClip.transition !== "none" && (
                    <div style={{ marginTop: 8 }}>
                      <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 5 }}>
                        <label style={{ fontSize: 10, color: D.textMuted }}>Duration</label>
                        <span style={{ fontSize: 10, color: D.accent }}>{(selectedClip.transitionDuration ?? 0.5).toFixed(2)}s</span>
                      </div>
                      <input
                        type="range" min="0.1" max="2" step="0.1"
                        value={selectedClip.transitionDuration ?? 0.5}
                        onChange={e => updateClip("transitionDuration", parseFloat(e.target.value))}
                        style={{ width: "100%", accentColor: D.accent }}
                      />
                    </div>
                  )}
                </div>

                {/* Narration */}
                <div>
                  <p style={{ margin: "0 0 8px", fontSize: 10, fontWeight: 700, color: D.textMuted, textTransform: "uppercase", letterSpacing: "0.07em" }}>🎙️ Narration</p>
                  <textarea
                    value={selectedClip.narration ?? ""}
                    onChange={e => updateClip("narration", e.target.value)}
                    placeholder="Edit or add narration for this scene..."
                    style={{
                      width: "100%", minHeight: 70, padding: "8px 9px", borderRadius: 6, border: `1px solid ${D.border}`,
                      background: D.elevated, color: D.text, fontSize: 11, fontFamily: "monospace",
                      resize: "vertical", maxHeight: 150,
                    }}
                  />
                  <p style={{ margin: "4px 0 0", fontSize: 9, color: D.textDim }}>Edit narration — will be re-synthesized</p>
                </div>

                {/* Audio Overlay (Voice/SFX) */}
                <div>
                  <p style={{ margin: "0 0 8px", fontSize: 10, fontWeight: 700, color: D.textMuted, textTransform: "uppercase", letterSpacing: "0.07em" }}>🔊 Audio Overlay</p>
                  {selectedClip.audioOverlay ? (
                    <div style={{ background: D.accentDim, border: `1px solid ${D.accentGlow}`, borderRadius: 7, padding: 10, marginBottom: 8 }}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                        <span style={{ fontSize: 11, color: D.accent, fontWeight: 600 }}>✓ Audio Added</span>
                        <button
                          onClick={removeAudio}
                          style={{
                            fontSize: 10, color: D.accent, background: "none", border: "none", cursor: "pointer",
                            textDecoration: "underline"
                          }}
                        >Remove</button>
                      </div>
                      
                      <div style={{ marginBottom: 10 }}>
                        <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 5 }}>
                          <label style={{ fontSize: 10, color: D.textMuted }}>Start Time</label>
                          <span style={{ fontSize: 10, color: D.accent, fontWeight: 600 }}>{(selectedClip.audioOverlay.startTime).toFixed(2)}s</span>
                        </div>
                        <input
                          type="range" min="0" max={selectedClip.duration} step="0.1"
                          value={selectedClip.audioOverlay.startTime}
                          onChange={e => updateClip("audioOverlay", { ...selectedClip.audioOverlay, startTime: parseFloat(e.target.value) })}
                          style={{ width: "100%", accentColor: D.accent }}
                        />
                      </div>

                      <div style={{ marginBottom: 8 }}>
                        <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 5 }}>
                          <label style={{ fontSize: 10, color: D.textMuted }}>Volume</label>
                          <span style={{ fontSize: 10, color: D.accent, fontWeight: 600 }}>{Math.round(selectedClip.audioOverlay.volume * 100)}%</span>
                        </div>
                        <input
                          type="range" min="0" max="1" step="0.05"
                          value={selectedClip.audioOverlay.volume}
                          onChange={e => updateClip("audioOverlay", { ...selectedClip.audioOverlay, volume: parseFloat(e.target.value) })}
                          style={{ width: "100%", accentColor: D.accent }}
                        />
                      </div>
                    </div>
                  ) : (
                    <button
                      onClick={() => audioRef.current?.click()}
                      disabled={addingAudio}
                      style={{
                        width: "100%", padding: "9px 12px", borderRadius: 7, border: `1px dashed ${D.accent}`,
                        background: D.accentDim, color: D.accent, fontSize: 12, fontWeight: 600,
                        cursor: addingAudio ? "not-allowed" : "pointer", display: "flex", alignItems: "center", justifyContent: "center", gap: 6,
                      }}
                    >
                      {addingAudio ? <SpinnerInline /> : <>📎 Upload Voice/SFX</>}
                    </button>
                  )}
                </div>

                {/* Actions */}
                <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                  <button
                    onClick={() => { setReplaceIdx(selectedIdx); replaceRef.current?.click(); }}
                    style={{
                      padding: "9px 12px", borderRadius: 7, border: `1px solid ${D.border}`,
                      background: D.elevated, color: D.text, fontSize: 12, fontWeight: 600,
                      cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center", gap: 6,
                    }}
                  >⇄ Replace Clip</button>
                  <button
                    onClick={() => removeClip(selectedIdx)}
                    style={{
                      padding: "9px 12px", borderRadius: 7, border: "1px solid rgba(239,68,68,0.25)",
                      background: D.dangerDim, color: D.danger, fontSize: 12, fontWeight: 600,
                      cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center", gap: 6,
                    }}
                  >🗑 Remove Clip</button>
                </div>
              </div>
            ) : (
              <div style={{ textAlign: "center", paddingTop: 24 }}>
                <p style={{ color: D.textDim, fontSize: 13 }}>Select a clip<br />to edit its properties</p>
              </div>
            )}
          </div>

          {/* Summary footer */}
          <div style={{ padding: "10px 14px", borderTop: `1px solid ${D.border}`, background: D.elevated }}>
            <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11 }}>
              <span style={{ color: D.textMuted }}>{clips.length} clips</span>
              <span style={{ color: D.text, fontWeight: 600 }}>{fmt(totalDur)} total</span>
            </div>
          </div>
        </div>
      </div>

      {/* ══════════════════ TIMELINE ══════════════════ */}
      <div style={{
        height: 148, background: D.surface, borderTop: `1px solid ${D.border}`,
        display: "flex", flexDirection: "column", flexShrink: 0,
      }}>
        {/* Timeline header bar */}
        <div style={{
          height: 28, background: D.elevated,
          borderBottom: `1px solid ${D.border}`,
          display: "flex", alignItems: "center", padding: "0 14px", gap: 12,
        }}>
          <span style={{ fontSize: 10, fontWeight: 700, color: D.textMuted, textTransform: "uppercase", letterSpacing: "0.07em" }}>Timeline</span>
          <span style={{ fontSize: 9, color: D.textDim }}>drag to reorder · click to select · hover to delete</span>
          <div style={{ flex: 1 }} />
          <span style={{ fontSize: 10, color: D.textMuted }}>{fmt(totalDur)}</span>
        </div>

        {/* Filmstrip */}
        <div style={{
          flex: 1, overflowX: "auto", overflowY: "hidden",
          display: "flex", alignItems: "center",
          padding: "8px 14px", gap: 5,
        }}>
          {loading && <p style={{ color: D.textMuted, fontSize: 12 }}>Loading…</p>}

          {clips.map((clip, i) => {
            const isSelected   = i === selectedIdx && viewMode === "clip";
            const isDragging   = dragIdx === i;
            const isDragOver   = dragOverIdx === i && dragIdx !== null && dragIdx !== i;
            const clipDur      = (clip.trimEnd ?? clip.duration) - (clip.trimStart ?? 0);
            const w            = Math.max(88, Math.min(160, clipDur * 18));
            return (
              <div
                key={`${clip.index}-${i}`}
                draggable
                onDragStart={() => handleDragStart(i)}
                onDragOver={e => handleDragOver(e, i)}
                onDrop={e => handleDrop(e, i)}
                onDragEnd={handleDragEnd}
                onClick={() => { handleClipSelect(i); setFinalUrl(null); }}
                style={{
                  flexShrink: 0, width: w, height: 90,
                  borderRadius: 8, overflow: "hidden",
                  background: D.card,
                  border: `2px solid ${isSelected ? D.accent : isDragOver ? "rgba(59,130,246,0.4)" : D.border}`,
                  cursor: "grab", position: "relative",
                  opacity: isDragging ? 0.35 : 1,
                  transition: "border-color 0.1s, box-shadow 0.1s",
                  boxShadow: isSelected ? `0 0 0 1px ${D.accent}, 0 0 16px ${D.accentGlow}` : "none",
                  userSelect: "none",
                }}
              >
                {/* Thumbnail */}
                <div style={{ height: 62, background: "#0d0d0d", position: "relative", overflow: "hidden" }}>
                  {clip.thumb ? (
                    <img
                      src={`${API}${clip.thumb}`} alt=""
                      style={{ width: "100%", height: "100%", objectFit: "cover", display: "block" }}
                      onError={e => { (e.currentTarget as HTMLImageElement).style.display = "none"; }}
                    />
                  ) : (
                    <div style={{ width: "100%", height: "100%", display: "flex", alignItems: "center", justifyContent: "center", color: D.textDim, fontSize: 18 }}>🎬</div>
                  )}
                  {isSelected && <div style={{ position: "absolute", inset: 0, background: "rgba(59,130,246,0.1)", pointerEvents: "none" }} />}
                  {/* Trim indicators */}
                  {(clip.trimStart ?? 0) > 0 && (
                    <div style={{ position: "absolute", top: 0, left: 0, bottom: 0, width: `${((clip.trimStart ?? 0) / clip.duration) * 100}%`, background: "rgba(0,0,0,0.55)", borderRight: "2px solid #f59e0b" }} />
                  )}
                  {(clip.trimEnd ?? clip.duration) < clip.duration && (
                    <div style={{ position: "absolute", top: 0, right: 0, bottom: 0, width: `${((clip.duration - (clip.trimEnd ?? clip.duration)) / clip.duration) * 100}%`, background: "rgba(0,0,0,0.55)", borderLeft: "2px solid #f59e0b" }} />
                  )}
                  {/* Duration badge */}
                  <div style={{ position: "absolute", bottom: 2, right: 3, background: "rgba(0,0,0,0.8)", color: "#fff", fontSize: 8, padding: "1px 4px", borderRadius: 3, fontWeight: 700 }}>
                    {clipDur.toFixed(1)}s
                  </div>
                  {/* Remove button (shows on hover via opacity set on clip card hover) */}
                  <button
                    onClick={e => { e.stopPropagation(); removeClip(i); }}
                    className="clip-remove-btn"
                    style={{
                      position: "absolute", top: 3, left: 3,
                      width: 16, height: 16, borderRadius: 4,
                      background: "rgba(239,68,68,0.9)", border: "none",
                      color: "#fff", cursor: "pointer", fontSize: 9,
                      display: "flex", alignItems: "center", justifyContent: "center",
                      opacity: isSelected ? 1 : 0, transition: "opacity 0.15s",
                    }}
                  >✕</button>
                </div>
                {/* Label row */}
                <div style={{ height: 28, display: "flex", alignItems: "center", padding: "0 6px" }}>
                  <span style={{
                    fontSize: 9, color: isSelected ? D.accent : D.textMuted,
                    fontWeight: isSelected ? 700 : 400,
                    overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", width: "100%",
                  }}>
                    {clip.label}
                  </span>
                </div>
              </div>
            );
          })}

          {/* Add Scene button */}
          {!loading && (
            <div
              onClick={() => addSceneRef.current?.click()}
              style={{
                flexShrink: 0, width: 88, height: 90, borderRadius: 8,
                border: `2px dashed ${addingScene ? D.accent : "rgba(255,255,255,0.12)"}`,
                display: "flex", flexDirection: "column",
                alignItems: "center", justifyContent: "center",
                cursor: "pointer", gap: 5,
                transition: "all 0.18s",
                background: addingScene ? D.accentDim : "transparent",
              }}
              onMouseEnter={e => {
                const el = e.currentTarget as HTMLElement;
                el.style.borderColor = D.accent;
                el.style.background = D.accentDim;
              }}
              onMouseLeave={e => {
                const el = e.currentTarget as HTMLElement;
                el.style.borderColor = "rgba(255,255,255,0.12)";
                el.style.background = "transparent";
              }}
            >
              {addingScene ? (
                <SpinnerInline />
              ) : (
                <>
                  <span style={{ fontSize: 22, color: D.textMuted, lineHeight: 1 }}>+</span>
                  <span style={{ fontSize: 9, color: D.textMuted, textAlign: "center", lineHeight: 1.4 }}>Add<br />Scene</span>
                </>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Hidden file inputs */}
      <input ref={replaceRef} type="file" accept="video/*,.mp4" style={{ display: "none" }} onChange={handleReplaceFile} />
      <input ref={addSceneRef} type="file" accept="video/*,.mp4" style={{ display: "none" }} onChange={handleAddScene} />
      <input ref={audioRef} type="file" accept="audio/*,.mp3,.wav,.m4a,.aac" style={{ display: "none" }} onChange={handleAddAudio} />

      <style>{`
        @keyframes spin { to { transform: rotate(360deg); } }
        input[type="range"] { -webkit-appearance: none; height: 4px; border-radius: 2px; background: rgba(255,255,255,0.08); outline: none; }
        input[type="range"]::-webkit-slider-thumb { -webkit-appearance: none; width: 14px; height: 14px; border-radius: 50%; background: #3b82f6; cursor: pointer; box-shadow: 0 0 6px rgba(59,130,246,0.5); }
        input[type="range"]::-moz-range-thumb { width: 14px; height: 14px; border-radius: 50%; background: #3b82f6; cursor: pointer; border: none; }
      `}</style>
    </div>
  );
}

function Spinner() {
  return (
    <div style={{ width: 32, height: 32, border: "3px solid rgba(59,130,246,0.15)", borderTopColor: "#3b82f6", borderRadius: "50%", animation: "spin 0.8s linear infinite" }} />
  );
}

function SpinnerInline() {
  return (
    <div style={{ width: 14, height: 14, border: "2px solid rgba(59,130,246,0.2)", borderTopColor: "#3b82f6", borderRadius: "50%", animation: "spin 0.7s linear infinite", display: "inline-block" }} />
  );
}

function btnStyle(disabled: boolean): React.CSSProperties {
  return {
    flex: 1, padding: "7px 6px", borderRadius: 6, border: `1px solid ${disabled ? "rgba(255,255,255,0.05)" : "rgba(255,255,255,0.1)"}`,
    background: disabled ? "rgba(255,255,255,0.03)" : "rgba(255,255,255,0.06)",
    color: disabled ? "#374151" : "#9ca3af", fontSize: 11, fontWeight: 600,
    cursor: disabled ? "not-allowed" : "pointer",
  };
}
