import { useEffect, useState } from 'react';
import { send } from '../api';

// Shown only when the studio is reached through a tunnel that asks for a password.
export function Login({ onDone, onCancel }) {
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const submit = async event => {
    event.preventDefault();
    if (!password || busy) return;
    setBusy(true); setError('');
    try { await send('/api/login', { password }); onDone(); }
    catch (err) { setError(err.message); setBusy(false); }
  };
  useEffect(() => {
    const onKey = event => { if (event.key === 'Escape' && onCancel) onCancel(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onCancel]);
  return <div className="login-screen is-overlay" role="dialog" aria-modal="true" aria-label="Unlock the studio" onMouseDown={event => { if (event.target === event.currentTarget && onCancel) onCancel(); }}>
    <form className="login-card" onSubmit={submit}>
      <p className="eyebrow">Nocturne</p>
      <h1>Unlock the studio.</h1>
      <p className="login-sub">Anyone can look around. Painting is for people who have the password.</p>
      <label htmlFor="studio-password">Password</label>
      <input id="studio-password" type="password" autoComplete="current-password" autoFocus value={password} onChange={event => setPassword(event.target.value)} />
      {error && <p className="login-error" role="alert">{error}</p>}
      <button type="submit" disabled={!password || busy}>{busy ? 'Checking…' : 'Unlock'}</button>
      {onCancel && <button type="button" className="login-cancel" onClick={onCancel}>Keep browsing</button>}
    </form>
  </div>;
}
