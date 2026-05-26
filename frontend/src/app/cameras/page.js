"use client";
import { useEffect, useState, useCallback } from "react";
import AppShell from "@/components/AppShell";
import Modal from "@/components/Modal";
import API from "@/lib/api";

const STREAM_TYPES = ["Local File", "Directory", "rtsp", "http"];
const EMPTY_FORM = { camera_id: "", camera_name: "", site_id: "", zone_id: "", stream_type: "rtsp", path_url: "" };

export default function CameraManagementPage() {
  const [cameras, setCameras] = useState([]);
  const [sites,   setSites]   = useState([]);
  const [zones,   setZones]   = useState([]);
  const [loading, setLoading] = useState(true);
  const [search,  setSearch]  = useState("");
  const [modalOpen,   setModalOpen]   = useState(false);
  const [deleteOpen,  setDeleteOpen]  = useState(false);
  const [editCamera,  setEditCamera]  = useState(null);
  const [targetCamera,setTargetCamera]= useState(null);
  const [form,    setForm]    = useState(EMPTY_FORM);
  const [saving,  setSaving]  = useState(false);
  const [error,   setError]   = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    const [c, s, z] = await Promise.all([API.get("/api/cameras"), API.get("/api/sites"), API.get("/api/zones")]);
    setCameras(c.data); setSites(s.data); setZones(z.data); setLoading(false);
  }, []);

  useEffect(() => { load(); }, [load]);

  function openAdd()    { setEditCamera(null); setForm(EMPTY_FORM); setError(""); setModalOpen(true); }
  function openEdit(c)  { setEditCamera(c); setForm({ camera_id: c.camera_id, camera_name: c.camera_name, site_id: c.site_id || "", zone_id: c.zone_id || "", stream_type: c.stream_type || "rtsp", path_url: c.path_url || "" }); setError(""); setModalOpen(true); }
  function openDelete(c){ setTargetCamera(c); setDeleteOpen(true); }

  async function handleSave() {
    setSaving(true); setError("");
    try {
      const p = { ...form, site_id: form.site_id ? Number(form.site_id) : null, zone_id: form.zone_id ? Number(form.zone_id) : null };
      editCamera ? await API.put(`/api/cameras/${editCamera.id}`, p) : await API.post("/api/cameras", p);
      setModalOpen(false); load();
    } catch(e) { setError(e.response?.data?.detail || "Save failed"); }
    finally { setSaving(false); }
  }

  async function handleDelete() { await API.delete(`/api/cameras/${targetCamera.id}`); setDeleteOpen(false); load(); }

  const filtered = cameras.filter(c =>
    c.camera_id.toLowerCase().includes(search.toLowerCase()) ||
    c.camera_name.toLowerCase().includes(search.toLowerCase()) ||
    (c.site_name || "").toLowerCase().includes(search.toLowerCase())
  );
  const filteredZones = zones.filter(z => !form.site_id || String(z.site_id) === String(form.site_id));

  return (
    <AppShell title="Camera Management" breadcrumb={[{label:"Home"},{label:"Admin"},{label:"Camera Management",current:true}]}>
      <div className="page-header">
        <h1 className="page-title">Camera Management</h1>
        <button id="add-camera-btn" className="btn btn-primary" onClick={openAdd}>+ Add Camera</button>
      </div>

      <div className="table-card">
        <div className="table-toolbar">
          <span className="table-toolbar-title">Cameras</span>
          <div className="topbar-search" style={{marginLeft:0,width:260}}>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#707070" strokeWidth="2"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.35-4.35"/></svg>
            <input id="camera-search" placeholder="Search..." value={search} onChange={e=>setSearch(e.target.value)} />
          </div>
        </div>
        {loading ? <div className="loading-center"><div className="spinner"/></div> : (
          <div style={{overflowX:"auto"}}>
            <table>
              <thead><tr><th>ID</th><th>Camera Name</th><th>Site</th><th>Zonal</th><th>Stream</th><th>Path/URL</th><th>Status</th><th>Actions</th></tr></thead>
              <tbody>
                {filtered.length === 0 ? (
                  <tr><td colSpan={8}><div className="empty-state"><div className="empty-state-icon">🎥</div><p>No cameras. Click Add Camera to start.</p></div></td></tr>
                ) : filtered.map(cam => (
                  <tr key={cam.id}>
                    <td><code style={{fontWeight:600}}>{cam.camera_id}</code></td>
                    <td>{cam.camera_name}</td>
                    <td>{cam.site_name || "—"}</td>
                    <td>{cam.zone_name || "—"}</td>
                    <td><span className="badge badge-active">{cam.stream_type}</span></td>
                    <td style={{maxWidth:180,overflow:"hidden",textOverflow:"ellipsis",whiteSpace:"nowrap",fontSize:12,color:"#6B7280"}}>{cam.path_url}</td>
                    <td>
                      <span 
                        className={`badge ${cam.is_active?"badge-active":"badge-inactive"}`}
                        style={{ cursor: "pointer" }}
                        onClick={async () => {
                          try {
                            await API.put(`/api/cameras/${cam.id}`, { is_active: !cam.is_active });
                            load();
                          } catch (e) {
                            console.error("Failed to toggle status", e);
                          }
                        }}
                        title="Click to toggle status"
                      >
                        {cam.is_active ? "Active" : "Inactive"}
                      </span>
                    </td>
                    <td>
                      <div style={{display:"flex",gap:6}}>
                        <button id={`edit-cam-${cam.id}`} className="btn-icon" onClick={()=>openEdit(cam)}>✏️</button>
                        <button id={`del-cam-${cam.id}`}  className="btn-icon" onClick={()=>openDelete(cam)}>🗑️</button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <Modal open={modalOpen} onClose={()=>setModalOpen(false)} title={editCamera?"Edit Camera":"Add Camera"}
        actions={<><button id="cam-cancel" className="btn btn-ghost" onClick={()=>setModalOpen(false)}>Cancel</button><button id="cam-save" className="btn btn-primary" onClick={handleSave} disabled={saving}>{saving?"Saving…":"Save"}</button></>}>
        {error && <div className="login-error">{error}</div>}
        <div className="form-group"><label className="form-label">Camera ID *</label>
          <input id="cam-id" className="form-input" value={form.camera_id} placeholder="C-101" disabled={!!editCamera} onChange={e=>setForm(f=>({...f,camera_id:e.target.value}))} /></div>
        <div className="form-group"><label className="form-label">Camera Name *</label>
          <input id="cam-name" className="form-input" value={form.camera_name} placeholder="Lobby Dome" onChange={e=>setForm(f=>({...f,camera_name:e.target.value}))} /></div>
        <div style={{display:"grid",gridTemplateColumns:"1fr 1fr",gap:12}}>
          <div className="form-group"><label className="form-label">Select Site</label>
            <select id="cam-site" className="form-select" value={form.site_id} onChange={e=>setForm(f=>({...f,site_id:e.target.value,zone_id:""}))}>
              <option value="">— None —</option>{sites.map(s=><option key={s.id} value={s.id}>{s.site_name}</option>)}</select></div>
          <div className="form-group"><label className="form-label">Select Zonal</label>
            <select id="cam-zone" className="form-select" value={form.zone_id} onChange={e=>setForm(f=>({...f,zone_id:e.target.value}))}>
              <option value="">— None —</option>{filteredZones.map(z=><option key={z.id} value={z.id}>{z.name}</option>)}</select></div>
        </div>
        <div className="form-group"><label className="form-label">Select Stream</label>
          <select id="cam-stream" className="form-select" value={form.stream_type} onChange={e=>setForm(f=>({...f,stream_type:e.target.value}))}>
            {STREAM_TYPES.map(t=><option key={t}>{t}</option>)}</select></div>
        <div className="form-group"><label className="form-label">Path / URL</label>
          <input id="cam-url" className="form-input" value={form.path_url} placeholder="rtsp://192.168.1.50:554/live/main" onChange={e=>setForm(f=>({...f,path_url:e.target.value}))} /></div>
      </Modal>

      <Modal open={deleteOpen} onClose={()=>setDeleteOpen(false)} title="Delete Camera"
        actions={<><button id="del-cancel" className="btn btn-ghost" onClick={()=>setDeleteOpen(false)}>Cancel</button><button id="del-confirm" className="btn btn-danger" onClick={handleDelete}>Delete</button></>}>
        <p>Delete camera <strong>{targetCamera?.camera_id} – {targetCamera?.camera_name}</strong>? This cannot be undone.</p>
      </Modal>
    </AppShell>
  );
}
