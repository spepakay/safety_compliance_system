"use client";
import React, { useEffect, useState, useCallback } from "react";
import AppShell from "@/components/AppShell";
import Modal from "@/components/Modal";
import API from "@/lib/api";

const API_BASE = API.defaults.baseURL || "http://localhost:8000";

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
// Returns the UUID clip ID for a violation event, or null if the event has no clip
// (alarm-scheduler events use non-UUID IDs like "alarm_245_..." and have no file)
function getClipId(v) {
  const candidates = [v.payload?.id, v.payload?.event_id, v.event_id];
  return candidates.find(id => id && UUID_RE.test(id)) || null;
}

// Resolves the playable video source for an event. Always routes through the
// backend, which serves the clip from local disk or proxies it from MinIO —
// so the browser never needs to reach MinIO directly.
// Returns null when the event has no clip (e.g. alarm-scheduler events).
function getClipSrc(v) {
  const id = getClipId(v);
  return id ? `${API_BASE}/api/media/clip/${id}` : null;
}

const SEV_LABELS   = ["Critical","High","Medium","Pending"];
const SEV_BADGE    = { Critical:"badge-critical", High:"badge-high", Medium:"badge-medium", Pending:"badge-pending" };
const STATUS_LABELS = ["pending","acknowledged","resolved"];

const SEV_DOT = {
  Critical: "#EF4444", High: "#F59E0B", Medium: "#3B82F6", Pending: "#8B5CF6",
};

