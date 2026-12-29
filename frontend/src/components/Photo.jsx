import React, { useEffect, useState } from 'react';
import { ForkKnife } from '@phosphor-icons/react';

const RETRY_MS = 1500;

/**
 * A photo from another website, which sometimes fails for a moment. It tries `src`, then `fallback`,
 * then both once more. A plate symbol is shown while there is nothing better.
 */
const Photo = ({ src, fallback, className }) => {
  const urls = [src, fallback].filter((url, index, all) => url && all.indexOf(url) === index);
  const [tries, setTries] = useState(0);
  const waiting = tries === urls.length && urls.length > 0;

  useEffect(() => { setTries(0); }, [src, fallback]);
  useEffect(() => {
    if (!waiting) return undefined;
    const timer = setTimeout(() => setTries((n) => n + 1), RETRY_MS);
    return () => clearTimeout(timer);
  }, [waiting]);

  // 0 and 1 are the first round. After the pause the count is one higher, and the second round begins.
  const current = tries < urls.length ? urls[tries] : urls[tries - urls.length - 1];
  if (!current) {
    return <div className={`photo-fallback ${className}`} aria-hidden="true"><ForkKnife weight="fill" /></div>;
  }
  return (
    <img key={tries} src={current} alt="" loading="lazy" className={className} onError={() => setTries((n) => n + 1)} />
  );
};

export default Photo;
