import { useState, useEffect, useRef, useCallback } from "react";

const API = "/proc";
const grad = "linear-gradient(135deg, #a855f7, #ec4899)";

type AutoConfig = {
  source_channels: string[];
  schedule_hour: number;
  schedule_minute: number;
  days_of_week: string[];
  max_per_run: number;
  enabled: boolean;
  short_title_tpl: string;
  tags: string[];
};

type AutoStatus = {
  connected: boolean;
  channel_name: string;
  channel_id: string;
  enabled: boolean;
  running: boolean;
  last_run: number | null;
  current: string;
  log: string[];
  next_run: string | null;
};

type HistoryItem = {
  id: number;
  video_id: string;
  video_title: string;
  channel_name: string;
  status: string;
  youtube_url: string;
  yt_video_id: string;
  created_at: number;
  uploaded_at: number | null;
};

const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
const DAY_LABELS: Record<string, string> = {
  mon: "M", tue: "T", wed: "W", thu: "T", fri: "F", sat: "S", sun: "S"
};

const pill = (active: boolean): React.CSSProperties => ({
  padding: "6px 14px", borderRadius: 99, border: "none", cursor: "pointer",
  fontSize: 12, fontWeight: 700, transition: "all 0.2s",
  background: active ? grad : "rgba(255,255,255,0.07)",
  color: active ? "#fff" : "#6b7280",
});

const inputStyle: React.CSSProperties = {
  background: "rgba(255,255,255,0.06)", border: "1px solid rgba(255,255,255,0.1)",
  borderRadius: 10, color: "#f9fafb", padding: "10px 14px", fontSize: 14,
  outline: "none", width: "100%", boxSizing: "border-box",
};

const btn = (variant: "primary" | "ghost" | "danger" = "primary", small = false): React.CSSProperties => ({
  padding: small ? "7px 14px" : "10px 20px",
  borderRadius: 10, border: "none", cursor: "pointer", fontWeight: 600,
  fontSize: small ? 12 : 14, transition: "all 0.2s",
  background: variant === "primary" ? grad : variant === "danger" ? "rgba(239,68,68,0.15)" : "rgba(255,255,255,0.07)",
  color: variant === "danger" ? "#f87171" : "#fff",
});

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div style={{ background: "rgba(255,255,255,0.04)", border: "1px solid rgba(255,255,255,0.08)", borderRadius: 16, padding: 24, marginBottom: 20 }}>
      <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 18, color: "#e5e7eb" }}>{title}</div>
      {children}
    </div>
  );
}

function StatusBadge({ status }: { status: string }) {
  const map: Record<string, [string, string]> = {
    uploaded: ["#22c55e", "Uploaded"],
    processing: ["#f59e0b", "Processing"],
    failed: ["#ef4444", "Failed"],
    pending: ["#6b7280", "Pending"],
  };
  const [color, label] = map[status] || ["#6b7280", status];
  return (
    <span style={{ background: `${color}22`, color, border: `1px solid ${color}44`, borderRadius: 99, padding: "2px 10px", fontSize: 11, fontWeight: 700 }}>
      {label}
    </span>
  );
}

