import { Link, Navigate } from "react-router-dom";
import { useAuth } from "./AuthContext.jsx";
import { FEATURES } from "../config.js";
import { appUrl, homeFor } from "./roles.js";

// Role gate for the UI. The backend must enforce the same rule on every endpoint.
// With auth switched off (VITE_ENABLE_AUTH=false) the routes are open.
export default function ProtectedRoute({ role, children }) {
  const { user, logout } = useAuth();
  if (!FEATURES.auth) return children;
  if (!user) return <Navigate to="/login" replace />;
  if (user.role !== role) {
    const usesApp = user.role === "driver" || user.role === "customer";
    return (
      <main className="center-page">
        <h1>{usesApp ? `${user.role === "driver" ? "Drivers" : "Customers"} use the Foodgy app` : "You don't have access to this area"}</h1>
        <p>{usesApp
          ? `This site is for kitchens and administrators. Sign in to the app with the same ${user.role} account.`
          : `You're signed in with ${user.role === "admin" ? "an" : "a"} ${user.role} account. This page is for ${role} accounts.`}</p>
        <div className="center-actions">
          {usesApp
            ? <a className="btn btn-primary link-btn" href={appUrl(window.location)}>Open the Foodgy app</a>
            : <Link className="btn btn-primary link-btn" to={homeFor(user)}>Go to your page</Link>}
          <button className="btn" onClick={logout}>Sign in with a different account</button>
        </div>
      </main>
    );
  }
  return children;
}
