import type { ButtonHTMLAttributes } from 'react';

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'quiet';
  small?: boolean;
  busy?: boolean;
}

export const buttonClass = (variant: 'primary' | 'secondary' | 'quiet', small = false) =>
  `btn btn-${variant}${small ? ' btn-sm' : ''}`;

export function Button({ variant = 'primary', small, busy, className = '', onClick, ...props }: ButtonProps) {
  return (
    <button
      type="button"
      {...props}
      className={`${buttonClass(variant, small)} ${className}`.trim()}
      aria-busy={busy || undefined}
      onClick={busy ? (e) => e.preventDefault() : onClick}
    />
  );
}
