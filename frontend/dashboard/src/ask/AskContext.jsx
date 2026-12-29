import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { useAuth } from "../auth/AuthContext.jsx";
import { askAssistant } from "../api/insights.js";
import { recentTurns, sourceLabel, tidyAnswer } from "../lib/insights.js";

// Lives above the routes, so the conversation stays while moving between pages.
const AskCtx = createContext(null);
export const useAsk = () => useContext(AskCtx);

export function AskProvider({ children }) {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState([]);
  const [busy, setBusy] = useState(false);
  const session = useRef(0);
  const nextId = useRef(0);
  const shown = useRef([]);
  shown.current = messages;
  const inputRef = useRef(null);
  const opener = useRef(null);

  // A different account must not see the last one's questions.
  useEffect(() => {
    session.current += 1;
    setOpen(false); setMessages([]); setBusy(false);
  }, [user?.id]);

  const show = useCallback(() => {
    opener.current = document.activeElement;
    setOpen(true);
  }, []);
  const close = useCallback(() => {
    setOpen(false);
    // The button that opened it may be gone if the page changed since.
    (opener.current?.isConnected ? opener.current : document.querySelector(".ask-button"))?.focus();
  }, []);

  useEffect(() => {
    if (!open) return undefined;
    inputRef.current?.focus();
    const onKey = (e) => { if (e.key === "Escape") close(); };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, close]);

  const post = useCallback(async (question) => {
    const current = session.current;
    const add = (message) => {
      if (current !== session.current) return;
      setMessages((list) => [...list, { id: nextId.current++, ...message }]);
      setBusy(false);
    };
    setBusy(true);
    try {
      const data = await askAssistant(question, recentTurns(shown.current));
      add({ from: "reply", text: tidyAnswer(data.answer) || "I don't have an answer for that.", source: sourceLabel(data.providerUsed) });
    } catch (e) {
      add({ from: "error", text: e.status === 429 ? "That was a lot of questions at once. Wait a few seconds and try again." : e.message, question });
    }
  }, []);

  const send = useCallback((question) => {
    setMessages((list) => [...list.filter((m) => m.from !== "error"), { id: nextId.current++, from: "user", text: question }]);
    post(question);
  }, [post]);
  const retry = useCallback((failed) => {
    setMessages((list) => list.filter((m) => m.id !== failed.id));
    post(failed.question);
  }, [post]);

  const value = useMemo(
    () => ({ open, close, toggle: open ? close : show, messages, busy, send, retry, inputRef }),
    [open, close, show, messages, busy, send, retry]
  );
  return <AskCtx.Provider value={value}>{children}</AskCtx.Provider>;
}