export default function AutoMode() {
  const [config, setConfig] = useState<AutoConfig>({
    source_channels: [], schedule_hour: 15, schedule_minute: 0,
    days_of_week: ["mon","tue","wed","thu","fri","sat","sun"],
    max_per_run: 2, enabled: false,
    short_title_tpl: "{title} #shorts #viral",
    tags: ["shorts", "viral", "fyp", "trending"],
  });
  const [status, setStatus] = useState<AutoStatus | null>(null);
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [saving, setSaving] = useState(false);
  const [saveMsg, setSaveMsg] = useState("");
  const [channelInput, setChannelInput] = useState("");
  const [tagsInput, setTagsInput] = useState("shorts, viral, fyp, trending");
  const [runMsg, setRunMsg] = useState("");
  const [authError, setAuthError] = useState("");
  const [authLoading, setAuthLoading] = useState(false);
  const [tab, setTab] = useState<"setup" | "history">("setup");
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const logRef = useRef<HTMLDivElement>(null);

  const load = useCallback(async () => {
    try {
      const [cfgR, stR, hR] = await Promise.all([
        fetch(`${API}/api/automation/config`),
        fetch(`${API}/api/automation/status`),
        fetch(`${API}/api/automation/history`),
      ]);
      const cfg = await cfgR.json();
      const st  = await stR.json();
      const h   = await hR.json();
      setConfig(cfg);
      setTagsInput((cfg.tags || []).join(", "));
      setStatus(st);
      setHistory(h.history || []);
    } catch { /* ignore */ }
  }, []);

  useEffect(() => {
    load();
    // Check for OAuth redirect params
    const params = new URLSearchParams(window.location.search);
    if (params.get("auth_ok")) {
      const ch = params.get("channel") || "";
      setSaveMsg(`Connected to YouTube${ch ? `: ${ch}` : ""}!`);
      window.history.replaceState({}, "", window.location.pathname);
      load();
    }
    if (params.get("auth_error")) {
      setAuthError(`OAuth error: ${params.get("auth_error")}`);
      window.history.replaceState({}, "", window.location.pathname);
    }

    pollRef.current = setInterval(load, 4000);
    return () => { if (pollRef.current) clearInterval(pollRef.current); };
  }, [load]);

  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = 0;
  }, [status?.log]);

  const save = async (overrides?: Partial<AutoConfig>) => {
    setSaving(true); setSaveMsg("");
    const payload = { ...config, tags: tagsInput.split(",").map(t => t.trim()).filter(Boolean), ...overrides };
    try {
      await fetch(`${API}/api/automation/config`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      setConfig(c => ({ ...c, ...payload }));
      setSaveMsg("Saved!");
      setTimeout(() => setSaveMsg(""), 2500);
    } catch { setSaveMsg("Save failed."); }
    setSaving(false);
  };

  const toggle = () => save({ enabled: !config.enabled });

  const startAuth = async () => {
    setAuthLoading(true); setAuthError("");
    try {
      const r = await fetch(`${API}/api/automation/auth/start`);
      const d = await r.json();
      if (d.auth_url) {
        window.location.href = d.auth_url;
      } else {
        setAuthError(d.error || "Could not start auth.");
      }
    } catch (e) { setAuthError("Request failed."); }
    setAuthLoading(false);
  };

  const revoke = async () => {
    if (!confirm("Disconnect YouTube account?")) return;
    await fetch(`${API}/api/automation/auth/revoke`, { method: "POST" });
    load();
  };

  const runNow = async (testMode = false) => {
    setRunMsg("Starting…");
    try {
      const r = await fetch(`${API}/api/automation/run`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ test_mode: testMode }),
      });
      const d = await r.json();
      if (d.error) setRunMsg(`Error: ${d.error}`);
      else setRunMsg(testMode ? "Test run started!" : "Run started!");
    } catch { setRunMsg("Failed to start."); }
    setTimeout(() => setRunMsg(""), 4000);
  };

  const addChannel = () => {
    const v = channelInput.trim();
    if (!v || config.source_channels.includes(v)) return;
    const updated = [...config.source_channels, v];
    setConfig(c => ({ ...c, source_channels: updated }));
    setChannelInput("");
  };

  const removeChannel = (ch: string) => {
    setConfig(c => ({ ...c, source_channels: c.source_channels.filter(x => x !== ch) }));
  };

  const toggleDay = (d: string) => {
    const days = config.days_of_week.includes(d)
      ? config.days_of_week.filter(x => x !== d)
      : [...config.days_of_week, d];
    setConfig(c => ({ ...c, days_of_week: days }));
  };

  const isConnected = status?.connected;
  const isRunning   = status?.running;

  return (
    <div style={{ maxWidth: 780, margin: "0 auto" }}>

      {/* Header */}
      <div style={{ marginBottom: 28 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 14, marginBottom: 8 }}>
          <div style={{ width: 44, height: 44, borderRadius: 12, background: grad, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 22 }}>⚡</div>
          <div>
            <div style={{ fontWeight: 800, fontSize: 22 }}>Auto Shorts Pipeline</div>
            <div style={{ color: "#6b7280", fontSize: 13 }}>Monitor channels → clip viral moments → post to YouTube automatically</div>
          </div>
          {/* Enable toggle */}
          <div style={{ marginLeft: "auto", display: "flex", alignItems: "center", gap: 10 }}>
            <span style={{ fontSize: 13, color: config.enabled ? "#a855f7" : "#6b7280", fontWeight: 600 }}>
              {config.enabled ? "ON" : "OFF"}
            </span>
            <div
              onClick={toggle}
              style={{
                width: 52, height: 28, borderRadius: 99, cursor: "pointer", transition: "all 0.3s",
                background: config.enabled ? grad : "rgba(255,255,255,0.1)",
                position: "relative",
              }}
            >
              <div style={{
                position: "absolute", top: 4, left: config.enabled ? 28 : 4,
                width: 20, height: 20, borderRadius: "50%", background: "#fff", transition: "left 0.3s",
              }} />
            </div>
          </div>
        </div>

        {/* Status bar */}
        {status && (
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginTop: 12 }}>
            <span style={{ ...pill(isConnected!), pointerEvents: "none" }}>
              {isConnected ? `✓ ${status.channel_name || "Connected"}` : "⚠ YouTube not connected"}
            </span>
            {isRunning && (
              <span style={{ background: "rgba(168,85,247,0.15)", color: "#c084fc", border: "1px solid rgba(168,85,247,0.3)", borderRadius: 99, padding: "4px 14px", fontSize: 12, fontWeight: 700, animation: "pulse 1.5s infinite" }}>
                ● Running…
              </span>
            )}
            {status.next_run && !isRunning && (
              <span style={{ background: "rgba(255,255,255,0.05)", color: "#9ca3af", borderRadius: 99, padding: "4px 14px", fontSize: 12, fontWeight: 600 }}>
                Next: {new Date(status.next_run).toLocaleString()}
              </span>
            )}
          </div>
        )}
      </div>

      {/* Sub-tabs */}
      <div style={{ display: "flex", gap: 4, background: "rgba(255,255,255,0.05)", borderRadius: 12, padding: 4, marginBottom: 24, width: "fit-content" }}>
        {(["setup", "history"] as const).map(t => (
          <button key={t} onClick={() => setTab(t)} style={{
            padding: "7px 18px", borderRadius: 9, border: "none", cursor: "pointer",
            background: tab === t ? grad : "transparent",
            color: tab === t ? "#fff" : "#6b7280", fontWeight: 600, fontSize: 13,
          }}>{t === "setup" ? "⚙ Setup" : `📋 History (${history.length})`}</button>
        ))}
      </div>

      {tab === "setup" && (
        <>
          {/* Step 1 — YouTube Connect */}
          <Section title="Step 1 — Connect Your YouTube Channel">
            {authError && (
              <div style={{ background: "rgba(239,68,68,0.1)", border: "1px solid rgba(239,68,68,0.3)", borderRadius: 10, padding: "10px 14px", color: "#f87171", fontSize: 13, marginBottom: 14 }}>
                {authError}
              </div>
            )}
            {isConnected ? (
              <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
                <div style={{ width: 44, height: 44, borderRadius: 99, background: "rgba(34,197,94,0.15)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 22 }}>✓</div>
                <div>
                  <div style={{ fontWeight: 700, color: "#22c55e" }}>Connected</div>
                  <div style={{ color: "#9ca3af", fontSize: 13 }}>{status?.channel_name || "YouTube Channel"}</div>
                </div>
                <button onClick={revoke} style={{ ...btn("danger", true), marginLeft: "auto" }}>Disconnect</button>
              </div>
            ) : (
              <div>
                <p style={{ color: "#9ca3af", fontSize: 13, marginBottom: 16, lineHeight: 1.6 }}>
                  Connect your YouTube channel so ClipForge can automatically post Shorts.
                  You need a Google Cloud project with the YouTube Data API v3 enabled, and
                  set <code style={{ background: "rgba(255,255,255,0.08)", padding: "1px 6px", borderRadius: 4 }}>GOOGLE_CLIENT_ID</code> and <code style={{ background: "rgba(255,255,255,0.08)", padding: "1px 6px", borderRadius: 4 }}>GOOGLE_CLIENT_SECRET</code> in your Replit Secrets.
                </p>
                <button onClick={startAuth} disabled={authLoading} style={btn("primary")}>
                  {authLoading ? "Redirecting…" : "Connect YouTube Channel"}
                </button>
              </div>
            )}
          </Section>

          {/* Step 2 — Source Channels */}
          <Section title="Step 2 — Source Channels to Monitor">
            <p style={{ color: "#9ca3af", fontSize: 13, marginBottom: 14 }}>
              Add YouTube channel URLs or @handles to monitor. ClipForge will check their latest videos and clip the best moments.
            </p>
            <div style={{ display: "flex", gap: 8, marginBottom: 14 }}>
              <input
                value={channelInput}
                onChange={e => setChannelInput(e.target.value)}
                onKeyDown={e => e.key === "Enter" && addChannel()}
                placeholder="@MrBeast or https://youtube.com/@channel"
                style={{ ...inputStyle, flex: 1 }}
              />
              <button onClick={addChannel} style={btn("primary", true)}>Add</button>
            </div>
            {config.source_channels.length === 0 ? (
              <div style={{ color: "#4b5563", fontSize: 13, textAlign: "center", padding: "20px 0" }}>No channels added yet</div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                {config.source_channels.map(ch => (
                  <div key={ch} style={{ display: "flex", alignItems: "center", background: "rgba(255,255,255,0.04)", border: "1px solid rgba(255,255,255,0.08)", borderRadius: 10, padding: "10px 14px" }}>
                    <div style={{ fontSize: 16, marginRight: 10 }}>📺</div>
                    <span style={{ flex: 1, fontSize: 13, color: "#e5e7eb", wordBreak: "break-all" }}>{ch}</span>
                    <button onClick={() => removeChannel(ch)} style={{ background: "none", border: "none", color: "#ef4444", cursor: "pointer", fontSize: 16, padding: "0 4px" }}>×</button>
                  </div>
                ))}
              </div>
            )}
          </Section>

          {/* Step 3 — Schedule */}
          <Section title="Step 3 — Upload Schedule">
            <div style={{ display: "flex", gap: 20, flexWrap: "wrap", marginBottom: 20 }}>
              <div style={{ flex: 1, minWidth: 180 }}>
                <div style={{ fontSize: 12, color: "#6b7280", marginBottom: 8, fontWeight: 600 }}>UPLOAD TIME (UTC)</div>
                <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                  <input
                    type="number" min={0} max={23}
                    value={config.schedule_hour}
                    onChange={e => setConfig(c => ({ ...c, schedule_hour: Number(e.target.value) }))}
                    style={{ ...inputStyle, width: 70, textAlign: "center" }}
                  />
                  <span style={{ color: "#6b7280", fontWeight: 700, fontSize: 18 }}>:</span>
                  <input
                    type="number" min={0} max={59} step={5}
                    value={config.schedule_minute}
                    onChange={e => setConfig(c => ({ ...c, schedule_minute: Number(e.target.value) }))}
                    style={{ ...inputStyle, width: 70, textAlign: "center" }}
                  />
                </div>
              </div>
              <div style={{ flex: 1, minWidth: 220 }}>
                <div style={{ fontSize: 12, color: "#6b7280", marginBottom: 8, fontWeight: 600 }}>DAYS</div>
                <div style={{ display: "flex", gap: 6 }}>
                  {DAYS.map(d => (
                    <button key={d} onClick={() => toggleDay(d)} style={{ width: 36, height: 36, borderRadius: 99, border: "none", cursor: "pointer", fontSize: 12, fontWeight: 700, transition: "all 0.2s", background: config.days_of_week.includes(d) ? grad : "rgba(255,255,255,0.07)", color: "#fff" }}>
                      {DAY_LABELS[d]}
                    </button>
                  ))}
                </div>
              </div>
              <div style={{ flex: 1, minWidth: 160 }}>
                <div style={{ fontSize: 12, color: "#6b7280", marginBottom: 8, fontWeight: 600 }}>MAX VIDEOS PER RUN</div>
                <input
                  type="number" min={1} max={10}
                  value={config.max_per_run}
                  onChange={e => setConfig(c => ({ ...c, max_per_run: Number(e.target.value) }))}
                  style={{ ...inputStyle, width: 80, textAlign: "center" }}
                />
              </div>
            </div>
          </Section>

          {/* Step 4 — Short Settings */}
          <Section title="Step 4 — Short Video Settings">
            <div style={{ marginBottom: 16 }}>
              <div style={{ fontSize: 12, color: "#6b7280", marginBottom: 8, fontWeight: 600 }}>TITLE TEMPLATE</div>
              <input
                value={config.short_title_tpl}
                onChange={e => setConfig(c => ({ ...c, short_title_tpl: e.target.value }))}
                placeholder="{title} #shorts #viral"
                style={inputStyle}
              />
              <div style={{ fontSize: 11, color: "#4b5563", marginTop: 6 }}>Use <code style={{ color: "#9ca3af" }}>{"{title}"}</code> for video title, <code style={{ color: "#9ca3af" }}>{"{channel}"}</code> for channel name.</div>
            </div>
            <div>
              <div style={{ fontSize: 12, color: "#6b7280", marginBottom: 8, fontWeight: 600 }}>TAGS (comma-separated)</div>
              <input
                value={tagsInput}
                onChange={e => setTagsInput(e.target.value)}
                placeholder="shorts, viral, fyp, trending"
                style={inputStyle}
              />
            </div>
          </Section>

          {/* Save + Manual Run */}
          <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
            <button onClick={() => save()} disabled={saving} style={btn("primary")}>
              {saving ? "Saving…" : "Save Configuration"}
            </button>
            {saveMsg && <span style={{ color: "#22c55e", fontSize: 13, fontWeight: 600 }}>{saveMsg}</span>}
            <div style={{ marginLeft: "auto", display: "flex", gap: 10 }}>
              <button onClick={() => runNow(true)} disabled={isRunning} style={btn("ghost", true)}>
                Test Run (no upload)
              </button>
              <button onClick={() => runNow(false)} disabled={isRunning || !isConnected} style={btn("primary", true)}>
                {isRunning ? "Running…" : "Run Now"}
              </button>
            </div>
          </div>
          {runMsg && <div style={{ marginTop: 10, color: "#a855f7", fontSize: 13 }}>{runMsg}</div>}

          {/* Live log */}
          {status && (status.running || (status.log && status.log.length > 0)) && (
            <div style={{ marginTop: 20, background: "rgba(0,0,0,0.4)", border: "1px solid rgba(168,85,247,0.2)", borderRadius: 12, padding: 16 }}>
              <div style={{ fontSize: 12, color: "#6b7280", fontWeight: 600, marginBottom: 10, display: "flex", justifyContent: "space-between" }}>
                <span>LIVE LOG</span>
                {status.running && <span style={{ color: "#a855f7", animation: "pulse 1s infinite" }}>● RUNNING</span>}
              </div>
              <div ref={logRef} style={{ fontFamily: "monospace", fontSize: 12, color: "#9ca3af", maxHeight: 200, overflowY: "auto", lineHeight: 1.8 }}>
                {status.log.length === 0 ? (
                  <span style={{ color: "#4b5563" }}>No activity yet…</span>
                ) : (
                  status.log.map((line, i) => (
                    <div key={i} style={{ color: i === 0 ? "#e5e7eb" : "#6b7280" }}>{line}</div>
                  ))
                )}
              </div>
            </div>
          )}
        </>
      )}

      {tab === "history" && (
        <Section title="Upload History">
          {history.length === 0 ? (
            <div style={{ textAlign: "center", color: "#4b5563", padding: "40px 0", fontSize: 14 }}>
              No videos processed yet. Set up your channels and run the automation.
            </div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              {history.map(item => (
                <div key={item.id} style={{ display: "flex", alignItems: "center", gap: 14, background: "rgba(255,255,255,0.03)", border: "1px solid rgba(255,255,255,0.07)", borderRadius: 12, padding: "12px 16px" }}>
                  {/* Status icon */}
                  <div style={{ fontSize: 20 }}>
                    {item.status === "uploaded" ? "✅" : item.status === "failed" ? "❌" : "⏳"}
                  </div>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ fontWeight: 600, fontSize: 13, color: "#e5e7eb", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                      {item.video_title || "Unknown video"}
                    </div>
                    <div style={{ fontSize: 11, color: "#6b7280", marginTop: 2 }}>
                      {item.channel_name} • {new Date(item.created_at * 1000).toLocaleDateString()}
                    </div>
                  </div>
                  <StatusBadge status={item.status} />
                  {item.youtube_url && (
                    <a href={item.youtube_url} target="_blank" rel="noreferrer" style={{ color: "#a855f7", fontSize: 12, fontWeight: 600, textDecoration: "none", whiteSpace: "nowrap" }}>
                      View Short →
                    </a>
                  )}
                </div>
              ))}
            </div>
          )}
        </Section>
      )}

      {/* Setup instructions hint */}
      {!isConnected && (
        <div style={{ marginTop: 20, background: "rgba(168,85,247,0.06)", border: "1px solid rgba(168,85,247,0.2)", borderRadius: 14, padding: 20 }}>
          <div style={{ fontWeight: 700, fontSize: 14, marginBottom: 12, color: "#c084fc" }}>Quick Setup Guide</div>
          <ol style={{ margin: 0, paddingLeft: 20, color: "#9ca3af", fontSize: 13, lineHeight: 2 }}>
            <li>Go to <a href="https://console.cloud.google.com" target="_blank" rel="noreferrer" style={{ color: "#a855f7" }}>Google Cloud Console</a> → create a project</li>
            <li>Enable <strong style={{ color: "#e5e7eb" }}>YouTube Data API v3</strong></li>
            <li>Create <strong style={{ color: "#e5e7eb" }}>OAuth 2.0 credentials</strong> (Web application type)</li>
            <li>Add <code style={{ background: "rgba(255,255,255,0.08)", padding: "1px 6px", borderRadius: 4 }}>{"<your-replit-domain>/proc/api/automation/auth/callback"}</code> as Authorized redirect URI</li>
            <li>Copy Client ID + Secret → add as Replit Secrets <code style={{ background: "rgba(255,255,255,0.08)", padding: "1px 6px", borderRadius: 4 }}>GOOGLE_CLIENT_ID</code> and <code style={{ background: "rgba(255,255,255,0.08)", padding: "1px 6px", borderRadius: 4 }}>GOOGLE_CLIENT_SECRET</code></li>
            <li>Click <strong style={{ color: "#e5e7eb" }}>Connect YouTube Channel</strong> above</li>
          </ol>
        </div>
      )}
    </div>
  );
}
