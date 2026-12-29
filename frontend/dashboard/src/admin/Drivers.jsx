import AccountList from "./AccountList.jsx";

const COLUMNS = [
  { key: "vehicleType", label: "Vehicle" },
  { key: "rating", label: "Rating" },
  { key: "isOnline", label: "Availability", render: (d) => (!d.isOnline ? "Offline" : d.isAvailable ? "Online" : "Busy") },
];

export default function Drivers() {
  return <AccountList title="Drivers" path="/api/records/drivers" columns={COLUMNS} />;
}
