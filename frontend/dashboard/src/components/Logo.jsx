import React from 'react';

/** Foodgy: the F is a fork. */
const Logo = ({ className = '' }) => (
  <span className={`logo ${className}`} role="img" aria-label="Foodgy">
    <svg viewBox="0 0 64 100" fill="none" stroke="currentColor" strokeLinecap="round" aria-hidden="true" className="logo-fork">
      <path d="M57 8H33Q11 8 11 30Q11 52 33 52H57M57 30H12" strokeWidth="12" />
      <path d="M11 30V90" strokeWidth="19" />
    </svg>
    <span aria-hidden="true">oodgy</span><span className="logo-dot" />
  </span>
);

export default Logo;
