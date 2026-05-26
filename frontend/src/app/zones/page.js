"use client";
import { useState, useEffect, useRef, useCallback } from "react";
import { useSearchParams } from "next/navigation";
import AppShell from "@/components/AppShell";
import API from "@/lib/api";

function captureFrameFromVideo(pathUrl) {
  return new Promise((resolve) => {
    const video = document.createElement("video");
    video.crossOrigin = "anonymous";
    video.muted = true;
    video.preload = "auto";
    video.src = `http://localhost:8000/api/media/stream?path=${encodeURIComponent(pathUrl)}`;
    const cleanup = () => { try { video.src = ""; } catch (_) {} };
    video.addEventListener("error", () => { cleanup(); resolve(null); });
    video.addEventListener("loadeddata", () => { video.currentTime = Math.min(1, video.duration || 1); });
    video.addEventListener("seeked", () => {
      try {
        const canvas = document.createElement("canvas");
        canvas.width = video.videoWidth || 1280;
        canvas.height = video.videoHeight || 720;
        canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);
        cleanup(); resolve({ dataUrl: canvas.toDataURL("image/jpeg", 0.85), w: canvas.width, h: canvas.height });
      } catch (_) { cleanup(); resolve(null); }
    });
    setTimeout(() => { cleanup(); resolve(null); }, 8000);
    video.load();
  });
}

