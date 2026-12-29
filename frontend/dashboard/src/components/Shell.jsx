import { useEffect, useRef, useState } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import { ChatCircleDots, List, SignOut, X } from "@phosphor-icons/react";
import { useAuth } from "../auth/AuthContext.jsx";
import AskPanel from "../ask/AskPanel.jsx";
import { useAsk } from "../ask/AskContext.jsx";
import { FEATURES } from "../config.js";
import Logo from "./Logo.jsx";

/** `nav` is a list of groups: { title, items: [{ to, label, icon, end }] } */
export default function Shell({ title, nav, children, right }) {
  const { user, logout } = useAuth();
  const { pathname } = useLocation();
  const ask = useAsk();
  const [menuOpen, setMenuOpen] = useState(false); // phones only; the sidebar is always open on a wide screen
  const menuButton = useRef(null);
  const canAsk = Boolean(nav) && FEATURES.auth;

  useEffect(() => { setMenuOpen(false); }, [pathname]);

  const onMenuKey = (e) => {
    if (e.key !== "Escape" || !menuOpen) return;
    setMenuOpen(false); menuButton.current?.focus();
  };

  return (
    <div className={canAsk && ask.open ? "layout asking" : "layout"}>
      <a className="skip" href="#main">Skip to content</a>
      <header className={menuOpen ? "topbar menu-open" : "topbar"} onKeyDown={onMenuKey}>
        <div className="brand"><Logo /><small>{title}</small></div>
        {canAsk && (
          <button className="ask-button" aria-expanded={ask.open} aria-controls="ask" onClick={ask.toggle}>
            <ChatCircleDots size={20} weight="fill" aria-hidden="true" />Ask Foodgy
          </button>
        )}
        <button ref={menuButton} className="menu-button" aria-expanded={menuOpen} aria-controls="side-menu"
          aria-label={menuOpen ? "Close menu" : "Open menu"} onClick={() => setMenuOpen(!menuOpen)}>
          {menuOpen ? <X size={22} weight="bold" /> : <List size={24} weight="bold" />}
        </button>
        <div className="side-menu" id="side-menu">
          {nav && (
            <nav aria-label="Sections" className="tabs">
              {nav.map((group) => (
                <div className="tab-group" key={group.title} role="group" aria-label={group.title}>
                  <p aria-hidden="true">{group.title}</p>
                  {group.items.map(({ to, end, label, icon: Icon }) => (
                    <NavLink key={to} to={to} end={end} className={({ isActive }) => (isActive ? "tab active" : "tab")}>
                      <Icon size={19} aria-hidden="true" />{label}
                    </NavLink>
                  ))}
                </div>
              ))}
            </nav>
          )}
          <div className="who">
            {right}
            {FEATURES.auth ? (
              <>
                <span>{user?.name}</span>
                <button className="btn btn-ghost" onClick={logout}><SignOut size={18} aria-hidden="true" />Sign out</button>
              </>
            ) : (
              <Link className="btn btn-ghost link-btn" to="/">Switch portal</Link>
            )}
          </div>
        </div>
      </header>
      <div className="content">
        {!FEATURES.auth && (
          <p className="open-banner" role="note">Sign-in isn't connected yet, so anyone with this link can open this console.</p>
        )}
        <main key={pathname} id="main" className="page">{children}</main>
      </div>
      {canAsk && <AskPanel />}
    </div>
  );
}
