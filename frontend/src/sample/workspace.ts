/** Which customer's sample portfolio to show. Set once at sign-in, before `portfolio.ts` loads
 *  (the app is loaded after the gate); signing out reloads the page. Has no data of its own. */
const SHARES: Record<string, number> = { 'alder-health': 0.35 };
let share = 1;

export const setWorkspace = (tenantId: string) => {
  share = SHARES[tenantId] ?? 1;
};
/** Scales a sample headcount to the customer's size. */
export const sized = (n: number) => Math.round(n * share);
