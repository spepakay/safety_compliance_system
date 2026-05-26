"use client";
import { useState, useEffect, useCallback } from "react";
import AppShell from "@/components/AppShell";
import API from "@/lib/api";

// ── UI primitives — all defined outside page to prevent remounts ─────────────

function Section({ title, fromDb, open, onToggle, children }) {
  return (
    <div className="table-card" style={{ marginBottom: 16 }}>
      <div
        className="table-toolbar"
        style={{ cursor: "pointer", userSelect: "none", display: "flex", justifyContent: "space-between", alignItems: "center" }}
        onClick={onToggle}
      >
        <span className="table-toolbar-title" style={{ display: "flex", alignItems: "center", gap: 10 }}>
          {title}
          {fromDb && (
            <span style={{ fontSize: 11, color: "#22D6D7", background: "rgba(34,214,215,0.1)", padding: "2px 8px", borderRadius: 10, fontWeight: 500 }}>
              ↻ Auto from DB
            </span>
          )}
        </span>
        <span style={{ color: "#9CA3AF", fontSize: 12, paddingRight: 4 }}>{open ? "▲" : "▼"}</span>
      </div>
      {open && <div style={{ padding: "16px 20px" }}>{children}</div>}
    </div>
  );
}

function Field({ label, help, half, children }) {
  return (
    <div className="form-group" style={half ? { gridColumn: "span 1" } : {}}>
      <label className="form-label">{label}</label>
      {help && <div style={{ fontSize: 11, color: "#9CA3AF", marginBottom: 4 }}>{help}</div>}
      {children}
    </div>
  );
}

function Toggle({ checked, onChange, label }) {
  return (
    <label style={{ display: "inline-flex", alignItems: "center", gap: 8, cursor: "pointer", padding: "6px 0" }}>
      <input
        type="checkbox"
        checked={!!checked}
        onChange={e => onChange(e.target.checked)}
        style={{ width: 16, height: 16, cursor: "pointer", accentColor: "#0a3450" }}
      />
      <span style={{ fontSize: 13, color: "#374151" }}>{label || (checked ? "Enabled" : "Disabled")}</span>
    </label>
  );
}

function Num({ value, onChange, min, max, step }) {
  return (
    <input type="number" className="form-input" value={value ?? ""} min={min} max={max} step={step}
      onChange={e => onChange(Number(e.target.value))} />
  );
}

function Txt({ value, onChange, placeholder }) {
  return (
    <input type="text" className="form-input" value={value ?? ""} placeholder={placeholder || ""}
      onChange={e => onChange(e.target.value)} />
  );
}

function Tags({ value, onChange }) {
  const toStr = (v) => Array.isArray(v) ? v.join(", ") : (v ?? "");
  const [text, setText] = useState(() => toStr(value));
  const [focused, setFocused] = useState(false);

  // Sync from parent whenever value changes externally (e.g. switching assignments)
  const serialized = toStr(value);
  useEffect(() => {
    if (!focused) setText(serialized);
  }, [serialized, focused]);

  return (
    <input
      type="text"
      className="form-input"
      value={text}
      placeholder="item1, item2, item3"
      onChange={e => setText(e.target.value)}
      onFocus={() => setFocused(true)}
      onBlur={() => {
        setFocused(false);
        onChange(text.split(",").map(v => v.trim()).filter(Boolean));
      }}
    />
  );
}

function InfoRow({ label, value }) {
  return (
    <div style={{ display: "flex", padding: "8px 0", borderBottom: "1px solid #F3F4F6", gap: 12, alignItems: "center" }}>
      <span style={{ width: 180, fontSize: 13, color: "#6B7280", flexShrink: 0 }}>{label}</span>
      <span style={{ fontSize: 13, fontWeight: 500 }}>{value || "—"}</span>
    </div>
  );
}

// ── Condition type labels ─────────────────────────────────────────────────────

const COND_LABELS = {
  ppe_missing: "PPE Missing",
  proximity:   "Proximity (Vehicle)",
  smoke_fire:  "Smoke / Fire",
  intrusion:   "Intrusion",
};

