"use client";
import { useState } from "react";
import { usePathname } from "next/navigation";
import { useAuth } from "@/context/AuthContext";

export default function Topbar({ title, breadcrumb }) {
  const [search, setSearch] = useState("");
  const { user } = useAuth();
  const pathname = usePathname();

  const crumb = breadcrumb || [
    { label: "Home" },
    ...(title ? [{ label: title, current: true }] : []),
  ];

  return (
    <div className="topbar">
      <div className="topbar-breadcrumb">
        {crumb.map((c, i) => (
          <span key={i} style={{display:"flex",alignItems:"center",gap:8}}>
            {i > 0 && <span className="topbar-chevron">›</span>}
            <span className={c.current ? "current" : ""}>{c.label}</span>
          </span>
        ))}
      </div>

      <div className="topbar-search">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#707070" strokeWidth="2">
          <circle cx="11" cy="11" r="8"/><path d="m21 21-4.35-4.35"/>
        </svg>
        <input
          id="topbar-search-input"
          placeholder="Search..."
          value={search}
          onChange={e => setSearch(e.target.value)}
        />
      </div>

      <div className="topbar-user">
        <div className="topbar-avatar">
          {user?.username?.[0]?.toUpperCase() || "A"}
        </div>
        <div>
          <div className="topbar-username">{user?.username || "John Smith"}</div>
          <div className="topbar-role" style={{textTransform:"capitalize"}}>{user?.role || "Admin"}</div>
        </div>
      </div>
    </div>
  );
}
