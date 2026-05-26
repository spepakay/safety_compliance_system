"use client";
import { useState, useEffect, useCallback } from "react";
import AppShell from "@/components/AppShell";
import API from "@/lib/api";

// ── Constants ─────────────────────────────────────────────────────────────────

const CONDITION_TYPES = [
  { value: "ppe_missing", label: "PPE Missing" },
  { value: "proximity", label: "Proximity (Vehicle)" },
  { value: "smoke_fire", label: "Smoke / Fire" },
  { value: "intrusion", label: "Intrusion" },
  { value: "action_detected", label: "Action Alert" },
];

const PPE_OPTIONS = ["Hardhat", "Safety Vest", "Gloves", "Safety Glasses", "Boots", "Hi-Vis Jacket"];
const VEHICLE_OPTIONS = ["forklift", "truck", "loader", "pallet_jack"];
const HAZARD_OPTIONS = ["fire", "smoke"];
const ZONE_TYPE_OPTIONS = ["loading", "restricted", "hazardous", "general"];
const ACTION_OPTIONS = [
  "falling", "running"
];

const SEV_COLOR = {
  Critical: "#EF4444", High: "#F59E0B", Medium: "#3B82F6", Pending: "#8B5CF6",
};

// ── Helpers ───────────────────────────────────────────────────────────────────

function parseDef(rule) {
  if (!rule?.definition_json) return { conditions: [], cooldown_seconds: 300, zone_ids: [] };
  try { return JSON.parse(rule.definition_json); } catch { return { conditions: [], cooldown_seconds: 300, zone_ids: [] }; }
}

function parseJson(str) {
  if (!str) return [];
  try { return JSON.parse(str); } catch { return []; }
}

function ruleZoneIds(rule) {
  const def = parseDef(rule);
  return (def.zone_ids || []).map(Number);
}

function condLabel(type) {
  return CONDITION_TYPES.find(t => t.value === type)?.label || type;
}

function CondSummary({ cond }) {
  if (cond.type === "ppe_missing") {
    const items = cond.parameters?.items || [];
    return <>{items.length ? items.join(", ") : "any PPE"} missing</>;
  }
  if (cond.type === "proximity") {
    const vc = cond.parameters?.vehicle_classes || [];
    return <>{vc.length ? vc.join(", ") : "any vehicle"} within {cond.parameters?.distance_meters ?? "?"}m</>;
  }
  if (cond.type === "smoke_fire") {
    const ht = cond.parameters?.hazard_types || [];
    return <>{ht.length ? ht.join("/") : "smoke/fire"} ≥ {cond.parameters?.min_severity ?? "medium"}</>;
  }
  if (cond.type === "intrusion") return <>intrusion detected</>;
  if (cond.type === "action_detected") {
    const acts = cond.parameters?.actions || [];
    return <>{acts.length ? acts.join(", ") : "any action"} detected</>;
  }
  return <>{cond.type}</>;
}

// ── Shared tab style ──────────────────────────────────────────────────────────

const tabBtn = active => ({
  padding: "8px 20px", fontWeight: 600, fontSize: 13, border: "none",
  background: "none", cursor: "pointer",
  borderBottom: active ? "2px solid #165680" : "2px solid transparent",
  color: active ? "#165680" : "#6B7280", marginBottom: -2,
});

// ═══════════════════════════════════════════════════════════════════════════════
// TAB 1 — ZONE CONFIGURATIONS  (mirrors rules.zones in the YAML)
// Shows each zone with its ppe_required, vehicles_allowed and zone_type.
// ═══════════════════════════════════════════════════════════════════════════════

function Chip({ label, color }) {
  return (
    <span style={{
      fontSize: 11, padding: "2px 9px", borderRadius: 12, fontWeight: 500,
      background: color === "blue" ? "#EFF6FF" : color === "amber" ? "#FFFBEB" : "#F3F4F6",
      color: color === "blue" ? "#1D4ED8" : color === "amber" ? "#92400E" : "#374151",
      border: `1px solid ${color === "blue" ? "#BFDBFE" : color === "amber" ? "#FDE68A" : "#E5E7EB"}`,
    }}>
      {label}
    </span>
  );
}

