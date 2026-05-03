import { useState, useEffect, useRef, useCallback } from "react";

const API = "/proc";

const bloodRed  = "#cc0000";
const darkRed   = "#7f0000";
const horrorGrad = "linear-gradient(135deg, #7f0000, #1a0000)";
const activeGrad = "linear-gradient(135deg, #cc0000, #7f0000)";

const card: React.CSSProperties = {
  background: "rgba(10,0,0,0.7)",
  border: "1px solid rgba(180,0,0,0.3)",
  borderRadius: 18,
  padding: 24,
  marginBottom: 20,
};

const inputStyle: React.CSSProperties = {
  background: "rgba(0,0,0,0.5)",
  border: "1px solid rgba(180,0,0,0.35)",
  borderRadius: 10,
  color: "#f9fafb",
  padding: "10px 14px",
  fontSize: 14,
  outline: "none",
  width: "100%",
  boxSizing: "border-box",
};

const DAYS = ["mon","tue","wed","thu","fri","sat","sun"];
const DAY_LABELS: Record<string,string> = { mon:"M", tue:"T", wed:"W", thu:"T", fri:"F", sat:"S", sun:"S" };

type Config = {
  enabled: boolean;
  schedule_hour: number;
  schedule_minute: number;
  days_of_week: string[];
  topics: string[];
  topic_mode: string;
  title_tpl: string;
  tags: string[];
};

type Status = {
  running: boolean;
  run_id: string | null;
  topic: string;
  phase: string;
  progress: number;
  log: string[];
  last_run: number | null;
  next_run: string | null;
  enabled: boolean;
  connected: boolean;
  channel_name: string;
  channel_id: string;
};

type HistoryItem = {
  id: number;
  run_id: string;
  topic: string;
  status: string;
  youtube_url: string;
  yt_video_id: string;
  started_at: number;
  finished_at: number | null;
  error_msg: string;
};

const DEFAULT_TOPICS = [
  "The Bunny Man","Slender Man","The Rake","Jeff the Killer",
  "The Black Eyed Kids","Skinwalker Ranch","Haunted Hospital",
  "The Shadow People","Room 1408","The Midnight Man",
];

const statusColor = (s: string) => {
  if (s === "uploaded") return "#22c55e";
  if (s === "done_test") return "#a78bfa";
  if (s === "running") return "#f59e0b";
  if (s.includes("fail") || s === "error") return "#ef4444";
  return "#6b7280";
};

const statusLabel = (s: string) => {
  const map: Record<string,string> = {
    uploaded: "Uploaded",
    done_test: "Test Done",
    done_no_upload: "Saved (no YT)",
    running: "Running",
    upload_failed: "Upload Failed",
    error: "Error",
  };
  return map[s] || s;
};

function fmtTime(ts: number | null) {
  if (!ts) return "—";
  return new Date(ts * 1000).toLocaleString();
}

function fmtNextRun(iso: string | null) {
  if (!iso) return "—";
  try {
    const d = new Date(iso);
    return d.toLocaleString();
  } catch { return iso; }
}

