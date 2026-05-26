"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useAuth } from "@/context/AuthContext";

const NAV = [
  { href: "/dashboard",        label: "Dashboard",             icon: "📊" },
  { href: "/realtime",         label: "Real-time Monitor",     icon: "📹" },
  { label: "Admin",            group: true },
  { href: "/infrastructure",   label: "Infrastructure",        icon: "🏢" },
  { href: "/cameras",          label: "Camera Management",     icon: "🎥" },
  { href: "/zones",            label: "Zone & Pipeline Editor",icon: "🗺️" },
  { href: "/rules",            label: "Rules",                 icon: "📋" },
  { href: "/alarms",           label: "Alarms",                icon: "🔔" },
  //{ label: "Config",           group: true },
  { href: "/pipeline-control",  label: "Pipeline Control",       icon: "⚙️" },
  { href: "/pipeline-config",   label: "Pipeline Config",        icon: "🔧" },
  { href: "/calibration",      label: "Calibration",           icon: "📐" },
];

export default function Sidebar() {
  const pathname = usePathname();
  const { user, logout } = useAuth();

  return (
    <aside className="sidebar">
       <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <img src="/white_logo.svg" alt="Thinkprecise Logo" style={{ height: 45, width: "auto",margin:'20px' }} />
        </div>

      <nav className="sidebar-nav">
        {NAV.map((item, i) =>
          item.group ? (
            <div key={i} className="nav-group-label">{item.label}</div>
          ) : (
            <Link
              key={item.href}
              href={item.href}
              className={`nav-item ${pathname.startsWith(item.href) ? "active" : ""}`}
            >
              <span style={{fontSize:17}}>{item.icon}</span>
              {item.label}
            </Link>
          )
        )}
      </nav>

      <div style={{padding:"16px 20px",borderTop:"1px solid rgba(255,255,255,.1)"}}>
        <div style={{display:"flex",alignItems:"center",gap:10,marginBottom:12}}>
          <div style={{width:34,height:34,borderRadius:"50%",background:"linear-gradient(135deg,#165680,#22D6D7)",display:"flex",alignItems:"center",justifyContent:"center",color:"#fff",fontWeight:700,fontSize:13,flexShrink:0}}>
            {user?.username?.[0]?.toUpperCase() || "A"}
          </div>
          <div>
            <div style={{color:"#fff",fontSize:13,fontWeight:600}}>{user?.username || "Admin"}</div>
            <div style={{color:"rgba(255,255,255,.5)",fontSize:11,textTransform:"capitalize"}}>{user?.role || "admin"}</div>
          </div>
        </div>
        <button id="sidebar-logout" onClick={logout} className="btn btn-ghost btn-sm" style={{width:"100%",color:"rgba(255,255,255,.7)",borderColor:"rgba(255,255,255,.2)"}}>
          ⎋ Logout
        </button>
      </div>
    </aside>
  );
}
