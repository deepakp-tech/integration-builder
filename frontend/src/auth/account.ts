import { createContext, useContext } from 'react';

import type { Account } from '../api/types';

export const AccountContext = createContext<Account | null>(null);
/** The signed-in account; null only where a screen is rendered without the gate (tests). */
export const useAccount = () => useContext(AccountContext);
