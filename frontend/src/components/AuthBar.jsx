import { useState } from 'react';
import { requestOtp, verifyOtp } from '../api';
import { translate } from '../i18n';

export default function AuthBar({ lang, authUser, onAuthSuccess, onLogout }) {
  const t = (key, vars) => translate(lang, key, vars);
  const [expanded, setExpanded] = useState(false);
  const [phone, setPhone] = useState('+919826011101');
  const [name, setName] = useState('');
  const [role, setRole] = useState('farmer');
  const [otpSent, setOtpSent] = useState(false);
  const [otp, setOtp] = useState('1234');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState(null);

  const handleRequestOtp = async (e) => {
    e.preventDefault();
    setMessage(null);
    setBusy(true);
    try {
      const res = await requestOtp({ phone });
      setOtpSent(true);
      setOtp(res.demo_otp || '1234');
      setMessage({
        type: 'success',
        text: t('otpSentHint', { otp: res.demo_otp || '1234' }),
      });
    } catch (err) {
      setMessage({ type: 'error', text: err.message });
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyOtp = async (e) => {
    e.preventDefault();
    setMessage(null);
    setBusy(true);
    try {
      const res = await verifyOtp({ phone, otp, role, name, language: lang });
      onAuthSuccess(res.user, res.vehicles || []);
      setExpanded(false);
      setOtpSent(false);
    } catch (err) {
      setMessage({ type: 'error', text: err.message });
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="auth-strip">
      <div className="auth-strip-row">
        {authUser ? (
          <div className="auth-identity">
            <span>
              {t('loggedInAs', { name: authUser.name, role: authUser.role })}
            </span>
            {authUser.role === 'driver' && (
              <span
                className={`badge ${
                  authUser.is_verified ? 'badge-green' : 'badge-status-pending'
                }`}
              >
                {authUser.is_verified
                  ? t('verifiedDriverBadge')
                  : t('unverifiedDriverBadge')}
              </span>
            )}
          </div>
        ) : (
          <span className="hint">{t('authTitle')} (Demo OTP: 1234)</span>
        )}

        <div className="auth-strip-actions">
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => setExpanded((prev) => !prev)}
          >
            {t('loginToggleBtn')}
          </button>
          {authUser && (
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={onLogout}
            >
              {t('logoutBtn')}
            </button>
          )}
        </div>
      </div>

      {expanded && (
        <div className="auth-drawer-card">
          <form
            className="form-grid"
            onSubmit={otpSent ? handleVerifyOtp : handleRequestOtp}
          >
            <label className="field">
              <span>{t('phoneLabel')}</span>
              <input
                type="tel"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                required
              />
            </label>

            <label className="field">
              <span>{t('roleLabel')}</span>
              <select value={role} onChange={(e) => setRole(e.target.value)}>
                <option value="farmer">{t('roleFarmer')}</option>
                <option value="business">{t('roleBusiness')}</option>
                <option value="driver">{t('roleDriver')}</option>
              </select>
            </label>

            <label className="field">
              <span>{t('nameOptionalLabel')}</span>
              <input
                type="text"
                value={name}
                placeholder="e.g. Mahesh Yadav"
                onChange={(e) => setName(e.target.value)}
              />
            </label>

            {otpSent && (
              <label className="field">
                <span>{t('otpInputLabel')}</span>
                <input
                  type="text"
                  inputMode="numeric"
                  maxLength={6}
                  value={otp}
                  onChange={(e) => setOtp(e.target.value)}
                  required
                />
              </label>
            )}

            <div className="field-full auth-submit-row">
              {!otpSent ? (
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={busy}
                >
                  {t('sendOtpBtn')}
                </button>
              ) : (
                <>
                  <button
                    type="submit"
                    className="btn btn-primary"
                    disabled={busy}
                  >
                    {t('verifyLoginBtn')}
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary"
                    onClick={() => setOtpSent(false)}
                  >
                    {t('sendOtpBtn')}
                  </button>
                </>
              )}
            </div>
          </form>

          {message && (
            <div className={`alert alert-${message.type}`}>{message.text}</div>
          )}
        </div>
      )}
    </section>
  );
}
