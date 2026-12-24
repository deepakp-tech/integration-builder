import { createContext, useContext } from 'react';

/** Whether the server offers demo access; null while still asking. Off without a provider. */
export const DemoContext = createContext<boolean | null>(false);
export const useDemo = () => useContext(DemoContext);
