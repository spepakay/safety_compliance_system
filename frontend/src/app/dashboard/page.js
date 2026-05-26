"use client";
import { useEffect, useState } from "react";
import AppShell from "@/components/AppShell";
import API from "@/lib/api";
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  PieChart, Pie, Cell, Legend, LineChart, Line,
} from "recharts";

const SEV_COLORS = {
  Critical: "#EF4444",
  High:     "#F59E0B",
  Medium:   "#3B82F6",
  Low:      "#10B981",
};
const TYPE_COLORS = ["#165680", "#22D6D7", "#31A0EA", "#F59E0B"];

function StatCard({ label, value, variant }) {
  return (
    <div className={`stat-card ${variant}`}>
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value ?? "—"}</div>
    </div>
  );
}

function ChartCard({ title, children }) {
  return (
    <div className="chart-card">
      <div className="chart-title">{title}</div>
      {children}
    </div>
  );
}

export default function DashboardPage() {
  const [stats, setStats]   = useState(null);
  const [alarms, setAlarms] = useState([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState("all");

  useEffect(() => {
    Promise.all([
      API.get("/api/dashboard/stats"),
      API.get("/api/alarms?limit=20"),
    ]).then(([s, a]) => {
      setStats(s.data);
      setAlarms(a.data);
    }).finally(() => setLoading(false));
  }, []);

  // Build chart data
  const alarmsByType = stats
    ? Object.entries(stats.alarms_by_type).map(([name, value]) => ({ name, value }))
    : [];

  const SEV_ALLOWED = new Set(["critical", "high", "medium", "low"]);
  const severityPie = stats
    ? Object.entries(stats.severity_distribution)
        .filter(([name]) => SEV_ALLOWED.has(name.toLowerCase()))
        .map(([name, value]) => ({ name, value }))
        .filter(e => e.value > 0)
    : [];

  const overtime = stats?.alarms_over_time ?? [];

  const alarmsByCam = stats?.alarms_by_camera ?? [];

  const filteredAlarms = filter === "all"
    ? alarms
    : alarms.filter(a => a.severity.toLowerCase() === filter);

  return (
    <AppShell
      title="Dashboard"
      breadcrumb={[{ label: "Home" }, { label: "Dashboard", current: true }]}
    >
      {/* ── Actions Row ── */}
      <div className="page-header">
        <h1 className="page-title">Dashboard</h1>
        <div style={{ display: "flex", gap: 10 }}>
          <button id="dash-filter-btn" className="btn btn-ghost" style={{ gap: 8 }}>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <polygon points="22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3"/>
            </svg>
            Filter
          </button>
          <button 
            id="dash-export-btn" 
            className="btn btn-primary" 
            style={{ gap: 8 }}
            onClick={() => {
              alert("Generating analytical report... CSV download will start shortly.");
              // In a real app, this would trigger a window.location.href or blob download
            }}
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>
            </svg>
            Export
          </button>
        </div>
      </div>

      {loading ? (
        <div className="loading-center"><div className="spinner" /></div>
      ) : (
        <>
          {/* ── Stat Cards ── */}
          <div className="stat-grid">
            <StatCard label="Total Cameras"      value={stats?.total_cameras}    variant="total"    />
            <StatCard label="Total Violations"   value={stats?.total_violations} variant="high"     />
            <StatCard label="Critical Alarms"    value={stats?.critical_alarms}  variant="critical" />
            <StatCard label="High Alarms"        value={stats?.high_alarms}      variant="high"     />
            <StatCard label="Pending Alarms"     value={stats?.pending_alarms}   variant="pending"  />
          </div>

          {/* ── Charts Row ── */}
          <div className="chart-grid">

            {/* Violations by Rule */}
            <ChartCard title="Violations by Rule">
              <ResponsiveContainer width="100%" height={220}>
                <BarChart
                  data={Object.entries(stats?.violations_by_rule ?? {}).map(([name, value]) => ({ name, value }))}
                  margin={{ top: 4, right: 8, left: -10, bottom: 40 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                  <XAxis dataKey="name" tick={{ fontSize: 10 }} angle={-25} textAnchor="end" interval={0} />
                  <YAxis tick={{ fontSize: 12 }} />
                  <Tooltip />
                  <Bar dataKey="value" radius={[4, 4, 0, 0]}>
                    {Object.keys(stats?.violations_by_rule ?? {}).map((_, i) => (
                      <Cell key={i} fill={TYPE_COLORS[i % TYPE_COLORS.length]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </ChartCard>

            {/* Violations by Camera */}
            <ChartCard title="Violations by Camera">
              <ResponsiveContainer width="100%" height={220}>
                <BarChart
                  layout="vertical"
                  data={stats?.violations_by_camera ?? []}
                  margin={{ top: 4, right: 16, left: 8, bottom: 0 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                  <XAxis type="number" tick={{ fontSize: 12 }} />
                  <YAxis dataKey="camera" type="category" tick={{ fontSize: 11 }} width={80} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#EF4444" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </ChartCard>

            {/* Violations Over Time */}
            <ChartCard title="Violations Over Time (7d)">
              <ResponsiveContainer width="100%" height={220}>
                <LineChart
                  data={stats?.violations_over_time ?? []}
                  margin={{ top: 4, right: 8, left: -10, bottom: 0 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 12 }} />
                  <Tooltip />
                  <Line type="monotone" dataKey="count" stroke="#EF4444" strokeWidth={2.5} dot={{ r: 4, fill: "#EF4444" }} />
                </LineChart>
              </ResponsiveContainer>
            </ChartCard>

            {/* Severity Distribution */}
            <ChartCard title="Alarm Severity Distribution">
              <ResponsiveContainer width="100%" height={220}>
                <PieChart>
                  <Pie
                    data={severityPie}
                    cx="50%" cy="50%"
                    innerRadius={55} outerRadius={85}
                    paddingAngle={3}
                    dataKey="value"
                  >
                    {severityPie.map((entry, i) => (
                      <Cell key={i} fill={SEV_COLORS[entry.name] || "#999"} />
                    ))}
                  </Pie>
                  <Tooltip formatter={(v) => `${v}%`} />
                  <Legend
                    iconType="circle"
                    formatter={(v, entry) => `${v} ${entry.payload.value}%`}
                  />
                </PieChart>
              </ResponsiveContainer>
            </ChartCard>
          </div>

          {/* ── Recent Alarms Table ── */}
          <div className="table-card">
            <div className="table-toolbar">
              <span className="table-toolbar-title">Recent Alarms</span>
              <div style={{ display: "flex", gap: 8 }}>
                {["all", "critical", "high", "medium", "low"].map(f => (
                  <button
                    key={f}
                    id={`filter-${f}`}
                    className={`btn btn-sm ${filter === f ? "btn-primary" : "btn-ghost"}`}
                    onClick={() => setFilter(f)}
                    style={{ textTransform: "capitalize" }}
                  >
                    {f}
                  </button>
                ))}
              </div>
            </div>
            <div style={{ overflowX: "auto" }}>
              <table>
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Type</th>
                    <th>Camera</th>
                    <th>Site</th>
                    <th>Severity</th>
                    <th>Status</th>
                    <th>Timestamp</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredAlarms.length === 0 ? (
                    <tr>
                      <td colSpan={7}>
                        <div className="empty-state">
                          <div className="empty-state-icon">🔔</div>
                          <p>No alarms found</p>
                        </div>
                      </td>
                    </tr>
                  ) : filteredAlarms.map(a => (
                    <tr key={a.id}>
                      <td><code style={{ fontSize: 12 }}>#{a.id}</code></td>
                      <td>{a.alarm_type}</td>
                      <td>{a.camera_name || "—"}</td>
                      <td>{a.site_name || "—"}</td>
                      <td>
                        <span className={`badge badge-${a.severity.toLowerCase()}`}>
                          {a.severity}
                        </span>
                      </td>
                      <td>
                        <span className={`badge badge-${a.status}`}>
                          {a.status}
                        </span>
                      </td>
                      <td style={{ fontSize: 12, color: "#6B7280" }}>
                        {new Date(a.timestamp).toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </AppShell>
  );
}
