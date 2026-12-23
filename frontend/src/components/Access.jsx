import { createContext, useContext } from 'react';

// Who is looking: a visitor (not signed in, may browse the examples) or the studio being offline (PC off).
export const AccessContext = createContext({ visitor: false, offline: false, checking: false, unlock: () => {} });
export const useAccess = () => useContext(AccessContext);
