import { createContext, useContext } from 'react';

/** Whether the server offers demo accounts. */
export const DemoContext = createContext(false);
export const useDemo = () => useContext(DemoContext);

const KEY = 'demo-access';

/** The server says this only while signed out, so it is kept for a reload while signed in. It can't
 *  go stale: changing the setting restarts the server, which signs everyone out. */
export const rememberDemo = (on: boolean) => {
  try {
    localStorage.setItem(KEY, on ? '1' : '0');
  } catch {
    // storage blocked: known until the next reload
  }
};
export const recallDemo = () => {
  try {
    return localStorage.getItem(KEY) === '1';
  } catch {
    return false;
  }
};
