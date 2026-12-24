import { ArrowRight, Loader2 } from 'lucide-react';

import { signIn as copy } from '../copy/auth';

const initials = (name: string) => name.split(' ').map((w) => w[0]).join('');

interface Props {
  /** The account being signed in, if one was picked. */
  picked: string | null;
  disabled: boolean;
  onPick: (account: string) => void;
}

/** The demo accounts, one click each. No password is involved, so there is none to leak. */
export function SavedAccounts({ picked, disabled, onPick }: Props) {
  return (
    <section aria-labelledby="saved-h">
      <h2 id="saved-h" className="label">{copy.saved}</h2>
      <ul className="flex flex-col gap-2.5">
        {copy.savedAccounts.map((a) => {
          const busy = picked === a.account;
          return (
            <li key={a.account}>
              <button
                type="button"
                disabled={disabled}
                aria-busy={busy || undefined}
                aria-label={`${a.name}, ${busy ? copy.busy : a.about}`}
                onClick={() => onPick(a.account)}
                className={`seal-target flex min-h-14 w-full items-center gap-3 rounded-md border border-control px-3 py-2 text-left transition-colors enabled:bg-paper enabled:hover:border-ink-3 enabled:hover:bg-sunken disabled:cursor-not-allowed ${busy ? 'bg-harbor-soft' : 'disabled:bg-line-2'}`}
              >
                <span aria-hidden="true" className="inline-flex h-9 w-9 flex-none items-center justify-center rounded-full bg-harbor-soft text-sm font-bold text-harbor-2">{initials(a.name)}</span>
                <span className="min-w-0 flex-1">
                  <span className="block font-semibold">{a.name}</span>
                  <span className="small block">{busy ? copy.busy : a.about}</span>
                </span>
                {busy ? (
                  <Loader2 size={18} aria-hidden="true" className="flex-none animate-spin text-harbor motion-reduce:animate-none" />
                ) : (
                  <ArrowRight size={18} aria-hidden="true" className="flex-none text-ink-3" />
                )}
              </button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
