import { useEffect, useRef, useState } from "react";
import { ArrowClockwise, ArrowUp, CaretRight, WarningCircle, X } from "@phosphor-icons/react";
import { useAuth } from "../auth/AuthContext.jsx";
import { useAsk } from "./AskContext.jsx";
import Mascot from "../components/Mascot.jsx";

const SUGGESTIONS = {
  admin: ["How many orders are in progress?", "How many deliveries were late?", "Which restaurants are rated best?"],
  restaurant: ["How are my orders doing?", "Which dishes are on my menu?", "How is my restaurant rated?"],
};

/** A side panel, so the page it is asked about stays readable. Replies are plain text. */
export default function AskPanel() {
  const { user } = useAuth();
  const { open, close, messages, busy, send, retry, inputRef } = useAsk();
  const [draft, setDraft] = useState("");
  const listRef = useRef(null);

  useEffect(() => { listRef.current?.scrollTo({ top: listRef.current.scrollHeight }); }, [messages.length, busy, open]);

  const submit = (e) => {
    e.preventDefault();
    if (busy || draft.trim().length < 2) return;
    send(draft.trim()); setDraft("");
  };
  const last = messages.at(-1);

  return (
    <div id="ask" className={open ? "ask open" : "ask"} role="dialog" aria-labelledby="ask-title">
      <div className="ask-head">
        <span className="ask-face"><Mascot talking={busy} /></span>
        <div><h2 id="ask-title">Ask Foodgy</h2><p>{user?.role === "admin" ? "About orders and restaurants" : "About your orders and menu"}</p></div>
        <button className="icon-btn" aria-label="Close" onClick={close}><X size={20} weight="bold" /></button>
      </div>

      <div className="ask-list" ref={listRef}>
        {!messages.length && (
          <div className="ask-start">
            <span className="ask-face ask-face-big"><Mascot watching={open} /></span>
            <h3>What would you like to know?</h3>
            {(SUGGESTIONS[user?.role] ?? SUGGESTIONS.restaurant).map((q) => (
              <button key={q} onClick={() => { send(q); inputRef.current?.focus(); }}>{q}<CaretRight size={16} weight="bold" /></button>
            ))}
          </div>
        )}
        {messages.map((m) => (
          m.from === "error" ? (
            <div key={m.id} className="alert ask-error">
              <WarningCircle size={18} weight="fill" aria-hidden="true" />
              <div><p>{m.text}</p><button className="btn" onClick={() => { retry(m); inputRef.current?.focus(); }}><ArrowClockwise size={16} weight="bold" aria-hidden="true" />Try again</button></div>
            </div>
          ) : (
            <div key={m.id} className={`ask-msg ask-${m.from}`}>
              <p>{m.text}</p>
              {m.source && <small>Written by: {m.source}</small>}
            </div>
          )
        ))}
        {busy && <div className="ask-msg ask-reply ask-typing" aria-hidden="true"><i /><i /><i /></div>}
      </div>

      <form className="ask-form" onSubmit={submit}>
        <textarea ref={inputRef} rows={1} maxLength={600} aria-label="Your question" placeholder="Ask a question" value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) submit(e); }} />
        <button className="btn btn-primary" aria-label="Send question" disabled={busy || draft.trim().length < 2}><ArrowUp size={20} weight="bold" /></button>
      </form>
      <p className="sr-only" aria-live="polite">{busy ? "Looking that up" : last && last.from !== "user" ? last.text : ""}</p>
    </div>
  );
}
