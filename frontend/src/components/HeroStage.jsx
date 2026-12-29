import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { useReducedMotion } from 'motion/react';
import { useCart } from '../context/CartContext';
import { money } from '../lib/order';
import './HeroStage.css';

// Every film has the same timing: the layers float, come together, turn, and fly apart again.
const TOGETHER_FROM = 0.27;
const APART_FROM = 0.8;
const WHOLE_FROM = 0.4;

/** One film for each dish. The color is also inside the film, so changing it means making the film again. */
const FILMS = [
  { id: '53085', file: 'burger', color: '#c93d0a' },
  { id: '53014', file: 'pizza', color: '#1f6b45' },
  { id: '52855', file: 'pancakes', color: '#0f5f6b' },
  { id: '53550', file: 'tart', color: '#5b2a86' },
];

/** The films whose dish can be ordered now, with that dish and its restaurant. */
const filmsFor = (restaurants) => FILMS.flatMap((film) => {
  for (const restaurant of restaurants) {
    const dish = restaurant.menu.find((item) => String(item.id) === film.id && item.available);
    if (dish) return [{ ...film, restaurant, dish }];
  }
  return [];
});

// A round seal with a wavy edge, drawn in a box of 100 by 100.
const SEAL = `M${Array.from({ length: 72 }, (_, i) => {
  const angle = (i / 72) * 2 * Math.PI;
  const radius = 46.5 + 3 * Math.cos(12 * angle);
  return `${(50 + radius * Math.cos(angle)).toFixed(1)} ${(50 + radius * Math.sin(angle)).toFixed(1)}`;
}).join('L')}Z`;

const Seal = ({ film }) => (
  <div className="seal">
    <svg viewBox="0 0 100 100"><path d={SEAL} /></svg>
    <strong>{money(film.dish.price)}</strong>
    {film.restaurant.rating && <span>rated {film.restaurant.rating}</span>}
  </div>
);

const Film = ({ film, playing, leaving, preload, repeat, onEnd }) => {
  const video = useRef(null);
  const [whole, setWhole] = useState(false);

  useEffect(() => {
    if (!playing) {
      video.current.pause();
      return;
    }
    video.current.currentTime = 0;
    video.current.play().catch(() => {}); // the browser may refuse; the first picture stays
  }, [playing]);

  const follow = () => {
    const at = video.current.currentTime / video.current.duration;
    setWhole(at >= WHOLE_FROM && at < APART_FROM - 0.02);
  };

  /** Tapping the dish takes it apart straight away. */
  const takeApart = () => {
    const { duration, currentTime } = video.current;
    const at = currentTime / duration;
    if (at > TOGETHER_FROM && at < APART_FROM) video.current.currentTime = APART_FROM * duration;
  };

  return (
    <div className={`film ${playing ? 'film-playing' : ''} ${leaving ? 'film-leaving' : ''} ${whole ? 'film-whole' : ''}`}
      style={{ '--film-color': film.color }}>
      <video ref={video} poster={`/hero/${film.file}-poster.webp`} preload={preload ? 'auto' : 'none'} muted playsInline
        disablePictureInPicture onTimeUpdate={follow} onClick={takeApart}
        onEnded={() => { if (repeat) video.current.play(); else onEnd(); }}>
        <source src={`/hero/${film.file}.webm`} type="video/webm" />
        <source src={`/hero/${film.file}.mp4`} type="video/mp4" />
      </video>
      <Seal film={film} />
    </div>
  );
};

/** Dishes from the menu that come apart, show what is inside and come together again. */
const HeroStage = ({ restaurants, onBrowse }) => {
  const still = useReducedMotion();
  const cart = useCart();
  const films = useMemo(() => filmsFor(restaurants), [restaurants]);
  const [{ active, last }, setShown] = useState({ active: 0, last: null });
  const [hold, setHold] = useState(false); // the pointer or keyboard is on the buttons
  const pick = films[active];
  const next = (active + 1) % (films.length || 1);

  const show = (index) => {
    if (index !== active) setShown({ active: index, last: active });
  };

  return (
    <section className="hero bleed" style={{ backgroundColor: (pick || FILMS[0]).color }}>
      <div className="hero-inner">
        <div className="hero-copy">
          <h1>Hungry? It's already on the way.</h1>
          <div onPointerEnter={() => setHold(true)} onPointerLeave={() => setHold(false)}
            onFocus={() => setHold(true)} onBlur={() => setHold(false)}>
            {pick && (
              <p className="hero-dish">
                <Link to={`/restaurant/${pick.restaurant.id}`}>{pick.dish.name}</Link>
                <span>{pick.restaurant.name}, {pick.restaurant.deliveryTime}</span>
              </p>
            )}
            <div className="hero-actions">
              {pick && (
                <button className="hero-add" onClick={(event) => cart.add(pick.restaurant, pick.dish, event.currentTarget)}>
                  Add to cart
                </button>
              )}
              <button className="hero-browse" onClick={onBrowse}>See restaurants</button>
            </div>
          </div>
          {films.length > 1 && (
            <div className="hero-menu" role="group" aria-label="Dishes">
              {films.map((film, index) => (
                <button key={film.id} aria-label={film.dish.name} aria-pressed={index === active} onClick={() => show(index)}>
                  <img src={`/hero/${film.file}-small.webp`} alt="" />
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="stage" aria-hidden="true">
          {still ? pick && <><img src={`/hero/${pick.file}-still.webp`} alt="" className="stage-still" /><Seal film={pick} /></>
            : films.map((film, index) => (
              <Film key={film.id} film={film} playing={index === active} leaving={index === last} preload={index === active || index === next}
                repeat={hold || films.length === 1} onEnd={() => show(next)} />
            ))}
        </div>
      </div>
    </section>
  );
};

export default HeroStage;
