import React, { useState } from 'react';

/** A photo that falls back to the name's first letter if it can't be loaded. */
const Photo = ({ src, name, className }) => {
  const [failed, setFailed] = useState(false);
  if (!src || failed) {
    return <div className={`photo-fallback ${className}`} aria-hidden="true">{name[0]}</div>;
  }
  return <img src={src} alt="" loading="lazy" className={className} onError={() => setFailed(true)} />;
};

export default Photo;
