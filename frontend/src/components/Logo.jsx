import React from 'react';

/** The Foodgy scooter. Its wheels are the two o's of the name. */
export const Scooter = (props) => (
  <svg viewBox="0 -14 118 96" fill="none" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" {...props}>
    <rect className="logo-box" x="3" y="-12" width="36" height="26" rx="6" />
    <path className="logo-body" d="M22 19H45Q50 19 53 24L56 29Q59 33 63 30L81 18L75 -9H65M70 26Q80 14 97 18" />
    <circle cx="29" cy="53" r="21.5" stroke="currentColor" strokeWidth="14" />
    <circle cx="89" cy="53" r="21.5" stroke="currentColor" strokeWidth="14" />
  </svg>
);

const Logo = ({ className = '' }) => (
  <span className={`logo ${className}`} role="img" aria-label="Foodgy">
    <span aria-hidden="true">F</span><Scooter className="logo-scooter" /><span aria-hidden="true">dgy</span>
  </span>
);

export default Logo;
