import React from 'react';

const SITE = 'https://www.mehdihrairi.com';

// Credit and copyright. On the Studio page it floats over the bottom of the hero; elsewhere it closes the page.
export function Footer({ overlay = false }) {
  return <footer className={`site-footer ${overlay ? 'is-overlay' : ''}`}>
    <span className="foot-copy">&copy; {new Date().getFullYear()} Mehdi Hrairi. All rights reserved.</span>
    <a className="foot-credit" href={SITE} target="_blank" rel="noopener noreferrer" aria-label="Mehdi Hrairi, open the portfolio website">
      <span>Designed and built by <b>Mehdi Hrairi</b></span>
      <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9" /><path d="M3 12h18" /><path d="M12 3c2.6 2.7 3.9 5.7 3.9 9s-1.3 6.3-3.9 9c-2.6-2.7-3.9-5.7-3.9-9S9.4 5.7 12 3z" /></svg>
    </a>
  </footer>;
}
