import { useEffect, useRef } from 'react';

/** Keyboard behaviour of a pop-up: Escape closes it, Tab stays inside, and focus returns afterwards. */
export const useDialog = (onClose) => {
  const ref = useRef(null);
  const before = useRef(document.activeElement); // what had focus when the pop-up opened
  const close = useRef(onClose);
  close.current = onClose;

  useEffect(() => {
    if (!ref.current.contains(document.activeElement)) ref.current.querySelector('input, button')?.focus();

    const handleKeyDown = (event) => {
      if (event.key === 'Escape') close.current();
      if (event.key !== 'Tab') return;
      const items = [...ref.current.querySelectorAll('button:not(:disabled), a, input')];
      const edge = event.shiftKey ? items[0] : items.at(-1);
      if (document.activeElement === edge || !ref.current.contains(document.activeElement)) {
        event.preventDefault();
        (event.shiftKey ? items.at(-1) : items[0]).focus();
      }
    };
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('keydown', handleKeyDown);
      before.current?.focus();
    };
  }, []);

  return ref;
};
