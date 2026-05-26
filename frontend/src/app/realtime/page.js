"use client";
import { useState, useEffect, useCallback } from "react";
import AppShell from "@/components/AppShell";
import API from "@/lib/api";

// Renders the appropriate player based on the camera's stream_type and path_url
function StreamPlayer({ cam, onError }) {
  const { stream_type, path_url, id } = cam;

  // HTTP streams (MJPEG) — browser renders these natively via <img>
  if (stream_type === "http" && path_url) {
    return (
      <img
        src={path_url}
        alt={cam.camera_name}
        style={{ width: "100%", height: "100%", objectFit: "cover" }}
        onError={onError}
      />
    );
  }

  // Local video files — served via backend streaming endpoint
  if (stream_type === "Local File" && path_url) {
    const streamUrl = `http://localhost:8000/api/media/stream?path=${encodeURIComponent(path_url)}`;
    return (
      <video
        src={streamUrl}
        style={{ width: "100%", height: "100%", objectFit: "cover" }}
        autoPlay
        muted
        loop
        playsInline
        onError={onError}
      />
    );
  }

  // RTSP — backend transcodes RTSP→WebM on the fly via FFmpeg and streams it
  // as a single chunked HTTP response.  The browser's native <video> element
  // handles WebM without any JS library, and the relative URL goes through the
  // Next.js proxy so there are no CORS issues.
  if (stream_type === "rtsp" && id) {
    const token = typeof window !== "undefined" ? localStorage.getItem("tp_token") : "";
    const liveUrl = `/api/stream/live/${id}?token=${encodeURIComponent(token || "")}`;
    return (
      <video
        src={liveUrl}
        style={{ width: "100%", height: "100%", objectFit: "cover" }}
        autoPlay
        muted
        playsInline
        onError={onError}
      />
    );
  }

  // Directory — no live playback
  return null;
}

function FallbackTile({ cam }) {
  const icon = cam.stream_type === "rtsp" ? "📡" : cam.stream_type === "Directory" ? "📁" : "🎥";
  const note = cam.stream_type === "rtsp"
    ? "RTSP stream unavailable — check camera is online and credentials are correct"
    : cam.stream_type === "Directory"
    ? "Directory source — no live playback available"
    : "Stream unavailable";

  return (
    <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 8, background: "#0d2035" }}>
      <span style={{ fontSize: 36 }}>{icon}</span>
      <span style={{ color: "#fff", fontSize: 13, fontWeight: 600 }}>{cam.camera_name}</span>
      <span style={{ color: "rgba(255,255,255,0.5)", fontSize: 11, textAlign: "center", padding: "0 16px" }}>{note}</span>
      {cam.path_url && (
        <code style={{ color: "#22D6D7", fontSize: 10, wordBreak: "break-all", padding: "4px 12px", maxWidth: "90%", textAlign: "center" }}>
          {cam.path_url}
        </code>
      )}
    </div>
  );
}

