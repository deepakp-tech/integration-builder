import { useEffect, useRef, type ReactNode } from 'react';

const FOCUSABLE = 'button:not([disabled]), [href], input:not([disabled]), select, textarea, [tabindex]:not([tabindex="-1"])';

interface Props {
  label: string;
  onClose: () => void;
  children: ReactNode;
  variant: 'drawer' | 'palette';
}

/** A modal dialog: focus moves in and stays in, Esc closes, focus returns where it was. */
export function Overlay({ label, onClose, children, variant }: Props) {
  const panel = useRef<HTMLDivElement>(null);
  const close = useRef(onClose);
  useEffect(() => {
    close.current = onClose;
  });
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    const node = panel.current!;
    (node.querySelector<HTMLElement>('[data-autofocus]') ?? node.querySelector<HTMLElement>(FOCUSABLE) ?? node).focus();
    const key = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        close.current();
        return;
      }
      if (e.key !== 'Tab') return;
      const items = [...node.querySelectorAll<HTMLElement>(FOCUSABLE)];
      if (!items.length) return e.preventDefault();
      const first = items[0];
      const last = items[items.length - 1];
      const inside = node.contains(document.activeElement);
      if (e.shiftKey && (document.activeElement === first || !inside)) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && (document.activeElement === last || !inside)) {
        e.preventDefault();
        first.focus();
      }
    };
    document.addEventListener('keydown', key);
    return () => {
      document.removeEventListener('keydown', key);
      before?.focus?.();
    };
  }, []);
  const drawer = variant === 'drawer';
  return (
    <div
      className={`fixed inset-0 z-20 flex ${drawer ? 'justify-end' : 'items-start justify-center pt-24'}`}
    >
      <div aria-hidden="true" className="absolute inset-0 bg-night opacity-40" onClick={onClose} />
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-label={label}
        tabIndex={-1}
        className={`enter relative flex flex-col overflow-auto bg-paper shadow-lift ${drawer ? 'h-full w-drawer max-w-full gap-6 p-6' : 'max-h-palette w-palette max-w-full gap-2 rounded-lg p-3'}`}
      >
        {children}
      </div>
    </div>
  );
}
