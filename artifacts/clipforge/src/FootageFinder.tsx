import { useState, useRef, useCallback } from "react";

const API = "/proc";
const grad = "linear-gradient(135deg, #f59e0b, #f97316)";
const card: React.CSSProperties = {
  background: "rgba(255,255,255,0.05)",
  border: "1px solid rgba(255,255,255,0.1)",
  borderRadius: 20,
  padding: 28,
};

type FootageResult = {
  id: string;
  source: "Pexels" | "Pixabay" | "Wikimedia Commons" | "Vimeo";
  url: string;
  thumbnail: string | null;
  duration: number;
  author: string;
  page_url: string;
  tags: string;
};

const SOURCE_COLORS: Record<string, string> = {
  "Pexels":            "rgba(5,200,122,0.15)",
  "Pixabay":           "rgba(34,131,255,0.15)",
  "Wikimedia Commons": "rgba(168,85,247,0.15)",
  "Vimeo":             "rgba(0,172,239,0.15)",
};
const SOURCE_BORDERS: Record<string, string> = {
  "Pexels":            "rgba(5,200,122,0.4)",
  "Pixabay":           "rgba(34,131,255,0.4)",
  "Wikimedia Commons": "rgba(168,85,247,0.45)",
  "Vimeo":             "rgba(0,172,239,0.5)",
};
const SOURCE_EMOJI: Record<string, string> = {
  "Pexels":            "🟢",
  "Pixabay":           "🔵",
  "Wikimedia Commons": "🟣",
  "Vimeo":             "🎬",
};

type SourceKey = "all" | "pexels" | "pixabay" | "wikimedia" | "vimeo";

const SOURCE_OPTIONS: { key: SourceKey; label: string; emoji: string; color: string; border: string; glow: string }[] = [
  { key: "all",      label: "All Sources",       emoji: "✨", color: "rgba(245,158,11,0.15)", border: "rgba(245,158,11,0.45)", glow: "rgba(245,158,11,0.3)" },
  { key: "pexels",   label: "Pexels",            emoji: "🟢", color: "rgba(5,200,122,0.15)",  border: "rgba(5,200,122,0.5)",   glow: "rgba(5,200,122,0.3)"  },
  { key: "pixabay",  label: "Pixabay",           emoji: "🔵", color: "rgba(34,131,255,0.15)", border: "rgba(34,131,255,0.5)",  glow: "rgba(34,131,255,0.3)" },
  { key: "wikimedia",label: "Wikimedia Commons", emoji: "🟣", color: "rgba(168,85,247,0.15)", border: "rgba(168,85,247,0.5)",  glow: "rgba(168,85,247,0.3)" },
  { key: "vimeo",    label: "Vimeo",             emoji: "🎬", color: "rgba(0,172,239,0.15)",  border: "rgba(0,172,239,0.5)",   glow: "rgba(0,172,239,0.3)"  },
];

