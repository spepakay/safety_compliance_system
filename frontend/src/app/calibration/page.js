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
    video.addEventListener("loadeddata", () => {
      video.currentTime = Math.min(1, video.duration || 1);
    });
    video.addEventListener("seeked", () => {
      try {
        const canvas = document.createElement("canvas");
        canvas.width  = video.videoWidth  || 1280;
        canvas.height = video.videoHeight || 720;
        canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);
        cleanup();
        resolve(canvas.toDataURL("image/jpeg", 0.85));
      } catch (_) { cleanup(); resolve(null); }
    });
    setTimeout(() => { cleanup(); resolve(null); }, 8000);
    video.load();
  });
}

const DEFAULT_POINTS = [
  { x: 0.2, y: 0.2 }, { x: 0.8, y: 0.2 },
  { x: 0.8, y: 0.8 }, { x: 0.2, y: 0.8 }
];

export default function CalibrationPage() {
  const searchParams = useSearchParams();
  const cameraIdParam = searchParams.get("camera_id");

  const [cameras,      setCameras]      = useState([]);
  const [selectedCam,  setSelectedCam]  = useState(null);
  const [points,       setPoints]       = useState(DEFAULT_POINTS);
  const [dragIdx,      setDragIdx]      = useState(-1);
  const [history,      setHistory]      = useState([]);
  const [params,       setParams]       = useState({ param_x: 100, param_y: 100 });
  const [saving,       setSaving]       = useState(false);
  const [frameDataUrl, setFrameDataUrl] = useState(null);
  const [frameLoading, setFrameLoading] = useState(false);
  const [frameError,   setFrameError]   = useState(false);

  const canvasRef    = useRef(null);
  const containerRef = useRef(null);

  useEffect(() => {
    API.get("/api/cameras").then(res => {
      setCameras(res.data);
      if (cameraIdParam) {
        const cam = res.data.find(c => c.camera_id === cameraIdParam || String(c.id) === cameraIdParam);
        if (cam) setSelectedCam(cam);
      }
    });
  }, [cameraIdParam]);

  const loadHistory = useCallback(async (camId) => {
    const res = await API.get(`/api/calibrations?camera_id=${camId}`);
    setHistory(res.data);
    if (res.data.length > 0 && res.data[0].is_active) {
      setPoints(JSON.parse(res.data[0].points));
      setParams({ param_x: res.data[0].param_x, param_y: res.data[0].param_y });
    } else {
      setPoints(DEFAULT_POINTS);
    }
  }, []);

  useEffect(() => {
    if (selectedCam) loadHistory(selectedCam.id);
  }, [selectedCam, loadHistory]);

  const captureFrame = useCallback(async (cam) => {
    if (!cam) { setFrameDataUrl(null); setFrameError(false); return; }
    if (cam.stream_type === "Local File" && cam.path_url) {
      setFrameLoading(true); setFrameError(false); setFrameDataUrl(null);
      const dataUrl = await captureFrameFromVideo(cam.path_url);
      setFrameLoading(false);
      dataUrl ? setFrameDataUrl(dataUrl) : setFrameError(true);
    } else if (cam.stream_type === "http" && cam.path_url) {
      setFrameDataUrl(cam.path_url); setFrameError(false);
    } else {
      setFrameDataUrl(null); setFrameError(false);
    }
  }, []);

  useEffect(() => { captureFrame(selectedCam); }, [selectedCam, captureFrame]);

  const draw = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    const rect = containerRef.current.getBoundingClientRect();
    canvas.width  = rect.width;
    canvas.height = rect.height;
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    const px = (i) => points[i].x * canvas.width;
    const py = (i) => points[i].y * canvas.height;

    // Filled polygon
    ctx.beginPath();
    ctx.moveTo(px(0), py(0));
    points.forEach((_, i) => ctx.lineTo(px(i), py(i)));
    ctx.closePath();
    ctx.strokeStyle = "#22D6D7";
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.fillStyle = "rgba(34, 214, 215, 0.15)";
    ctx.fill();

    // ── Edge dimension labels ──────────────────────────────────────
    const edgeLabel = (x1, y1, x2, y2, label, offset) => {
      const mx = (x1 + x2) / 2;
      const my = (y1 + y2) / 2;
      const angle = Math.atan2(y2 - y1, x2 - x1);
      ctx.save();
      ctx.translate(mx, my);
      ctx.rotate(angle);
      ctx.font = "bold 11px Roboto";
      ctx.textAlign = "center";
      const w = ctx.measureText(label).width + 12;
      ctx.fillStyle = "rgba(10,52,80,0.75)";
      ctx.beginPath();
      ctx.roundRect(-w / 2, offset - 9, w, 17, 4);
      ctx.fill();
      ctx.fillStyle = "#FFF";
      ctx.fillText(label, 0, offset + 4);
      ctx.restore();
    };

    // Top edge  (points 0→1) = Length
    edgeLabel(px(0), py(0), px(1), py(1), `Length  (${params.param_x} cm)`, -14);
    // Right edge (points 1→2) = Width
    edgeLabel(px(1), py(1), px(2), py(2), `Width  (${params.param_y} cm)`, 14);

    // ── Corner handles ─────────────────────────────────────────────
    // Point roles: 0=TL, 1=TR, 2=BR, 3=BL
    const LABELS = ["L-start", "L-end", "W-end", "W-start"];
    points.forEach((_, i) => {
      const cx = px(i), cy = py(i);
      ctx.beginPath();
      ctx.arc(cx, cy, 9, 0, Math.PI * 2);
      ctx.fillStyle = dragIdx === i ? "#31A0EA" : "#22D6D7";
      ctx.fill();
      ctx.strokeStyle = "#FFF";
      ctx.lineWidth = 2;
      ctx.stroke();

      // Point number inside the handle
      ctx.fillStyle = "#FFF";
      ctx.font = "bold 10px Roboto";
      ctx.textAlign = "center";
      ctx.fillText(i + 1, cx, cy + 4);

      // Small role label just outside the handle
      ctx.font = "10px Roboto";
      ctx.fillStyle = "#22D6D7";
      const offsets = [[-12, -14], [12, -14], [12, 18], [-12, 18]];
      ctx.textAlign = i === 0 || i === 3 ? "right" : "left";
      ctx.fillText(LABELS[i], cx + offsets[i][0], cy + offsets[i][1]);
    });
  }, [points, dragIdx, params]);

  useEffect(() => {
    draw();
    window.addEventListener("resize", draw);
    return () => window.removeEventListener("resize", draw);
  }, [draw]);

  const handleMouseDown = (e) => {
    const rect = canvasRef.current.getBoundingClientRect();
    const x = (e.clientX - rect.left) / rect.width;
    const y = (e.clientY - rect.top) / rect.height;

    const idx = points.findIndex(p => {
      const dx = (p.x - x) * rect.width;
      const dy = (p.y - y) * rect.height;
      return Math.sqrt(dx*dx + dy*dy) < 15;
    });

    if (idx !== -1) setDragIdx(idx);
  };

  const handleMouseMove = (e) => {
    if (dragIdx === -1) return;
    const rect = canvasRef.current.getBoundingClientRect();
    const x = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const y = Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height));

    const newPoints = [...points];
    newPoints[dragIdx] = { x, y };
    setPoints(newPoints);
  };

  const handleMouseUp = () => setDragIdx(-1);

  const handleSave = async () => {
    if (!selectedCam) return;
    setSaving(true);
    try {
      await API.post("/api/calibrations", {
        camera_id: selectedCam.id,
        points: JSON.stringify(points),
        param_x: params.param_x,
        param_y: params.param_y
      });
      loadHistory(selectedCam.id);
      alert("Calibration saved successfully!");
    } catch (e) {
      alert("Failed to save calibration");
    } finally {
      setSaving(false);
    }
  };

  return (
    <AppShell title="Calibration" breadcrumb={[{label:"Home"},{label:"Config"},{label:"Calibration",current:true}]}>
      <div className="page-header">
        <h1 className="page-title">Camera Calibration</h1>
        <div style={{display:"flex", gap:12}}>
          <select
            className="form-select"
            style={{width: 250}}
            value={selectedCam?.id || ""}
            onChange={e => setSelectedCam(cameras.find(c => c.id === Number(e.target.value)) || null)}
          >
            <option value="">— Select Camera —</option>
            {cameras.map(c => <option key={c.id} value={c.id}>{c.camera_id} – {c.camera_name}</option>)}
          </select>
          {selectedCam && (
            <button
              className="btn btn-ghost"
              onClick={() => captureFrame(selectedCam)}
              disabled={frameLoading}
            >
              {frameLoading ? "Capturing…" : "⟳ Capture Frame"}
            </button>
          )}
          <button
            className="btn btn-primary"
            onClick={handleSave}
            disabled={!selectedCam || saving}
          >
            {saving ? "Saving…" : "Save Calibration"}
          </button>
        </div>
      </div>

      <div style={{display:"grid", gridTemplateColumns: "1fr 380px", gap: 24, height: "calc(100vh - 220px)"}}>
        {/* Visual Area */}
        <div style={{display:"flex", flexDirection:"column", gap: 20}}>
          <div className="table-card" style={{flex: 1, position: "relative", background: "#000", overflow: "hidden"}} ref={containerRef}>
            {!selectedCam && (
              <div style={{height:"100%", display:"flex", flexDirection:"column", alignItems:"center", justifyContent:"center", color:"#6B7280", gap:12}}>
                <span style={{fontSize:48}}>🎥</span>
                <span style={{fontSize:15}}>Select a camera to start calibration</span>
              </div>
            )}

            {selectedCam && (
              <>
                {/* Background layer — frame, loading, or error */}
                {frameLoading && (
                  <div style={{position:"absolute", inset:0, display:"flex", flexDirection:"column", alignItems:"center", justifyContent:"center", gap:12, background:"#0d1f2d", zIndex:1}}>
                    <div className="spinner" />
                    <span style={{color:"#6B7280", fontSize:14}}>Capturing frame from camera…</span>
                  </div>
                )}

                {!frameLoading && frameDataUrl && (
                  <img
                    src={frameDataUrl}
                    alt="Camera frame"
                    style={{position:"absolute", inset:0, width:"100%", height:"100%", objectFit:"cover", opacity:0.7, zIndex:1}}
                  />
                )}

                {!frameLoading && !frameDataUrl && (
                  <div style={{position:"absolute", inset:0, display:"flex", flexDirection:"column", alignItems:"center", justifyContent:"center", gap:8, background:"#0d1f2d", zIndex:1}}>
                    <span style={{fontSize:36}}>{selectedCam.stream_type === "rtsp" ? "📡" : "⚠️"}</span>
                    <span style={{color:"rgba(255,255,255,0.5)", fontSize:12, textAlign:"center", maxWidth:300, lineHeight:1.5}}>
                      {frameError
                        ? "Could not capture frame. Check the file path and that the backend is running."
                        : "No preview available for this stream type. Calibration points still work on the blank canvas."}
                    </span>
                  </div>
                )}

                {/* Canvas is always mounted so points render immediately on camera select */}
                <canvas
                  ref={canvasRef}
                  style={{position:"absolute", inset:0, width:"100%", height:"100%", cursor: dragIdx !== -1 ? "grabbing" : "grab", zIndex:2}}
                  onMouseDown={handleMouseDown}
                  onMouseMove={handleMouseMove}
                  onMouseUp={handleMouseUp}
                  onMouseLeave={handleMouseUp}
                />

                {frameDataUrl && !frameLoading && (
                  <div style={{position:"absolute", top:10, left:12, background:"rgba(0,0,0,0.6)", color:"#22D6D7", fontSize:11, padding:"3px 10px", borderRadius:20, fontWeight:600, zIndex:3}}>
                    {selectedCam.camera_id} — {selectedCam.camera_name}
                  </div>
                )}
              </>
            )}
          </div>

          <div className="table-card" style={{padding: 20}}>
            <h3 style={{fontSize: 16, fontWeight: 600, marginBottom: 16}}>Parameters</h3>
            <div style={{display:"grid", gridTemplateColumns: "1fr 1fr", gap: 20}}>
              <div className="form-group">
                <label className="form-label">Floor Length (cm)</label>
                <input 
                  type="number" 
                  className="form-input" 
                  value={params.param_x}
                  onChange={(e) => setParams({...params, param_x: Number(e.target.value)})}
                />
              </div>
              <div className="form-group">
                <label className="form-label">Floor Width (cm)</label>
                <input 
                  type="number" 
                  className="form-input" 
                  value={params.param_y}
                  onChange={(e) => setParams({...params, param_y: Number(e.target.value)})}
                />
              </div>
            </div>
            <div style={{marginTop:16, padding:"10px 14px", background:"#F1F7FF", borderRadius:8, borderLeft:"3px solid var(--blue-accent)", fontSize:13, color:"var(--text-dark)", lineHeight:1.6}}>
              <strong>Calibration Guide:</strong> Drag the 4 corner points onto the physical floor markers in clockwise order. Points <strong>1 (L-start) → 2 (L-end)</strong> define the <strong>Length</strong>; points <strong>1 (W-start) → 4 (W-end)</strong> define the <strong>Width</strong>.
            </div>
          </div>
        </div>

        {/* History Panel */}
        <div className="table-card" style={{display:"flex", flexDirection:"column", padding: 20}}>
          <h3 style={{fontSize: 16, fontWeight: 600, marginBottom: 16}}>Calibration History</h3>
          <div style={{flex: 1, overflowY: "auto"}}>
            {history.length > 0 ? (
              <table style={{fontSize: 13}}>
                <thead>
                  <tr>
                    <th>Version</th>
                    <th>Date</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {history.map(h => (
                    <tr key={h.id}>
                      <td>v{h.version}</td>
                      <td>{new Date(h.created_at).toLocaleDateString()}</td>
                      <td>
                        <span className={`badge ${h.is_active ? 'badge-active' : 'badge-inactive'}`}>
                          {h.is_active ? 'Active' : 'Archived'}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <div style={{textAlign:"center", padding: 40, color: "#9CA3AF"}}>
                No history for this camera.
              </div>
            )}
          </div>
        </div>
      </div>
    </AppShell>
  );
}
