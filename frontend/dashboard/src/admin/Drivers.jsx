import AccountList from "./AccountList.jsx";
import { readable } from "../lib/format.js";

const COLUMNS = [
  { key: "vehicleType", label: "Vehicle", render: (d) => readable(d.vehicleType ?? "") },
  { key: "rating", label: "Rating" },
  { key: "isOnline", label: "Availability", render: (d) => (!d.isOnline ? "Offline" : d.isAvailable ? "Online" : "Busy") },
];

export default function Drivers() {
  return <AccountList title="Drivers" text="Everyone who delivers, and whether they are on shift." path="/api/records/drivers" columns={COLUMNS} />;
}
