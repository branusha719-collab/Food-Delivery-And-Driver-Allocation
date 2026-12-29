import React, { useState } from 'react';

/** A photo that tries `fallback` next, then shows the name's first letter. */
const Photo = ({ src, fallback, name, className }) => {
  const [failed, setFailed] = useState([]);
  const current = [src, fallback].find((url) => url && !failed.includes(url));
  if (!current) {
    return <div className={`photo-fallback ${className}`} aria-hidden="true">{name[0]}</div>;
  }
  return (
    <img src={current} alt="" loading="lazy" className={className}
      onError={() => setFailed((urls) => [...urls, current])} />
  );
};

export default Photo;
