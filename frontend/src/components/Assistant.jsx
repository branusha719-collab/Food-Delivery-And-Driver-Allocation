import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Link, matchPath, useLocation } from 'react-router-dom';
import { AnimatePresence, motion } from 'motion/react';
import { ArrowClockwise, ArrowUp, CaretRight, WarningCircle, X } from '@phosphor-icons/react';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';
import { askAssistant } from '../services/api';
import { contextFor, orderLinks, recentTurns, suggestionsFor, tidyAnswer } from '../lib/assistant';
import Mascot from './Mascot';
import './Assistant.css';

export const OPEN_ASSISTANT = 'foodgy-open-assistant';

const EASE = [0.22, 1, 0.36, 1];
const PHONE = '(max-width: 640px)';

const useIsPhone = () => {
  const [phone, setPhone] = useState(() => window.matchMedia(PHONE).matches);
  useEffect(() => {
    const query = window.matchMedia(PHONE);
    const update = () => setPhone(query.matches);
    query.addEventListener('change', update);
    return () => query.removeEventListener('change', update);
  }, []);
  return phone;
};

/** What the person is looking at, so "where is it?" means this order. */
const usePageContext = () => {
  const { pathname } = useLocation();
  const order = pathname === '/order/checkout' ? null : matchPath('/order/:id', pathname);
  const restaurant = matchPath('/restaurant/:id', pathname);
  return { orderId: order?.params.id, restaurantId: restaurant?.params.id };
};

const Typing = () => (
  <motion.div className="chat-bubble chat-reply chat-typing" aria-hidden="true"
    initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>
    <Mascot talking /><i /><i /><i />
  </motion.div>
);

const Message = ({ message, onRetry, onLeave }) => (
  <motion.div className={`chat-row chat-row-${message.from}`}
    initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3, ease: EASE }}>
    {message.from === 'error' ? (
      <div className="chat-error">
        <WarningCircle size={18} weight="fill" />
        <div>
          <p>{message.text}</p>
          <button className="chat-retry" onClick={() => onRetry(message)}><ArrowClockwise size={14} weight="bold" /> Try again</button>
        </div>
      </div>
    ) : (
      <p className={`chat-bubble chat-${message.from}`}>{message.text}</p>
    )}
    {message.orders?.length > 0 && (
      <ul className="chat-orders">
        {message.orders.map((order) => (
          <li key={order.id}>
            <Link to={`/order/${order.id}`} onClick={onLeave}>
              <span><strong>{order.restaurant}</strong>Order {order.code}, {order.status.toLowerCase()}</span>
              <CaretRight size={16} weight="bold" />
            </Link>
          </li>
        ))}
      </ul>
    )}
  </motion.div>
);

const Panel = ({ phone, page, chat, onClose, onSignIn }) => {
  const { user } = useAuth();
  const { messages, busy, send, retry } = chat;
  const [draft, setDraft] = useState('');
  const panelRef = useRef(null);
  const inputRef = useRef(null);
  const endRef = useRef(null);

  // Move into the panel when it opens. On a phone that is the panel itself, so the keyboard stays down.
  useEffect(() => { (phone ? panelRef : inputRef).current?.focus(); if (!inputRef.current) panelRef.current?.focus(); }, []);

  useEffect(() => {
    if (!phone) return undefined;
    document.body.style.overflow = 'hidden';
    return () => { document.body.style.overflow = ''; };
  }, [phone]);

  useEffect(() => {
    const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (messages.length) endRef.current?.scrollIntoView({ block: 'end', behavior: still ? 'auto' : 'smooth' });
  }, [messages.length, busy]);

  const handleKeyDown = (event) => {
    if (event.key === 'Escape') { event.stopPropagation(); onClose(); }
    if (event.key !== 'Tab' || !phone) return; // the full-screen sheet keeps focus inside
    const items = [...panelRef.current.querySelectorAll('button:not(:disabled), a, textarea')];
    const edge = event.shiftKey ? items[0] : items.at(-1);
    if (document.activeElement === edge || (event.shiftKey && document.activeElement === panelRef.current)) {
      event.preventDefault();
      (event.shiftKey ? items.at(-1) : items[0]).focus();
    }
  };

  const submit = (event) => {
    event?.preventDefault();
    if (busy || draft.trim().length < 2) return;
    send(draft.trim());
    setDraft('');
    inputRef.current?.focus();
  };

  const ask = (question) => {
    send(question);
    (phone ? panelRef : inputRef).current?.focus();
  };

  return (
    <motion.section ref={panelRef} id="assistant" className="chat-panel" role="dialog" aria-modal={phone || undefined}
      aria-labelledby="assistant-title" tabIndex={-1} onKeyDown={handleKeyDown}
      initial={phone ? { y: '100%' } : { opacity: 0, y: 24, scale: 0.96 }}
      animate={phone ? { y: 0 } : { opacity: 1, y: 0, scale: 1 }}
      exit={phone ? { y: '100%' } : { opacity: 0, y: 16, scale: 0.97 }}
      transition={{ duration: 0.32, ease: EASE }}>
      <div className="chat-head">
        <span className="chat-head-face"><Mascot talking={busy} /></span>
        <div>
          <h2 id="assistant-title">Ask Foodgy</h2>
          <p>{page.orderId ? 'About this order' : page.restaurantId ? 'About this menu and your orders' : 'About your orders and restaurants'}</p>
        </div>
        <button className="chat-close" aria-label="Close assistant" onClick={onClose}><X size={20} weight="bold" /></button>
      </div>

      {!user ? (
        <div className="chat-signin">
          <span className="chat-mark" aria-hidden="true"><Mascot watching /></span>
          <h3>Sign in to ask a question</h3>
          <p>Answers come from your own orders, so the assistant needs to know who you are.</p>
          <button className="btn-primary" onClick={onSignIn}>Sign in</button>
        </div>
      ) : (
        <>
          <div className="chat-messages">
            {messages.length === 0 && (
              <div className="chat-start">
                <span className="chat-start-face"><Mascot watching /></span>
                <h3>Hi {user.name.split(' ')[0]}, what would you like to know?</h3>
                <ul>
                  {suggestionsFor(page).map((question, index) => (
                    <motion.li key={question} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}
                      transition={{ delay: 0.1 + index * 0.06, duration: 0.35, ease: EASE }}>
                      <button onClick={() => ask(question)}>{question}<CaretRight size={16} weight="bold" /></button>
                    </motion.li>
                  ))}
                </ul>
              </div>
            )}
            {messages.map((message) => <Message key={message.id} message={message} onRetry={retry} onLeave={onClose} />)}
            <AnimatePresence>{busy && <Typing />}</AnimatePresence>
            <div ref={endRef} />
          </div>
          <form className="chat-form" onSubmit={submit}>
            <textarea ref={inputRef} rows={1} maxLength={600} value={draft} aria-label="Your question"
              placeholder="Ask a question" onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) submit(e); }} />
            <button type="submit" aria-label="Send question" disabled={busy || draft.trim().length < 2}>
              <ArrowUp size={20} weight="bold" />
            </button>
          </form>
          <p className="chat-note">Answers use your orders and the live menus. Allergies? Ask the restaurant directly.</p>
        </>
      )}
      <p className="chat-live" aria-live="polite">{busy ? 'Looking that up' : messages.at(-1)?.from !== 'user' ? messages.at(-1)?.text : ''}</p>
    </motion.section>
  );
};

