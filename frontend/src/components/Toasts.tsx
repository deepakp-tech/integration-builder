import { X } from 'lucide-react';
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react';

import { toast as copy } from '../copy/dashboard';

export const TOAST_MS = 5000;
const Context = createContext<(message: string) => void>(() => undefined);
export const useToast = () => useContext(Context);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<{ id: number; message: string }[]>([]);
  const next = useRef(0);
  const timers = useRef<ReturnType<typeof setTimeout>[]>([]);
  const dismiss = useCallback((id: number) => setToasts((t) => t.filter((x) => x.id !== id)), []);
  const push = useCallback(
    (message: string) => {
      const id = ++next.current;
      setToasts((t) => [...t, { id, message }]);
      timers.current.push(setTimeout(() => dismiss(id), TOAST_MS));
    },
    [dismiss],
  );
  useEffect(() => {
    const pending = timers.current;
    return () => pending.forEach(clearTimeout);
  }, []);
  return (
    <Context.Provider value={push}>
      {children}
      <div aria-live="polite" role="log" className="fixed bottom-6 right-6 z-30 flex flex-col gap-2">
        {toasts.map((t) => (
          <div key={t.id} className="enter flex items-center gap-3 rounded-md bg-night px-4 py-3 text-sm text-paper shadow-lift">
            {t.message}
            <button type="button" className="sidebar-link rounded-sm p-1 text-night-text hover:text-paper" aria-label={copy.dismiss} onClick={() => dismiss(t.id)}>
              <X size={14} aria-hidden="true" />
            </button>
          </div>
        ))}
      </div>
    </Context.Provider>
  );
}