export default function HorrorAutoMode() {
  const [cfg, setCfg]         = useState<Config>({
    enabled: false,
    schedule_hour: 15,
    schedule_minute: 0,
    days_of_week: [...DAYS],
    topics: [...DEFAULT_TOPICS],
    topic_mode: "random",
    title_tpl: "{topic} - Horror Short #shorts #horror #scary",
    tags: ["shorts","horror","scary","creepy","supernatural"],
  });
  const [status, setStatus]   = useState<Status | null>(null);
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [saving, setSaving]   = useState(false);
  const [saveMsg, setSaveMsg] = useState("");
  const [newTopic, setNewTopic] = useState("");
  const [activeTab, setActiveTab] = useState<"setup"|"live"|"history">("setup");

  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const fetchStatus = useCallback(async () => {
    try {
      const r = await fetch(`${API}/api/horror-auto/status`);
      const d: Status = await r.json();
      setStatus(d);
    } catch { /* ignore */ }
  }, []);

  const fetchHistory = useCallback(async () => {
    try {
      const r = await fetch(`${API}/api/horror-auto/history`);
      const d = await r.json();
      setHistory(d.history || []);
    } catch { /* ignore */ }
  }, []);

  const fetchConfig = useCallback(async () => {
    try {
      const r = await fetch(`${API}/api/horror-auto/config`);
      const d = await r.json();
      if (d && d.id) setCfg(c => ({ ...c, ...d }));
    } catch { /* ignore */ }
  }, []);

  useEffect(() => {
    fetchConfig();
    fetchStatus();
    fetchHistory();
    pollRef.current = setInterval(() => {
      fetchStatus();
      fetchHistory();
    }, 4000);
    return () => { if (pollRef.current) clearInterval(pollRef.current); };
  }, [fetchConfig, fetchStatus, fetchHistory]);

  const saveConfig = async (patch?: Partial<Config>) => {
    const toSave = { ...cfg, ...(patch || {}) };
    setCfg(toSave);
    setSaving(true);
    setSaveMsg("");
    try {
      await fetch(`${API}/api/horror-auto/config`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(toSave),
      });
      setSaveMsg("Saved!");
      await fetchStatus();
    } catch {
      setSaveMsg("Save failed.");
    } finally {
      setSaving(false);
      setTimeout(() => setSaveMsg(""), 2500);
    }
  };

  const toggleEnable = () => saveConfig({ enabled: !cfg.enabled });

  const triggerRun = async (testMode = false) => {
    try {
      const r = await fetch(`${API}/api/horror-auto/run`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ test_mode: testMode }),
      });
      const d = await r.json();
      if (d.error) alert(d.error);
      else setActiveTab("live");
    } catch (e: any) { alert("Error: " + e.message); }
  };

  const connectYouTube = async () => {
    const r = await fetch(`${API}/api/automation/auth/start`);
    const d = await r.json();
    if (d.auth_url) window.open(d.auth_url, "_blank", "width=500,height=700");
  };

  const addTopic = () => {
    const t = newTopic.trim();
    if (!t || cfg.topics.includes(t)) return;
    saveConfig({ topics: [...cfg.topics, t] });
    setNewTopic("");
  };

  const removeTopic = (t: string) => saveConfig({ topics: cfg.topics.filter(x => x !== t) });

  const isRunning = status?.running;
  const isConnected = status?.connected;

  return (
    <div style={{ position: "relative", zIndex: 1 }}>

      {/* ── Hero ── */}
      <div style={{ textAlign: "center", marginBottom: 36 }}>
        <div style={{ fontSize: 44, marginBottom: 10, filter: "drop-shadow(0 0 20px #cc000099)" }}>🤖💀</div>
        <h1 style={{ fontSize: "clamp(1.6rem,4vw,2.4rem)", fontWeight: 900, marginBottom: 10, lineHeight: 1.15 }}>
          Horror Auto Mode
        </h1>
        <p style={{ color: "#9ca3af", fontSize: 15, maxWidth: 480, margin: "0 auto", lineHeight: 1.6 }}>
          Set it and forget it. Every day, ClipForge picks a horror topic, generates a full
          AI horror short, and posts it to your YouTube channel — fully automatic.
        </p>
      </div>

      {/* ── Enable toggle banner ── */}
      <div style={{
        ...card,
        display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 12,
        border: cfg.enabled ? "1px solid rgba(204,0,0,0.6)" : "1px solid rgba(180,0,0,0.2)",
        boxShadow: cfg.enabled ? "0 0 32px rgba(180,0,0,0.2)" : "none",
        transition: "all 0.3s",
      }}>
        <div>
          <div style={{ fontWeight: 800, fontSize: 16 }}>
            {cfg.enabled ? "🔴 Auto Mode is ON" : "⚫ Auto Mode is OFF"}
          </div>
          <div style={{ color: "#9ca3af", fontSize: 13, marginTop: 4 }}>
            {cfg.enabled
              ? `Next post: ${fmtNextRun(status?.next_run || null)}`
              : "Enable to start posting horror shorts daily."}
          </div>
        </div>
        <button
          onClick={toggleEnable}
          disabled={saving}
          style={{
            padding: "12px 28px", borderRadius: 12, border: "none", cursor: "pointer",
            fontWeight: 800, fontSize: 14,
            background: cfg.enabled ? "rgba(220,0,0,0.2)" : activeGrad,
            color: cfg.enabled ? "#f87171" : "#fff",
            boxShadow: cfg.enabled ? "none" : "0 4px 20px rgba(180,0,0,0.35)",
            transition: "all 0.2s",
          }}
        >
          {cfg.enabled ? "Disable Auto Mode" : "Enable Auto Mode"}
        </button>
      </div>

      {/* ── Tab nav ── */}
      <div style={{ display: "flex", gap: 8, marginBottom: 24, flexWrap: "wrap" }}>
        {([["setup","⚙️ Setup"],["live","📡 Live Status"],["history","📜 History"]] as const).map(([t, label]) => (
          <button
            key={t}
            onClick={() => setActiveTab(t)}
            style={{
              padding: "8px 18px", borderRadius: 999, border: "none", cursor: "pointer",
              fontSize: 13, fontWeight: 700, transition: "all 0.2s",
              background: activeTab === t ? horrorGrad : "rgba(180,0,0,0.1)",
              color: activeTab === t ? "#fff" : "#9ca3af",
              boxShadow: activeTab === t ? "0 2px 12px rgba(180,0,0,0.3)" : "none",
            }}
          >{label}</button>
        ))}
      </div>

      {/* ══════════════ SETUP TAB ══════════════ */}
      {activeTab === "setup" && (
        <>
          {/* YouTube connection */}
          <div style={card}>
            <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 16, color: "#e5e7eb" }}>
              📺 YouTube Connection
            </div>
            {isConnected ? (
              <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                <div style={{
                  width: 40, height: 40, borderRadius: "50%",
                  background: "rgba(34,197,94,0.15)", border: "1px solid rgba(34,197,94,0.4)",
                  display: "flex", alignItems: "center", justifyContent: "center", fontSize: 18,
                }}>✓</div>
                <div>
                  <div style={{ fontWeight: 700, color: "#22c55e" }}>Connected</div>
                  <div style={{ fontSize: 13, color: "#9ca3af" }}>{status?.channel_name || "YouTube Channel"}</div>
                </div>
              </div>
            ) : (
              <div>
                <p style={{ color: "#9ca3af", fontSize: 14, marginBottom: 14 }}>
                  Connect your YouTube account so ClipForge can auto-post horror shorts.
                </p>
                <button
                  onClick={connectYouTube}
                  style={{
                    padding: "11px 24px", borderRadius: 10, border: "none", cursor: "pointer",
                    background: "linear-gradient(135deg,#dc2626,#991b1b)", color: "#fff",
                    fontWeight: 700, fontSize: 14,
                  }}
                >
                  🔗 Connect YouTube Account
                </button>
              </div>
            )}
          </div>

          {/* Schedule */}
          <div style={card}>
            <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 18, color: "#e5e7eb" }}>
              🕐 Schedule
            </div>
            <div style={{ display: "flex", gap: 12, flexWrap: "wrap", marginBottom: 20 }}>
              <div style={{ flex: 1, minWidth: 120 }}>
                <label style={{ display: "block", fontSize: 12, color: "#9ca3af", marginBottom: 6 }}>Hour (UTC)</label>
                <select
                  value={cfg.schedule_hour}
                  onChange={e => setCfg(c => ({ ...c, schedule_hour: +e.target.value }))}
                  style={{ ...inputStyle, paddingRight: 8 }}
                >
                  {Array.from({ length: 24 }, (_, i) => (
                    <option key={i} value={i}>{String(i).padStart(2,"0")}:00</option>
                  ))}
                </select>
              </div>
              <div style={{ flex: 1, minWidth: 120 }}>
                <label style={{ display: "block", fontSize: 12, color: "#9ca3af", marginBottom: 6 }}>Minute</label>
                <select
                  value={cfg.schedule_minute}
                  onChange={e => setCfg(c => ({ ...c, schedule_minute: +e.target.value }))}
                  style={{ ...inputStyle, paddingRight: 8 }}
                >
                  {[0,5,10,15,20,25,30,35,40,45,50,55].map(m => (
                    <option key={m} value={m}>{String(m).padStart(2,"0")}</option>
                  ))}
                </select>
              </div>
            </div>

            <label style={{ display: "block", fontSize: 12, color: "#9ca3af", marginBottom: 8 }}>Days of week</label>
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 20 }}>
              {DAYS.map(d => {
                const active = cfg.days_of_week.includes(d);
                return (
                  <button
                    key={d}
                    onClick={() => setCfg(c => ({
                      ...c,
                      days_of_week: active
                        ? c.days_of_week.filter(x => x !== d)
                        : [...c.days_of_week, d],
                    }))}
                    style={{
                      width: 38, height: 38, borderRadius: "50%", border: "none",
                      cursor: "pointer", fontSize: 13, fontWeight: 700,
                      background: active ? horrorGrad : "rgba(255,255,255,0.06)",
                      color: active ? "#fff" : "#6b7280",
                      transition: "all 0.2s",
                    }}
                  >{DAY_LABELS[d]}</button>
                );
              })}
            </div>
          </div>

          {/* Topic pool */}
          <div style={card}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 16 }}>
              <div style={{ fontWeight: 700, fontSize: 15, color: "#e5e7eb" }}>💀 Topic Pool</div>
              <div style={{ display: "flex", gap: 8 }}>
                {["random","sequential"].map(m => (
                  <button
                    key={m}
                    onClick={() => setCfg(c => ({ ...c, topic_mode: m }))}
                    style={{
                      padding: "5px 14px", borderRadius: 999, border: "none", cursor: "pointer",
                      fontSize: 11, fontWeight: 700,
                      background: cfg.topic_mode === m ? horrorGrad : "rgba(255,255,255,0.06)",
                      color: cfg.topic_mode === m ? "#fff" : "#6b7280",
                    }}
                  >{m === "random" ? "🎲 Random" : "🔢 Sequential"}</button>
                ))}
              </div>
            </div>
            <p style={{ color: "#6b7280", fontSize: 13, marginBottom: 14 }}>
              ClipForge picks one topic per day. Add your own legends, urban myths, or horror themes.
            </p>

            <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginBottom: 16 }}>
              {cfg.topics.map(t => (
                <div
                  key={t}
                  style={{
                    display: "flex", alignItems: "center", gap: 6,
                    padding: "6px 12px", borderRadius: 999,
                    background: "rgba(180,0,0,0.12)", border: "1px solid rgba(180,0,0,0.25)",
                    fontSize: 13, color: "#fca5a5",
                  }}
                >
                  {t}
                  <button
                    onClick={() => removeTopic(t)}
                    style={{ background: "none", border: "none", cursor: "pointer", color: "#9ca3af", fontSize: 12, padding: "0 2px", lineHeight: 1 }}
                  >✕</button>
                </div>
              ))}
            </div>

            <div style={{ display: "flex", gap: 8 }}>
              <input
                value={newTopic}
                onChange={e => setNewTopic(e.target.value)}
                onKeyDown={e => { if (e.key === "Enter") addTopic(); }}
                placeholder="Add topic (e.g. The Slender Man)…"
                style={{ ...inputStyle, flex: 1 }}
              />
              <button
                onClick={addTopic}
                style={{
                  padding: "10px 20px", borderRadius: 10, border: "none", cursor: "pointer",
                  background: horrorGrad, color: "#fff", fontWeight: 700, fontSize: 14, flexShrink: 0,
                }}
              >+ Add</button>
            </div>
          </div>

          {/* Title template */}
          <div style={card}>
            <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 14, color: "#e5e7eb" }}>
              📝 Video Title Template
            </div>
            <input
              value={cfg.title_tpl}
              onChange={e => setCfg(c => ({ ...c, title_tpl: e.target.value }))}
              style={inputStyle}
              placeholder="{topic} - Horror Short #shorts #horror"
            />
            <p style={{ fontSize: 12, color: "#6b7280", marginTop: 8 }}>
              Use <code style={{ color: "#f87171" }}>{"{topic}"}</code> to insert the chosen topic name.
            </p>
          </div>

          {/* Tags */}
          <div style={card}>
            <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 14, color: "#e5e7eb" }}>🏷️ YouTube Tags</div>
            <input
              value={cfg.tags.join(", ")}
              onChange={e => setCfg(c => ({ ...c, tags: e.target.value.split(",").map(t => t.trim()).filter(Boolean) }))}
              style={inputStyle}
              placeholder="shorts, horror, scary, creepy"
            />
            <p style={{ fontSize: 12, color: "#6b7280", marginTop: 8 }}>Comma-separated tags added to every upload.</p>
          </div>

          {/* Save + manual run */}
          <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
            <button
              onClick={() => saveConfig()}
              disabled={saving}
              style={{
                flex: 1, padding: "14px", borderRadius: 12, border: "none", cursor: saving ? "not-allowed" : "pointer",
                background: horrorGrad, color: "#fff", fontWeight: 800, fontSize: 15,
                boxShadow: "0 4px 20px rgba(180,0,0,0.35)", opacity: saving ? 0.6 : 1,
              }}
            >
              {saving ? "Saving…" : "💾 Save Settings"}
            </button>
            <button
              onClick={() => triggerRun(false)}
              disabled={!!isRunning}
              style={{
                flex: 1, padding: "14px", borderRadius: 12,
                border: "1px solid rgba(180,0,0,0.3)",
                cursor: isRunning ? "not-allowed" : "pointer",
                background: isRunning ? "rgba(180,0,0,0.2)" : "rgba(180,0,0,0.15)",
                color: isRunning ? "#6b7280" : "#fca5a5",
                fontWeight: 700, fontSize: 14, opacity: isRunning ? 0.6 : 1,
              }}
            >
              {isRunning ? "⏳ Already Running…" : "▶ Run Now"}
            </button>
          </div>
          {saveMsg && (
            <p style={{ textAlign: "center", color: saveMsg.includes("fail") ? "#f87171" : "#22c55e", marginTop: 12, fontSize: 14 }}>
              {saveMsg}
            </p>
          )}
        </>
      )}

      {/* ══════════════ LIVE STATUS TAB ══════════════ */}
      {activeTab === "live" && (
        <div>
          {/* Status card */}
          <div style={{ ...card, border: isRunning ? "1px solid rgba(204,0,0,0.5)" : "1px solid rgba(180,0,0,0.2)" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 18 }}>
              <div style={{
                width: 12, height: 12, borderRadius: "50%",
                background: isRunning ? "#cc0000" : "#374151",
                boxShadow: isRunning ? "0 0 8px #cc0000" : "none",
                animation: isRunning ? "pulse 1s infinite" : "none",
              }} />
              <span style={{ fontWeight: 700, fontSize: 16 }}>
                {isRunning ? "Running…" : "Idle"}
              </span>
              {status?.topic && (
                <span style={{ fontSize: 13, color: "#f87171", marginLeft: "auto" }}>
                  Topic: {status.topic}
                </span>
              )}
            </div>

            {/* Progress bar */}
            {isRunning && (
              <>
                <div style={{ height: 6, background: "rgba(255,255,255,0.06)", borderRadius: 999, marginBottom: 12, overflow: "hidden" }}>
                  <div style={{
                    height: "100%",
                    width: `${status?.progress || 0}%`,
                    background: "linear-gradient(90deg,#7f0000,#cc0000)",
                    borderRadius: 999,
                    transition: "width 0.6s ease",
                  }} />
                </div>
                <p style={{ fontSize: 13, color: "#fca5a5", marginBottom: 16, fontStyle: "italic" }}>
                  {status?.phase || ""}
                </p>
              </>
            )}

            <div style={{ display: "flex", gap: 24, flexWrap: "wrap" }}>
              <div>
                <div style={{ fontSize: 11, color: "#6b7280", marginBottom: 2 }}>LAST RUN</div>
                <div style={{ fontSize: 13, color: "#e5e7eb" }}>{fmtTime(status?.last_run || null)}</div>
              </div>
              <div>
                <div style={{ fontSize: 11, color: "#6b7280", marginBottom: 2 }}>NEXT RUN</div>
                <div style={{ fontSize: 13, color: cfg.enabled ? "#fca5a5" : "#6b7280" }}>
                  {cfg.enabled ? fmtNextRun(status?.next_run || null) : "Auto Mode is off"}
                </div>
              </div>
              <div>
                <div style={{ fontSize: 11, color: "#6b7280", marginBottom: 2 }}>CHANNEL</div>
                <div style={{ fontSize: 13, color: isConnected ? "#22c55e" : "#6b7280" }}>
                  {isConnected ? (status?.channel_name || "Connected") : "Not connected"}
                </div>
              </div>
            </div>
          </div>

          {/* Live log */}
          {status?.log && status.log.length > 0 && (
            <div style={card}>
              <div style={{ fontWeight: 700, fontSize: 14, marginBottom: 14, color: "#e5e7eb" }}>📟 Live Log</div>
              <div style={{
                fontFamily: "monospace", fontSize: 12, color: "#9ca3af",
                maxHeight: 280, overflowY: "auto",
                display: "flex", flexDirection: "column", gap: 4,
              }}>
                {status.log.map((line, i) => (
                  <div key={i} style={{
                    padding: "4px 10px", borderRadius: 6,
                    background: i === 0 ? "rgba(180,0,0,0.1)" : "transparent",
                    color: i === 0 ? "#fca5a5" : "#6b7280",
                  }}>
                    {line}
                  </div>
                ))}
              </div>
            </div>
          )}

          {!isRunning && (
            <button
              onClick={() => triggerRun(false)}
              style={{
                width: "100%", padding: "14px", borderRadius: 12, border: "none", cursor: "pointer",
                background: horrorGrad, color: "#fff", fontWeight: 800, fontSize: 15,
                boxShadow: "0 4px 20px rgba(180,0,0,0.35)",
              }}
            >
              ▶ Run Now (Generate + Post)
            </button>
          )}
        </div>
      )}

      {/* ══════════════ HISTORY TAB ══════════════ */}
      {activeTab === "history" && (
        <div>
          {history.length === 0 ? (
            <div style={{ ...card, textAlign: "center", padding: 48 }}>
              <div style={{ fontSize: 36, marginBottom: 12, opacity: 0.4 }}>💀</div>
              <p style={{ color: "#6b7280" }}>No runs yet. Enable Auto Mode or click Run Now to get started.</p>
            </div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              {history.map(h => (
                <div key={h.id} style={{
                  ...card,
                  marginBottom: 0,
                  display: "flex", gap: 14, alignItems: "flex-start",
                }}>
                  <div style={{
                    width: 40, height: 40, borderRadius: 10, flexShrink: 0,
                    background: "rgba(180,0,0,0.15)", border: "1px solid rgba(180,0,0,0.25)",
                    display: "flex", alignItems: "center", justifyContent: "center", fontSize: 18,
                  }}>💀</div>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap", marginBottom: 4 }}>
                      <span style={{ fontWeight: 700, fontSize: 14, color: "#f9fafb" }}>{h.topic}</span>
                      <span style={{
                        fontSize: 11, padding: "2px 8px", borderRadius: 999, fontWeight: 700,
                        background: `${statusColor(h.status)}22`,
                        color: statusColor(h.status),
                        border: `1px solid ${statusColor(h.status)}44`,
                      }}>{statusLabel(h.status)}</span>
                    </div>
                    <div style={{ fontSize: 12, color: "#6b7280", marginBottom: 6 }}>
                      {fmtTime(h.started_at)}
                      {h.finished_at && ` — ${Math.round((h.finished_at - h.started_at)/60)} min`}
                    </div>
                    {h.youtube_url && (
                      <a
                        href={h.youtube_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        style={{
                          fontSize: 12, color: "#f87171", textDecoration: "none",
                          display: "inline-flex", alignItems: "center", gap: 4,
                        }}
                      >
                        ▶ Watch on YouTube
                      </a>
                    )}
                    {h.error_msg && !h.youtube_url && (
                      <div style={{ fontSize: 12, color: "#ef4444", marginTop: 4 }}>
                        {h.error_msg}
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

    </div>
  );
}
