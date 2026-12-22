import React, { useEffect, useRef, useState } from 'react';

export function Lightbox({ src, alt, onClose, onPrev, onNext }) {
  const [zoomed, setZoomed] = useState(false);
  const closeRef = useRef(null);
  useEffect(() => {
    const previous = document.activeElement;
    closeRef.current?.focus();
    document.body.style.overflow = 'hidden';
    const onKey = event => {
      if (event.key === 'Escape') onClose();
      else if (event.key === 'ArrowLeft') onPrev?.();
      else if (event.key === 'ArrowRight') onNext?.();
      else if (event.key === 'Tab') { event.preventDefault(); closeRef.current?.focus(); }
    };
    window.addEventListener('keydown', onKey);
    return () => { window.removeEventListener('keydown', onKey); document.body.style.overflow = ''; previous?.focus?.(); };
  }, [onClose, onPrev, onNext]);
  return <div className="lightbox" role="dialog" aria-modal="true" aria-label={alt || 'Painting'} onClick={event => { if (event.target === event.currentTarget) onClose(); }}>
    <button ref={closeRef} type="button" className="lightbox-close" onClick={onClose} aria-label="Close full-screen view">✕</button>
    {onPrev && <button type="button" className="lightbox-nav prev" onClick={onPrev} aria-label="Previous painting">‹</button>}
    <div className={`lightbox-stage ${zoomed ? 'zoomed' : ''}`}><img src={src} alt={alt} onClick={() => setZoomed(value => !value)} draggable="false" /></div>
    {onNext && <button type="button" className="lightbox-nav next" onClick={onNext} aria-label="Next painting">›</button>}
    <p className="lightbox-hint">{zoomed ? 'Click to fit the screen' : 'Click to zoom'} · Esc to close{onPrev || onNext ? ' · ← → to browse' : ''}</p>
  </div>;
}
