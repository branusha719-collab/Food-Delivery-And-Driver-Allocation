import { useEffect, useState } from "react";
import { Check, CookingPot, HouseLine, Moped, Package, Pause, Play, Receipt } from "@phosphor-icons/react";

const STAGES = [
  { label: "New", icon: Receipt, stamp: "New order" },
  { label: "Cooking", icon: CookingPot, stamp: "Cooking" },
  { label: "Ready", icon: Package, stamp: "Ready for pickup" },
  { label: "On the way", icon: Moped, stamp: "On the way" },
  { label: "Delivered", icon: HouseLine, stamp: "Delivered" },
];
const DISHES = ["Lasagne", "Fettuccine Alfredo", "Chilli prawn linguine"];
const LAST = STAGES.length - 1;

/** A picture of the product for the sign-in page: one ticket going from the kitchen to the door. */
export default function TicketJourney() {
  const [still] = useState(() => window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  const [stage, setStage] = useState(still ? 3 : 0);
  const [playing, setPlaying] = useState(!still);

  useEffect(() => {
    if (!playing) return undefined;
    const t = setTimeout(() => setStage((s) => (s + 1) % STAGES.length), stage === LAST ? 3600 : 2200);
    return () => clearTimeout(t);
  }, [playing, stage]);

  // Dishes are ticked off while cooking, and all done from then on.
  return (
    <div className={`journey stage-${stage}`}>
      <div className="paper-wrap" aria-hidden="true">
        <div className="paper">
          <div className="paper-head"><strong>La Trattoria</strong><span key={stage}>{STAGES[stage].stamp}</span></div>
          <ul>
            {DISHES.map((dish, i) => (
              <li key={dish} className={stage > 0 ? "done" : ""} style={{ transitionDelay: `${stage === 1 ? 350 + i * 450 : 0}ms` }}>
                <i><Check size={13} weight="bold" /></i>{dish}
              </li>
            ))}
          </ul>
          <div className="paper-foot"><HouseLine size={18} weight="fill" /><span>Indiranagar, Bengaluru</span></div>
        </div>
      </div>
      <div className="track" aria-hidden="true">
        <div className="track-line"><span style={{ transform: `scaleX(${stage / LAST})` }} /></div>
        <ol>
          {STAGES.map(({ label, icon: Icon }, i) => (
            <li key={label} className={i < stage ? "past" : i === stage ? "now" : ""}><i><Icon size={24} weight="fill" /></i><span>{label}</span></li>
          ))}
        </ol>
      </div>
      {!still && (
        <button type="button" className="journey-toggle" aria-label={playing ? "Pause animation" : "Play animation"} onClick={() => setPlaying(!playing)}>
          {playing ? <Pause size={16} weight="fill" /> : <Play size={16} weight="fill" />}
        </button>
      )}
    </div>
  );
}
