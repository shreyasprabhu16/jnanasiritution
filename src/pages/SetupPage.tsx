import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, CheckCircle2, Eye, EyeOff, Lock, ShieldCheck } from 'lucide-react';
import { apiRequest } from '../api/client';
import { Navbar } from '../components/Navbar';

export const SetupPage: React.FC = () => {
  const [status, setStatus] = useState<{ initialized: boolean; setup_token_configured: boolean } | null>(null);
  const [loadingStatus, setLoadingStatus] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [showToken, setShowToken] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [form, setForm] = useState({ setup_token: '', full_name: '', username: '', email: '', password: '' });
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiRequest<{ initialized: boolean; setup_token_configured: boolean }>('/auth/setup-status')
      .then(setStatus)
      .catch(() => setError('Unable to reach backend setup status endpoint.'))
      .finally(() => setLoadingStatus(false));
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!form.setup_token.trim()) {
      setError('One-time setup token is required.');
      return;
    }
    setSubmitting(true);
    try {
      const res = await apiRequest<{ message: string }>('/auth/admin/setup', {
        method: 'POST',
        body: JSON.stringify({
          setup_token: form.setup_token.trim(),
          full_name: form.full_name.trim(),
          username: form.username.trim(),
          email: form.email.trim() || null,
          password: form.password,
        }),
      });
      setMsg(res.message);
      setStatus({ initialized: true, setup_token_configured: false });
      setForm({ setup_token: '', full_name: '', username: '', email: '', password: '' });
    } catch (err: any) {
      setError(err.message || 'Initial Admin setup failed. Check your setup token and inputs.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-slate-100">
      <Navbar />
      <main className="flex-1 flex items-center justify-center p-4">
        <div className="w-full max-w-md bg-white rounded-3xl shadow-xl border border-slate-200 p-8">
          <div className="w-12 h-12 rounded-xl bg-navy-800 text-white flex items-center justify-center mb-4">
            <ShieldCheck className="w-6 h-6" />
          </div>
          <h1 className="text-2xl font-extrabold text-navy-900">Initial Admin Setup</h1>
          <p className="text-xs text-slate-500 mt-1">
            Creates the single authorized Admin account using your backend one-time token.
          </p>

          {loadingStatus ? (
            <div className="mt-6 py-8 text-center text-sm text-slate-500">Checking setup status...</div>
          ) : msg ? (
            <div className="mt-5 p-4 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-900 text-sm space-y-3">
              <div className="flex items-start gap-2 font-bold">
                <CheckCircle2 className="w-5 h-5 shrink-0 mt-0.5" />
                <span>{msg}</span>
              </div>
              <p className="text-xs text-emerald-800">
                Reminder: remove <code>ADMIN_SETUP_TOKEN</code> from your backend environment variables as an extra safeguard.
              </p>
              <Link to="/admin/login" className="inline-block px-4 py-2 rounded-lg bg-navy-800 text-white font-semibold">
                Proceed to Admin Login
              </Link>
            </div>
          ) : status?.initialized ? (
            <div className="mt-5 p-4 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-900 text-sm space-y-2">
              <p className="font-semibold">This JNANASIRI installation is already initialized.</p>
              <p>For security, the one-time setup token is invalidated and this endpoint is permanently locked.</p>
              <Link to="/admin/login" className="inline-block text-royal-700 font-bold hover:underline">
                Go to Admin Login →
              </Link>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="mt-5 space-y-4">
              {!status?.setup_token_configured && (
                <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 text-xs flex items-start gap-2">
                  <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                  <span>
                    A valid <code>ADMIN_SETUP_TOKEN</code> (24+ random characters) is not configured in backend environment variables. Set it in <code>backend/.env</code> (or your hosting dashboard), restart the backend, and refresh this page.
                  </span>
                </div>
              )}
              {error && (
                <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-sm font-medium">
                  {error}
                </div>
              )}

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">One-Time Setup Token *</label>
                <div className="relative">
                  <input
                    required
                    type={showToken ? 'text' : 'password'}
                    autoComplete="off"
                    spellCheck={false}
                    placeholder="Enter backend ADMIN_SETUP_TOKEN"
                    value={form.setup_token}
                    onChange={(e) => setForm({ ...form, setup_token: e.target.value })}
                    className="w-full px-4 py-2.5 pr-11 rounded-xl border border-slate-300 focus:ring-2 focus:ring-royal-500 outline-none text-sm"
                  />
                  <button
                    type="button"
                    onClick={() => setShowToken(!showToken)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700"
                    aria-label="Toggle token visibility"
                  >
                    {showToken ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Admin Full Name *</label>
                <input
                  required
                  placeholder="Administrator full name"
                  value={form.full_name}
                  onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                  className="w-full px-4 py-2.5 rounded-xl border border-slate-300 focus:ring-2 focus:ring-royal-500 outline-none text-sm"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Admin Username *</label>
                <input
                  required
                  autoComplete="username"
                  placeholder="Min 4 characters"
                  value={form.username}
                  onChange={(e) => setForm({ ...form, username: e.target.value })}
                  className="w-full px-4 py-2.5 rounded-xl border border-slate-300 focus:ring-2 focus:ring-royal-500 outline-none text-sm"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Admin Email (optional)</label>
                <input
                  type="email"
                  placeholder="admin@yourdomain.com"
                  value={form.email}
                  onChange={(e) => setForm({ ...form, email: e.target.value })}
                  className="w-full px-4 py-2.5 rounded-xl border border-slate-300 focus:ring-2 focus:ring-royal-500 outline-none text-sm"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Strong Password *</label>
                <div className="relative">
                  <input
                    required
                    type={showPassword ? 'text' : 'password'}
                    autoComplete="new-password"
                    placeholder="10+ chars (upper, lower & number)"
                    value={form.password}
                    onChange={(e) => setForm({ ...form, password: e.target.value })}
                    className="w-full px-4 py-2.5 pr-11 rounded-xl border border-slate-300 focus:ring-2 focus:ring-royal-500 outline-none text-sm"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700"
                    aria-label="Toggle password visibility"
                  >
                    {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>

              <button
                type="submit"
                disabled={submitting || !status?.setup_token_configured}
                className="w-full py-3 rounded-xl bg-navy-800 hover:bg-navy-900 text-white font-bold flex items-center justify-center gap-2 disabled:opacity-50"
              >
                <Lock className="w-4 h-4" />
                {submitting ? 'Creating Admin...' : 'Create Admin Account'}
              </button>
            </form>
          )}
        </div>
      </main>
    </div>
  );
};