export default function FootageFinder() {
  const [prompt, setPrompt]               = useState("");
  const [selectedSource, setSelectedSource] = useState<SourceKey>("all");
  const [results, setResults]             = useState<FootageResult[]>([]);
  const [currentIdx, setCurrentIdx]       = useState(0);
  const [seenIds, setSeenIds]             = useState<string[]>([]);
  const [page, setPage]                   = useState(1);
  const [loading, setLoading]             = useState(false);
  const [retrying, setRetrying]           = useState(false);
  const [error, setError]                 = useState<string | null>(null);
  const [hasSearched, setHasSearched]     = useState(false);
  const [videoError, setVideoError]       = useState(false);
  const videoRef = useRef<HTMLVideoElement | null>(null);

  const resetSearch = () => {
    setResults([]); setCurrentIdx(0); setSeenIds([]);
    setHasSearched(false); setError(null); setPage(1);
  };

  const handleSourceChange = (src: SourceKey) => {
    setSelectedSource(src);
    resetSearch();
  };

  const fetchResults = useCallback(async (
    q: string,
    pg: number,
    exclude: string[],
    src: SourceKey,
  ) => {
    const params = new URLSearchParams({
      query: q,
      page: String(pg),
      exclude_ids: exclude.join(","),
      source: src,
    });
    const r = await fetch(`${API}/api/footage-finder/search?${params}`);
    if (!r.ok) throw new Error("Search failed");
    const data = await r.json();
    return data.results as FootageResult[];
  }, []);

  const handleSearch = async () => {
    if (!prompt.trim()) return;
    setLoading(true);
    setError(null);
    setHasSearched(false);
    setVideoError(false);
    try {
      const res = await fetchResults(prompt.trim(), 1, [], selectedSource);
      if (!res.length) {
        setError("No footage found for that prompt. Try different words.");
        return;
      }
      setResults(res);
      setCurrentIdx(0);
      setSeenIds([res[0].id]);
      setPage(1);
      setHasSearched(true);
    } catch {
      setError("Search failed. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  const handleRetry = async () => {
    setVideoError(false);
    const next = currentIdx + 1;

    // Still have buffered results
    if (next < results.length) {
      setCurrentIdx(next);
      setSeenIds(prev => [...prev, results[next].id]);
      return;
    }

    // Need to fetch more
    setRetrying(true);
    setError(null);
    try {
      const nextPage = page + 1;
      const newRes = await fetchResults(prompt.trim(), nextPage, seenIds, selectedSource);
      if (!newRes.length) {
        const fresh = await fetchResults(prompt.trim(), 1, seenIds, selectedSource);
        if (!fresh.length) {
          setError("No more results found. Try a different prompt.");
          return;
        }
        setResults(fresh);
        setCurrentIdx(0);
        setSeenIds(prev => [...prev, fresh[0].id]);
        setPage(1);
      } else {
        setResults(newRes);
        setCurrentIdx(0);
        setSeenIds(prev => [...prev, newRes[0].id]);
        setPage(nextPage);
      }
    } catch {
      setError("Could not load more footage. Please try again.");
    } finally {
      setRetrying(false);
    }
  };

  const current: FootageResult | null = results[currentIdx] ?? null;
  const isLoading = loading || retrying;
  const totalSeen = seenIds.length;

  return (
    <div style={{ maxWidth: 860, margin: "0 auto" }}>

      {/* Header */}
      <div style={{ textAlign: "center", marginBottom: 32 }}>
        <div style={{ fontSize: 44, marginBottom: 12 }}>🔍</div>
        <h1 style={{ fontSize: 32, fontWeight: 900, marginBottom: 12 }}>
          Footage <span style={{ background: grad, WebkitBackgroundClip: "text", WebkitTextFillColor: "transparent" }}>Finder</span>
        </h1>
        <p style={{ fontSize: 15, color: "#9ca3af", maxWidth: 500, margin: "0 auto" }}>
          Describe exactly what you want to see and pick your source — no editing, just the footage.
        </p>
      </div>

      {/* Source selector */}
      <div style={{ marginBottom: 20 }}>
        <p style={{ fontSize: 12, fontWeight: 600, color: "#6b7280", letterSpacing: "0.05em", marginBottom: 10, textAlign: "center" }}>
          SEARCH IN
        </p>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", justifyContent: "center" }}>
          {SOURCE_OPTIONS.map(opt => {
            const active = selectedSource === opt.key;
            return (
              <button
                key={opt.key}
                onClick={() => handleSourceChange(opt.key)}
                style={{
                  padding: "10px 20px", borderRadius: 12, border: `1.5px solid ${active ? opt.border : "rgba(255,255,255,0.08)"}`,
                  background: active ? opt.color : "rgba(255,255,255,0.03)",
                  color: active ? "#f9fafb" : "#6b7280",
                  fontWeight: active ? 700 : 500, fontSize: 13,
                  cursor: "pointer", transition: "all 0.15s",
                  boxShadow: active ? `0 0 18px ${opt.glow}` : "none",
                  display: "flex", alignItems: "center", gap: 6,
                }}
              >
                <span>{opt.emoji}</span>
                <span>{opt.label}</span>
                {active && (
                  <span style={{ width: 6, height: 6, borderRadius: "50%", background: opt.border, marginLeft: 2 }} />
                )}
              </button>
            );
          })}
        </div>
        {selectedSource !== "all" && (
          <p style={{ fontSize: 11, color: "#4b5563", textAlign: "center", marginTop: 8 }}>
            Only searching <strong style={{ color: "#9ca3af" }}>{SOURCE_OPTIONS.find(o => o.key === selectedSource)?.label}</strong> · <button onClick={() => handleSourceChange("all")} style={{ background: "none", border: "none", color: "#f59e0b", cursor: "pointer", fontSize: 11, padding: 0 }}>search all sources</button>
          </p>
        )}
      </div>

      {/* Search box */}
      <div style={{ ...card, marginBottom: 28 }}>
        <label style={{ display: "block", fontSize: 13, fontWeight: 600, color: "#9ca3af", marginBottom: 10, letterSpacing: "0.04em" }}>
          DESCRIBE THE FOOTAGE YOU WANT
        </label>
        <div style={{ display: "flex", gap: 10 }}>
          <textarea
            value={prompt}
            onChange={e => setPrompt(e.target.value)}
            onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); if (!isLoading) handleSearch(); } }}
            placeholder={"e.g. \"aerial drone shot of dense jungle at sunset\"\n\"time-lapse of busy city street at night\"\n\"close-up of ocean waves crashing on rocks\""}
            rows={3}
            style={{
              flex: 1, background: "rgba(0,0,0,0.35)", border: "1px solid rgba(255,255,255,0.1)",
              borderRadius: 12, padding: "14px 16px", color: "#fff", fontSize: 14,
              outline: "none", resize: "none", lineHeight: 1.6,
            }}
          />
          <button
            onClick={handleSearch}
            disabled={isLoading || !prompt.trim()}
            style={{
              padding: "0 24px", borderRadius: 12, border: "none",
              background: (!prompt.trim() || isLoading) ? "rgba(245,158,11,0.3)" : grad,
              color: "#fff", fontWeight: 700, fontSize: 15, cursor: isLoading || !prompt.trim() ? "not-allowed" : "pointer",
              flexShrink: 0, minWidth: 110, transition: "all 0.15s",
              boxShadow: (!prompt.trim() || isLoading) ? "none" : "0 0 20px rgba(245,158,11,0.3)",
            }}
          >
            {loading ? (
              <span style={{ display: "inline-block", width: 18, height: 18, borderRadius: "50%", border: "3px solid rgba(255,255,255,0.3)", borderTopColor: "#fff", animation: "spin 0.7s linear infinite" }} />
            ) : "🔍 Search"}
          </button>
        </div>
        <p style={{ fontSize: 11, color: "#4b5563", marginTop: 8 }}>
          Press Enter to search · Be specific — mention lighting, camera angle, subject, mood
        </p>
      </div>

      {/* Error */}
      {error && (
        <div style={{ background: "rgba(239,68,68,0.08)", border: "1px solid rgba(239,68,68,0.25)", borderRadius: 14, padding: "14px 20px", marginBottom: 24 }}>
          <p style={{ color: "#f87171", fontSize: 14 }}>⚠ {error}</p>
        </div>
      )}

      {/* Loading skeleton */}
      {(loading || retrying) && (
        <div style={{ ...card, textAlign: "center", padding: 48 }}>
          <div style={{ fontSize: 36, marginBottom: 16 }}>⏳</div>
          <p style={{ color: "#9ca3af", fontSize: 15, fontWeight: 600 }}>
            {retrying ? "Finding the next match…" : `Searching ${SOURCE_OPTIONS.find(o => o.key === selectedSource)?.label ?? "all sources"}…`}
          </p>
          <p style={{ color: "#4b5563", fontSize: 13, marginTop: 6 }}>
            {selectedSource === "all" ? "Comparing across all three libraries for the best visual match" : `Querying ${SOURCE_OPTIONS.find(o => o.key === selectedSource)?.label} for the best match`}
          </p>
          <div style={{ display: "flex", justifyContent: "center", gap: 6, marginTop: 20 }}>
            {[0,1,2].map(i => (
              <div key={i} style={{ width: 8, height: 8, borderRadius: "50%", background: "#f59e0b", animation: `pulse 1.2s ${i * 0.2}s ease-in-out infinite` }} />
            ))}
          </div>
        </div>
      )}

      {/* Result card */}
      {hasSearched && current && !loading && !retrying && (
        <div style={{ ...card, padding: 0, overflow: "hidden" }}>

          {/* Video player */}
          <div style={{ position: "relative", background: "#000", aspectRatio: "16/9" }}>
            {!videoError ? (
              <video
                ref={videoRef}
                key={current.url}
                src={current.url}
                autoPlay
                muted
                loop
                playsInline
                controls
                onError={() => setVideoError(true)}
                style={{ width: "100%", height: "100%", objectFit: "cover", display: "block" }}
              />
            ) : (
              /* Fallback: show thumbnail with error message */
              <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 12 }}>
                {current.thumbnail && (
                  <img src={current.thumbnail} alt="" style={{ position: "absolute", inset: 0, width: "100%", height: "100%", objectFit: "cover", opacity: 0.4 }} />
                )}
                <div style={{ position: "relative", textAlign: "center" }}>
                  <p style={{ color: "#9ca3af", fontSize: 14 }}>⚠ Preview unavailable</p>
                  <a href={current.url} target="_blank" rel="noreferrer" style={{ color: "#f59e0b", fontSize: 13, textDecoration: "underline" }}>Open video directly ↗</a>
                </div>
              </div>
            )}

            {/* Source badge on video */}
            <div style={{
              position: "absolute", top: 14, left: 14,
              background: SOURCE_COLORS[current.source],
              border: `1px solid ${SOURCE_BORDERS[current.source]}`,
              borderRadius: 99, padding: "4px 12px", fontSize: 12, fontWeight: 700, color: "#fff",
              backdropFilter: "blur(8px)",
            }}>
              {SOURCE_EMOJI[current.source]} {current.source}
            </div>

            {/* Duration badge */}
            {current.duration > 0 && (
              <div style={{
                position: "absolute", top: 14, right: 14,
                background: "rgba(0,0,0,0.7)", borderRadius: 99, padding: "4px 10px",
                fontSize: 12, fontWeight: 600, color: "#e5e7eb",
                backdropFilter: "blur(8px)",
              }}>
                {current.duration}s
              </div>
            )}

            {/* Result counter */}
            <div style={{
              position: "absolute", bottom: 14, right: 14,
              background: "rgba(0,0,0,0.65)", borderRadius: 99, padding: "3px 10px",
              fontSize: 11, color: "#9ca3af", backdropFilter: "blur(8px)",
            }}>
              result #{totalSeen}
            </div>
          </div>

          {/* Footer info + actions */}
          <div style={{ padding: "20px 24px" }}>
            {/* Tags */}
            {current.tags && (
              <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginBottom: 14 }}>
                {current.tags.split(",").slice(0, 6).map(t => t.trim()).filter(Boolean).map(tag => (
                  <span key={tag} style={{ fontSize: 11, padding: "3px 10px", borderRadius: 99, background: "rgba(255,255,255,0.06)", color: "#9ca3af" }}>
                    {tag}
                  </span>
                ))}
              </div>
            )}

            {/* Author */}
            {current.author && (
              <p style={{ fontSize: 13, color: "#6b7280", marginBottom: 16 }}>
                by <span style={{ color: "#9ca3af", fontWeight: 600 }}>{current.author}</span>
                {" · "}
                <a href={current.page_url} target="_blank" rel="noreferrer" style={{ color: "#f59e0b", textDecoration: "none", fontSize: 12 }}>
                  View on {current.source} ↗
                </a>
              </p>
            )}

            {/* Action buttons */}
            <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>

              {/* Download */}
              <a
                href={current.url}
                download
                target="_blank"
                rel="noreferrer"
                style={{
                  padding: "11px 22px", borderRadius: 12,
                  background: grad, color: "#fff",
                  fontWeight: 700, fontSize: 14, textDecoration: "none",
                  display: "inline-flex", alignItems: "center", gap: 8,
                  boxShadow: "0 0 20px rgba(245,158,11,0.3)",
                }}
              >
                ⬇ Download Footage
              </a>

              {/* Not what I wanted */}
              <button
                onClick={handleRetry}
                disabled={retrying}
                style={{
                  flex: 1, padding: "11px 22px", borderRadius: 12,
                  border: "1px solid rgba(255,255,255,0.12)",
                  background: "rgba(255,255,255,0.04)",
                  color: "#9ca3af", fontWeight: 600, fontSize: 14,
                  cursor: retrying ? "not-allowed" : "pointer",
                  display: "flex", alignItems: "center", justifyContent: "center", gap: 8,
                  transition: "all 0.15s",
                  minWidth: 180,
                }}
                onMouseEnter={e => { if (!retrying) { (e.currentTarget as HTMLButtonElement).style.background = "rgba(255,255,255,0.08)"; (e.currentTarget as HTMLButtonElement).style.color = "#e5e7eb"; } }}
                onMouseLeave={e => { (e.currentTarget as HTMLButtonElement).style.background = "rgba(255,255,255,0.04)"; (e.currentTarget as HTMLButtonElement).style.color = "#9ca3af"; }}
              >
                {retrying ? (
                  <><span style={{ display: "inline-block", width: 14, height: 14, borderRadius: "50%", border: "2px solid #6b7280", borderTopColor: "#e5e7eb", animation: "spin 0.7s linear infinite" }} /> Finding next…</>
                ) : (
                  <>🔄 Not what I wanted — show me another</>
                )}
              </button>

              {/* New search */}
              <button
                onClick={() => { resetSearch(); setPrompt(""); }}
                style={{
                  padding: "11px 18px", borderRadius: 12,
                  border: "1px solid rgba(255,255,255,0.08)",
                  background: "transparent",
                  color: "#6b7280", fontWeight: 600, fontSize: 13,
                  cursor: "pointer",
                }}
              >
                ✕ New search
              </button>
            </div>

            {/* Seen counter */}
            {totalSeen > 1 && (
              <p style={{ fontSize: 12, color: "#4b5563", marginTop: 12 }}>
                Searched through <span style={{ color: "#9ca3af", fontWeight: 600 }}>{totalSeen}</span> results so far
              </p>
            )}
          </div>
        </div>
      )}

      {/* Empty state */}
      {!hasSearched && !loading && !error && (
        <div style={{ textAlign: "center", padding: "48px 0", color: "#4b5563" }}>
          <div style={{ fontSize: 56, marginBottom: 16, opacity: 0.4 }}>🎥</div>
          <p style={{ fontSize: 15 }}>Describe your shot above and hit Search</p>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill,minmax(200px,1fr))", gap: 10, marginTop: 28, textAlign: "left" }}>
            {[
              "aerial view of mountains at golden hour",
              "close-up of person typing on keyboard",
              "crowded marketplace in India",
              "slow motion ocean waves at sunset",
              "time-lapse night sky with stars",
              "corporate team meeting in office",
            ].map(ex => (
              <button key={ex} onClick={() => setPrompt(ex)} style={{
                padding: "10px 14px", borderRadius: 10,
                border: "1px solid rgba(255,255,255,0.07)",
                background: "rgba(255,255,255,0.03)",
                color: "#6b7280", fontSize: 12, cursor: "pointer",
                textAlign: "left", transition: "all 0.15s",
              }}
                onMouseEnter={e => { (e.currentTarget as HTMLButtonElement).style.background = "rgba(245,158,11,0.08)"; (e.currentTarget as HTMLButtonElement).style.color = "#e5e7eb"; (e.currentTarget as HTMLButtonElement).style.borderColor = "rgba(245,158,11,0.3)"; }}
                onMouseLeave={e => { (e.currentTarget as HTMLButtonElement).style.background = "rgba(255,255,255,0.03)"; (e.currentTarget as HTMLButtonElement).style.color = "#6b7280"; (e.currentTarget as HTMLButtonElement).style.borderColor = "rgba(255,255,255,0.07)"; }}
              >
                "{ex}"
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
