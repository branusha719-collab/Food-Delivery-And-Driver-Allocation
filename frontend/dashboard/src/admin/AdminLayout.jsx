import { Outlet } from "react-router-dom";
import { Brain, ChatCircleText, ClipboardText, FileText, Flask, Gauge, MapPinArea, Megaphone, Moped, Table, Timer, UploadSimple, Users } from "@phosphor-icons/react";
import Shell from "../components/Shell.jsx";

const NAV = [
  { title: "Operations", items: [
    { to: "/admin", label: "Overview", icon: Gauge, end: true },
    { to: "/admin/hotspots", label: "Hotspots", icon: MapPinArea },
    { to: "/admin/risk", label: "Late risk", icon: Timer },
  ] },
  { title: "Intelligence", items: [
    { to: "/admin/reports", label: "Reports", icon: FileText },
    { to: "/admin/briefing", label: "AI briefing", icon: Megaphone },
    { to: "/admin/experiments", label: "Experiments", icon: Flask },
    { to: "/admin/models", label: "Models", icon: Brain },
  ] },
  { title: "Data", items: [
    { to: "/admin/upload", label: "Data upload", icon: UploadSimple },
    { to: "/admin/export", label: "Order export", icon: Table },
  ] },
  { title: "People", items: [
    { to: "/admin/users", label: "Users", icon: Users },
    { to: "/admin/drivers", label: "Drivers", icon: Moped },
    { to: "/admin/questions", label: "Driver questions", icon: ChatCircleText },
    { to: "/admin/audit", label: "Audit log", icon: ClipboardText },
  ] },
];
export default function AdminLayout() {
  return <Shell title="Admin" nav={NAV}><Outlet /></Shell>;
}
