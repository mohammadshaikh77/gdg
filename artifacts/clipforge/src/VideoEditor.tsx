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
};

type RenderStatus = {
  running: boolean;
  progress: number;
  url: string | null;
  error: string | null;
};

export default function VideoEditor({
  mode,
  jobId,
  onClose,
}: {
  mode: string;
  jobId: string;
  onClose: () => void;
}) {
  const [clips, setClips] = useState<EditorClip[]>([]);
  const [loading, setLoading] = useState(true);
  const [fetchError, setFetchError] = useState<string | null>(null);
  const [selectedIdx, setSelectedIdx] = useState(0);
  const [dragIdx, setDragIdx] = useState<number | null>(null);
  const [dragOverIdx, setDragOverIdx] = useState<number | null>(null);
  const [rendering, setRendering] = useState(false);
  const [renderStatus, setRenderStatus] = useState<RenderStatus | null>(null);
  const [finalUrl, setFinalUrl] = useState<string | null>(null);
  const [replaceIdx, setReplaceIdx] = useState<number | null>(null);
  const [replacing, setReplacing] = useState(false);
  const [trimStart, setTrimStart] = useState(0);
  const [trimEnd, setTrimEnd] = useState(0);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const replaceInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    fetchClips();
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, []);

  const fetchClips = async () => {
    setLoading(true);
    setFetchError(null);
    try {
      const r = await fetch(`${API}/api/editor/${mode}/${jobId}/clips`);
      const d = await r.json();
      if (Array.isArray(d.clips)) {
        setClips(d.clips);
        setSelectedIdx(0);
      } else {
        setFetchError(d.error || "Failed to load clips");
      }
    } catch (e: any) {
      setFetchError("Failed to connect: " + e.message);
    } finally {
      setLoading(false);
    }
  };

  const removeClip = (idx: number) => {
    setClips((prev) => {
      const next = prev.filter((_, i) => i !== idx);
      setSelectedIdx((s) => Math.min(s, Math.max(0, next.length - 1)));
      return next;
    });
    setFinalUrl(null);
  };

  const handleDragStart = (idx: number) => {
    setDragIdx(idx);
  };

  const handleDragOver = (e: React.DragEvent, idx: number) => {
    e.preventDefault();
    setDragOverIdx(idx);
  };

  const handleDrop = (e: React.DragEvent, idx: number) => {
    e.preventDefault();
    if (dragIdx === null || dragIdx === idx) {
      setDragIdx(null);
      setDragOverIdx(null);
      return;
    }
    setClips((prev) => {
      const arr = [...prev];
      const [removed] = arr.splice(dragIdx, 1);
      arr.splice(idx, 0, removed);
      return arr;
    });
    setSelectedIdx(idx);
    setDragIdx(null);
    setDragOverIdx(null);
    setFinalUrl(null);
  };

  const handleDragEnd = () => {
    setDragIdx(null);
    setDragOverIdx(null);
  };

  const handleRerender = async () => {
    if (clips.length === 0 || rendering) return;
    setRendering(true);
    setFinalUrl(null);
    setRenderStatus({ running: true, progress: 0, url: null, error: null });

    try {
      const clipOrder = clips.map((c) => ({
        index: c.index,
        trim_start: c.trimStart || 0,
        trim_end: c.trimEnd || c.duration,
      }));
      await fetch(`${API}/api/editor/${mode}/${jobId}/render`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ clip_order: clipOrder }),
      });
      if (pollRef.current) clearInterval(pollRef.current);
      pollRef.current = setInterval(async () => {
        try {
          const r = await fetch(
            `${API}/api/editor/${mode}/${jobId}/render-status`
          );
          const d: RenderStatus = await r.json();
          setRenderStatus(d);
          if (!d.running) {
            clearInterval(pollRef.current!);
            setRendering(false);
            if (d.url) setFinalUrl(`${API}${d.url}`);
          }
        } catch {
          /* ignore */
        }
      }, 1000);
    } catch (e: any) {
      setRenderStatus({
        running: false,
        progress: 0,
        url: null,
        error: e.message,
      });
      setRendering(false);
    }
  };

  const handleReplaceClick = (idx: number) => {
    setReplaceIdx(idx);
    replaceInputRef.current?.click();
  };

  const handleReplaceFile = async (
    e: React.ChangeEvent<HTMLInputElement>
  ) => {
    const file = e.target.files?.[0];
    if (!file || replaceIdx === null) return;
    const clip = clips[replaceIdx];
    setReplacing(true);
    const fd = new FormData();
    fd.append("file", file);
    try {
      await fetch(
        `${API}/api/editor/${mode}/${jobId}/replace/${clip.filename}`,
        { method: "POST", body: fd }
      );
      await fetchClips();
    } finally {
      setReplacing(false);
      setReplaceIdx(null);
      e.target.value = "";
    }
  };

  const moveClip = (from: number, to: number) => {
    if (to < 0 || to >= clips.length) return;
    setClips((prev) => {
      const arr = [...prev];
      const [removed] = arr.splice(from, 1);
      arr.splice(to, 0, removed);
      return arr;
    });
    setSelectedIdx(to);
    setFinalUrl(null);
  };

  const selectedClip = clips[selectedIdx];
  const previewSrc = finalUrl
    ? finalUrl
    : selectedClip
    ? `${API}${selectedClip.url}`
    : null;

  const modeLabel: Record<string, string> = {
    horror: "Horror",
    shorts: "Shorts",
    documentary: "Documentary",
    reddit: "Reddit",
    custom: "Custom",
    docstudio: "Doc Studio",
  };

  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 9999,
        background: "rgba(5,0,18,0.98)",
        display: "flex",
        flexDirection: "column",
        fontFamily: "'Inter', sans-serif",
      }}
    >
      {/* ── Top bar ── */}
      <div
        style={{
          padding: "14px 24px",
          borderBottom: "1px solid rgba(255,255,255,0.07)",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          flexShrink: 0,
          background: "rgba(0,0,0,0.4)",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
          <div
            style={{
              width: 36,
              height: 36,
              borderRadius: 10,
              background: "linear-gradient(135deg,#a855f7,#ec4899)",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              fontSize: 16,
            }}
          >
            ✂️
          </div>
          <div>
            <h2
              style={{
                fontWeight: 800,
                fontSize: 17,
                margin: 0,
                color: "#f9fafb",
              }}
            >
              Video Editor
            </h2>
            <p
              style={{
                fontSize: 11,
                color: "#6b7280",
                margin: 0,
                marginTop: 1,
              }}
            >
              {modeLabel[mode] ?? mode} · {clips.length} clips
            </p>
          </div>
        </div>
        <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
          {replacing && (
            <span style={{ fontSize: 12, color: "#c084fc" }}>
              Uploading replacement…
            </span>
          )}
          <button
            onClick={onClose}
            style={{
              background: "rgba(255,255,255,0.06)",
              border: "1px solid rgba(255,255,255,0.1)",
              color: "#9ca3af",
              borderRadius: 8,
              padding: "8px 18px",
              cursor: "pointer",
              fontSize: 13,
              fontWeight: 600,
            }}
          >
            ✕ Close
          </button>
        </div>
      </div>

      {/* ── Body ── */}
      <div style={{ flex: 1, display: "flex", overflow: "hidden" }}>
        {/* ── Left: video preview ── */}
        <div
          style={{
            flex: 1,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            justifyContent: "center",
            padding: "24px 20px",
            minWidth: 0,
            gap: 16,
          }}
        >
          {loading ? (
            <div style={{ textAlign: "center" }}>
              <div
                style={{
                  width: 40,
                  height: 40,
                  border: "3px solid rgba(168,85,247,0.2)",
                  borderTopColor: "#a855f7",
                  borderRadius: "50%",
                  animation: "spin 0.8s linear infinite",
                  margin: "0 auto 16px",
                }}
              />
              <p style={{ color: "#6b7280", fontSize: 14 }}>Loading clips…</p>
            </div>
          ) : fetchError ? (
            <div style={{ textAlign: "center" }}>
              <p style={{ color: "#f87171", marginBottom: 12, fontSize: 14 }}>
                {fetchError}
              </p>
              <button
                onClick={fetchClips}
                style={{
                  color: "#a855f7",
                  background: "none",
                  border: "none",
                  cursor: "pointer",
                  textDecoration: "underline",
                  fontSize: 13,
                }}
              >
                Retry
              </button>
            </div>
          ) : clips.length === 0 ? (
            <p style={{ color: "#6b7280", fontSize: 14 }}>
              No clips found for this job.
            </p>
          ) : previewSrc ? (
            <div
              style={{
                width: "100%",
                maxWidth: 340,
                borderRadius: 16,
                overflow: "hidden",
                background: "#000",
                boxShadow: finalUrl
                  ? "0 0 50px rgba(168,85,247,0.35)"
                  : "0 0 30px rgba(0,0,0,0.5)",
              }}
            >
              <video
                key={previewSrc}
                src={previewSrc}
                controls
                playsInline
                autoPlay={false}
                style={{ width: "100%", display: "block", maxHeight: 560 }}
              />
              {finalUrl && (
                <div
                  style={{
                    padding: "12px 16px",
                    background: "rgba(0,0,0,0.6)",
                    display: "flex",
                    gap: 8,
                  }}
                >
                  <a
                    href={finalUrl}
                    download={`edited_${mode}_${jobId}.mp4`}
                    style={{
                      flex: 1,
                      padding: "11px",
                      borderRadius: 10,
                      background: "linear-gradient(135deg,#a855f7,#ec4899)",
                      color: "#fff",
                      fontWeight: 700,
                      fontSize: 13,
                      textAlign: "center",
                      textDecoration: "none",
                      display: "block",
                    }}
                  >
                    ⬇ Download Edited Video
                  </a>
                </div>
              )}
            </div>
          ) : null}

          {/* Render progress */}
          {renderStatus?.running && (
            <div style={{ textAlign: "center", width: "100%", maxWidth: 300 }}>
              <p
                style={{
                  color: "#c084fc",
                  fontSize: 13,
                  fontWeight: 600,
                  marginBottom: 8,
                }}
              >
                Re-rendering… {renderStatus.progress}%
              </p>
              <div
                style={{
                  height: 4,
                  background: "rgba(255,255,255,0.08)",
                  borderRadius: 999,
                  overflow: "hidden",
                }}
              >
                <div
                  style={{
                    height: "100%",
                    background:
                      "linear-gradient(90deg,#a855f7,#ec4899)",
                    width: `${renderStatus.progress}%`,
                    transition: "width 0.5s ease",
                    borderRadius: 999,
                  }}
                />
              </div>
            </div>
          )}
          {renderStatus?.error && !renderStatus.running && (
            <p
              style={{
                color: "#f87171",
                fontSize: 12,
                textAlign: "center",
                maxWidth: 300,
              }}
            >
              Render error: {renderStatus.error}
            </p>
          )}
          {finalUrl && !renderStatus?.running && (
            <p
              style={{
                color: "#4ade80",
                fontSize: 13,
                fontWeight: 600,
                textAlign: "center",
              }}
            >
              ✓ Edited video ready! Preview above or download.
            </p>
          )}
        </div>

        {/* ── Right: clip timeline + trim panel ── */}
        <div
          style={{
            width: "100%",
            maxWidth: 350,
            flexShrink: 0,
            borderLeft: "1px solid rgba(255,255,255,0.07)",
            display: "flex",
            flexDirection: "column",
            background: "rgba(0,0,0,0.2)",
          }}
        >
          {/* Timeline header */}
          <div
            style={{
              padding: "12px 14px",
              borderBottom: "1px solid rgba(255,255,255,0.06)",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              flexShrink: 0,
            }}
          >
            <span
              style={{
                fontSize: 11,
                color: "#9ca3af",
                fontWeight: 700,
                textTransform: "uppercase",
                letterSpacing: "0.06em",
              }}
            >
              Timeline ({clips.length})
            </span>
            <span style={{ fontSize: 10, color: "#4b5563" }}>
              Drag to reorder
            </span>
          </div>

          {/* Clip list */}
          <div
            style={{
              flex: 1,
              overflowY: "auto",
              padding: "8px 10px",
              display: "flex",
              flexDirection: "column",
              gap: 5,
            }}
          >
            {clips.map((clip, i) => {
              const isSelected = selectedIdx === i;
              const isDragging = dragIdx === i;
              const isDragOver = dragOverIdx === i && dragIdx !== null && dragIdx !== i;
              return (
                <div
                  key={`${clip.index}-${clip.filename}-${i}`}
                  draggable
                  onDragStart={() => handleDragStart(i)}
                  onDragOver={(e) => handleDragOver(e, i)}
                  onDrop={(e) => handleDrop(e, i)}
                  onDragEnd={handleDragEnd}
                  onClick={() => {
                    setSelectedIdx(i);
                    setFinalUrl(null);
                  }}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 8,
                    padding: "8px 9px",
                    borderRadius: 10,
                    cursor: "grab",
                    background: isSelected
                      ? "rgba(168,85,247,0.15)"
                      : isDragOver
                      ? "rgba(168,85,247,0.08)"
                      : "rgba(255,255,255,0.03)",
                    border: `1px solid ${
                      isSelected
                        ? "rgba(168,85,247,0.45)"
                        : isDragOver
                        ? "rgba(168,85,247,0.25)"
                        : "rgba(255,255,255,0.06)"
                    }`,
                    transition: "all 0.12s",
                    opacity: isDragging ? 0.4 : 1,
                    userSelect: "none",
                  }}
                >
                  {/* Drag handle */}
                  <span
                    style={{
                      color: "#374151",
                      fontSize: 15,
                      cursor: "grab",
                      flexShrink: 0,
                      lineHeight: 1,
                    }}
                  >
                    ⠿
                  </span>

                  {/* Thumbnail */}
                  <div
                    style={{
                      width: 52,
                      height: 38,
                      borderRadius: 6,
                      overflow: "hidden",
                      background: "#111",
                      flexShrink: 0,
                      position: "relative",
                      border: "1px solid rgba(255,255,255,0.06)",
                    }}
                  >
                    {clip.thumb ? (
                      <img
                        src={`${API}${clip.thumb}`}
                        alt=""
                        style={{
                          width: "100%",
                          height: "100%",
                          objectFit: "cover",
                        }}
                        onError={(e) => {
                          (e.currentTarget as HTMLImageElement).style.display =
                            "none";
                        }}
                      />
                    ) : (
                      <div
                        style={{
                          width: "100%",
                          height: "100%",
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "center",
                          color: "#374151",
                          fontSize: 11,
                          fontWeight: 700,
                        }}
                      >
                        {i + 1}
                      </div>
                    )}
                    {/* Scene number badge */}
                    <span
                      style={{
                        position: "absolute",
                        bottom: 2,
                        right: 2,
                        background: "rgba(0,0,0,0.75)",
                        color: "#fff",
                        fontSize: 8,
                        padding: "1px 3px",
                        borderRadius: 3,
                        fontWeight: 700,
                      }}
                    >
                      {i + 1}
                    </span>
                  </div>

                  {/* Label + duration */}
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <p
                      style={{
                        fontSize: 12,
                        fontWeight: 600,
                        color: isSelected ? "#e9d5ff" : "#d1d5db",
                        margin: 0,
                        overflow: "hidden",
                        textOverflow: "ellipsis",
                        whiteSpace: "nowrap",
                      }}
                    >
                      {clip.label}
                    </p>
                    {clip.duration > 0 && (
                      <p
                        style={{
                          fontSize: 10,
                          color: "#4b5563",
                          margin: 0,
                          marginTop: 1,
                        }}
                      >
                        {clip.trimStart !== undefined && clip.trimEnd !== undefined
                          ? (clip.trimEnd - clip.trimStart).toFixed(1)
                          : clip.duration.toFixed(1)}s
                      </p>
                    )}
                  </div>

                  {/* Up/Down + Replace + Remove */}
                  <div
                    style={{
                      display: "flex",
                      flexDirection: "column",
                      gap: 2,
                      flexShrink: 0,
                    }}
                  >
                    <div style={{ display: "flex", gap: 2 }}>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          moveClip(i, i - 1);
                        }}
                        disabled={i === 0}
                        title="Move up"
                        style={{
                          width: 20,
                          height: 18,
                          borderRadius: 4,
                          background: "rgba(255,255,255,0.06)",
                          border: "none",
                          color: i === 0 ? "#1f2937" : "#9ca3af",
                          cursor: i === 0 ? "not-allowed" : "pointer",
                          fontSize: 10,
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "center",
                        }}
                      >
                        ↑
                      </button>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          moveClip(i, i + 1);
                        }}
                        disabled={i === clips.length - 1}
                        title="Move down"
                        style={{
                          width: 20,
                          height: 18,
                          borderRadius: 4,
                          background: "rgba(255,255,255,0.06)",
                          border: "none",
                          color:
                            i === clips.length - 1 ? "#1f2937" : "#9ca3af",
                          cursor:
                            i === clips.length - 1
                              ? "not-allowed"
                              : "pointer",
                          fontSize: 10,
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "center",
                        }}
                      >
                        ↓
                      </button>
                    </div>
                    <div style={{ display: "flex", gap: 2 }}>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          handleReplaceClick(i);
                        }}
                        title="Replace with your own clip"
                        style={{
                          width: 20,
                          height: 18,
                          borderRadius: 4,
                          background: "rgba(99,102,241,0.15)",
                          border: "none",
                          color: "#818cf8",
                          cursor: "pointer",
                          fontSize: 9,
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "center",
                        }}
                      >
                        ⇄
                      </button>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          removeClip(i);
                        }}
                        title="Remove this clip"
                        style={{
                          width: 20,
                          height: 18,
                          borderRadius: 4,
                          background: "rgba(239,68,68,0.12)",
                          border: "none",
                          color: "#f87171",
                          cursor: "pointer",
                          fontSize: 11,
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "center",
                        }}
                      >
                        ✕
                      </button>
                    </div>
                  </div>
                </div>
              );
            })}
            {clips.length === 0 && !loading && (
              <p
                style={{
                  fontSize: 12,
                  color: "#4b5563",
                  textAlign: "center",
                  marginTop: 20,
                }}
              >
                All clips removed
              </p>
            )}
          </div>

          {/* Trim panel for selected clip */}
          {selectedClip && (
            <div
              style={{
                padding: "12px",
                borderTop: "1px solid rgba(255,255,255,0.06)",
                background: "rgba(255,255,255,0.02)",
              }}
            >
              <p
                style={{
                  fontSize: 10,
                  fontWeight: 700,
                  color: "#9ca3af",
                  textTransform: "uppercase",
                  margin: "0 0 8px",
                  letterSpacing: "0.06em",
                }}
              >
                Trim Clip
              </p>
              <div style={{ display: "flex", gap: 6, marginBottom: 8, fontSize: 11, color: "#9ca3af" }}>
                <div style={{ flex: 1 }}>
                  <label style={{ display: "block", fontSize: 10, color: "#6b7280", marginBottom: 2 }}>Start</label>
                  <input
                    type="number"
                    min="0"
                    max={selectedClip.duration}
                    step="0.1"
                    value={selectedClip.trimStart ?? 0}
                    onChange={(e) => {
                      const val = Math.max(0, Math.min(parseFloat(e.target.value) || 0, selectedClip.duration));
                      setClips((prev) =>
                        prev.map((c, i) =>
                          i === selectedIdx
                            ? { ...c, trimStart: val, trimEnd: Math.max(val, c.trimEnd ?? c.duration) }
                            : c
                        )
                      );
                      setFinalUrl(null);
                    }}
                    style={{
                      width: "100%",
                      background: "rgba(0,0,0,0.5)",
                      border: "1px solid rgba(255,255,255,0.1)",
                      borderRadius: 6,
                      color: "#d1d5db",
                      padding: "5px 6px",
                      fontSize: 11,
                    }}
                  />
                </div>
                <div style={{ flex: 1 }}>
                  <label style={{ display: "block", fontSize: 10, color: "#6b7280", marginBottom: 2 }}>End</label>
                  <input
                    type="number"
                    min="0"
                    max={selectedClip.duration}
                    step="0.1"
                    value={selectedClip.trimEnd ?? selectedClip.duration}
                    onChange={(e) => {
                      const val = Math.max(0, Math.min(parseFloat(e.target.value) || selectedClip.duration, selectedClip.duration));
                      setClips((prev) =>
                        prev.map((c, i) =>
                          i === selectedIdx
                            ? { ...c, trimEnd: val, trimStart: Math.min(c.trimStart ?? 0, val) }
                            : c
                        )
                      );
                      setFinalUrl(null);
                    }}
                    style={{
                      width: "100%",
                      background: "rgba(0,0,0,0.5)",
                      border: "1px solid rgba(255,255,255,0.1)",
                      borderRadius: 6,
                      color: "#d1d5db",
                      padding: "5px 6px",
                      fontSize: 11,
                    }}
                  />
                </div>
              </div>
              <div style={{ fontSize: 9, color: "#4b5563", textAlign: "center" }}>
                {((selectedClip.trimEnd ?? selectedClip.duration) - (selectedClip.trimStart ?? 0)).toFixed(1)}s
              </div>
            </div>
          )}

          {/* Bottom: render button */}
          <div
            style={{
              padding: "12px",
              borderTop: "1px solid rgba(255,255,255,0.06)",
              flexShrink: 0,
            }}
          >
            <div
              style={{
                fontSize: 11,
                color: "#4b5563",
                marginBottom: 8,
                textAlign: "center",
              }}
            >
              {clips.length} clip{clips.length !== 1 ? "s" : ""} ·{" "}
              {clips.reduce((acc, c) => acc + ((c.trimEnd ?? c.duration) - (c.trimStart ?? 0)), 0).toFixed(1)}s total
            </div>
            <button
              onClick={handleRerender}
              disabled={rendering || clips.length === 0}
              style={{
                width: "100%",
                padding: "12px",
                borderRadius: 12,
                background:
                  rendering || clips.length === 0
                    ? "rgba(168,85,247,0.25)"
                    : "linear-gradient(135deg,#a855f7,#ec4899)",
                color:
                  rendering || clips.length === 0 ? "#6b7280" : "#fff",
                fontWeight: 700,
                fontSize: 14,
                border: "none",
                cursor:
                  rendering || clips.length === 0
                    ? "not-allowed"
                    : "pointer",
                transition: "all 0.2s",
              }}
            >
              {rendering ? "Rendering…" : "🎬 Compile & Re-render"}
            </button>
            {finalUrl && !rendering && (
              <p
                style={{
                  textAlign: "center",
                  fontSize: 11,
                  color: "#4ade80",
                  marginTop: 6,
                  fontWeight: 600,
                }}
              >
                ✓ New video ready
              </p>
            )}
          </div>
        </div>
      </div>

      {/* Hidden file input for clip replacement */}
      <input
        ref={replaceInputRef}
        type="file"
        accept="video/*,.mp4"
        style={{ display: "none" }}
        onChange={handleReplaceFile}
      />

      <style>{`
        @keyframes spin { to { transform: rotate(360deg); } }
      `}</style>
    </div>
  );
}
