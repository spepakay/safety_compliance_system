"use client";
import { useState, useEffect, useCallback } from "react";
import AppShell from "@/components/AppShell";
import API from "@/lib/api";

export default function PipelineControlPage() {
  const [cameras,       setCameras]       = useState([]);
  const [cameraZones,   setCameraZones]   = useState([]);
  const [assignments,   setAssignments]   = useState([]);
  const [pipelineTypes, setPipelineTypes] = useState([]);
  const [loading,       setLoading]       = useState(true);
  const [actionLoading, setActionLoading] = useState({});

  const load = useCallback(async () => {
    setLoading(true);
    const [c, cz, a, pt] = await Promise.all([
      API.get("/api/cameras"),
      API.get("/api/camera-zones"),
      API.get("/api/pipeline-assignments"),
      API.get("/api/pipeline-types"),
    ]);
    setCameras(c.data);
    setCameraZones(cz.data);
    setAssignments(a.data);
    setPipelineTypes(pt.data);
    setLoading(false);
  }, []);

  useEffect(() => { load(); }, [load]);

  const ptName = (id) => pipelineTypes.find(t => t.id === id)?.name || "—";
  const camFor  = (camId) => cameras.find(c => c.id === camId);

  // One row per camera zone, joined with its pipeline assignment
  const rows = cameraZones.map(cz => {
    const cam = camFor(cz.camera_id);
    const assignment = assignments.find(a => a.camera_zone_id === cz.id) || null;
    return { cz, cam, assignment };
  });

  const running   = rows.filter(r => r.assignment?.status === "running").length;
  const stopped   = rows.filter(r => r.assignment?.status === "stopped").length;
  const noPipeline = rows.filter(r => !r.assignment).length;

  async function handleStart(assignmentId) {
    setActionLoading(prev => ({ ...prev, [assignmentId]: "starting" }));
    try {
      await API.post(`/api/pipeline-assignments/${assignmentId}/start`);
      setAssignments(prev => prev.map(a => a.id === assignmentId ? { ...a, status: "running" } : a));
    } finally {
      setActionLoading(prev => { const n = { ...prev }; delete n[assignmentId]; return n; });
    }
  }

  async function handleStop(assignmentId) {
    setActionLoading(prev => ({ ...prev, [assignmentId]: "stopping" }));
    try {
      await API.post(`/api/pipeline-assignments/${assignmentId}/stop`);
      setAssignments(prev => prev.map(a => a.id === assignmentId ? { ...a, status: "stopped" } : a));
    } finally {
      setActionLoading(prev => { const n = { ...prev }; delete n[assignmentId]; return n; });
    }
  }

  function StatusBadge({ status }) {
    if (!status) return <span className="badge" style={{ background: "#F3F4F6", color: "#6B7280" }}>No Pipeline</span>;
    const running = status === "running";
    return (
      <span className="badge" style={{ background: running ? "#D1FAE5" : "#F3F4F6", color: running ? "#065F46" : "#6B7280", display: "inline-flex", alignItems: "center", gap: 5 }}>
        <span style={{ width: 7, height: 7, borderRadius: "50%", background: running ? "#10B981" : "#9CA3AF", display: "inline-block" }} />
        {running ? "Running" : "Stopped"}
      </span>
    );
  }

  return (
    <AppShell title="Pipeline Control" breadcrumb={[{ label: "Home" }, { label: "Pipeline Control", current: true }]}>
      <div className="page-header">
        <h1 className="page-title">Pipeline Control</h1>
        <button className="btn btn-ghost btn-sm" onClick={load}>⟳ Refresh</button>
      </div>

      <div className="stat-grid" style={{ marginBottom: 24 }}>
        {[
          { label: "Total Zones",  value: rows.length,   cls: "total"   },
          { label: "Running",      value: running,        cls: "high"    },
          { label: "Stopped",      value: stopped,        cls: "medium"  },
          { label: "No Pipeline",  value: noPipeline,     cls: "pending" },
        ].map(s => (
          <div key={s.label} className={`stat-card ${s.cls}`}>
            <div className="stat-label">{s.label}</div>
            <div className="stat-value">{s.value}</div>
          </div>
        ))}
      </div>

      <div className="table-card">
        <div className="table-toolbar">
          <span className="table-toolbar-title">Pipeline Assignments by Camera Zone</span>
        </div>

        {loading ? (
          <div className="loading-center"><div className="spinner" /></div>
        ) : rows.length === 0 ? (
          <div className="empty-state">
            <div className="empty-state-icon">⚙️</div>
            <p>No camera zones found. Draw zones in the Zone &amp; Pipeline Editor first.</p>
          </div>
        ) : (
          <div style={{ overflowX: "auto" }}>
            <table>
              <thead>
                <tr>
                  <th>Camera ID</th>
                  <th>Camera Name</th>
                  <th>Zone</th>
                  <th>Stream</th>
                  <th>Pipeline Type</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {rows.map(({ cz, cam, assignment }) => {
                  const a = assignment;
                  const busy = a ? actionLoading[a.id] : null;
                  return (
                    <tr key={cz.id}>
                      <td style={{ fontFamily: "monospace", fontSize: 13 }}>{cam?.camera_id || "—"}</td>
                      <td style={{ fontWeight: 500 }}>{cam?.camera_name || "—"}</td>
                      <td>
                        <span style={{ fontSize: 12, padding: "2px 8px", borderRadius: 4, background: "#EFF6FF", color: "#1E40AF", fontWeight: 500 }}>
                          {cz.name}
                        </span>
                      </td>
                      <td>
                        <span className="badge badge-medium" style={{ fontSize: 11 }}>{cam?.stream_type || "—"}</span>
                      </td>
                      <td>{a ? ptName(a.pipeline_type_id) : "—"}</td>
                      <td><StatusBadge status={a?.status} /></td>
                      <td>
                        <div style={{ display: "flex", gap: 6 }}>
                          <button className="btn btn-sm" style={{ backgroundColor: "#0a3450", color: "#ffffff" }}
                            disabled={!a || a.status === "running" || !!busy} onClick={() => handleStart(a.id)}>
                            {busy === "starting" ? "…" : "Start"}
                          </button>
                          <button className="btn btn-sm"
                            disabled={!a || a.status === "stopped" || !!busy} onClick={() => handleStop(a.id)}>
                            {busy === "stopping" ? "…" : "Stop"}
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </AppShell>
  );
}