export default function ZonesPage() {
  const searchParams = useSearchParams();
  const cameraIdParam = searchParams.get("camera_id");

  const [cameras,        setCameras]        = useState([]);
  const [selectedCam,    setSelectedCam]    = useState(null);
  const [cameraZones,    setCameraZones]    = useState([]);
  const [selectedCamZone,setSelectedCamZone]= useState(null);
  const [zonals,         setZonals]         = useState([]);
  const [pipelineTypes,  setPipelineTypes]  = useState([]);
  const [servers,        setServers]        = useState([]);

  // per-zone assignments: { [camera_zone_id]: assignment[] }
  const [zoneAssignments, setZoneAssignments] = useState({});
  // assignments for the currently selected zone
  const [pipelines,      setPipelines]      = useState([]);
  const [edgeStatuses,   setEdgeStatuses]   = useState({});
  const [actionLog,      setActionLog]      = useState([]);
  const [pendingAssign,  setPendingAssign]  = useState({ pipeline_type_id: "", server_id: "" });
  const edgePollRef = useRef(null);

  const appendLog = (msg, ok = null) =>
    setActionLog(prev => [...prev.slice(-49), { ts: new Date().toLocaleTimeString(), msg, ok }]);

  const [frameDataUrl,  setFrameDataUrl]  = useState(null);
  const [frameLoading,  setFrameLoading]  = useState(false);
  const [frameError,    setFrameError]    = useState(false);
  const [imgSize,       setImgSize]       = useState({ w: 1280, h: 720 });
  const [isDrawing,     setIsDrawing]     = useState(false);
  const [currentPoints, setCurrentPoints] = useState([]);
  const canvasRef    = useRef(null);
  const containerRef = useRef(null);

  useEffect(() => {
    Promise.all([
      API.get("/api/cameras"),
      API.get("/api/pipeline-types"),
      API.get("/api/servers"),
      API.get("/api/zones"),
    ]).then(([c, pt, s, z]) => {
      setCameras(c.data);
      setPipelineTypes(pt.data);
      setServers(s.data);
      setZonals(z.data);
      if (cameraIdParam) {
        const cam = c.data.find(x => x.camera_id === cameraIdParam || String(x.id) === cameraIdParam);
        if (cam) setSelectedCam(cam);
      }
    });
  }, [cameraIdParam]);

  const captureFrame = useCallback(async (cam) => {
    if (!cam) { setFrameDataUrl(null); setFrameError(false); return; }
    if (cam.stream_type === "Local File" && cam.path_url) {
      setFrameLoading(true); setFrameError(false); setFrameDataUrl(null);
      const result = await captureFrameFromVideo(cam.path_url);
      setFrameLoading(false);
      if (result) { setFrameDataUrl(result.dataUrl); setImgSize({ w: result.w, h: result.h }); }
      else setFrameError(true);
    } else if (cam.stream_type === "rtsp" && cam.path_url) {
      setFrameLoading(true); setFrameError(false); setFrameDataUrl(null);
      try {
        const res = await API.get(`/api/stream/snapshot/${cam.id}`, { responseType: "blob", timeout: 20000 });
        const url = URL.createObjectURL(res.data);
        const img = new Image();
        img.onload = () => {
          setImgSize({ w: img.naturalWidth || 1280, h: img.naturalHeight || 720 });
          setFrameDataUrl(url);
          setFrameLoading(false);
        };
        img.onerror = () => { setFrameError(true); setFrameLoading(false); };
        img.src = url;
      } catch (_) { setFrameError(true); setFrameLoading(false); }
    } else if (cam.stream_type === "http" && cam.path_url) {
      setFrameDataUrl(cam.path_url); setFrameError(false);
    } else {
      setFrameDataUrl(null); setFrameError(false);
    }
  }, []);

  useEffect(() => { captureFrame(selectedCam); }, [selectedCam, captureFrame]);

  const loadCameraZones = useCallback(async (camId) => {
    if (!camId) { setCameraZones([]); setZoneAssignments({}); return; }
    const res = await API.get(`/api/camera-zones?camera_id=${camId}`);
    const zones = res.data;
    setCameraZones(zones);
    // fetch assignments for each zone in parallel
    if (zones.length > 0) {
      const results = await Promise.all(
        zones.map(cz => API.get(`/api/pipeline-assignments?camera_zone_id=${cz.id}`))
      );
      const map = {};
      zones.forEach((cz, i) => { map[cz.id] = results[i].data; });
      setZoneAssignments(map);
    } else {
      setZoneAssignments({});
    }
  }, []);

  useEffect(() => {
    if (selectedCam) loadCameraZones(selectedCam.id);
    else { setCameraZones([]); setZoneAssignments({}); }
    setSelectedCamZone(null);
    setPipelines([]);
    setEdgeStatuses({});
    setActionLog([]);
  }, [selectedCam, loadCameraZones]);

  // When a camera zone is selected, load its pipelines
  const loadZonePipelines = useCallback(async (czId) => {
    if (!czId) { setPipelines([]); return; }
    const res = await API.get(`/api/pipeline-assignments?camera_zone_id=${czId}`);
    setPipelines(res.data);
    // update the map too
    setZoneAssignments(prev => ({ ...prev, [czId]: res.data }));
  }, []);

  useEffect(() => {
    if (selectedCamZone) {
      loadZonePipelines(selectedCamZone.id);
      setPendingAssign({ pipeline_type_id: "", server_id: "" });
      setEdgeStatuses({});
    } else {
      setPipelines([]);
    }
  }, [selectedCamZone, loadZonePipelines]);

  // Edge status polling
  useEffect(() => {
    if (edgePollRef.current) clearInterval(edgePollRef.current);
    if (!pipelines.length) return;
    const fetchAll = async () => {
      const entries = await Promise.all(
        pipelines.map(async (p) => {
          try {
            const res = await API.get(`/api/pipeline-assignments/${p.id}/edge-status`);
            return [p.id, res.data];
          } catch (err) {
            return [p.id, { init_state: "unreachable", detail: err?.message, edge_url: null }];
          }
        })
      );
      setEdgeStatuses(Object.fromEntries(entries));
    };
    fetchAll();
    edgePollRef.current = setInterval(fetchAll, 4000);
    return () => clearInterval(edgePollRef.current);
  }, [pipelines]);

  const draw = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    const rect = containerRef.current.getBoundingClientRect();
    canvas.width = rect.width;
    canvas.height = rect.height;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    cameraZones.forEach(z => {
      if (!z.coordinates) return;
      const points = JSON.parse(z.coordinates);
      if (points.length < 2) return;
      ctx.beginPath();
      const toCanvasX = (px) => px / imgSize.w * canvas.width;
      const toCanvasY = (py) => py / imgSize.h * canvas.height;
      ctx.moveTo(toCanvasX(points[0].x), toCanvasY(points[0].y));
      points.slice(1).forEach(p => ctx.lineTo(toCanvasX(p.x), toCanvasY(p.y)));
      ctx.closePath();
      const isSelected = selectedCamZone?.id === z.id;
      ctx.strokeStyle = isSelected ? "#31A0EA" : "rgba(34,214,215,0.8)";
      ctx.lineWidth = isSelected ? 3 : 2;
      ctx.stroke();
      ctx.fillStyle = isSelected ? "rgba(49,160,234,0.2)" : "rgba(34,214,215,0.1)";
      ctx.fill();
      ctx.fillStyle = "#FFF";
      ctx.font = "bold 12px Roboto";
      ctx.shadowColor = "rgba(0,0,0,0.8)";
      ctx.shadowBlur = 4;
      ctx.fillText(z.name, toCanvasX(points[0].x) + 4, toCanvasY(points[0].y) - 6);
      ctx.shadowBlur = 0;
    });
    if (currentPoints.length > 0) {
      const toCanvasX = (px) => px / imgSize.w * canvas.width;
      const toCanvasY = (py) => py / imgSize.h * canvas.height;
      ctx.beginPath();
      ctx.moveTo(toCanvasX(currentPoints[0].x), toCanvasY(currentPoints[0].y));
      currentPoints.slice(1).forEach(p => ctx.lineTo(toCanvasX(p.x), toCanvasY(p.y)));
      ctx.strokeStyle = "#22D6D7";
      ctx.lineWidth = 2;
      ctx.setLineDash([5, 5]);
      ctx.stroke();
      ctx.setLineDash([]);
      currentPoints.forEach((p, i) => {
        ctx.beginPath();
        ctx.arc(toCanvasX(p.x), toCanvasY(p.y), i === 0 ? 6 : 4, 0, Math.PI * 2);
        ctx.fillStyle = i === 0 ? "#31A0EA" : "#22D6D7";
        ctx.fill();
      });
    }
  }, [cameraZones, currentPoints, selectedCamZone, imgSize]);

  useEffect(() => {
    draw();
    window.addEventListener("resize", draw);
    return () => window.removeEventListener("resize", draw);
  }, [draw]);

  const handleCanvasClick = (e) => {
    if (!isDrawing) return;
    const rect = canvasRef.current.getBoundingClientRect();
    const x = Math.round((e.clientX - rect.left) / rect.width * imgSize.w);
    const y = Math.round((e.clientY - rect.top)  / rect.height * imgSize.h);
    if (currentPoints.length > 2) {
      const start = currentPoints[0];
      if (Math.sqrt((x - start.x) ** 2 + (y - start.y) ** 2) < 20) {
        saveCameraZone(currentPoints); return;
      }
    }
    setCurrentPoints([...currentPoints, { x, y }]);
  };

  const saveCameraZone = async (points) => {
    const name = prompt("Enter Zone Name:");
    if (!name) { setCurrentPoints([]); setIsDrawing(false); return; }
    try {
      await API.post("/api/camera-zones", {
        camera_id: selectedCam.id,
        name,
        coordinates: JSON.stringify(points),
      });
      setIsDrawing(false);
      setCurrentPoints([]);
      await loadCameraZones(selectedCam.id);
    } catch (_) { alert("Failed to save zone"); }
  };

  const deleteCameraZone = async (id) => {
    if (!confirm("Delete this zone and all its pipeline assignments?")) return;
    await API.delete(`/api/camera-zones/${id}`);
    if (selectedCamZone?.id === id) setSelectedCamZone(null);
    loadCameraZones(selectedCam.id);
  };

  const addAssignment = async () => {
    if (!pendingAssign.pipeline_type_id || !pendingAssign.server_id || !selectedCamZone) return;
    appendLog("Creating assignment…");
    const res = await API.post("/api/pipeline-assignments", {
      camera_zone_id: selectedCamZone.id,
      zone_id: selectedCam?.zone_id || null,
      pipeline_type_id: Number(pendingAssign.pipeline_type_id),
      server_id: Number(pendingAssign.server_id),
    });
    const pa = res.data;
    appendLog(`Assignment #${pa.id} created — initializing pipeline on edge…`);
    try {
      const st = await API.get(`/api/pipeline-assignments/${pa.id}/edge-status`);
      const { init_state, detail, edge_url } = st.data;
      if (init_state === "initializing" || init_state === "ready")
        appendLog(`Edge state: ${init_state} (${edge_url})`, true);
      else if (init_state === "deploying")
        appendLog(`Deploying container to edge server… (${edge_url})`, null);
      else if (init_state === "not_initialized")
        appendLog(`Edge reachable — pipeline init triggered (${edge_url})`, null);
      else if (init_state === "no_server")
        appendLog("No server configured for this assignment", false);
      else
        appendLog(`Edge not reachable at ${edge_url ?? "unknown"}: ${detail ?? init_state}`, false);
    } catch (err) { appendLog(`Edge status check failed: ${err?.message}`, false); }
    setPendingAssign({ pipeline_type_id: "", server_id: "" });
    loadZonePipelines(selectedCamZone.id);
  };

  const removeAssignment = async (id) => {
    await API.delete(`/api/pipeline-assignments/${id}`);
    loadZonePipelines(selectedCamZone?.id);
  };

  const showFrame = !!frameDataUrl && !frameLoading;
  const canDraw   = selectedCam && !frameLoading;
  const camZonal  = selectedCam?.zone_id ? zonals.find(z => z.id === selectedCam.zone_id) : null;

  const BADGES = {
    deploying:       { label: "Deploying…",     bg: "#EDE9FE", color: "#5B21B6" },
    initializing:    { label: "Initializing…",  bg: "#FEF3C7", color: "#92400E" },
    ready:           { label: "Ready",           bg: "#D1FAE5", color: "#065F46" },
    error:           { label: "Error",           bg: "#FEE2E2", color: "#991B1B" },
    unreachable:     { label: "Unreachable",     bg: "#FEE2E2", color: "#991B1B" },
    no_server:       { label: "No server",       bg: "#F3F4F6", color: "#6B7280" },
    not_initialized: { label: "Not initialized", bg: "#EFF6FF", color: "#1E40AF" },
  };

  return (
    <AppShell title="Zone & Pipeline Editor" breadcrumb={[{ label: "Home" }, { label: "Zone & Pipeline Editor", current: true }]}>
      <div className="page-header">
        <h1 className="page-title">Zone & Pipeline Editor</h1>
        <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
          <select className="form-select" style={{ width: 260 }} value={selectedCam?.id || ""}
            onChange={e => {
              const cam = cameras.find(c => c.id === Number(e.target.value));
              setSelectedCam(cam || null);
              setIsDrawing(false); setCurrentPoints([]); setSelectedCamZone(null);
            }}>
            <option value="">— Select Camera —</option>
            {cameras.map(c => <option key={c.id} value={c.id}>{c.camera_id} – {c.camera_name}</option>)}
          </select>
          {selectedCam && (
            <button className="btn btn-ghost btn-sm" onClick={() => captureFrame(selectedCam)} disabled={frameLoading}>
              {frameLoading ? "Capturing…" : "⟳ Capture Frame"}
            </button>
          )}
          <button className={`btn ${isDrawing ? "btn-danger" : "btn-primary"}`}
            onClick={() => { setIsDrawing(!isDrawing); setCurrentPoints([]); }} disabled={!canDraw}>
            {isDrawing ? "Cancel Drawing" : "+ Draw Zone"}
          </button>
        </div>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 340px", gap: 20, height: "calc(100vh - 220px)" }}>

        {/* Canvas */}
        <div className="table-card" style={{ position: "relative", background: "#0d1f2d", overflow: "hidden" }} ref={containerRef}>
          {!selectedCam && (
            <div style={{ height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", color: "#6B7280", gap: 12 }}>
              <span style={{ fontSize: 48 }}>🎥</span>
              <span style={{ fontSize: 15 }}>Select a camera to start editing zones</span>
            </div>
          )}
          {selectedCam && frameLoading && (
            <div style={{ height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", color: "#6B7280", gap: 12 }}>
              <div className="spinner" /><span style={{ fontSize: 14 }}>Capturing frame…</span>
            </div>
          )}
          {selectedCam && !frameLoading && !showFrame && (
            <div style={{ height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", color: "#6B7280", gap: 10 }}>
              <span style={{ fontSize: 40 }}>{selectedCam.stream_type === "rtsp" ? "📡" : selectedCam.stream_type === "Directory" ? "📁" : "⚠️"}</span>
              <span style={{ fontSize: 14, textAlign: "center", maxWidth: 320, lineHeight: 1.5 }}>
                {frameError ? "Could not capture frame. Check file path and backend." : selectedCam.stream_type === "rtsp" ? "RTSP stream — zone drawing available on blank canvas." : "No preview. You can still draw zones."}
              </span>
            </div>
          )}
          {selectedCam && !frameLoading && (
            <>
              {showFrame && <img src={frameDataUrl} alt="Camera frame" style={{ position: "absolute", inset: 0, width: "100%", height: "100%", objectFit: "cover", opacity: 0.65 }} />}
              {showFrame && (
                <div style={{ position: "absolute", top: 10, left: 12, background: "rgba(0,0,0,0.6)", color: "#22D6D7", fontSize: 11, padding: "3px 10px", borderRadius: 20, fontWeight: 600, zIndex: 2 }}>
                  {selectedCam.camera_id} — {selectedCam.camera_name}
                  {camZonal && <span style={{ marginLeft: 8, color: "#94A3B8" }}>· {camZonal.name}</span>}
                </div>
              )}
              <canvas ref={canvasRef} style={{ position: "absolute", inset: 0, width: "100%", height: "100%", cursor: isDrawing ? "crosshair" : "default", zIndex: 3 }} onClick={handleCanvasClick} />
              {isDrawing && (
                <div style={{ position: "absolute", bottom: 16, left: "50%", transform: "translateX(-50%)", background: "rgba(0,0,0,0.75)", color: "#FFF", padding: "8px 18px", borderRadius: 20, fontSize: 13, zIndex: 4, pointerEvents: "none", whiteSpace: "nowrap" }}>
                  Click to add points · Click first point (blue) to close polygon
                </div>
              )}
            </>
          )}
        </div>

        {/* Right panel */}
        <div style={{ display: "flex", flexDirection: "column", gap: 16, overflowY: "auto" }}>

          {/* Camera Zones list */}
          <div className="table-card" style={{ padding: 16 }}>
            <h3 style={{ fontSize: 15, fontWeight: 600, marginBottom: 4 }}>Camera Zones ({cameraZones.length})</h3>
            {selectedCam && (
              <div style={{ fontSize: 12, color: "#6B7280", marginBottom: 10 }}>
                Zonal: <strong>{camZonal?.name || <span style={{ color: "#F59E0B" }}>Not assigned</span>}</strong>
              </div>
            )}
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              {cameraZones.map(z => {
                const assigns = zoneAssignments[z.id] || [];
                const isSelected = selectedCamZone?.id === z.id;
                return (
                  <div key={z.id}
                    style={{ display: "flex", alignItems: "flex-start", padding: "8px 10px", borderRadius: 8, border: `1px solid ${isSelected ? "#31A0EA" : "#E5E7EB"}`, background: isSelected ? "#F1F7FF" : "#FFF", cursor: "pointer" }}
                    onClick={() => setSelectedCamZone(isSelected ? null : z)}>
                    <div style={{ flex: 1 }}>
                      <div style={{ fontSize: 13, fontWeight: isSelected ? 600 : 400 }}>{z.name}</div>
                      {assigns.length > 0 && (
                        <div style={{ display: "flex", gap: 4, flexWrap: "wrap", marginTop: 4 }}>
                          {assigns.map(a => (
                            <span key={a.id} style={{ fontSize: 10, padding: "1px 6px", borderRadius: 4, background: a.status === "running" ? "#D1FAE5" : "#F3F4F6", color: a.status === "running" ? "#065F46" : "#6B7280", fontWeight: 600 }}>
                              {pipelineTypes.find(t => t.id === a.pipeline_type_id)?.name || "Pipeline"} · {a.status}
                            </span>
                          ))}
                        </div>
                      )}
                      {assigns.length === 0 && <div style={{ fontSize: 10, color: "#9CA3AF", marginTop: 2 }}>No pipeline assigned</div>}
                    </div>
                    <button className="btn-icon" style={{ marginLeft: 6, flexShrink: 0 }} onClick={e => { e.stopPropagation(); deleteCameraZone(z.id); }}>🗑️</button>
                  </div>
                );
              })}
              {cameraZones.length === 0 && (
                <div style={{ fontSize: 13, color: "#9CA3AF", textAlign: "center", padding: 16 }}>
                  {selectedCam ? "No zones drawn yet. Use the Draw Zone button." : "Select a camera to view zones."}
                </div>
              )}
            </div>
          </div>

          {/* Pipeline assignment for selected zone */}
          {selectedCamZone && (
            <div className="table-card" style={{ padding: 16 }}>
              <h3 style={{ fontSize: 15, fontWeight: 600, marginBottom: 4 }}>Pipelines — {selectedCamZone.name}</h3>
              <div style={{ fontSize: 11, color: "#9CA3AF", marginBottom: 10 }}>Each zone can have multiple pipelines (e.g. Safety + QSR)</div>

              {/* Assign form */}
              <div style={{ display: "flex", flexDirection: "column", gap: 8, padding: "10px 12px", background: "#F8FAFC", borderRadius: 8, border: "1px solid #E5E7EB", marginBottom: 12 }}>
                <select className="form-select" style={{ fontSize: 13, height: 34, padding: "0 10px" }}
                  value={pendingAssign.pipeline_type_id}
                  onChange={e => setPendingAssign(p => ({ ...p, pipeline_type_id: e.target.value }))}>
                  <option value="">— Select Pipeline Type —</option>
                  {pipelineTypes.filter(t => !pipelines.some(p => p.pipeline_type_id === t.id))
                    .map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
                </select>
                <select className="form-select" style={{ fontSize: 13, height: 34, padding: "0 10px" }}
                  value={pendingAssign.server_id}
                  onChange={e => setPendingAssign(p => ({ ...p, server_id: e.target.value }))}>
                  <option value="">— Select Server —</option>
                  {servers.map(s => <option key={s.id} value={s.id}>{s.name} ({s.host})</option>)}
                </select>
                <button className="btn btn-primary btn-sm" onClick={addAssignment}
                  disabled={!pendingAssign.pipeline_type_id || !pendingAssign.server_id}>
                  + Assign Pipeline
                </button>
              </div>

              {/* Assigned pipelines */}
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                {pipelines.map(p => {
                  const es = edgeStatuses[p.id] ?? {};
                  const badge = BADGES[es.init_state] ?? null;
                  const tooltip = [es.edge_url ? `URL: ${es.edge_url}` : null, es.detail ? `Error: ${es.detail}` : null].filter(Boolean).join("\n") || undefined;
                  return (
                    <div key={p.id} style={{ display: "flex", alignItems: "center", justifyContent: "space-between", padding: "8px 10px", borderRadius: 8, border: "1px solid #E5E7EB", background: "#FFF" }}>
                      <div style={{ display: "flex", flexDirection: "column", gap: 3 }}>
                        <span style={{ fontSize: 13, fontWeight: 600 }}>{pipelineTypes.find(t => t.id === p.pipeline_type_id)?.name}</span>
                        <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                          <span style={{ fontSize: 11, color: "#6B7280" }}>{servers.find(s => s.id === p.server_id)?.name || "No server"}</span>
                          {badge && <span title={tooltip} style={{ fontSize: 10, fontWeight: 600, padding: "1px 6px", borderRadius: 4, background: badge.bg, color: badge.color, cursor: tooltip ? "help" : "default" }}>{badge.label}</span>}
                        </div>
                      </div>
                      <button className="btn-icon" onClick={() => removeAssignment(p.id)}>✕</button>
                    </div>
                  );
                })}
                {pipelines.length === 0 && <div style={{ fontSize: 12, color: "#9CA3AF" }}>No pipelines assigned to this zone yet.</div>}
              </div>

              {/* Activity log */}
              {actionLog.length > 0 && (
                <div style={{ marginTop: 12, borderTop: "1px solid #E5E7EB", paddingTop: 10 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
                    <span style={{ fontSize: 11, fontWeight: 600, color: "#6B7280", textTransform: "uppercase", letterSpacing: "0.05em" }}>Activity Log</span>
                    <button onClick={() => setActionLog([])} style={{ fontSize: 10, color: "#9CA3AF", background: "none", border: "none", cursor: "pointer" }}>Clear</button>
                  </div>
                  <div style={{ background: "#F9FAFB", borderRadius: 6, padding: "6px 8px", maxHeight: 120, overflowY: "auto", fontFamily: "monospace" }}>
                    {actionLog.map((entry, i) => (
                      <div key={i} style={{ fontSize: 11, lineHeight: "18px", color: entry.ok === false ? "#DC2626" : entry.ok === true ? "#059669" : "#374151" }}>
                        <span style={{ color: "#9CA3AF", marginRight: 6 }}>{entry.ts}</span>
                        {entry.ok === true ? "✓ " : entry.ok === false ? "✗ " : "· "}{entry.msg}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}
