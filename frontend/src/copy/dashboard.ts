export const sampleBanner = 'Sample data: shows how CloudEagle presents usage once apps are connected.';

export const overview = {
  title: 'Dashboard',
  lede: (found: number, sending: number) =>
    `${found} apps found in finance and sign-in records. ${sending} send people and usage data automatically.`,
  summary: {
    label: 'Explore sections',
    savingsTitle: 'Savings',
    savingsBody: (seats: number, monthly: string) => `${seats} unused seats (~${monthly}/month)`,
    savingsLink: 'View savings',
    renewalsTitle: 'Renewals',
    renewalsBody: (count: number, soonest: string) =>
      count > 0 ? `${count} renewing in 90 days · next: ${soonest}` : 'No renewals in 90 days',
    renewalsLink: 'View renewals',
    integrationsTitle: 'Integrations',
    integrationsBody: (live: number, total: number) =>
      total === 0 ? 'No connections built yet' : `${live} live of ${total} ${total === 1 ? 'connection' : 'connections'}`,
    integrationsLink: 'View integrations',
  },
  lookUp: 'Look up a person',
  connect: 'Connect an app',
  attention: 'Needs your attention',
  items: (n: number) => `${n} item${n === 1 ? '' : 's'}`,
  nothing: 'Nothing needs your attention',
  kpis: {
    label: 'Summary',
    connected: 'Apps connected',
    connectedNote: (live: boolean) => (live ? 'Including Calendly, live' : 'Calendly not connected'),
    active: 'Active people',
    activeNote: 'This week, each person counted once',
    unused: 'Unused licences',
    unusedNote: 'Not used in 30+ days. Calendly not included.',
    savings: 'Potential monthly savings',
    savingsNote: 'At sample prices. Calendly not included.',
    estimate: 'estimate',
  },
  trend: {
    title: 'People active across your apps',
    range: 'Weekly, last 12 weeks',
    note: (up: number, idle: number) =>
      `Up ${up} people since September. ${idle} people with access haven't used any app this week.`,
    access: (n: string) => `With access: ${n}`,
    point: (week: string, value: string, pct: number) => `Week of ${week}: ${value} active, ${pct}% of people with access`,
    label: 'Line chart of weekly active people',
  },
  mix: {
    title: (n: number) => `How your ${n} apps are doing`,
    hint: 'Select a status to filter the list below.',
    center: 'apps found',
    label: 'Apps by status',
  },
  groups: { healthy: 'Healthy', attention: 'Needs attention', setup: 'Needs setup', engineer: 'With an engineer' },
  apps: {
    title: 'All applications',
    tabs: 'Filter applications',
    all: 'All',
    search: 'Search apps',
    searchLabel: 'Search applications',
    department: 'Department',
    usage: 'Usage level',
    levels: { high: 'High use', medium: 'Medium use', low: 'Low use', none: 'No data yet' },
    columns: { app: 'Application', connection: 'Connection', people: 'People', active: 'Active, 30 days', updated: 'Last update', action: 'Action' },
    estimated: 'estimated',
    noData: 'No data yet',
    empty: (q: string) => (q ? `No apps match “${q}”` : 'No apps match these filters'),
    emptyNote: "Check the spelling, or connect it if it isn't in your list yet.",
    clear: 'Clear search',
    showing: (n: number, of: number) => `Showing ${n} of ${of} apps`,
  },
  savings: {
    title: 'Savings opportunities',
    note: 'Seats with no use in 30 days or more.',
    row: (n: number, cost: string) => `${n} seats unused 30+ days, ~${cost}/month`,
    liveRow: (n: number) => `${n} ${n === 1 ? 'member' : 'members'} with no meetings in 30 days (estimate). Seat price not known.`,
    review: 'Review',
    reviewName: (app: string) => `Review ${app}`,
    calendlyConnect: 'Connect to see live data',
    calendlyNone: 'No unused seats found (estimate).',
    calendlyUnknown: "Unused seats can't be worked out from what this connection could read.",
    peopleTitle: (app: string) => `${app}: unused for 30+ days`,
    livePeople: "The live connection doesn't list who these people are yet.",
  },
  renewals: {
    title: 'Renewals in the next 90 days',
    note: 'Colour and shape show how much of each licence is used.',
    empty: 'No renewals in the next 90 days',
    health: { good: 'Well used', fair: 'Partly used', poor: 'Little used' },
    in: (days: number) => `in ${days} days`,
    label: 'Timeline of renewals',
  },
  drawer: {
    close: 'Close',
    trend: 'Usage trend',
    trendLabel: (app: string) => `Weekly active people in ${app}`,
    licences: 'Licences',
    licencesLabel: (app: string) => `Licence breakdown for ${app}`,
    top: 'Top users',
    days: (n: number) => `${n} of 30 days`,
    renewal: 'Renewal date',
    noRenewal: 'Not known',
    status: 'Connection status',
    noData: 'No data yet',
    noDataNote: "This app isn't connected, so there is nothing to show. That isn't the same as unused.",
  },
  live: {
    badge: 'Live',
    sample: 'Sample',
    connect: 'Connect to see live data',
    loading: 'Checking for live data',
    failed: "Couldn't read live data",
    notKnown: 'Not known',
    members: 'Members',
    active: 'Active in 30 days',
    coverage: 'Coverage',
    full: 'Whole organization',
    partial: 'Part of your organization',
    noTrend: 'The live connection has no usage history yet.',
    state: 'Healthy',
  },
};

