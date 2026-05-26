"use client";
import AppShell from "@/components/AppShell";
export default function CameraFeedsPage() {
  return (
    <AppShell title="Camera Feeds" breadcrumb={[{label:"Home"},{label:"Camera Feeds",current:true}]}>
      <div className="page-header"><h1 className="page-title">Camera Feeds</h1></div>
      <div className="chart-card" style={{minHeight:400,display:"flex",flexDirection:"column",alignItems:"center",justifyContent:"center",gap:12,color:"#6B7280"}}>
        <div style={{fontSize:56}}>📡</div>
        <div style={{fontSize:18,fontWeight:500}}>Camera Feeds</div>
        <div style={{fontSize:14}}>Browse and manage raw stream feeds from all registered cameras.</div>
      </div>
    </AppShell>
  );
}
