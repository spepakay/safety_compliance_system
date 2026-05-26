"use client";
import { useEffect, useState, useCallback } from "react";
import AppShell from "@/components/AppShell";
import Modal from "@/components/Modal";
import API from "@/lib/api";

const TABS = ["Sites", "Zonals", "Pipeline Type", "Servers"];

// ── Sites Tab ────────────────────────────────────────────────────────────
function SitesTab() {
  const [sites,  setSites]  = useState([]);
  const [loading,setLoading]= useState(true);
  const [modal,  setModal]  = useState(false);
  const [del,    setDel]    = useState(false);
  const [edit,   setEdit]   = useState(null);
  const [target, setTarget] = useState(null);
  const [form,   setForm]   = useState({site_name:"",address:""});
  const [saving, setSaving] = useState(false);
  const [error,  setError]  = useState("");

  const load = useCallback(async()=>{ setLoading(true); const r=await API.get("/api/sites"); setSites(r.data); setLoading(false); },[]);
  useEffect(()=>{ load(); },[load]);

  function openAdd() { setEdit(null); setForm({site_name:"",address:""}); setError(""); setModal(true); }
  function openEdit(s){ setEdit(s); setForm({site_name:s.site_name,address:s.address||""}); setError(""); setModal(true); }
  function openDel(s) { setTarget(s); setDel(true); }

  async function save() {
    setSaving(true); setError("");
    try { edit ? await API.put(`/api/sites/${edit.id}`,form) : await API.post("/api/sites",form); setModal(false); load(); }
    catch(e){ setError(e.response?.data?.detail||"Save failed"); } finally{ setSaving(false); }
  }
  async function doDelete() { await API.delete(`/api/sites/${target.id}`); setDel(false); load(); }

  return (
    <>
      <div style={{display:"flex",justifyContent:"flex-end",marginBottom:14}}>
        <button id="add-site-btn" className="btn btn-primary" onClick={openAdd}>+ Add Site</button>
      </div>
      {loading ? <div className="loading-center"><div className="spinner"/></div> : (
        <div style={{overflowX:"auto"}}>
          <table>
            <thead><tr><th>#</th><th>Site Name</th><th>Address</th><th>Created</th><th>Actions</th></tr></thead>
            <tbody>
              {sites.length===0 ? <tr><td colSpan={5}><div className="empty-state"><div className="empty-state-icon">🏢</div><p>No sites yet.</p></div></td></tr>
              : sites.map((s,i)=>(
                <tr key={s.id}>
                  <td style={{color:"#6B7280",fontSize:13}}>{i+1}</td>
                  <td style={{fontWeight:500}}>{s.site_name}</td>
                  <td style={{color:"#6B7280",fontSize:13}}>{s.address||"—"}</td>
                  <td style={{color:"#6B7280",fontSize:12}}>{new Date(s.created_at).toLocaleDateString()}</td>
                  <td><div style={{display:"flex",gap:6}}><button id={`edit-site-${s.id}`} className="btn-icon" onClick={()=>openEdit(s)}>✏️</button><button id={`del-site-${s.id}`} className="btn-icon" onClick={()=>openDel(s)}>🗑️</button></div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Modal open={modal} onClose={()=>setModal(false)} title={edit?"Edit Site":"Add Site"}
        actions={<><button className="btn btn-ghost" onClick={()=>setModal(false)}>Cancel</button><button id="site-save-btn" className="btn btn-primary" onClick={save} disabled={saving}>{saving?"Saving…":"Save"}</button></>}>
        {error&&<div className="login-error">{error}</div>}
        <div className="form-group"><label className="form-label">Site Name *</label>
          <input id="site-name-input" className="form-input" value={form.site_name} placeholder="Head Office" onChange={e=>setForm(f=>({...f,site_name:e.target.value}))} /></div>
        <div className="form-group"><label className="form-label">Address</label>
          <textarea id="site-addr-input" className="form-textarea" value={form.address} placeholder="New Delhi" onChange={e=>setForm(f=>({...f,address:e.target.value}))} /></div>
      </Modal>
      <Modal open={del} onClose={()=>setDel(false)} title="Delete Site"
        actions={<><button className="btn btn-ghost" onClick={()=>setDel(false)}>Cancel</button><button id="site-del-confirm" className="btn btn-danger" onClick={doDelete}>Delete</button></>}>
        <p>Delete site <strong>{target?.site_name}</strong>? All associated zones may be affected.</p>
      </Modal>
    </>
  );
}

// ── Zones Tab ────────────────────────────────────────────────────────────
function ZonalsTab() {
  const [zones,  setZones]  = useState([]);
  const [sites,  setSites]  = useState([]);
  const [loading,setLoading]= useState(true);
  const [modal,  setModal]  = useState(false);
  const [del,    setDel]    = useState(false);
  const [edit,   setEdit]   = useState(null);
  const [target, setTarget] = useState(null);
  const [form,   setForm]   = useState({name:"",site_id:"",description:""});
  const [saving, setSaving] = useState(false);
  const [error,  setError]  = useState("");

  const load = useCallback(async()=>{ setLoading(true); const [z,s]=await Promise.all([API.get("/api/zones"),API.get("/api/sites")]); setZones(z.data); setSites(s.data); setLoading(false); },[]);
  useEffect(()=>{ load(); },[load]);

  function openAdd() { setEdit(null); setForm({name:"",site_id:"",description:""}); setError(""); setModal(true); }
  function openEdit(z){ setEdit(z); setForm({name:z.name,site_id:String(z.site_id),description:z.description||""}); setError(""); setModal(true); }
  function openDel(z) { setTarget(z); setDel(true); }

  async function save() {
    setSaving(true); setError("");
    try { const p={...form,site_id:Number(form.site_id)}; edit ? await API.put(`/api/zones/${edit.id}`,p) : await API.post("/api/zones",p); setModal(false); load(); }
    catch(e){ setError(e.response?.data?.detail||"Save failed"); } finally{ setSaving(false); }
  }
  async function doDelete() { await API.delete(`/api/zones/${target.id}`); setDel(false); load(); }
  const siteName = id => sites.find(s=>s.id===id)?.site_name || "—";

  return (
    <>
      <div style={{display:"flex",justifyContent:"flex-end",marginBottom:14}}>
        <button id="add-zone-btn" className="btn btn-primary" onClick={openAdd}>+ Add Zonal</button>
      </div>
      {loading ? <div className="loading-center"><div className="spinner"/></div> : (
        <div style={{overflowX:"auto"}}>
          <table>
            <thead><tr><th>#</th><th>Zonal Name</th><th>Site</th><th>Description</th><th>Actions</th></tr></thead>
            <tbody>
              {zones.length===0 ? <tr><td colSpan={5}><div className="empty-state"><div className="empty-state-icon">🗺️</div><p>No zones yet.</p></div></td></tr>
              : zones.map((z,i)=>(
                <tr key={z.id}>
                  <td style={{color:"#6B7280",fontSize:13}}>{i+1}</td>
                  <td style={{fontWeight:500}}>{z.name}</td>
                  <td>{siteName(z.site_id)}</td>
                  <td style={{color:"#6B7280",fontSize:13}}>{z.description||"—"}</td>
                  <td><div style={{display:"flex",gap:6}}><button id={`edit-zone-${z.id}`} className="btn-icon" onClick={()=>openEdit(z)}>✏️</button><button id={`del-zone-${z.id}`} className="btn-icon" onClick={()=>openDel(z)}>🗑️</button></div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Modal open={modal} onClose={()=>setModal(false)} title={edit?"Edit Zonal":"Add Zonal"}
        actions={<><button className="btn btn-ghost" onClick={()=>setModal(false)}>Cancel</button><button id="zone-save-btn" className="btn btn-primary" onClick={save} disabled={saving}>{saving?"Saving…":"Save"}</button></>}>
        {error&&<div className="login-error">{error}</div>}
        <div className="form-group"><label className="form-label">Zone Name *</label>
          <input id="zone-name-input" className="form-input" value={form.name} placeholder="Reception Area" onChange={e=>setForm(f=>({...f,name:e.target.value}))} /></div>
        <div className="form-group"><label className="form-label">Site *</label>
          <select id="zone-site-select" className="form-select" value={form.site_id} onChange={e=>setForm(f=>({...f,site_id:e.target.value}))}>
            <option value="">— Select Site —</option>{sites.map(s=><option key={s.id} value={s.id}>{s.site_name}</option>)}</select></div>
        <div className="form-group"><label className="form-label">Description</label>
          <textarea id="zone-desc-input" className="form-textarea" value={form.description} onChange={e=>setForm(f=>({...f,description:e.target.value}))} /></div>
      </Modal>
      <Modal open={del} onClose={()=>setDel(false)} title="Delete Zonal"
        actions={<><button className="btn btn-ghost" onClick={()=>setDel(false)}>Cancel</button><button id="zone-del-confirm" className="btn btn-danger" onClick={doDelete}>Delete</button></>}>
        <p>Delete zone <strong>{target?.name}</strong>?</p>
      </Modal>
    </>
  );
}

// ── Servers Tab ──────────────────────────────────────────────────────────
function ServersTab() {
  const [servers, setServers]  = useState([]);
  const [loading, setLoading]  = useState(true);
  const [modal,   setModal]    = useState(false);
  const [del,     setDel]      = useState(false);
  const [edit,    setEdit]     = useState(null);
  const [target,  setTarget]   = useState(null);
  const [form,    setForm]     = useState({name:"",username:"",password:"",host:"",port:8080,status:"active",description:""});
  const [saving,  setSaving]   = useState(false);
  const [error,   setError]    = useState("");

  const load = useCallback(async()=>{ setLoading(true); const r=await API.get("/api/servers"); setServers(r.data); setLoading(false); },[]);
  useEffect(()=>{ load(); },[load]);

  function openAdd() {
    setEdit(null);
    setForm({name:"",username:"",password:"",host:"",port:8080,status:"active",description:""});
    setError(""); setModal(true);
  }
  function openEdit(s) {
    setEdit(s);
    // password is never returned by the API — leave blank; user fills in only if changing
    setForm({name:s.name,username:s.username||"",password:"",host:s.host,port:s.port,status:s.status,description:s.description||""});
    setError(""); setModal(true);
  }
  function openDel(s) { setTarget(s); setDel(true); }

  async function save() {
    setSaving(true); setError("");
    try {
      const p = {...form, port: Number(form.port)};
      // When editing, omit password from payload if left blank (keep existing)
      if (edit && !p.password) delete p.password;
      edit ? await API.put(`/api/servers/${edit.id}`, p) : await API.post("/api/servers", p);
      setModal(false); load();
    }
    catch(e){ setError(e.response?.data?.detail||"Save failed"); } finally{ setSaving(false); }
  }
  async function doDelete() { await API.delete(`/api/servers/${target.id}`); setDel(false); load(); }

  return (
    <>
      <div style={{display:"flex",justifyContent:"flex-end",marginBottom:14}}>
        <button id="add-server-btn" className="btn btn-primary" onClick={openAdd}>+ Add Server</button>
      </div>
      {loading ? <div className="loading-center"><div className="spinner"/></div> : (
        <div style={{overflowX:"auto"}}>
          <table>
            <thead><tr><th>#</th><th>Server Name</th><th>Username</th><th>IP</th><th>Port</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>
              {servers.length===0 ? <tr><td colSpan={7}><div className="empty-state"><div className="empty-state-icon">🖥️</div><p>No servers yet.</p></div></td></tr>
              : servers.map((s,i)=>(
                <tr key={s.id}>
                  <td style={{color:"#6B7280",fontSize:13}}>{i+1}</td>
                  <td style={{fontWeight:500}}>{s.name}</td>
                  <td style={{color:"#6B7280",fontSize:13}}>{s.username||"—"}</td>
                  <td><code style={{fontSize:13}}>{s.host}</code></td>
                  <td>{s.port}</td>
                  <td><span className={`badge badge-${s.status==="active"?"active":"inactive"}`}>{s.status}</span></td>
                  <td><div style={{display:"flex",gap:6}}><button id={`edit-srv-${s.id}`} className="btn-icon" onClick={()=>openEdit(s)}>✏️</button><button id={`del-srv-${s.id}`} className="btn-icon" onClick={()=>openDel(s)}>🗑️</button></div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Modal open={modal} onClose={()=>setModal(false)} title={edit?"Edit Server":"Add Server"}
        actions={<><button className="btn btn-ghost" onClick={()=>setModal(false)}>Cancel</button><button id="srv-save-btn" className="btn btn-primary" onClick={save} disabled={saving}>{saving?"Saving…":"Save"}</button></>}>
        {error&&<div className="login-error">{error}</div>}
        <div className="form-group"><label className="form-label">Server Name *</label>
          <input id="srv-name" className="form-input" value={form.name} placeholder="Edge-Server-01" onChange={e=>setForm(f=>({...f,name:e.target.value}))} /></div>
        <div style={{display:"grid",gridTemplateColumns:"1fr 1fr",gap:12}}>
          <div className="form-group"><label className="form-label">Username</label>
            <input id="srv-username" className="form-input" value={form.username} placeholder="admin" onChange={e=>setForm(f=>({...f,username:e.target.value}))} /></div>
          <div className="form-group"><label className="form-label">{edit?"Password (leave blank to keep)":"Password"}</label>
            <input id="srv-password" className="form-input" type="password" value={form.password} placeholder={edit?"••••••••":""} onChange={e=>setForm(f=>({...f,password:e.target.value}))} /></div>
        </div>
        <div style={{display:"grid",gridTemplateColumns:"2fr 1fr",gap:12}}>
          <div className="form-group"><label className="form-label">IP Address *</label>
            <input id="srv-host" className="form-input" value={form.host} placeholder="192.168.1.10" onChange={e=>setForm(f=>({...f,host:e.target.value}))} /></div>
          <div className="form-group"><label className="form-label">Port</label>
            <input id="srv-port" className="form-input" type="number" value={form.port} onChange={e=>setForm(f=>({...f,port:e.target.value}))} /></div>
        </div>
        <div className="form-group"><label className="form-label">Status</label>
          <select id="srv-status" className="form-select" value={form.status} onChange={e=>setForm(f=>({...f,status:e.target.value}))}>
            <option value="active">Active</option><option value="inactive">Inactive</option><option value="maintenance">Maintenance</option></select></div>
        <div className="form-group"><label className="form-label">Description</label>
          <textarea id="srv-desc" className="form-textarea" value={form.description} onChange={e=>setForm(f=>({...f,description:e.target.value}))} /></div>
      </Modal>
      <Modal open={del} onClose={()=>setDel(false)} title="Delete Server"
        actions={<><button className="btn btn-ghost" onClick={()=>setDel(false)}>Cancel</button><button id="srv-del-confirm" className="btn btn-danger" onClick={doDelete}>Delete</button></>}>
        <p>Delete server <strong>{target?.name}</strong>?</p>
      </Modal>
    </>
  );
}

// ── Pipeline Types Tab ───────────────────────────────────────────────────
function PipelineTypesTab() {
  const [pts,    setPts]    = useState([]);
  const [loading,setLoading]= useState(true);
  const [modal,  setModal]  = useState(false);
  const [del,    setDel]    = useState(false);
  const [edit,   setEdit]   = useState(null);
  const [target, setTarget] = useState(null);
  const [form,   setForm]   = useState({name:"",description:""});
  const [saving, setSaving] = useState(false);
  const [error,  setError]  = useState("");

  const load = useCallback(async()=>{ setLoading(true); const r=await API.get("/api/pipeline-types"); setPts(r.data); setLoading(false); },[]);
  useEffect(()=>{ load(); },[load]);

  function openAdd() { setEdit(null); setForm({name:"",description:""}); setError(""); setModal(true); }
  function openEdit(p){ setEdit(p); setForm({name:p.name,description:p.description||""}); setError(""); setModal(true); }
  function openDel(p) { setTarget(p); setDel(true); }

  async function save() {
    setSaving(true); setError("");
    try { edit ? await API.put(`/api/pipeline-types/${edit.id}`,form) : await API.post("/api/pipeline-types",form); setModal(false); load(); }
    catch(e){ setError(e.response?.data?.detail||"Save failed"); } finally{ setSaving(false); }
  }
  async function doDelete() { await API.delete(`/api/pipeline-types/${target.id}`); setDel(false); load(); }

  return (
    <>
      <div style={{display:"flex",justifyContent:"flex-end",marginBottom:14}}>
        <button id="add-pt-btn" className="btn btn-primary" onClick={openAdd}>+ Add Pipeline Type</button>
      </div>
      {loading ? <div className="loading-center"><div className="spinner"/></div> : (
        <div style={{overflowX:"auto"}}>
          <table>
            <thead><tr><th>#</th><th>Name</th><th>Description</th><th>Actions</th></tr></thead>
            <tbody>
              {pts.length===0 ? <tr><td colSpan={4}><div className="empty-state"><div className="empty-state-icon">⚙️</div><p>No pipeline types yet.</p></div></td></tr>
              : pts.map((p,i)=>(
                <tr key={p.id}>
                  <td style={{color:"#6B7280",fontSize:13}}>{i+1}</td>
                  <td style={{fontWeight:500}}>{p.name}</td>
                  <td style={{color:"#6B7280",fontSize:13}}>{p.description||"—"}</td>
                  <td><div style={{display:"flex",gap:6}}><button id={`edit-pt-${p.id}`} className="btn-icon" onClick={()=>openEdit(p)}>✏️</button><button id={`del-pt-${p.id}`} className="btn-icon" onClick={()=>openDel(p)}>🗑️</button></div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Modal open={modal} onClose={()=>setModal(false)} title={edit?"Edit Pipeline Type":"Add Pipeline Type"}
        actions={<><button className="btn btn-ghost" onClick={()=>setModal(false)}>Cancel</button><button id="pt-save-btn" className="btn btn-primary" onClick={save} disabled={saving}>{saving?"Saving…":"Save"}</button></>}>
        {error&&<div className="login-error">{error}</div>}
        <div className="form-group"><label className="form-label">Name *</label><input id="pt-name" className="form-input" value={form.name} placeholder="Fire Detection" onChange={e=>setForm(f=>({...f,name:e.target.value}))} /></div>
        <div className="form-group"><label className="form-label">Description</label><textarea id="pt-desc" className="form-textarea" value={form.description} onChange={e=>setForm(f=>({...f,description:e.target.value}))} /></div>
      </Modal>
      <Modal open={del} onClose={()=>setDel(false)} title="Delete Pipeline Type"
        actions={<><button className="btn btn-ghost" onClick={()=>setDel(false)}>Cancel</button><button id="pt-del-confirm" className="btn btn-danger" onClick={doDelete}>Delete</button></>}>
        <p>Delete pipeline type <strong>{target?.name}</strong>?</p>
      </Modal>
    </>
  );
}

// ── Main Infrastructure Page ─────────────────────────────────────────────
export default function InfrastructurePage() {
  const [tab, setTab] = useState(0);
  const TabContent = [SitesTab, ZonalsTab, PipelineTypesTab, ServersTab][tab];

  return (
    <AppShell title="Infrastructure" breadcrumb={[{label:"Home"},{label:"Admin"},{label:"Infrastructure",current:true}]}>
      <div className="page-header">
        <h1 className="page-title">Infrastructure</h1>
      </div>
      <div className="tabs">
        {TABS.map((t,i)=>(
          <button key={t} id={`tab-${t.toLowerCase().replace(/\s/g,"-")}`}
            className={`tab-btn${tab===i?" active":""}`} onClick={()=>setTab(i)}>{t}</button>
        ))}
      </div>
      <div className="table-card" style={{padding:"0 0 8px"}}>
        <div style={{padding:"16px 20px 0"}}>
          <TabContent />
        </div>
      </div>
    </AppShell>
  );
}