function ZoneConfigCard({ zone, onEdit }) {
  const ppe = parseJson(zone.ppe_required);
  const vehicles = parseJson(zone.vehicles_allowed);
  const typeLabel = zone.zone_type
    ? zone.zone_type.charAt(0).toUpperCase() + zone.zone_type.slice(1)
    : "—";

  return (
    <div style={{ border: "1px solid #E5E7EB", borderRadius: 10, background: "#FFF", padding: "14px 18px" }}>
      <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 12 }}>
        <div style={{ flex: 1 }}>
          {/* Zone name + type badge */}
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 10 }}>
            <span style={{ fontWeight: 700, fontSize: 15 }}>📍 {zone.name}</span>
            {zone.site_name && <span style={{ fontSize: 12, color: "#6B7280" }}>· {zone.site_name}</span>}
            <span style={{
              fontSize: 11, padding: "2px 9px", borderRadius: 12, fontWeight: 600,
              background: "#F0FDF4", color: "#166534", border: "1px solid #BBF7D0",
            }}>
              {typeLabel}
            </span>
          </div>

          {/* PPE Required */}
          <div style={{ display: "flex", alignItems: "flex-start", gap: 10, marginBottom: 8 }}>
            <span style={{ fontSize: 12, color: "#6B7280", fontWeight: 600, minWidth: 110, paddingTop: 2 }}>
              PPE Required
            </span>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 5 }}>
              {ppe.length > 0
                ? ppe.map(p => <Chip key={p} label={p} color="blue" />)
                : <span style={{ fontSize: 12, color: "#9CA3AF" }}>None specified</span>
              }
            </div>
          </div>

          {/* Vehicles Allowed */}
          <div style={{ display: "flex", alignItems: "flex-start", gap: 10 }}>
            <span style={{ fontSize: 12, color: "#6B7280", fontWeight: 600, minWidth: 110, paddingTop: 2 }}>
              Vehicles Allowed
            </span>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 5 }}>
              {vehicles.length > 0
                ? vehicles.map(v => <Chip key={v} label={v} color="amber" />)
                : <span style={{ fontSize: 12, color: "#9CA3AF" }}>None specified</span>
              }
            </div>
          </div>
        </div>

        <button className="btn btn-ghost btn-sm" onClick={() => onEdit(zone)} style={{ flexShrink: 0 }}>
          ✏️ Edit
        </button>
      </div>
    </div>
  );
}

function ZoneConfigModal({ zone, onSave, onClose }) {
  const [form, setForm] = useState({
    zone_type: zone.zone_type || "",
    ppe_required: parseJson(zone.ppe_required),
    vehicles_allowed: parseJson(zone.vehicles_allowed),
  });
  const [saving, setSaving] = useState(false);

  const togglePPE = item =>
    setForm(f => ({ ...f, ppe_required: f.ppe_required.includes(item) ? f.ppe_required.filter(x => x !== item) : [...f.ppe_required, item] }));

  const toggleVehicle = item =>
    setForm(f => ({ ...f, vehicles_allowed: f.vehicles_allowed.includes(item) ? f.vehicles_allowed.filter(x => x !== item) : [...f.vehicles_allowed, item] }));

  const handleSave = async () => {
    setSaving(true);
    try {
      await onSave(zone.id, {
        zone_type: form.zone_type || null,
        ppe_required: JSON.stringify(form.ppe_required),
        vehicles_allowed: JSON.stringify(form.vehicles_allowed),
      });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.5)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 1000, padding: 24 }}>
      <div className="table-card" style={{ padding: 24, width: "100%", maxWidth: 520 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 20 }}>
          <h2 style={{ fontSize: 18, fontWeight: 700 }}>Zone Configuration — {zone.name}</h2>
          <button className="btn-icon" onClick={onClose}>✕</button>
        </div>

        {/* Zone Type */}
        <div className="form-group">
          <label className="form-label">Zone Type</label>
          <select className="form-select" value={form.zone_type}
            onChange={e => setForm(f => ({ ...f, zone_type: e.target.value }))}>
            <option value="">— Select type —</option>
            {ZONE_TYPE_OPTIONS.map(t => <option key={t} value={t}>{t.charAt(0).toUpperCase() + t.slice(1)}</option>)}
          </select>
        </div>

        {/* PPE Required */}
        <div className="form-group">
          <label className="form-label">PPE Required</label>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 10, padding: "10px 12px", background: "#F8FAFC", borderRadius: 8, border: "1px solid #E5E7EB" }}>
            {PPE_OPTIONS.map(item => (
              <label key={item} style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 13, cursor: "pointer" }}>
                <input type="checkbox" checked={form.ppe_required.includes(item)} onChange={() => togglePPE(item)} />
                {item}
              </label>
            ))}
          </div>
        </div>

        {/* Vehicles Allowed */}
        <div className="form-group">
          <label className="form-label">Vehicles Allowed</label>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 10, padding: "10px 12px", background: "#F8FAFC", borderRadius: 8, border: "1px solid #E5E7EB" }}>
            {VEHICLE_OPTIONS.map(item => (
              <label key={item} style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 13, cursor: "pointer" }}>
                <input type="checkbox" checked={form.vehicles_allowed.includes(item)} onChange={() => toggleVehicle(item)} />
                {item}
              </label>
            ))}
          </div>
        </div>

        <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, marginTop: 8 }}>
          <button className="btn btn-ghost" onClick={onClose}>Cancel</button>
          <button className="btn btn-primary" onClick={handleSave} disabled={saving}>
            {saving ? "Saving…" : "Save"}
          </button>
        </div>
      </div>
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// TAB 2 — RULE DEFINITIONS  (mirrors rules.rules in the YAML)
// Flat list of every rule with conditions, severity, cooldown, enabled, zone_ids.
// ═══════════════════════════════════════════════════════════════════════════════

