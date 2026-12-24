// The theme points at the variables in src/styles/tokens.css. `colors` replaces (not extends)
// Tailwind's, so the default palette is gone.
const colour = (name) => `var(--${name})`;
const names = [
  'ink', 'ink-2', 'ink-3', 'line', 'line-2', 'canvas', 'paper', 'sunken', 'night', 'night-2',
  'night-3', 'night-text', 'control', 'harbor', 'harbor-2', 'harbor-soft', 'harbor-line',
  'brand-1', 'brand-2', 'brand-3', 'accent', 'moss', 'moss-soft', 'moss-ink', 'moss-line',
  'ochre', 'ochre-soft', 'ochre-ink', 'ochre-line', 'brick', 'brick-soft', 'brick-ink', 'brick-line',
];

/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    colors: {
      transparent: 'transparent',
      current: 'currentColor',
      ...Object.fromEntries(names.map((n) => [n, colour(n)])),
    },
    borderRadius: { none: '0', safety: '6px', sm: colour('r-sm'), md: colour('r-md'), lg: colour('r-lg'), full: '999px' },
    boxShadow: { none: 'none', card: colour('card'), lift: colour('lift'), focus: colour('focus') },
    fontFamily: { sans: colour('sans'), mono: colour('mono') },
    extend: {
      backgroundImage: { brand: colour('brand'), 'brand-night': colour('brand-night') },
      fontSize: {
        hero: ['44px', { lineHeight: '52px', letterSpacing: '-.02em' }],
        figure: ['30px', { lineHeight: '38px', letterSpacing: '-.02em' }],
      },
      width: { sidebar: '232px', drawer: '440px', palette: '560px', tip: '300px' },
      maxHeight: { palette: '480px' },
      gridTemplateColumns: { bars: '150px 1fr 96px', timeline: '150px 1fr 110px', 'timeline-narrow': 'minmax(0, 1fr) 64px 76px' },
      maxWidth: { plan: '860px', calendar: '280px', 20: '80px' },
      flex: { main: '999 1 540px', side: '1 1 300px', half: '1 1 260px' },
      height: { hair: '3px' },
      borderWidth: { 3: '3px' },
      transitionDuration: { 1: colour('dur-1'), 2: colour('dur-2'), 3: colour('dur-3') },
      transitionTimingFunction: { token: colour('ease') },
    },
  },
  plugins: [],
};