/** One conversation. It is cleared when a different person signs in. */
const useChat = (page, userId) => {
  const [messages, setMessages] = useState([]);
  const [busy, setBusy] = useState(false);
  const session = useRef(0);
  const nextId = useRef(0);
  const shown = useRef([]);
  shown.current = messages;

  useEffect(() => {
    session.current += 1;
    setMessages([]);
    setBusy(false);
  }, [userId]);

  const post = async (question, context) => {
    const current = session.current;
    const add = (message) => {
      if (current !== session.current) return;
      setMessages((list) => [...list, { id: nextId.current++, ...message }]);
      setBusy(false);
    };
    setBusy(true);
    try {
      const data = await askAssistant(question, { ...context, history: recentTurns(shown.current) });
      add({
        from: 'reply',
        text: tidyAnswer(data.answer) || "I don't have an answer for that.",
        orders: orderLinks(question, data.observedFacts, context.orderId),
      });
    } catch (error) {
      const text = error.status === 429 ? 'That was a lot of questions at once. Wait a few seconds and try again.' : error.message;
      add({ from: 'error', text, question, context });
    }
  };

  const send = (question) => {
    setMessages((list) => [...list.filter((m) => m.from !== 'error'), { id: nextId.current++, from: 'user', text: question }]);
    post(question, contextFor(question, page));
  };
  const retry = (failed) => {
    setMessages((list) => list.filter((m) => m.id !== failed.id));
    post(failed.question, failed.context);
  };
  return { messages, busy, send, retry };
};

const Assistant = () => {
  const { user, openSignIn } = useAuth();
  const cart = useCart();
  const page = usePageContext();
  const phone = useIsPhone();
  const chat = useChat(page, user?.id);
  const [open, setOpen] = useState(false);
  const buttonRef = useRef(null);
  const resume = useRef(false); // open again once the person has signed in

  const close = useCallback(() => {
    setOpen(false);
    requestAnimationFrame(() => buttonRef.current?.focus());
  }, []);

  useEffect(() => {
    if (user && resume.current) setOpen(true);
    resume.current = false;
  }, [user]);

  // Other parts of a page can open the assistant too, such as "Get help" on an order.
  useEffect(() => {
    const show = () => setOpen(true);
    window.addEventListener(OPEN_ASSISTANT, show);
    return () => window.removeEventListener(OPEN_ASSISTANT, show);
  }, []);

  const signIn = () => {
    resume.current = true;
    setOpen(false);
    openSignIn();
  };

  const aboveCart = Boolean(page.restaurantId) && cart.count > 0;
  return (
    <>
      <motion.button ref={buttonRef} className={`chat-button ${aboveCart ? 'above-cart' : ''}`} hidden={open && phone}
        aria-expanded={open} aria-controls="assistant" onClick={() => (open ? close() : setOpen(true))}
        initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ type: 'spring', stiffness: 380, damping: 24, delay: 0.3 }}>
        <span className="chat-invite">{open ? 'Close' : 'Ask Foodgy'}</span>
        <span className="chat-face" aria-hidden="true">{open ? <X size={26} weight="bold" /> : <Mascot watching />}</span>
      </motion.button>
      <AnimatePresence>
        {open && <Panel key="panel" phone={phone} page={page} chat={chat} onClose={close} onSignIn={signIn} />}
      </AnimatePresence>
    </>
  );
};

export default Assistant;
