export default function PageHead({ title, text, children }) {
  return (
    <header className="page-head">
      <div><h1>{title}</h1>{text && <p>{text}</p>}</div>
      {children}
    </header>
  );
}

export const Cards = ({ items }) => (
  <div className="cards">
    {items.map(([label, value]) => (
      <div className="card" key={label}><span>{label}</span><strong>{value}</strong></div>
    ))}
  </div>
);

// "restaurantActiveOrders" -> "Restaurant active orders"
export const readable = (k) => {
  const s = k.replace(/_/g, " ").replace(/([a-z])([A-Z])/g, "$1 $2").toLowerCase();
  return s.charAt(0).toUpperCase() + s.slice(1);
};