export const placeholderPerson = "We couldn't find that person";

export const person = {
  find: 'Find a person',
  placeholder: 'Name or email',
  noMatch: (q: string) => `No one matches “${q}”. Try part of their email.`,
  meta: (title: string, team: string, manager: string, email: string) => `${title}, ${team} team. Reports to ${manager}. ${email}`,
  summary: { label: 'Summary', access: 'Apps with access', used: 'Used in last 30 days', unused: 'Not used in 30 days', unknown: 'No data yet', unknownNote: 'Apps not connected, not counted as unused' },
  unusedNote: (first: string) => `Their licence may be free to reassign. Check with ${first} or their manager first.`,
  export: 'Export for review',
  inactive: 'Possibly inactive everywhere',
  inactiveNote: 'No use in the last 30 days in any app that reports data. Apps without data are not counted.',
  joinedTitle: (first: string, date: string) => `${first} joined on ${date}`,
  joinedNote: "There's only a week of activity so far.",
  bars: { title: 'Days active in each app', note: 'Last 30 days. Hover or focus an app for details.', label: 'Days active in each app' },
  calendar: { title: 'Activity by day', note: 'Number of apps used each day, last 30 days', label: (name: string) => `Calendar of daily app use for ${name} over the last 30 days`, apps: (n: number) => `${n} ${n === 1 ? 'app' : 'apps'} used`, none: 'None', many: '5 or more apps' },
  table: { title: (first: string) => `${first}'s apps`, app: 'Application', access: 'Access', last: 'Last used', status: 'Status', how: 'How we know' },
  footnote: 'Usage shows whether someone used an app on a given day, never what they did in it.',
  status: { none: 'No data yet', unused: 'Not used in 30 days', regular: 'Regular use', occasional: 'Occasional use' },
  detail: {
    unknown: (app: string) => `${app}: no data yet, because this app isn't connected. It isn't counted as unused.`,
    known: (app: string, days: number, last: string, how: string) => `${app}: active on ${days} of the last 30 days. Last used ${last.toLowerCase()}. ${how}.`,
  },
  calendlyLive: 'Per-person use not available yet',
};

/** An employee's own page. */
export const myUsage = {
  title: 'My usage',
  meta: (name: string, title: string, team: string, email: string) => `${name}. ${title}, ${team} team. ${email}`,
  apps: 'My apps',
  none: "We don't have any usage to show for you yet",
};

export const toast = {
  verified: (role: 'admin' | 'user') => `Connection verified: ${role === 'admin' ? 'admin' : 'regular user'} key`,
  planSealed: 'Plan approved and sealed',
  resultsSealed: 'Results approved and sealed',
  held: 'This connection is held for an engineer',
  dismiss: 'Dismiss',
};

