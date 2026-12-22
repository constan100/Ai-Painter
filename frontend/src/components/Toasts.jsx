import React, { createContext, useCallback, useContext, useMemo, useRef, useState } from 'react';

const ToastContext = createContext({ toast: () => {} });
export const useToast = () => useContext(ToastContext).toast;

export function ToastProvider({ children }) {
  const [items, setItems] = useState([]);
  const counter = useRef(0);
  const toast = useCallback((message, kind = 'info') => {
    const id = ++counter.current;
    setItems(current => [...current.slice(-3), { id, message, kind }]);
    setTimeout(() => setItems(current => current.filter(item => item.id !== id)), kind === 'error' ? 6500 : 3500);
  }, []);
  const value = useMemo(() => ({ toast }), [toast]);
  return <ToastContext.Provider value={value}>
    {children}
    <div className="toasts" role="status" aria-live="polite">
      {items.map(item => <div key={item.id} className={`toast toast-${item.kind}`}>{item.message}</div>)}
    </div>
  </ToastContext.Provider>;
}