// ── Zone definition card (read-only, matches YAML zones[] structure) ──────────

function ZoneDefCard({ zone }) {
  const [open, setOpen] = useState(false);
  const polygon = zone.polygon || [];
  const ppeRequired = zone.ppe_required || [];
  const vehiclesAllowed = zone.vehicles_allowed || [];
  return (
    <div style={{ border: "1px solid #E5E7EB", borderRadius: 8, overflow: "hidden" }}>
      <div
        style={{ display: "flex", alignItems: "center", padding: "10px 14px", cursor: "pointer", gap: 10, background: "#FFF" }}
        onClick={() => setOpen(o => !o)}
      >
        <div style={{ flex: 1 }}>
          <div style={{ fontWeight: 600, fontSize: 13 }}>{zone.name}</div>
          <div style={{ fontSize: 12, color: "#6B7280", marginTop: 2 }}>
            <code style={{ fontSize: 11 }}>{zone.slug}</code>
            {polygon.length > 0 && <span style={{ marginLeft: 8 }}>{polygon.length} polygon points</span>}
            {ppeRequired.length > 0 && <span style={{ marginLeft: 8 }}>· PPE: {ppeRequired.join(", ")}</span>}
            {vehiclesAllowed.length > 0 && <span style={{ marginLeft: 8 }}>· Vehicles: {vehiclesAllowed.join(", ")}</span>}
          </div>
        </div>
        <span style={{ fontSize: 11, background: "#F0FDF4", color: "#065F46", padding: "2px 8px", borderRadius: 8, fontWeight: 500 }}>
          {zone.type}
        </span>
        <span style={{ color: "#9CA3AF", fontSize: 11 }}>{open ? "▲" : "▼"}</span>
      </div>

      {open && (
        <div style={{ borderTop: "1px solid #F3F4F6", padding: "12px 16px", background: "#FAFAFA", display: "flex", flexDirection: "column", gap: 12 }}>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "8px 24px" }}>
            <div>
              <div style={{ fontSize: 11, color: "#9CA3AF", fontWeight: 600, letterSpacing: "0.05em", marginBottom: 6 }}>PPE REQUIRED</div>
              <div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
                {ppeRequired.length > 0
                  ? ppeRequired.map(p => (
                      <span key={p} style={{ fontSize: 11, background: "#E0E7FF", color: "#3730A3", padding: "2px 8px", borderRadius: 10 }}>{p}</span>
                    ))
                  : <span style={{ fontSize: 12, color: "#9CA3AF" }}>—</span>
                }
              </div>
            </div>
            <div>
              <div style={{ fontSize: 11, color: "#9CA3AF", fontWeight: 600, letterSpacing: "0.05em", marginBottom: 6 }}>VEHICLES ALLOWED</div>
              <div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
                {vehiclesAllowed.length > 0
                  ? vehiclesAllowed.map(v => (
                      <span key={v} style={{ fontSize: 11, background: "#FEF3C7", color: "#92400E", padding: "2px 8px", borderRadius: 10 }}>{v}</span>
                    ))
                  : <span style={{ fontSize: 12, color: "#9CA3AF" }}>—</span>
                }
              </div>
            </div>
          </div>

          {polygon.length > 0 && (
            <div>
              <div style={{ fontSize: 11, color: "#9CA3AF", fontWeight: 600, letterSpacing: "0.05em", marginBottom: 6 }}>POLYGON POINTS (normalised 0–1)</div>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                {polygon.map((pt, i) => (
                  <code key={i} style={{ fontSize: 11, background: "#F1F5F9", padding: "3px 8px", borderRadius: 6, color: "#374151" }}>
                    [{pt[0]}, {pt[1]}]
                  </code>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// ── Rule definition card (read-only, matches YAML rules[] structure) ──────────

function RuleDefCard({ rule, zoneDefs }) {
  const [open, setOpen] = useState(false);
  const appliedZones = (zoneDefs || []).filter(z => (rule.zone_ids || []).includes(z.id));

  return (
    <div style={{ border: "1px solid #E5E7EB", borderRadius: 8, overflow: "hidden" }}>
      <div
        style={{ display: "flex", alignItems: "center", padding: "10px 14px", cursor: "pointer", gap: 10, background: "#FFF" }}
        onClick={() => setOpen(o => !o)}
      >
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontWeight: 600, fontSize: 13 }}>{rule.name}</div>
          <div style={{ fontSize: 12, color: "#6B7280", marginTop: 2 }}>
            {rule.conditions && rule.conditions.length > 0
              ? rule.conditions.map((c, i) => (
                  <span key={i}>
                    {i > 0 && <span style={{ margin: "0 5px", color: "#D1D5DB" }}>·</span>}
                    {COND_LABELS[c.type] || c.type}
                  </span>
                ))
              : <span style={{ color: "#9CA3AF" }}>No conditions</span>
            }
          </div>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 6, flexShrink: 0 }}>
          <span className={`badge badge-${rule.severity.toLowerCase()}`}>{rule.severity}</span>
          <span className={`badge ${rule.is_active ? "badge-active" : "badge-inactive"}`}>
            {rule.is_active ? "Enabled" : "Disabled"}
          </span>
          <span style={{ color: "#9CA3AF", fontSize: 11 }}>{open ? "▲" : "▼"}</span>
        </div>
      </div>

      {open && (
        <div style={{ borderTop: "1px solid #F3F4F6", padding: "12px 16px", background: "#FAFAFA", display: "flex", flexDirection: "column", gap: 12 }}>
          {/* Meta row */}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: "8px 24px" }}>
            <div>
              <div style={{ fontSize: 11, color: "#9CA3AF", fontWeight: 600, letterSpacing: "0.05em", marginBottom: 4 }}>RULE ID</div>
              <code style={{ fontSize: 12 }}>{rule.name.toLowerCase().replace(/\s+/g, "_").replace(/-/g, "_")}</code>
            </div>
            <div>
              <div style={{ fontSize: 11, color: "#9CA3AF", fontWeight: 600, letterSpacing: "0.05em", marginBottom: 4 }}>COOLDOWN</div>
              <div style={{ fontSize: 13 }}>{rule.cooldown_seconds ?? 300}s</div>
            </div>
            <div>
              <div style={{ fontSize: 11, color: "#9CA3AF", fontWeight: 600, letterSpacing: "0.05em", marginBottom: 4 }}>CAMERA</div>
              <div style={{ fontSize: 13 }}>{rule.camera_name || "—"}</div>
            </div>
          </div>

          {/* Applicable zones */}
          {appliedZones.length > 0 && (
            <div>
              <div style={{ fontSize: 11, color: "#9CA3AF", fontWeight: 600, letterSpacing: "0.05em", marginBottom: 6 }}>APPLICABLE ZONES</div>
              <div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
                {appliedZones.map(z => (
                  <span key={z.id} className="badge badge-medium" style={{ fontSize: 11 }}>{z.name}</span>
                ))}
              </div>
            </div>
          )}

          {/* Conditions */}
          {rule.conditions && rule.conditions.length > 0 && (
            <div>
              <div style={{ fontSize: 11, color: "#9CA3AF", fontWeight: 600, letterSpacing: "0.05em", marginBottom: 8 }}>CONDITIONS</div>
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                {rule.conditions.map((cond, i) => (
                  <div key={i} style={{ background: "#F1F5F9", borderRadius: 8, padding: "10px 14px" }}>
                    <div style={{ fontWeight: 600, fontSize: 12, color: "#374151", marginBottom: 6 }}>
                      {COND_LABELS[cond.type] || cond.type}
                    </div>
                    {cond.type === "ppe_missing" && (
                      <div>
                        <div style={{ fontSize: 11, color: "#6B7280", marginBottom: 4 }}>Required items:</div>
                        <div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
                          {(cond.parameters?.items || []).length > 0
                            ? (cond.parameters.items).map(item => (
                                <span key={item} style={{ fontSize: 11, background: "#E0E7FF", color: "#3730A3", padding: "2px 8px", borderRadius: 10 }}>{item}</span>
                              ))
                            : <span style={{ fontSize: 12, color: "#9CA3AF" }}>any</span>
                          }
                        </div>
                      </div>
                    )}
                    {cond.type === "proximity" && (
                      <div>
                        <div style={{ fontSize: 11, color: "#6B7280", marginBottom: 4 }}>Vehicle classes:</div>
                        <div style={{ display: "flex", gap: 4, flexWrap: "wrap", marginBottom: 6 }}>
                          {(cond.parameters?.vehicle_classes || []).map(v => (
                            <span key={v} style={{ fontSize: 11, background: "#FEF3C7", color: "#92400E", padding: "2px 8px", borderRadius: 10 }}>{v}</span>
                          ))}
                        </div>
                        <div style={{ fontSize: 12, color: "#6B7280" }}>
                          Min distance: <strong>{cond.parameters?.distance_meters ?? "?"}m</strong>
                        </div>
                      </div>
                    )}
                    {cond.type === "smoke_fire" && (
                      <div>
                        <div style={{ display: "flex", gap: 4, flexWrap: "wrap", marginBottom: 6 }}>
                          {(cond.parameters?.hazard_types || []).map(h => (
                            <span key={h} style={{ fontSize: 11, background: "#FEE2E2", color: "#DC2626", padding: "2px 8px", borderRadius: 10 }}>{h}</span>
                          ))}
                        </div>
                        <div style={{ fontSize: 12, color: "#6B7280" }}>
                          Min severity: <strong>{cond.parameters?.min_severity ?? "medium"}</strong>
                        </div>
                      </div>
                    )}
                    {cond.type === "intrusion" && (
                      <div style={{ fontSize: 12, color: "#6B7280" }}>Intrusion detected in zone</div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// ── Main page ─────────────────────────────────────────────────────────────────

export default function PipelineConfigPage() {
  const [assignments,   setAssignments]   = useState([]);
  const [selectedId,    setSelectedId]    = useState(null);
  const [config,        setConfig]        = useState(null);
  const [settings,      setSettings]      = useState({});
  const [loading,       setLoading]       = useState(false);
  const [saving,        setSaving]        = useState(false);
  const [saved,         setSaved]         = useState(false);
  const [openSections,  setOpenSections]  = useState({
    pipeline: true, cameras: true, rules: true,
    general: true, detection: false, alarms: false,
    clips: false, kafka: false, debug: false, tracker: false, logging: false,
  });

  // Load assignment list
  const loadList = useCallback(async () => {
    const r = await API.get("/api/pipeline-configs");
    setAssignments(r.data);
  }, []);

  useEffect(() => { loadList(); }, [loadList]);

  // Auto-select first assignment
  useEffect(() => {
    if (assignments.length > 0 && !selectedId) setSelectedId(assignments[0].assignment_id);
  }, [assignments, selectedId]);

  // Load full config when selection changes
  const loadConfig = useCallback(async (id) => {
    if (!id) return;
    setLoading(true);
    try {
      const r = await API.get(`/api/pipeline-configs/${id}`);
      setConfig(r.data);
      setSettings(r.data.settings || {});
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { loadConfig(selectedId); }, [selectedId, loadConfig]);

  const set = (key, val) => setSettings(s => ({ ...s, [key]: val }));
  const toggle = (key) => setOpenSections(s => ({ ...s, [key]: !s[key] }));

  async function handleSave() {
    setSaving(true);
    try {
      await API.put(`/api/pipeline-configs/${selectedId}/settings`, { settings });
      setSaved(true);
      setTimeout(() => setSaved(false), 2500);
    } finally {
      setSaving(false);
    }
  }

  async function handleExport() {
    const r = await API.get(`/api/pipeline-configs/${selectedId}/yaml`);
    const blob = new Blob([r.data], { type: "text/yaml" });
    const url  = URL.createObjectURL(blob);
    const a    = document.createElement("a");
    const auto = config?.auto;
    a.download = auto
      ? `config_${auto.zone_name.replace(/\s+/g, "_")}_${auto.pipeline_type.replace(/\s+/g, "_")}.yaml`
      : "pipeline_config.yaml";
    a.href = url; a.click();
    URL.revokeObjectURL(url);
  }

  const auto = config?.auto;
  const s    = settings;

  return (
    <AppShell title="Pipeline Config" breadcrumb={[{ label: "Home" }, { label: "Pipeline Config", current: true }]}>

      {/* ── Header ── */}
      <div className="page-header" style={{ flexWrap: "wrap", gap: 12 }}>
        <h1 className="page-title">Pipeline Configuration</h1>
        <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
          <select className="form-select" style={{ width: 300 }} value={selectedId || ""}
            onChange={e => setSelectedId(Number(e.target.value))}>
            <option value="">— Select Assignment —</option>
            {assignments.map(a => (
              <option key={a.assignment_id} value={a.assignment_id}>
                {a.pipeline_type} · {a.zone_name} · {a.server_name}
              </option>
            ))}
          </select>
          <button className="btn btn-ghost btn-sm" onClick={() => loadConfig(selectedId)}>⟳ Refresh</button>
          {config && <>
            <button className="btn btn-ghost btn-sm" onClick={handleExport}>⬇ Export YAML</button>
            <button className="btn btn-primary" onClick={handleSave} disabled={saving}>
              {saving ? "Saving…" : saved ? "✓ Saved" : "Save Settings"}
            </button>
          </>}
        </div>
      </div>

      {/* ── Empty state ── */}
      {!selectedId && !loading && (
        <div className="empty-state">
          <div className="empty-state-icon">⚙️</div>
          <p>Select a pipeline assignment to view and edit its configuration.<br />
            Assignments are created in the Zone &amp; Pipeline Editor.</p>
        </div>
      )}

      {loading && <div className="loading-center"><div className="spinner" /></div>}

      {config && !loading && (
        <>
          {/* ── Pipeline & Device (auto) ── */}
          <Section title="Pipeline & Device" fromDb open={openSections.pipeline} onToggle={() => toggle("pipeline")}>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0 40px" }}>
              <div>
                <InfoRow label="Pipeline Type"     value={auto.pipeline_type} />
                <InfoRow label="Description"       value={auto.pipeline_type_description || "—"} />
                <InfoRow label="Site"              value={auto.site_name} />
                <InfoRow label="Zone"              value={auto.zone_name} />
              </div>
              <div>
                <InfoRow label="Server Name"       value={auto.server_name} />
                <InfoRow label="IP Address"        value={auto.server_host} />
                <InfoRow label="Port"              value={String(auto.server_port)} />
                <InfoRow label="Username"          value={auto.server_username} />
                <InfoRow label="Backend URL"       value={`http://${auto.server_host}:${auto.server_port}`} />
              </div>
            </div>
          </Section>

          {/* ── Cameras (auto) ── */}
          <Section title={`Cameras (${auto.cameras.length})`} fromDb open={openSections.cameras} onToggle={() => toggle("cameras")}>
            {auto.cameras.length === 0 ? (
              <p style={{ color: "#9CA3AF", fontSize: 13 }}>No cameras assigned to this zone yet.</p>
            ) : (
              <div style={{ overflowX: "auto" }}>
                <table>
                  <thead>
                    <tr><th>Camera ID</th><th>Name</th><th>Zonal</th><th>Drawn Zones</th><th>Stream Type</th><th>URL / Path</th><th>Active</th></tr>
                  </thead>
                  <tbody>
                    {auto.cameras.map(c => (
                      <tr key={c.camera_id}>
                        <td><code style={{ fontSize: 12 }}>{c.camera_id}</code></td>
                        <td style={{ fontWeight: 500 }}>{c.name}</td>
                        <td>
                          <div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
                            {(c.zonals || []).length > 0
                              ? (c.zonals || []).map(z => (
                                  <span key={z} style={{ fontSize: 11, background: "#F3F4F6", color: "#374151", padding: "2px 8px", borderRadius: 8 }}>{z}</span>
                                ))
                              : <span style={{ color: "#9CA3AF", fontSize: 12 }}>—</span>
                            }
                          </div>
                        </td>
                        <td>
                          <div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
                            {(c.zones || []).length > 0
                              ? (c.zones || []).map(z => (
                                  <span key={z} className="badge badge-medium" style={{ fontSize: 11 }}>{z}</span>
                                ))
                              : <span style={{ color: "#9CA3AF", fontSize: 12 }}>—</span>
                            }
                          </div>
                        </td>
                        <td><span className="badge badge-medium" style={{ fontSize: 11 }}>{c.stream_type}</span></td>
                        <td style={{ fontSize: 12, color: "#6B7280", maxWidth: 260, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                          {c.stream_url || "—"}
                        </td>
                        <td>
                          <span className={`badge ${c.is_active ? "badge-active" : "badge-inactive"}`}>
                            {c.is_active ? "Active" : "Inactive"}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Section>

          {/* ── Rules & Zones (auto) ── */}
          <Section
            title={`Rules (${auto.rules.length}) · Drawn Zones (${(auto.camera_zone_defs || []).length})`}
            fromDb
            open={openSections.rules}
            onToggle={() => toggle("rules")}
          >
            {/* Drawn Zone Definitions (CameraZones with polygon coordinates) */}
            <div style={{ marginBottom: 24 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 12 }}>
                <span style={{ fontSize: 13, fontWeight: 600, color: "#374151" }}>Drawn Zone Definitions</span>
                <span style={{ fontSize: 11, background: "#F3F4F6", color: "#6B7280", padding: "2px 8px", borderRadius: 10 }}>
                  {(auto.camera_zone_defs || []).length}
                </span>
              </div>
              {(auto.camera_zone_defs || []).length === 0 ? (
                <p style={{ color: "#9CA3AF", fontSize: 13 }}>
                  No drawn zones for this pipeline yet. Draw zones in the{" "}
                  <a href="/zones" style={{ color: "#0a3450", fontWeight: 600 }}>Zone &amp; Pipeline Editor</a>.
                </p>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  {(auto.camera_zone_defs || []).map(z => (
                    <ZoneDefCard key={z.czone_id} zone={z} />
                  ))}
                </div>
              )}
            </div>

            {/* Rule Definitions */}
            <div style={{ borderTop: "1px solid #F3F4F6", paddingTop: 20 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 12 }}>
                <span style={{ fontSize: 13, fontWeight: 600, color: "#374151" }}>Rule Definitions</span>
                <span style={{ fontSize: 11, background: "#F3F4F6", color: "#6B7280", padding: "2px 8px", borderRadius: 10 }}>
                  {auto.rules.length}
                </span>
              </div>
              {auto.rules.length === 0 ? (
                <p style={{ color: "#9CA3AF", fontSize: 13 }}>
                  No rules for this pipeline type. Add them in the{" "}
                  <a href="/rules" style={{ color: "#0a3450", fontWeight: 600 }}>Rules</a> tab.
                </p>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  {auto.rules.map(r => (
                    <RuleDefCard key={r.id} rule={r} zoneDefs={auto.zone_defs || []} />
                  ))}
                </div>
              )}
            </div>
          </Section>

          {/* ── General Settings ── */}
          <Section title="General Settings" open={openSections.general} onToggle={() => toggle("general")}>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0 24px" }}>
              <Field label="Max Cameras"><Num value={s.max_cameras} onChange={v => set("max_cameras", v)} min={1} /></Field>
              <Field label="Target FPS"><Num value={s.target_fps} onChange={v => set("target_fps", v)} min={1} max={60} /></Field>
              <Field label="Frame Buffer (seconds)"><Num value={s.frame_buffer_seconds} onChange={v => set("frame_buffer_seconds", v)} min={1} /></Field>
              <Field label="Pixels per Meter"><Num value={s.pixels_per_meter} onChange={v => set("pixels_per_meter", v)} min={1} /></Field>
              <Field label="Queue DB Path"><Txt value={s.queue_db_path} onChange={v => set("queue_db_path", v)} placeholder="/tmp/event_queue.db" /></Field>
              <Field label="Max Queue Size"><Num value={s.max_queue_size} onChange={v => set("max_queue_size", v)} min={100} /></Field>
            </div>
          </Section>

          {/* ── Detection Settings ── */}
          <Section title="Detection Settings" open={openSections.detection} onToggle={() => toggle("detection")}>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0 24px" }}>
              <Field label="Device">
                <select className="form-select" value={s.det_device ?? "cpu"} onChange={e => set("det_device", e.target.value)}>
                  <option value="cpu">CPU</option>
                  <option value="cuda">CUDA (GPU)</option>
                </select>
              </Field>
              <Field label="Confidence Threshold"><Num value={s.confidence_threshold} onChange={v => set("confidence_threshold", v)} min={0} max={1} step={0.05} /></Field>
              <Field label="Temporal Window (frames)"><Num value={s.temporal_window} onChange={v => set("temporal_window", v)} min={1} /></Field>
              <div />
              <Field label="Object Model Path"><Txt value={s.object_model} onChange={v => set("object_model", v)} placeholder="models/yolov8n.pt" /></Field>
              <Field label="PPE Model Path"><Txt value={s.ppe_model} onChange={v => set("ppe_model", v)} placeholder="models/ppe_detector.pt" /></Field>
              <Field label="Smoke / Fire Model"><Txt value={s.smoke_fire_model} onChange={v => set("smoke_fire_model", v)} placeholder="models/smoke_fire.pt" /></Field>
              <Field label="Key Point Model"><Txt value={s.key_point_model} onChange={v => set("key_point_model", v)} placeholder="models/key_point_detection.pt" /></Field>
              <Field label="Vehicle Model"><Txt value={s.vehicle_model} onChange={v => set("vehicle_model", v)} placeholder="models/vehicle.pt" /></Field>
              <Field label="Action Recognition Model"><Txt value={s.action_model} onChange={v => set("action_model", v)} placeholder="models/action_recognition.h5" /></Field>
            </div>

            <div style={{ marginTop: 20 }}>
              <div style={{ fontSize: 13, fontWeight: 600, color: "#374151", marginBottom: 12 }}>Feature Toggles</div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr 1fr", gap: 8 }}>
                <Toggle checked={s.enable_ppe}                label="PPE Detection"       onChange={v => set("enable_ppe", v)} />
                <Toggle checked={s.enable_vehicle}            label="Vehicle Detection"   onChange={v => set("enable_vehicle", v)} />
                <Toggle checked={s.enable_smoke_fire}         label="Smoke / Fire"        onChange={v => set("enable_smoke_fire", v)} />
                <Toggle checked={s.enable_action_recognition} label="Action Recognition"  onChange={v => set("enable_action_recognition", v)} />
              </div>
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0 24px", marginTop: 16 }}>
              <Field label="Vehicle Classes" help="Comma-separated list">
                <Tags value={s.vehicle_classes} onChange={v => set("vehicle_classes", v)} />
              </Field>
              <Field label="Default PPE Required" help="Comma-separated list">
                <Tags value={s.default_ppe_required} onChange={v => set("default_ppe_required", v)} />
              </Field>
            </div>
          </Section>

          {/* ── Alarms ── */}
          <Section title="Alarms" open={openSections.alarms} onToggle={() => toggle("alarms")}>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: "0 24px" }}>
              <Field label="Enabled"><Toggle checked={s.alarms_enabled} onChange={v => set("alarms_enabled", v)} /></Field>
              <Field label="Periodic Interval (s)"><Num value={s.alarm_interval_seconds} onChange={v => set("alarm_interval_seconds", v)} min={0} step={0.5} /></Field>
              <div />
              <Field label="Pre-event Seconds"><Num value={s.alarm_pre_seconds} onChange={v => set("alarm_pre_seconds", v)} min={0} step={0.1} /></Field>
              <Field label="Post-event Seconds"><Num value={s.alarm_post_seconds} onChange={v => set("alarm_post_seconds", v)} min={0} step={0.1} /></Field>
            </div>
          </Section>

          {/* ── Video Clips ── */}
          <Section title="Video Clips" open={openSections.clips} onToggle={() => toggle("clips")}>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0 24px" }}>
              <Field label="Enabled"><Toggle checked={s.enable_video_clips} onChange={v => set("enable_video_clips", v)} /></Field>
              <Field label="Output Directory"><Txt value={s.clip_output_dir} onChange={v => set("clip_output_dir", v)} placeholder="/tmp/event_clips" /></Field>
              <Field label="Pre-event Seconds"><Num value={s.clip_pre_seconds} onChange={v => set("clip_pre_seconds", v)} min={0} /></Field>
              <Field label="Post-event Seconds"><Num value={s.clip_post_seconds} onChange={v => set("clip_post_seconds", v)} min={0} /></Field>
            </div>
          </Section>

          {/* ── Kafka ── */}
          <Section title="Kafka" open={openSections.kafka} onToggle={() => toggle("kafka")}>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0 24px" }}>
              <Field label="Enabled"><Toggle checked={s.kafka_enabled} onChange={v => set("kafka_enabled", v)} /></Field>
              <Field label="Bootstrap Servers"><Txt value={s.kafka_bootstrap_servers} onChange={v => set("kafka_bootstrap_servers", v)} placeholder="localhost:9092" /></Field>
              <Field label="Topic"><Txt value={s.kafka_topic} onChange={v => set("kafka_topic", v)} placeholder="safety-events" /></Field>
              <Field label="Acks">
                <select className="form-select" value={s.kafka_acks ?? "all"} onChange={e => set("kafka_acks", e.target.value)}>
                  <option value="all">all</option>
                  <option value="1">1</option>
                  <option value="0">0</option>
                </select>
              </Field>
              <Field label="Retries"><Num value={s.kafka_retries} onChange={v => set("kafka_retries", v)} min={0} /></Field>
            </div>
          </Section>

          {/* ── Debug Visualization ── */}
          <Section title="Debug Visualization" open={openSections.debug} onToggle={() => toggle("debug")}>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0 24px" }}>
              <Field label="Enabled"><Toggle checked={s.debug_enabled} onChange={v => set("debug_enabled", v)} /></Field>
              <Field label="Output Directory"><Txt value={s.debug_output_dir} onChange={v => set("debug_output_dir", v)} placeholder="output/videos/debug" /></Field>
              <Field label="Draw Detections"><Toggle checked={s.draw_detections} onChange={v => set("draw_detections", v)} /></Field>
              <Field label="Draw Tracks"><Toggle checked={s.draw_tracks} onChange={v => set("draw_tracks", v)} /></Field>
              <Field label="Draw Violations"><Toggle checked={s.draw_violations} onChange={v => set("draw_violations", v)} /></Field>
            </div>
          </Section>

          {/* ── Tracker ── */}
          <Section title="Tracker" open={openSections.tracker} onToggle={() => toggle("tracker")}>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0 24px" }}>
              <Field label="Max Age (frames)"><Num value={s.tracker_max_age} onChange={v => set("tracker_max_age", v)} min={1} /></Field>
              <Field label="Min Hits"><Num value={s.tracker_min_hits} onChange={v => set("tracker_min_hits", v)} min={1} /></Field>
            </div>
          </Section>

          {/* ── Logging ── */}
          <Section title="Logging" open={openSections.logging} onToggle={() => toggle("logging")}>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0 24px" }}>
              <Field label="Log Level">
                <select className="form-select" value={s.log_level ?? "INFO"} onChange={e => set("log_level", e.target.value)}>
                  {["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"].map(l => (
                    <option key={l} value={l}>{l}</option>
                  ))}
                </select>
              </Field>
              <Field label="Log File"><Txt value={s.log_file} onChange={v => set("log_file", v)} placeholder="logs/edge_node.log" /></Field>
              <Field label="Max File Size (MB)"><Num value={s.log_max_size_mb} onChange={v => set("log_max_size_mb", v)} min={1} /></Field>
              <Field label="Backup Count"><Num value={s.log_backup_count} onChange={v => set("log_backup_count", v)} min={0} /></Field>
            </div>
          </Section>
        </>
      )}
    </AppShell>
  );
}
