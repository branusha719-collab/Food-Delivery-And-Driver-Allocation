import React, { useEffect, useRef } from 'react';
import './Mascot.css';

/** The burger pin of the logo with a face. It talks while `talking`, and `watching` eyes follow the pointer. */
const Mascot = ({ talking = false, watching = false }) => {
  const face = useRef(null);

  useEffect(() => {
    if (!watching) return undefined;
    const look = ({ clientX, clientY }) => {
      const box = face.current.getBoundingClientRect();
      const x = clientX - box.left - box.width / 2;
      const y = clientY - box.top - box.height / 4;
      const reach = 4 / Math.max(Math.hypot(x, y), 40);
      face.current.style.setProperty('--look', `${(x * reach).toFixed(1)}px, ${(y * reach).toFixed(1)}px`);
    };
    window.addEventListener('pointermove', look, { passive: true });
    return () => window.removeEventListener('pointermove', look);
  }, [watching]);

  return (
    <svg ref={face} className={`mascot ${talking ? 'mascot-talking' : ''}`} viewBox="0 -4 100 146" aria-hidden="true">
      <path fill="#ffab1a" d="M9 73H91Q97 73 95 80C90 101 66 112 54 135Q50 141 46 135C34 112 10 101 5 80Q3 73 9 73Z" />
      <rect fill="#a3401f" x="2" y="57" width="96" height="13" rx="6.5" />
      <rect fill="#5c0f1c" x="10" y="26" width="80" height="24" />
      <path fill="#ff6f61" d="M26 50Q50 34 74 50Z" />
      <path fill="#3fa34d" d="M0 47Q0 43 5 43H95Q100 43 100 47Q97 57 87 53Q78 49 70 54Q60 60 50 54Q41 49 32 54Q22 59 13 54Q3 53 0 47Z" />
      <g className="mascot-bun">
        <path fill="#ffab1a" d="M9 40Q2 40 4 32C9 11 28 0 50 0S91 11 96 32Q98 40 91 40Z" />
        <path fill="none" stroke="#fff4d9" strokeWidth="4" strokeLinecap="round" d="M40 7l5-1M57 6l5 1" />
        <g fill="#ff7a3d"><ellipse cx="16" cy="33" rx="6" ry="4" /><ellipse cx="84" cy="33" rx="6" ry="4" /></g>
        <g className="mascot-eyes">
          <g fill="#fff"><circle cx="34" cy="23" r="10.5" /><circle cx="66" cy="23" r="10.5" /></g>
          <g className="mascot-pupils" fill="#3a0d28"><circle cx="34" cy="23" r="5.5" /><circle cx="66" cy="23" r="5.5" /></g>
        </g>
      </g>
    </svg>
  );
};

export default Mascot;
