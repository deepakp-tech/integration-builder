export const signIn = {
  title: 'Sign in to your workspace',
  lede: 'You only see the apps, people and connections of your own company.',
  email: 'Work email',
  password: 'Password',
  submit: 'Sign in',
  busy: 'Signing in…',
  emptyEmail: 'Enter your work email.',
  emptyPassword: 'Enter your password.',
  promise: 'Connect an app without writing code',
  points: [
    { title: 'Read only', body: 'Every create, edit or delete is blocked.' },
    { title: 'You approve twice', body: 'First what we will read, then the results.' },
    { title: 'Kept apart', body: "Other customers can't open your connections or their results." },
  ],
  demoAccounts: [
    { customer: 'northwind', label: 'Continue as Priya, Northwind' },
    { customer: 'alder-health', label: 'Continue as Tom, Alder Health' },
  ],
  demoNote: 'Demo with invented companies. No password needed. Switch customer to see that their connections stay separate.',
  prototype: 'Prototype with invented companies.',
};

export const account = {
  label: 'Your account',
  signOut: 'Sign out',
  switchCustomer: 'Switch customer',
};

export const demoKeyNote =
  'This is a shared demo. Use a test Calendly account, because other visitors to this customer can see the results.';