// ── Condition editors ─────────────────────────────────────────────────────────

function CondPPE({ params, onChange }) {
  const items = params?.items || [];
  return (
    <div>
      <div style={{ fontSize: 12, color: "#6B7280", marginBottom: 6 }}>Required PPE items</div>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
        {PPE_OPTIONS.map(item => (
          <label key={item} style={{ display: "inline-flex", alignItems: "center", gap: 5, fontSize: 13, cursor: "pointer" }}>
            <input type="checkbox" checked={items.includes(item)}
              onChange={e => onChange({ ...params, items: e.target.checked ? [...items, item] : items.filter(i => i !== item) })} />
            {item}
          </label>
        ))}
      </div>
    </div>
  );
}

function CondProximity({ params, onChange }) {
  const vc = params?.vehicle_classes || [];
  return (
    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
      <div>
        <div style={{ fontSize: 12, color: "#6B7280", marginBottom: 6 }}>Vehicle classes</div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
          {VEHICLE_OPTIONS.map(v => (
            <label key={v} style={{ display: "inline-flex", alignItems: "center", gap: 5, fontSize: 13, cursor: "pointer" }}>
              <input type="checkbox" checked={vc.includes(v)}
                onChange={e => onChange({ ...params, vehicle_classes: e.target.checked ? [...vc, v] : vc.filter(x => x !== v) })} />
              {v}
            </label>
          ))}
        </div>
      </div>
      <div>
        <div style={{ fontSize: 12, color: "#6B7280", marginBottom: 6 }}>Min distance (m)</div>
        <input type="number" className="form-input" value={params?.distance_meters ?? 3} min={1} step={1}
          onChange={e => onChange({ ...params, distance_meters: Number(e.target.value) })} />
      </div>
    </div>
  );
}

function CondSmokeFire({ params, onChange }) {
  const ht = params?.hazard_types || [];
  return (
    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
      <div>
        <div style={{ fontSize: 12, color: "#6B7280", marginBottom: 6 }}>Hazard types</div>
        <div style={{ display: "flex", gap: 12 }}>
          {HAZARD_OPTIONS.map(h => (
            <label key={h} style={{ display: "inline-flex", alignItems: "center", gap: 5, fontSize: 13, cursor: "pointer" }}>
              <input type="checkbox" checked={ht.includes(h)}
                onChange={e => onChange({ ...params, hazard_types: e.target.checked ? [...ht, h] : ht.filter(x => x !== h) })} />
              {h}
            </label>
          ))}
        </div>
      </div>
      <div>
        <div style={{ fontSize: 12, color: "#6B7280", marginBottom: 6 }}>Min severity</div>
        <select className="form-select" value={params?.min_severity ?? "medium"}
          onChange={e => onChange({ ...params, min_severity: e.target.value })}>
          <option value="low">Low (20-30%)</option>
          <option value="medium">Medium (40-60%)</option>
          <option value="high">High (70-100%)</option>
        </select>
      </div>  
    </div>
  );
}

function CondAction({ params, onChange }) {
  const acts = params?.actions || [];
  return (
    <div>
      <div style={{ fontSize: 12, color: "#6B7280", marginBottom: 6 }}>Actions to alert on</div>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
        {ACTION_OPTIONS.map(a => (
          <label key={a} style={{ display: "inline-flex", alignItems: "center", gap: 5, fontSize: 13, cursor: "pointer" }}>
            <input type="checkbox" checked={acts.includes(a)}
              onChange={e => onChange({ ...params, actions: e.target.checked ? [...acts, a] : acts.filter(x => x !== a) })} />
            {a.replace(/_/g, " ")}
          </label>
        ))}
      </div>
    </div>
  );
}

