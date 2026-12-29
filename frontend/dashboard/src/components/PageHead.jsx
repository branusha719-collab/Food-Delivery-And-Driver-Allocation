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

export { readable } from "../lib/format.js";