export const palette = {
  open: 'Search',
  shortcut: '⌘K',
  label: 'Command palette',
  input: 'Search pages, apps and people',
  page: 'Page',
  apps: 'App',
  people: 'Person',
  action: 'Action',
  dashboard: 'Dashboard',
  savings: 'Savings',
  renewals: 'Renewals',
  integrations: 'Integrations',
  connect: 'Connect an app',
  none: 'Nothing matches',
};

export const savingsPage = {
  title: 'Savings',
  lede: 'Unused licences and potential monthly savings across your apps.',
  total: {
    label: 'Potential savings',
    monthly: 'Potential monthly savings',
    note: 'An estimate at sample prices. Calendly not included.',
    yearly: 'Potential yearly savings',
    yearlyNote: 'The monthly figure times 12.',
    seats: 'Unused licences',
    seatsNote: 'Not used in 30+ days.',
  },
};

export const renewalsPage = {
  title: 'Renewals',
  lede: 'Upcoming contract renewals in the next 90 days, paired with current seat use.',
  tableTitle: 'Upcoming renewals',
  value: {
    label: 'Yearly value renewing in the next 90 days',
    note: (apps: number) => `${apps} ${apps === 1 ? 'app' : 'apps'}: seats times sample price times 12. Calendly not included.`,
    missing: (apps: number) => `${apps} more not counted, because the seats or price aren't known.`,
  },
  notKnown: 'Not known',
  columns: {
    app: 'Application',
    date: 'Renewal date',
    days: 'Time left',
    usage: 'Active / seats',
    value: 'Yearly value (estimate)',
    health: 'Usage level',
    action: 'Action',
  },
  review: 'Review',
};

export const integrationsPage = {
  title: 'Integrations',
  lede: 'Connections built and tested with your apps, including sample runs.',
  connect: 'Connect an app',
  loading: 'Loading integrations',
  emptyTitle: 'No integrations yet',
  emptyBody: 'Connect an app to start reading live people and usage data.',
  columns: {
    app: 'Application',
    status: 'Status',
    source: 'Source',
    lastRun: 'Last run',
    actions: 'Links',
  },
  finished: 'Finished',
  sourceAi: 'AI-generated',
  sourceEngineer: 'Engineer-corrected',
  resultsLink: 'View results',
  continueLink: 'Open setup',
  technicalLink: 'Technical details',
  status: {
    NEW: 'Starting',
    INGESTING: 'Reading documentation',
    NEEDS_SPEC: 'Needs documentation',
    PROFILING: 'Building plan',
    VERIFYING: 'Checking plan',
    AWAITING_PLAN_APPROVAL: 'Waiting for plan approval',
    TESTING: 'Testing safely',
    AWAITING_RESULTS_APPROVAL: 'Waiting for results approval',
    READY: 'Live',
    FAILED: 'Needs attention',
    PAUSED_AUTH: 'Paused for access key',
    PAUSED_PERMISSION: 'Paused for permission',
    HELD_FOR_REVIEW: 'Held for an engineer',
    NEEDS_REVIEW: 'Needs engineer review',
  } as Record<string, string>,
};

export const tour = {
  label: 'Quick tour',
  skip: 'Skip tour',
  next: 'Next',
  done: 'Done',
  count: (i: number, n: number) => `${i} of ${n}`,
  steps: [
    { target: 'kpis', title: 'The numbers that matter', body: 'Apps connected, people active and seats going unused.' },
    { target: 'savings', title: 'Where money is leaking', body: 'Review each app to see who holds an unused seat.' },
    { target: 'apps', title: 'Every app in one list', body: 'Search, filter, and select a row for detail.' },
    { target: 'connect', title: 'Make it real', body: 'Connect an app to replace sample data with your own.' },
  ],
};

export const safety = {
  button: 'Try to change data',
  note: 'Asks the safety layer to send a change. Watch it get blocked.',
  never: 'Never sent',
};
