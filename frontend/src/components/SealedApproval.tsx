import { motion, useReducedMotion } from 'framer-motion';
import { Check } from 'lucide-react';

import { Button } from './Button';

interface Props {
  label: string;
  busyLabel: string;
  sealedLabel: string;
  sealed: boolean;
  busy?: boolean;
  disabled?: boolean;
  onApprove: () => void;
}

/** An approval button that turns into a seal once the server has recorded the approval. */
export function SealedApproval({ label, busyLabel, sealedLabel, sealed, busy, disabled, onApprove }: Props) {
  const still = useReducedMotion();
  if (sealed) {
    return (
      <motion.div
        role="status"
        className="inline-flex h-11 items-center gap-2 rounded-md border border-moss-line bg-moss-soft px-4 font-semibold text-moss-ink"
        initial={still ? false : { scale: 0.94, opacity: 0.5 }}
        animate={{ scale: 1, opacity: 1 }}
        transition={{ duration: still ? 0 : 0.3, ease: [0.2, 0.7, 0.2, 1] }}
      >
        <Check size={18} aria-hidden="true" />
        {sealedLabel}
      </motion.div>
    );
  }
  return (
    <Button busy={busy} disabled={disabled} onClick={onApprove}>
      {busy ? busyLabel : label}
    </Button>
  );
}
