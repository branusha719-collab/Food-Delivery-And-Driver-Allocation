import React, { useEffect, useState } from 'react';
import { CheckCircle, Path, SpeakerHigh, Stop, XCircle } from '@phosphor-icons/react';
import { questionDecision } from '../services/driverApi';
import { WORDS, sentences } from '../lib/dispatchWords';
import { clock, isToday } from '../lib/order';
import './FairDispatch.css';

const LANGUAGE_KEY = 'foodgy-driver-language';

export function useDriverLanguage() {
  const [language, setLanguage] = useState(() => (localStorage.getItem(LANGUAGE_KEY) === 'kn' ? 'kn' : 'en'));
  const choose = (next) => { localStorage.setItem(LANGUAGE_KEY, next); setLanguage(next); };
  return [language, choose];
}

/** Reads text aloud. Hidden when the device has no voice for the language. */
const Listen = ({ text, words }) => {
  const speech = window.speechSynthesis;
  const [voices, setVoices] = useState(() => speech?.getVoices() ?? []);
  const [speaking, setSpeaking] = useState(false);
  useEffect(() => {
    if (!speech) return undefined;
    const update = () => setVoices(speech.getVoices());
    speech.addEventListener?.('voiceschanged', update);
    return () => { speech.removeEventListener?.('voiceschanged', update); speech.cancel(); };
  }, [speech]);

  const base = words.tag.slice(0, 2);
  const voice = voices.find((v) => v.lang.replace('_', '-') === words.tag) || voices.find((v) => v.lang.startsWith(base));
  if (!voice) return null;
  const toggle = () => {
    speech.cancel();
    if (speaking) { setSpeaking(false); return; }
    const said = new SpeechSynthesisUtterance(text);
    said.voice = voice;
    said.lang = voice.lang;
    said.onend = said.onerror = () => setSpeaking(false);
    setSpeaking(true);
    speech.speak(said);
  };
  return (
    <button className="fair-link" onClick={toggle}>
      {speaking ? <Stop size={18} weight="fill" /> : <SpeakerHigh size={18} weight="fill" />}
      {speaking ? words.stop : words.listen}
    </button>
  );
};

/** Where this driver stood among the ones compared. The others stay anonymous. */
const Places = ({ decision, words }) => decision.compared > 1 && (
  <p className="fair-places" aria-label={words.place(decision)}>
    <span aria-hidden="true">
      {Array.from({ length: Math.min(decision.compared, 12) }, (_, i) => (
        <i key={i} className={i + 1 === decision.rank ? 'me' : ''}>{i + 1 === decision.rank ? words.you : i + 1}</i>
      ))}
    </span>
    {words.place(decision)}
  </p>
);

const Question = ({ decision, words, onAsked }) => {
  const [open, setOpen] = useState(false);
  const [topic, setTopic] = useState('I_WAS_CLOSER');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  if (decision.question) {
    return (
      <div className="fair-answer" role="status">
        {decision.question.reply
          ? <><strong>{words.reply}</strong><p>{decision.question.reply}</p></>
          : <p>{words.waiting}</p>}
      </div>
    );
  }
  if (!open) return <button className="fair-link" onClick={() => setOpen(true)}>{words.ask}</button>;

  const send = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      await questionDecision(decision.id, topic, note.trim());
      await onAsked();
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };
  return (
    <form className="fair-form" onSubmit={send}>
      <fieldset>
        <legend>{words.ask}</legend>
        {Object.entries(words.topics).map(([id, label]) => (
          <label key={id} className={topic === id ? 'on' : ''}>
            <input type="radio" name={`topic-${decision.id}`} checked={topic === id} onChange={() => setTopic(id)} />{label}
          </label>
        ))}
      </fieldset>
      <label className="fair-note">{words.note}
        <textarea rows={2} maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} />
      </label>
      {error && <p className="notice notice-error" role="alert">{error}</p>}
      <div className="fair-row">
        <button className="btn-primary" disabled={busy}>{words.send}</button>
        <button type="button" className="btn-quiet" onClick={() => setOpen(false)}>{words.cancel}</button>
      </div>
    </form>
  );
};

/** On a delivery card: why this driver got it. */
export const WhyThisOrder = ({ decision, language }) => {
  if (!decision) return null;
  const words = WORDS[language];
  const [first, ...rest] = sentences(decision, words);
  return (
    <section className="fair-why" lang={language}>
      <h3>{words.why}</h3>
      <p><strong>{first}</strong> {rest.join(' ')}</p>
      <Places decision={decision} words={words} />
    </section>
  );
};

/** Every recent decision that involved this driver, including the orders they didn't get. */
const FairDispatch = ({ data, language, onLanguage, onAsked }) => {
  const words = WORDS[language];
  const { items, share } = data;
  return (
    <section className="fair" lang={language}>
      <header>
        <h2>{words.title}</h2>
        <div className="fair-language" role="group" aria-label="Language">
          <button lang="en" aria-pressed={language === 'en'} onClick={() => onLanguage('en')}>English</button>
          <button lang="kn" aria-pressed={language === 'kn'} onClick={() => onLanguage('kn')}>ಕನ್ನಡ</button>
        </div>
      </header>

      {share.compared > 0 && (
        <div className="fair-share">
          <div className="fair-bar" aria-hidden="true">
            <span style={{ width: `${(100 * share.got) / share.compared}%` }} />
            <i style={{ left: `${Math.min(100, (100 * share.evenSplit) / share.compared)}%` }} />
          </div>
          <p><strong>{words.share(share)}</strong> {share.declined > 0 && `${words.shareDeclined(share)} `}{words.even(share)}</p>
        </div>
      )}

      {items.length === 0 && <p>{words.empty}</p>}
      <ul>
        {items.map((d, i) => {
          const [first, ...rest] = sentences(d, words);
          const at = new Date(d.at);
          const result = d.declined ? words.declined : d.got ? words.got : words.missed;
          return (
            <li key={d.id}>
              <details open={i === 0 && !d.got}>
                <summary>
                  {d.declined ? <XCircle className="fair-missed" size={24} weight="bold" aria-hidden="true" /> : d.got
                    ? <CheckCircle className="fair-got" size={24} weight="fill" aria-hidden="true" />
                    : <Path className="fair-missed" size={24} weight="bold" aria-hidden="true" />}
                  <span><strong>{d.restaurant}</strong>{result}</span>
                  <time dateTime={d.at}>{isToday(at) ? clock(at) : at.toLocaleDateString(words.tag, { day: 'numeric', month: 'short' })}</time>
                </summary>
                <p className="fair-main">{first}</p>
                <p>{rest.join(' ')}</p>
                {d.method === 'scored' && <Places decision={d} words={words} />}
                <div className="fair-row">
                  <Listen text={[d.restaurant, result, first, ...rest].join('. ')} words={words} />
                  <Question decision={d} words={words} onAsked={onAsked} />
                </div>
              </details>
            </li>
          );
        })}
      </ul>

      <dl>
        <div><dt>{words.counts}</dt><dd>{words.countsText}</dd></div>
        <div><dt>{words.ignored}</dt><dd>{words.ignoredText}</dd></div>
      </dl>
    </section>
  );
};

export default FairDispatch;
