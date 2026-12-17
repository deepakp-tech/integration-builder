import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';

import { overview, palette as copy } from '../copy/dashboard';
import { Badge } from './Badge';
import { Overlay } from './Overlay';

export interface Command {
  id: string;
  label: string;
  kind: string;
  to: string;
  sample: boolean;
}

export function PaletteDialog({ commands, onClose }: { commands: Command[]; onClose: () => void }) {
  const [query, setQuery] = useState('');
  const [active, setActive] = useState(0);
  const navigate = useNavigate();
  const q = query.trim().toLowerCase();
  const matches = commands.filter((c) => !q || c.label.toLowerCase().includes(q)).slice(0, 8);
  const go = (c: Command | undefined) => {
    if (!c) return;
    onClose();
    navigate(c.to);
  };
  return (
    <Overlay label={copy.label} onClose={onClose} variant="palette">
      <input
        data-autofocus
        className="input"
        role="combobox"
        aria-label={copy.input}
        aria-expanded="true"
        aria-controls="palette-list"
        aria-activedescendant={matches[active] ? `cmd-${matches[active].id}` : undefined}
        placeholder={copy.input}
        value={query}
        onChange={(e) => {
          setQuery(e.target.value);
          setActive(0);
        }}
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
            e.preventDefault();
            const step = e.key === 'ArrowDown' ? 1 : -1;
            setActive((a) => (a + step + matches.length) % Math.max(1, matches.length));
          }
          if (e.key === 'Enter') go(matches[active]);
        }}
      />
      <ul id="palette-list" role="listbox" aria-label={copy.label}>
        {matches.map((c, i) => (
          <li
            key={c.id}
            id={`cmd-${c.id}`}
            role="option"
            aria-selected={i === active}
            onMouseEnter={() => setActive(i)}
            onClick={() => go(c)}
            className={`flex cursor-pointer items-center gap-3 rounded-md px-3 py-2 text-sm ${i === active ? 'bg-harbor-soft' : ''}`}
          >
            <span className="flex-1 font-medium">{c.label}</span>
            <span className="small">{c.kind}</span>
            {c.sample && <Badge tone="idle">{overview.live.sample}</Badge>}
          </li>
        ))}
      </ul>
      {matches.length === 0 && <p role="status" className="small px-3 py-2">{copy.none}</p>}
    </Overlay>
  );
}

/** Cmd/Ctrl+K from anywhere. */
export function useShortcut(toggle: () => void) {
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        toggle();
      }
    };
    window.addEventListener('keydown', key);
    return () => window.removeEventListener('keydown', key);
  }, [toggle]);
}
