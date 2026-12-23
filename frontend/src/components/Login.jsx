import { useEffect, useState } from 'react';
import { send } from '../api';
import { t } from '../i18n';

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
  return <div className="login-screen is-overlay" role="dialog" aria-modal="true" aria-label={t('login.aria')} onMouseDown={event => { if (event.target === event.currentTarget && onCancel) onCancel(); }}>
    <form className="login-card" onSubmit={submit}>
      <p className="eyebrow">Nocturne</p>
      <h1>{t('login.title')}</h1>
      <p className="login-sub">{t('login.sub')}</p>
      <label htmlFor="studio-password">{t('login.password')}</label>
      <input id="studio-password" type="password" autoComplete="current-password" autoFocus value={password} onChange={event => setPassword(event.target.value)} />
      {error && <p className="login-error" role="alert">{error}</p>}
      <button type="submit" disabled={!password || busy}>{busy ? t('login.checking') : t('login.unlock')}</button>
      {onCancel && <button type="button" className="login-cancel" onClick={onCancel}>{t('login.cancel')}</button>}
    </form>
  </div>;
}