function LiveFeed({ cam }) {
  const [time, setTime] = useState(new Date().toLocaleTimeString());
  const [useFallback, setUseFallback] = useState(cam.stream_type === "Directory");
  const handleError = useCallback(() => setUseFallback(true), []);

  useEffect(() => {
    const timer = setInterval(() => setTime(new Date().toLocaleTimeString()), 1000);
    return () => clearInterval(timer);
  }, []);

  return (
    <div className="chart-card" style={{ padding: 0, overflow: "hidden", border: "1px solid #0A3450" }}>
      <div style={{ position: "relative", aspectRatio: "16/9", background: "#000" }}>

        {!useFallback && <StreamPlayer cam={cam} onError={handleError} />}
        {/* Fallback shown for RTSP/Directory or on stream error */}
        <div style={{ width: "100%", height: "100%", display: useFallback ? "flex" : "none", position: useFallback ? "relative" : "absolute", inset: 0 }}>
          <FallbackTile cam={cam} />
        </div>

        {/* LIVE badge */}
        <div style={{ position: "absolute", top: 10, left: 10, display: "flex", alignItems: "center", gap: 6, zIndex: 2 }}>
          <LiveDot />
          <span style={{ color: "#FFF", fontSize: 11, fontWeight: 700, textShadow: "0 1px 4px rgba(0,0,0,0.9)" }}>LIVE</span>
        </div>

        {/* Camera ID + clock */}
        <div style={{ position: "absolute", top: 10, right: 10, color: "#FFF", fontSize: 10, fontFamily: "monospace", textShadow: "0 1px 4px rgba(0,0,0,0.9)", zIndex: 2 }}>
          {cam.camera_id} | {time}
        </div>

        {/* Camera name bottom-left */}
        <div style={{ position: "absolute", bottom: 10, left: 10, color: "#FFF", fontSize: 12, fontWeight: 600, textShadow: "0 1px 4px rgba(0,0,0,0.9)", zIndex: 2 }}>
          {cam.camera_name}
        </div>

        {/* Zone bottom-right */}
        {cam.zone_name && (
          <div style={{ position: "absolute", bottom: 10, right: 10, color: "rgba(255,255,255,0.7)", fontSize: 10, textShadow: "0 1px 4px rgba(0,0,0,0.9)", zIndex: 2 }}>
            {cam.zone_name}
          </div>
        )}
      </div>

      {/* Tile footer */}
      <div style={{ padding: "8px 12px", display: "flex", alignItems: "center", justifyContent: "space-between", background: "#FFF" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
          <span className={`badge ${cam.is_active ? "badge-active" : "badge-inactive"}`} style={{ fontSize: 11 }}>
            {cam.is_active ? "Active" : "Inactive"}
          </span>
          <span style={{ fontSize: 11, color: "#6B7280" }}>{cam.stream_type}</span>
        </div>
        <span style={{ fontSize: 11, color: "#6B7280" }}>{cam.site_name || "—"}</span>
      </div>
    </div>
  );
}

function LiveDot() {
  return (
    <span style={{
      display: "inline-block",
      width: 8, height: 8,
      background: "#EF4444",
      borderRadius: "50%",
      animation: "rtBlink 1s infinite",
    }} />
  );
}

export default function RealtimePage() {
  const [cameras, setCameras] = useState([]);
  const [sites,   setSites]   = useState([]);
  const [loading, setLoading] = useState(true);
  const [siteFilter, setSiteFilter] = useState("");  // "" = All
  const [gridCols, setGridCols] = useState(2);        // 1 | 2 | 4

  const load = useCallback(async () => {
    setLoading(true);
    const [c, s] = await Promise.all([API.get("/api/cameras"), API.get("/api/sites")]);
    setCameras(c.data);
    setSites(s.data);
    setLoading(false);
  }, []);

  useEffect(() => { load(); }, [load]);

  const visible = cameras.filter(cam => {
    if (!cam.is_active) return false;
    if (siteFilter && String(cam.site_id) !== siteFilter) return false;
    return true;
  });

  const gridStyle = {
    display: "grid",
    gridTemplateColumns: gridCols === 1
      ? "1fr"
      : gridCols === 4
      ? "repeat(4, 1fr)"
      : "repeat(auto-fill, minmax(400px, 1fr))",
    gap: 20,
  };

  return (
    <AppShell title="Real-time Monitor" breadcrumb={[{ label: "Home" }, { label: "Real-time Monitor", current: true }]}>
      <div className="page-header">
        <h1 className="page-title">Real-time Monitor</h1>
        <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
          <select
            className="form-select"
            style={{ width: 200 }}
            value={siteFilter}
            onChange={e => setSiteFilter(e.target.value)}
          >
            <option value="">All Sites</option>
            {sites.map(s => <option key={s.id} value={String(s.id)}>{s.site_name}</option>)}
          </select>

          <div style={{ display: "flex", gap: 6 }}>
            {[{ label: "1×1", val: 1 }, { label: "2×2", val: 2 }, { label: "4×4", val: 4 }].map(g => (
              <button
                key={g.val}
                className={`btn btn-sm ${gridCols === g.val ? "btn-primary" : "btn-ghost"}`}
                onClick={() => setGridCols(g.val)}
              >
                {g.label}
              </button>
            ))}
          </div>

          <button className="btn btn-sm btn-ghost" onClick={load} title="Refresh">⟳ Refresh</button>
        </div>
      </div>

      {loading ? (
        <div className="loading-center"><div className="spinner" /></div>
      ) : visible.length === 0 ? (
        <div className="empty-state">
          <div className="empty-state-icon">🎥</div>
          <p>
            {cameras.length === 0
              ? "No cameras added yet. Go to Camera Management to add one."
              : "No active cameras match the selected filter."}
          </p>
        </div>
      ) : (
        <div style={gridStyle}>
          {visible.map(cam => <LiveFeed key={cam.id} cam={cam} />)}
        </div>
      )}

      <style jsx global>{`
        @keyframes rtBlink {
          0%,100% { opacity: 1; }
          50%      { opacity: 0.2; }
        }
      `}</style>
    </AppShell>
  );
}