export default function AlarmsPage() {
  const [tab,         setTab]         = useState("violations"); // "violations" | "alarms"
  const [alarms,      setAlarms]      = useState([]);
  const [violations,  setViolations]  = useState([]);
  const [cameras,     setCameras]     = useState([]);
  const [loading,     setLoading]     = useState(true);
  const [sevFilter,   setSevFilter]   = useState("");
  const [statusFilter,setStatusFilter]= useState("");
  const [ruleFilter,  setRuleFilter]  = useState("");
  const [modal,       setModal]       = useState(false);
  const [editAlarm,   setEditAlarm]   = useState(null);
  const [form,        setForm]        = useState({camera_id:"",alarm_type:"Fire",severity:"High",status:"pending",description:""});
  const [saving,      setSaving]      = useState(false);
  const [error,       setError]       = useState("");
  const [expandedId,  setExpandedId]  = useState(null);
  const [clipEvent,   setClipEvent]   = useState(null); // violation whose clip is shown in the side panel
  const [clipError,   setClipError]   = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    const params = new URLSearchParams();
    if (sevFilter)    params.append("severity", sevFilter);
    if (statusFilter) params.append("status",   statusFilter);
    const [a, c, v] = await Promise.all([
      API.get(`/api/alarms?${params}`),
      API.get("/api/cameras"),
      API.get("/api/events?limit=200"),
    ]);
    setAlarms(a.data);
    setCameras(c.data);
    setViolations(v.data);
    setLoading(false);
  }, [sevFilter, statusFilter]);

  useEffect(() => { load(); }, [load]);

  function openAdd()   { setEditAlarm(null); setForm({camera_id:"",alarm_type:"Fire",severity:"High",status:"pending",description:""}); setError(""); setModal(true); }
  function openEdit(a) { setEditAlarm(a); setForm({camera_id:a.camera_id||"",alarm_type:a.alarm_type,severity:a.severity,status:a.status,description:a.description||""}); setError(""); setModal(true); }

  async function save() {
    setSaving(true); setError("");
    try {
      const p = {...form, camera_id: form.camera_id ? Number(form.camera_id) : null};
      editAlarm ? await API.put(`/api/alarms/${editAlarm.id}`, p) : await API.post("/api/alarms", p);
      setModal(false); load();
    } catch(e) { setError(e.response?.data?.detail || "Save failed"); }
    finally { setSaving(false); }
  }

  async function acknowledge(a) { await API.put(`/api/alarms/${a.id}`, {status:"acknowledged"}); load(); }
  async function resolve(a)     { await API.put(`/api/alarms/${a.id}`, {status:"resolved"});     load(); }

  const uniqueRules = [...new Set(violations.map(v => v.rule_name).filter(Boolean))];
  const filteredViolations = violations.filter(v => {
    if (sevFilter   && (v.severity||"").toLowerCase() !== sevFilter.toLowerCase()) return false;
    if (ruleFilter  && v.rule_name !== ruleFilter) return false;
    return true;
  });

  return (
    <AppShell title="Alarms & Violations" breadcrumb={[{label:"Home"},{label:"Alarms & Violations",current:true}]}>
      <div className="page-header">
        <h1 className="page-title">Alarms &amp; Violations</h1>
        <button className="btn btn-primary" onClick={openAdd}>+ Add Alarm</button>
      </div>

      {/* Tabs */}
      <div style={{display:"flex",gap:4,marginBottom:18,borderBottom:"2px solid #E5E7EB"}}>
        {[["violations","Violations (Edge Events)"],["alarms","Managed Alarms"]].map(([key,label])=>(
          <button key={key} onClick={()=>setTab(key)}
            style={{padding:"8px 18px",fontWeight:600,fontSize:13,border:"none",background:"none",cursor:"pointer",
              borderBottom: tab===key ? "2px solid #165680" : "2px solid transparent",
              color: tab===key ? "#165680" : "#6B7280", marginBottom:-2}}>
            {label}
          </button>
        ))}
      </div>

      {/* Filters */}
      <div style={{display:"flex",gap:10,marginBottom:18,flexWrap:"wrap"}}>
        <select className="form-select" style={{width:160}} value={sevFilter} onChange={e=>setSevFilter(e.target.value)}>
          <option value="">All Severities</option>{SEV_LABELS.map(s=><option key={s}>{s}</option>)}
        </select>
        {tab==="violations" && (
          <select className="form-select" style={{width:200}} value={ruleFilter} onChange={e=>setRuleFilter(e.target.value)}>
            <option value="">All Rules</option>{uniqueRules.map(r=><option key={r}>{r}</option>)}
          </select>
        )}
        {tab==="alarms" && (
          <select className="form-select" style={{width:160}} value={statusFilter} onChange={e=>setStatusFilter(e.target.value)}>
            <option value="">All Statuses</option>{STATUS_LABELS.map(s=><option key={s}>{s}</option>)}
          </select>
        )}
        <button className="btn btn-ghost" onClick={()=>{setSevFilter("");setStatusFilter("");setRuleFilter("");}}>Clear</button>
        <button className="btn btn-ghost" onClick={load} disabled={loading} title="Reload violations and alarms from the edge"
          style={{marginLeft:"auto"}}>
          {loading ? "Refreshing…" : "↻ Refresh"}
        </button>
      </div>

      {loading ? <div className="loading-center"><div className="spinner"/></div> : (

        tab === "violations" ? (
          /* ── Violations table ── */
          <div className="table-card">
            <div className="table-toolbar">
              <span className="table-toolbar-title">Detected Violations ({filteredViolations.length})</span>
            </div>
            <div style={{overflowX:"auto"}}>
              <table>
                <thead>
                  <tr>
                    <th style={{width:48}}>Snap</th>
                    <th>Rule</th>
                    <th>Camera</th>
                    <th>Severity</th>
                    <th>Timestamp</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredViolations.length === 0 ? (
                    <tr><td colSpan={5}><div className="empty-state"><div className="empty-state-icon">✅</div><p>No violations detected yet.</p></div></td></tr>
                  ) : filteredViolations.map(v => {
                    const snap = v.payload?.snapshot_url;
                    const sev  = (v.severity || "medium");
                    const isOpen = expandedId === v.id;
                    const clipSrc = getClipSrc(v);
                    return (
                      <React.Fragment key={v.id}>
                        <tr style={{cursor:"pointer"}} onClick={()=>setExpandedId(isOpen ? null : v.id)}>
                          <td onClick={e => { e.stopPropagation(); if (clipSrc) { setClipError(false); setClipEvent(v); } }}
                              title={clipSrc ? "Click to play event clip" : "No clip available for this alarm event"}
                              style={{cursor: clipSrc ? "pointer" : "default", position:"relative"}}>
                            {snap
                              ? <img src={snap} alt="snap" style={{width:40,height:28,objectFit:"cover",borderRadius:4,border:"1px solid #E5E7EB", opacity: clipSrc ? 1 : 0.5}}/>
                              : <div style={{width:40,height:28,background:"#F3F4F6",borderRadius:4,display:"flex",alignItems:"center",justifyContent:"center",fontSize:14}}>📷</div>}
                            {/* play overlay — only shown when a clip exists */}
                            {clipSrc && (
                              <div style={{position:"absolute",inset:0,display:"flex",alignItems:"center",justifyContent:"center",
                                background:"rgba(0,0,0,0.28)",borderRadius:4,opacity:0,transition:"opacity .15s"}}
                                onMouseEnter={e=>e.currentTarget.style.opacity=1}
                                onMouseLeave={e=>e.currentTarget.style.opacity=0}>
                                <svg width="16" height="16" viewBox="0 0 24 24" fill="white"><polygon points="5 3 19 12 5 21 5 3"/></svg>
                              </div>
                            )}
                          </td>
                          <td style={{fontWeight:500}}>{v.rule_name || v.rule_id || "—"}</td>
                          <td style={{fontFamily:"monospace",fontSize:12}}>{v.camera_id}</td>
                          <td>
                            <span style={{display:"inline-flex",alignItems:"center",gap:5,fontSize:12,fontWeight:600,
                              color: SEV_DOT[sev] || "#6B7280"}}>
                              <span style={{width:8,height:8,borderRadius:"50%",background:SEV_DOT[sev]||"#999",display:"inline-block"}}/>
                              {sev}
                            </span>
                          </td>
                          <td style={{fontSize:12,color:"#6B7280"}}>
                            {v.timestamp ? new Date(v.timestamp * 1000).toLocaleString() : (v.received_at ? new Date(v.received_at).toLocaleString() : "—")}
                          </td>
                        </tr>
                        {isOpen && (
                          <tr>
                            <td colSpan={5} style={{background:"#F8FAFC",padding:"12px 16px"}}>
                              <div style={{display:"grid",gridTemplateColumns:"repeat(auto-fill,minmax(200px,1fr))",gap:8,fontSize:12}}>
                                <div><strong>Event ID:</strong> <code style={{fontSize:11}}>{v.event_id}</code></div>
                                <div><strong>Rule ID:</strong> {v.rule_id || "—"}</div>
                                {v.payload?.zone_id    && <div><strong>Zone:</strong> {v.payload.zone_id}</div>}
                                {v.payload?.track_ids  && <div><strong>Track IDs:</strong> {(v.payload.track_ids||[]).join(", ")}</div>}
                                {v.payload?.details    && <div style={{gridColumn:"1/-1"}}><strong>Details:</strong> {JSON.stringify(v.payload.details)}</div>}
                                {snap && <div style={{gridColumn:"1/-1"}}><strong>Snapshot:</strong><br/>
                                  <img src={snap} alt="snapshot" style={{maxWidth:320,marginTop:6,borderRadius:6,border:"1px solid #E5E7EB"}}/>
                                </div>}
                              </div>
                            </td>
                          </tr>
                        )}
                      </React.Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        ) : (
          /* ── Managed alarms table ── */
          <div className="table-card">
            <div className="table-toolbar">
              <span className="table-toolbar-title">Managed Alarms ({alarms.length})</span>
            </div>
            <div style={{overflowX:"auto"}}>
              <table>
                <thead><tr><th>Snap</th><th>ID</th><th>Type</th><th>Camera</th><th>Site</th><th>Severity</th><th>Status</th><th>Timestamp</th><th>Actions</th></tr></thead>
                <tbody>
                  {alarms.length === 0 ? (
                    <tr><td colSpan={9}><div className="empty-state"><div className="empty-state-icon">✅</div><p>No alarms match your filters.</p></div></td></tr>
                  ) : alarms.map(a => (
                    <tr key={a.id}>
                      <td>
                        {a.snapshot_url
                          ? <img src={a.snapshot_url} alt="snap" style={{width:40,height:28,objectFit:"cover",borderRadius:4,border:"1px solid #E5E7EB"}}/>
                          : <div style={{width:40,height:28,background:"#F3F4F6",borderRadius:4,display:"flex",alignItems:"center",justifyContent:"center",fontSize:14}}>📷</div>}
                      </td>
                      <td><code style={{fontSize:12}}>#{a.id}</code></td>
                      <td>{a.alarm_type}</td>
                      <td>{a.camera_name||"—"}</td>
                      <td>{a.site_name||"—"}</td>
                      <td><span className={`badge ${SEV_BADGE[a.severity]||""}`}>{a.severity}</span></td>
                      <td><span className={`badge badge-${a.status}`} style={{textTransform:"capitalize"}}>{a.status}</span></td>
                      <td style={{fontSize:12,color:"#6B7280"}}>{new Date(a.timestamp).toLocaleString()}</td>
                      <td>
                        <div style={{display:"flex",gap:4}}>
                          {a.status==="pending"  && <button className="btn btn-sm btn-ghost"   onClick={()=>acknowledge(a)}>Ack</button>}
                          {a.status!=="resolved" && <button className="btn btn-sm btn-primary" onClick={()=>resolve(a)}>Resolve</button>}
                          <button className="btn-icon" onClick={()=>openEdit(a)}>✏️</button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )
      )}

      <Modal open={modal} onClose={()=>setModal(false)} title={editAlarm?"Edit Alarm":"Add Alarm"}
        actions={<><button className="btn btn-ghost" onClick={()=>setModal(false)}>Cancel</button><button className="btn btn-primary" onClick={save} disabled={saving}>{saving?"Saving…":"Save"}</button></>}>
        {error && <div className="login-error">{error}</div>}
        <div className="form-group"><label className="form-label">Camera</label>
          <select className="form-select" value={form.camera_id} onChange={e=>setForm(f=>({...f,camera_id:e.target.value}))}>
            <option value="">— None —</option>{cameras.map(c=><option key={c.id} value={c.id}>{c.camera_id} – {c.camera_name}</option>)}
          </select>
        </div>
        <div style={{display:"grid",gridTemplateColumns:"1fr 1fr",gap:12}}>
          <div className="form-group"><label className="form-label">Alarm Type</label>
            <select className="form-select" value={form.alarm_type} onChange={e=>setForm(f=>({...f,alarm_type:e.target.value}))}>
              {["Fire","Intrusion","PPE Violation","Smoke"].map(t=><option key={t}>{t}</option>)}
            </select>
          </div>
          <div className="form-group"><label className="form-label">Severity</label>
            <select className="form-select" value={form.severity} onChange={e=>setForm(f=>({...f,severity:e.target.value}))}>
              {SEV_LABELS.map(s=><option key={s}>{s}</option>)}
            </select>
          </div>
        </div>
        <div className="form-group"><label className="form-label">Status</label>
          <select className="form-select" value={form.status} onChange={e=>setForm(f=>({...f,status:e.target.value}))}>
            {STATUS_LABELS.map(s=><option key={s}>{s}</option>)}
          </select>
        </div>
        <div className="form-group"><label className="form-label">Description</label>
          <textarea className="form-textarea" value={form.description} onChange={e=>setForm(f=>({...f,description:e.target.value}))} />
        </div>
      </Modal>

      {/* ── Video clip side panel ── */}
      {clipEvent && (
        <>
          {/* backdrop */}
          <div onClick={()=>setClipEvent(null)}
            style={{position:"fixed",inset:0,background:"rgba(0,0,0,0.4)",zIndex:200}} />

          {/* drawer */}
          <div style={{
            position:"fixed",top:0,right:0,bottom:0,width:"clamp(320px,38vw,560px)",
            background:"#fff",boxShadow:"-4px 0 24px rgba(0,0,0,0.15)",
            zIndex:201,display:"flex",flexDirection:"column",overflow:"hidden",
          }}>
            {/* header */}
            <div style={{display:"flex",alignItems:"center",gap:10,padding:"14px 18px",
              borderBottom:"1px solid #E5E7EB",flexShrink:0}}>
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#165680" strokeWidth="2">
                <polygon points="23 7 16 12 23 17 23 7"/><rect x="1" y="5" width="15" height="14" rx="2" ry="2"/>
              </svg>
              <div style={{flex:1,minWidth:0}}>
                <div style={{fontWeight:600,fontSize:14,color:"#111827",whiteSpace:"nowrap",overflow:"hidden",textOverflow:"ellipsis"}}>
                  {clipEvent.rule_name || clipEvent.rule_id || "Event Clip"}
                </div>
                <div style={{fontSize:11,color:"#6B7280",marginTop:2}}>
                  {clipEvent.camera_id} &nbsp;·&nbsp;
                  {clipEvent.timestamp
                    ? new Date(clipEvent.timestamp * 1000).toLocaleString()
                    : (clipEvent.received_at ? new Date(clipEvent.received_at).toLocaleString() : "")}
                </div>
              </div>
              <button onClick={()=>setClipEvent(null)}
                style={{background:"none",border:"none",cursor:"pointer",padding:4,color:"#6B7280",fontSize:20,lineHeight:1}}>
                ×
              </button>
            </div>

            {/* video */}
            <div style={{flex:1,background:"#000",display:"flex",alignItems:"center",justifyContent:"center"}}>
              {(() => {
                const src = getClipSrc(clipEvent);
                if (!src || clipError) return (
                  <div style={{color:"#9CA3AF",textAlign:"center",padding:24}}>
                    <div style={{fontSize:32,marginBottom:8}}>🎬</div>
                    <div style={{fontSize:13}}>{clipError ? "Clip not found on server" : "No clip available for this event"}</div>
                  </div>
                );
                return (
                  <video
                    key={src}
                    controls
                    autoPlay
                    style={{width:"100%",maxHeight:"100%",outline:"none"}}
                    onError={() => setClipError(true)}
                  >
                    <source src={src} type="video/mp4" />
                  </video>
                );
              })()}
            </div>

            {/* meta */}
            <div style={{padding:"12px 18px",borderTop:"1px solid #E5E7EB",fontSize:12,color:"#6B7280",flexShrink:0}}>
              <code style={{fontSize:11,wordBreak:"break-all"}}>{clipEvent.event_id}</code>
            </div>
          </div>
        </>
      )}
    </AppShell>
  );
}
