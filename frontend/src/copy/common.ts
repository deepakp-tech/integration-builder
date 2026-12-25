export const errors = {
  network: "We couldn't reach the server. Check your connection and try again.",
  unknown: 'Something went wrong. Try again.',
};

export const nav = {
  product: 'SaaS Manager',
  label: 'Main',
  openMenu: 'Open menu',
  closeMenu: 'Close menu',
  dashboard: 'Dashboard',
  savings: 'Savings',
  renewals: 'Renewals',
  people: 'People',
  myUsage: 'My usage',
  integrations: 'Integrations',
  connect: 'Connect an app',
  current: (app: string) => `${app} setup`,
  attention: (n: number) => `${n} need${n === 1 ? 's' : ''} attention`,
};

export const placeholder = {
  title: "This screen isn't built yet",
  notFoundTitle: "We couldn't find that page",
  back: 'Go to Dashboard',
};
