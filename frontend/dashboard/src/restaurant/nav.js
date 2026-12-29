import { BookOpen, ChartBar, FileText, Receipt } from "@phosphor-icons/react";

export const RESTAURANT_NAV = [
  { title: "Kitchen", items: [
    { to: "/restaurant", label: "Orders", icon: Receipt, end: true },
    { to: "/restaurant/menu", label: "Menu", icon: BookOpen },
  ] },
  { title: "Insights", items: [
    { to: "/restaurant/analytics", label: "Analytics", icon: ChartBar },
    { to: "/restaurant/reports", label: "Reports", icon: FileText },
  ] },
];