function CondParamFields({ cond, onChange }) {
  const p = cond.parameters || {};
  const setP = next => onChange({ ...cond, parameters: next });
  if (cond.type === "ppe_missing") return <CondPPE params={p} onChange={setP} />;
  if (cond.type === "proximity") return <CondProximity params={p} onChange={setP} />;
  if (cond.type === "smoke_fire") return <CondSmokeFire params={p} onChange={setP} />;
  if (cond.type === "action_detected") return <CondAction params={p} onChange={setP} />;
  return <p style={{ fontSize: 13, color: "#9CA3AF" }}>No additional parameters.</p>;
}

// ── Rule definition card ──────────────────────────────────────────────────────

function RuleDefinitionCard({ rule, zonesById, onEdit, onDelete }) {
  const [open, setOpen] = useState(false);
  const def = parseDef(rule);
  const zoneIds = ruleZoneIds(rule);

  return (
    <div style={{ border: "1px solid #E5E7EB", borderRadius: 10, overflow: "hidden", background: "#FFF" }}>
      {/* Header row */}
      <div style={{ display: "flex", alignItems: "center", padding: "12px 16px", cursor: "pointer", gap: 10 }}
        onClick={() => setOpen(o => !o)}>
        <div style={{ width: 4, borderRadius: 4, alignSelf: "stretch", background: SEV_COLOR[rule.severity] || "#9CA3AF", flexShrink: 0 }} />
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontWeight: 600, fontSize: 14 }}>{rule.name}</div>
          {/* One-line condition summary */}
          <div style={{ fontSize: 12, color: "#6B7280", marginTop: 3, display: "flex", gap: 6, flexWrap: "wrap" }}>
            {def.conditions.length > 0
              ? def.conditions.map((c, i) => (
                <span key={i} style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                  {i > 0 && <span style={{ color: "#D1D5DB" }}>·</span>}
                  <span style={{ color: "#374151", fontWeight: 500 }}>{condLabel(c.type)}:</span>
                  <CondSummary cond={c} />
                </span>
              ))
              : <span style={{ color: "#9CA3AF" }}>No conditions defined</span>
            }
          </div>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 6, flexShrink: 0 }}>
          <span className={`badge badge-${rule.severity.toLowerCase()}`}>{rule.severity}</span>
          <span style={{
            fontSize: 11, padding: "2px 8px", borderRadius: 10, fontWeight: 600,
            background: rule.is_active ? "#F0FDF4" : "#FEF2F2",
            color: rule.is_active ? "#166534" : "#991B1B",
            border: `1px solid ${rule.is_active ? "#BBF7D0" : "#FECACA"}`,
          }}>
            {rule.is_active ? "Enabled" : "Disabled"}
          </span>
          <button className="btn-icon" title="Edit" onClick={e => { e.stopPropagation(); onEdit(rule); }}>✏️</button>
          <button className="btn-icon" title="Delete" onClick={e => { e.stopPropagation(); onDelete(rule.id); }}>🗑️</button>
          <span style={{ color: "#9CA3AF", fontSize: 11 }}>{open ? "▲" : "▼"}</span>
        </div>
      </div>

      {/* Expanded detail */}
      {open && (
        <div style={{ borderTop: "1px solid #F3F4F6", padding: "14px 18px", background: "#FAFAFA", display: "flex", flexDirection: "column", gap: 14 }}>

          {/* Meta row */}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill,minmax(140px,1fr))", gap: "8px 20px" }}>
            <div>
              <div style={{ fontSize: 10, color: "#9CA3AF", fontWeight: 700, letterSpacing: "0.07em", marginBottom: 3 }}>PIPELINE TYPE</div>
              <div style={{ fontSize: 13 }}>{rule.pipeline_type_name || "—"}</div>
            </div>
            <div>
              <div style={{ fontSize: 10, color: "#9CA3AF", fontWeight: 700, letterSpacing: "0.07em", marginBottom: 3 }}>COOLDOWN</div>
              <div style={{ fontSize: 13 }}>{def.cooldown_seconds ?? 300}s</div>
            </div>
            <div>
              <div style={{ fontSize: 10, color: "#9CA3AF", fontWeight: 700, letterSpacing: "0.07em", marginBottom: 3 }}>ZONE SCOPE</div>
              <div style={{ fontSize: 13, color: zoneIds.length ? "#374151" : "#9CA3AF" }}>
                {zoneIds.length ? `${zoneIds.length} zone${zoneIds.length !== 1 ? "s" : ""}` : "Global (all zones)"}
              </div>
            </div>
          </div>

          {/* Conditions */}
          {def.conditions.length > 0 && (
            <div>
              <div style={{ fontSize: 10, color: "#9CA3AF", fontWeight: 700, letterSpacing: "0.07em", marginBottom: 8 }}>CONDITIONS</div>
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                {def.conditions.map((cond, i) => (
                  <div key={i} style={{ background: "#F1F5F9", borderRadius: 8, padding: "10px 14px" }}>
                    <div style={{ fontWeight: 600, fontSize: 13, color: "#374151", marginBottom: 6 }}>{condLabel(cond.type)}</div>
                    {/* Parameters */}
                    {cond.type === "ppe_missing" && (cond.parameters?.items || []).length > 0 && (
                      <>
                        <div style={{ fontSize: 11, color: "#6B7280", marginBottom: 4 }}>items:</div>
                        <div style={{ display: "flex", gap: 5, flexWrap: "wrap" }}>
                          {cond.parameters.items.map(item => <Chip key={item} label={item} color="blue" />)}
                        </div>
                      </>
                    )}
                    {cond.type === "proximity" && (
                      <div style={{ fontSize: 12, color: "#6B7280" }}>
                        {(cond.parameters?.vehicle_classes || []).length > 0 && (
                          <div style={{ display: "flex", gap: 5, flexWrap: "wrap", marginBottom: 4 }}>
                            {cond.parameters.vehicle_classes.map(v => <Chip key={v} label={v} color="amber" />)}
                          </div>
                        )}
                        <span>distance_meters: <strong>{cond.parameters?.distance_meters ?? 3}m</strong></span>
                      </div>
                    )}
                    {cond.type === "smoke_fire" && (
                      <div style={{ fontSize: 12, color: "#6B7280" }}>
                        {(cond.parameters?.hazard_types || []).length > 0 && (
                          <div style={{ display: "flex", gap: 5, marginBottom: 4 }}>
                            {cond.parameters.hazard_types.map(h => <Chip key={h} label={h} color="default" />)}
                          </div>
                        )}
                        <span>min_severity: <strong>{cond.parameters?.min_severity ?? "medium"}</strong></span>
                      </div>
                    )}
                    {cond.type === "intrusion" && (
                      <div style={{ fontSize: 12, color: "#6B7280" }}>Triggers on any intrusion event.</div>
                    )}
                    {cond.type === "action_detected" && (
                      <div style={{ fontSize: 12, color: "#6B7280" }}>
                        {(cond.parameters?.actions || []).length > 0 ? (
                          <div style={{ display: "flex", gap: 5, flexWrap: "wrap" }}>
                            {cond.parameters.actions.map(a => (
                              <Chip key={a} label={a.replace(/_/g, " ")} color="default" />
                            ))}
                          </div>
                        ) : (
                          <span>Any detected action triggers this rule.</span>
                        )}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Zone scope */}
          {zoneIds.length > 0 && (
            <div>
              <div style={{ fontSize: 10, color: "#9CA3AF", fontWeight: 700, letterSpacing: "0.07em", marginBottom: 6 }}>APPLIES TO ZONES</div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 5 }}>
                {zoneIds.map(zid => (
                  <span key={zid} style={{ fontSize: 12, background: "#EFF6FF", color: "#1D4ED8", padding: "3px 10px", borderRadius: 12, border: "1px solid #BFDBFE" }}>
                    📍 {zonesById[zid]?.name || `Zone #${zid}`}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// ── Add / Edit Rule Modal ─────────────────────────────────────────────────────

function RuleModal({ rule, pipelineTypes, zones, preselectedZoneId, onSave, onClose }) {
  const initDef = rule
    ? parseDef(rule)
    : { conditions: [], cooldown_seconds: 300, zone_ids: preselectedZoneId ? [preselectedZoneId] : [] };

  const [form, setForm] = useState({
    name: rule?.name || "",
    pipeline_type_id: String(rule?.pipeline_type_id || ""),
    severity: rule?.severity || "Medium",
    is_active: rule?.is_active ?? true,
  });
  const [def, setDef] = useState(initDef);
  const [saving, setSaving] = useState(false);

  const setF = (key, val) => setForm(f => ({ ...f, [key]: val }));

  const addCondition = () => setDef(d => ({ ...d, conditions: [...d.conditions, { type: "ppe_missing", parameters: { items: [] } }] }));
  const removeCondition = i => setDef(d => ({ ...d, conditions: d.conditions.filter((_, idx) => idx !== i) }));
  const updateCondition = (i, cond) => setDef(d => ({ ...d, conditions: d.conditions.map((c, idx) => idx === i ? cond : c) }));
  const toggleZone = zid => setDef(d => {
    const ids = d.zone_ids || [];
    return { ...d, zone_ids: ids.includes(zid) ? ids.filter(id => id !== zid) : [...ids, zid] };
  });

  const handleSubmit = async e => {
    e.preventDefault();
    setSaving(true);
    try {
      await onSave({
        ...form,
        pipeline_type_id: parseInt(form.pipeline_type_id),
        definition_json: JSON.stringify(def),
      });
    } finally { setSaving(false); }
  };

  return (
    <div style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.5)", display: "flex", alignItems: "flex-start", justifyContent: "center", zIndex: 1000, overflowY: "auto", padding: "32px 16px" }}>
      <div className="table-card" style={{ padding: 24, width: "100%", maxWidth: 680 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 20 }}>
          <h2 style={{ fontSize: 20, fontWeight: 700 }}>{rule ? "Edit Rule" : "Add Rule"}</h2>
          <button className="btn-icon" onClick={onClose}>✕</button>
        </div>

        <form onSubmit={handleSubmit}>
          {/* ── Rule Definition ────────────────────────────────────────── */}
          <div style={{
            fontSize: 11, fontWeight: 700, color: "#165680", letterSpacing: "0.08em", textTransform: "uppercase",
            borderBottom: "2px solid #EFF6FF", paddingBottom: 6, marginBottom: 14
          }}>
            Rule Definition
          </div>

          <div className="form-group">
            <label className="form-label">Rule Name *</label>
            <input type="text" className="form-input" required value={form.name}
              onChange={e => setF("name", e.target.value)} placeholder="e.g. Hardhat Required in Loading Zone" />
          </div>

          <div className="form-group">
            <label className="form-label">Pipeline Type *</label>
            <select className="form-select" required value={form.pipeline_type_id}
              onChange={e => setF("pipeline_type_id", e.target.value)}>
              <option value="">— Select —</option>
              {pipelineTypes.map(pt => <option key={pt.id} value={pt.id}>{pt.name}</option>)}
            </select>
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: "0 16px" }}>
            <div className="form-group">
              <label className="form-label">Severity *</label>
              <select className="form-select" required value={form.severity}
                onChange={e => setF("severity", e.target.value)}>
                {["Critical", "High", "Medium", "Pending"].map(s => <option key={s} value={s}>{s}</option>)}
              </select>
            </div>
            <div className="form-group">
              <label className="form-label">Cooldown (seconds)</label>
              <input type="number" className="form-input" value={def.cooldown_seconds ?? 300} min={0}
                onChange={e => setDef(d => ({ ...d, cooldown_seconds: Number(e.target.value) }))} />
            </div>
            <div className="form-group" style={{ display: "flex", alignItems: "center", paddingTop: 24 }}>
              <label style={{ display: "inline-flex", alignItems: "center", gap: 8, cursor: "pointer", fontSize: 13 }}>
                <input type="checkbox" checked={form.is_active} onChange={e => setF("is_active", e.target.checked)} />
                Enabled
              </label>
            </div>
          </div>

          {/* Conditions */}
          <div className="form-group">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
              <label className="form-label" style={{ margin: 0 }}>Conditions</label>
              <button type="button" className="btn btn-ghost btn-sm" onClick={addCondition}>+ Add Condition</button>
            </div>
            {def.conditions.length === 0 && (
              <p style={{ fontSize: 13, color: "#9CA3AF" }}>No conditions yet. Click "+ Add Condition".</p>
            )}
            {def.conditions.map((cond, i) => (
              <div key={i} style={{ background: "#F8FAFC", border: "1px solid #E5E7EB", borderRadius: 8, padding: 14, marginBottom: 10 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
                  <select className="form-select" style={{ width: 220 }} value={cond.type}
                    onChange={e => updateCondition(i, { type: e.target.value, parameters: {} })}>
                    {CONDITION_TYPES.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}
                  </select>
                  <button type="button" className="btn-icon" onClick={() => removeCondition(i)}>✕</button>
                </div>
                <CondParamFields cond={cond} onChange={c => updateCondition(i, c)} />
              </div>
            ))}
          </div>

          {/* ── Zone Scope ─────────────────────────────────────────────── */}
          <div style={{
            fontSize: 11, fontWeight: 700, color: "#165680", letterSpacing: "0.08em", textTransform: "uppercase",
            borderBottom: "2px solid #EFF6FF", paddingBottom: 6, marginBottom: 14
          }}>
            Zone Scope
          </div>
          <div className="form-group">
            <label className="form-label">Restrict to specific zones (optional)</label>
            <p style={{ fontSize: 12, color: "#6B7280", margin: "0 0 8px 0" }}>
              Leave all unchecked to apply this rule globally to every zone.
            </p>
            {zones.length === 0
              ? <p style={{ fontSize: 13, color: "#9CA3AF" }}>No zones available — create zones first.</p>
              : (
                <div style={{ display: "flex", flexWrap: "wrap", gap: 10, padding: "10px 12px", background: "#F8FAFC", borderRadius: 8, border: "1px solid #E5E7EB" }}>
                  {zones.map(z => (
                    <label key={z.id} style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 13, cursor: "pointer" }}>
                      <input type="checkbox" checked={(def.zone_ids || []).includes(z.id)} onChange={() => toggleZone(z.id)} />
                      <span>{z.name}</span>
                      {z.site_name && <span style={{ color: "#9CA3AF", fontSize: 11 }}>({z.site_name})</span>}
                    </label>
                  ))}
                </div>
              )
            }
          </div>

          <div style={{ display: "flex", justifyContent: "flex-end", gap: 12, marginTop: 8 }}>
            <button type="button" className="btn btn-ghost" onClick={onClose}>Cancel</button>
            <button type="submit" className="btn btn-primary" disabled={saving}>
              {saving ? "Saving…" : "Save Rule"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// PAGE
// ═══════════════════════════════════════════════════════════════════════════════

function cameraZoneIds(camera) {
  const ids = new Set();
  if (camera?.zone_id) ids.add(camera.zone_id);
  if (camera?.zones_json) {
    try { JSON.parse(camera.zones_json).forEach(id => ids.add(Number(id))); } catch { }
  }
  return ids;
}

export default function RulesPage() {
  const [tab, setTab] = useState("zones");   // "zones" | "rules"
  const [rules, setRules] = useState([]);
  const [cameras, setCameras] = useState([]);
  const [pipelineTypes, setPipelineTypes] = useState([]);
  const [zones, setZones] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedCamera, setSelectedCamera] = useState("");      // camera.id (string) or ""
  const [ruleModal, setRuleModal] = useState(null);      // null | { rule, preZoneId }
  const [zoneModal, setZoneModal] = useState(null);      // null | zone object

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [rRes, cRes, ptRes, zRes] = await Promise.all([
        API.get("/api/rules"),
        API.get("/api/cameras"),
        API.get("/api/pipeline-types"),
        API.get("/api/zones"),
      ]);
      setRules(rRes.data);
      setCameras(cRes.data);
      setPipelineTypes(ptRes.data);
      setZones(zRes.data);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { loadData(); }, [loadData]);

  const zonesById = Object.fromEntries(zones.map(z => [z.id, z]));

  // Zones visible in the Zone Configurations tab — filtered to selected camera.
  const selectedCameraObj = cameras.find(c => String(c.id) === selectedCamera) || null;
  const visibleZones = selectedCameraObj
    ? zones.filter(z => cameraZoneIds(selectedCameraObj).has(z.id))
    : [];

  const handleRuleSave = async data => {
    if (ruleModal?.rule) {
      await API.put(`/api/rules/${ruleModal.rule.id}`, data);
    } else {
      await API.post("/api/rules", data);
    }
    setRuleModal(null);
    loadData();
  };

  const handleRuleDelete = async id => {
    if (!confirm("Delete this rule?")) return;
    await API.delete(`/api/rules/${id}`);
    loadData();
  };

  const handleZoneSave = async (zoneId, data) => {
    await API.put(`/api/zones/${zoneId}`, data);
    setZoneModal(null);
    loadData();
  };

  return (
    <AppShell title="Rules" breadcrumb={[{ label: "Home" }, { label: "Rules", current: true }]}>
      <div className="page-header">
        <h1 className="page-title">Rules</h1>
        {tab === "rules" && (
          <button className="btn btn-primary" onClick={() => setRuleModal({ rule: null, preZoneId: null })}>
            + Add Rule
          </button>
        )}
      </div>

      {/* ── Tabs ── */}
      <div style={{ display: "flex", gap: 4, marginBottom: 20, borderBottom: "2px solid #E5E7EB" }}>
        <button style={tabBtn(tab === "zones")} onClick={() => setTab("zones")}>
          Zone Configurations
        </button>
        <button style={tabBtn(tab === "rules")} onClick={() => setTab("rules")}>
          Rule Definitions
        </button>
      </div>

      {loading && <div className="loading-center"><div className="spinner" /></div>}

      {/* ──────────────────────────────────────────────────────────────
          TAB 1: ZONE CONFIGURATIONS  (camera-specific)
          Equivalent to rules.zones in the YAML.
          Select a camera first, then view/edit each zone's PPE and
          vehicle requirements for that camera.
         ────────────────────────────────────────────────────────────── */}
      {!loading && tab === "zones" && (
        <>
          <p style={{ fontSize: 13, color: "#6B7280", marginBottom: 16 }}>
            Zone safety configuration — equivalent to <code>rules.zones</code> in the edge config YAML.
            Select a camera to view and edit the PPE and vehicle requirements for its zones.
          </p>

          {/* Camera selector */}
          <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 20 }}>
            <label style={{ fontSize: 13, fontWeight: 600, color: "#374151", whiteSpace: "nowrap" }}>
              Camera
            </label>
            <select
              className="form-select"
              style={{ maxWidth: 320 }}
              value={selectedCamera}
              onChange={e => setSelectedCamera(e.target.value)}
            >
              <option value="">— Select a camera —</option>
              {cameras.map(c => (
                <option key={c.id} value={c.id}>
                  {c.camera_id} – {c.camera_name}
                </option>
              ))}
            </select>
          </div>

          {/* No camera selected */}
          {!selectedCamera && (
            <div className="empty-state">
              <div className="empty-state-icon">📷</div>
              <p>Select a camera above to view its zone configurations.</p>
            </div>
          )}

          {/* Camera selected but no zones assigned to it */}
          {selectedCamera && visibleZones.length === 0 && (
            <div className="empty-state">
              <div className="empty-state-icon">📐</div>
              <p>
                No zones are assigned to this camera.
                Assign zones to the camera in the <a href="/cameras" style={{ color: "#0a3450", fontWeight: 600 }}>Cameras</a> settings.
              </p>
            </div>
          )}

          {/* Zone cards for selected camera */}
          {selectedCamera && visibleZones.length > 0 && (
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              {visibleZones.map(zone => (
                <ZoneConfigCard key={zone.id} zone={zone} onEdit={z => setZoneModal(z)} />
              ))}
            </div>
          )}
        </>
      )}

      {/* ──────────────────────────────────────────────────────────────
          TAB 2: RULE DEFINITIONS
          Equivalent to rules.rules in the YAML.
          Each rule shows: conditions (type + parameters + items),
          severity, cooldown_seconds, enabled, zone_ids.
         ────────────────────────────────────────────────────────────── */}
      {!loading && tab === "rules" && (
        <>
          <p style={{ fontSize: 13, color: "#6B7280", marginBottom: 16 }}>
            Detection rule definitions — equivalent to <code>rules.rules</code> in the edge config YAML.
            Each rule specifies its conditions, severity, cooldown, and optional zone scope.
          </p>

          {rules.length === 0 ? (
            <div className="empty-state">
              <div className="empty-state-icon">📋</div>
              <p>No rules defined yet. Click "+ Add Rule" to create the first one.</p>
            </div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              {rules.map(rule => (
                <RuleDefinitionCard
                  key={rule.id}
                  rule={rule}
                  zonesById={zonesById}
                  onEdit={r => setRuleModal({ rule: r, preZoneId: null })}
                  onDelete={handleRuleDelete}
                />
              ))}
            </div>
          )}
        </>
      )}

      {/* Zone config modal */}
      {zoneModal && (
        <ZoneConfigModal
          zone={zoneModal}
          onSave={handleZoneSave}
          onClose={() => setZoneModal(null)}
        />
      )}

      {/* Rule add/edit modal */}
      {ruleModal !== null && (
        <RuleModal
          rule={ruleModal.rule || null}
          pipelineTypes={pipelineTypes}
          zones={zones}
          preselectedZoneId={ruleModal.preZoneId}
          onSave={handleRuleSave}
          onClose={() => setRuleModal(null)}
        />
      )}
    </AppShell>
  );
}
