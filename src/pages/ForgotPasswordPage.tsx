import React, { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { CheckCircle2, KeyRound } from 'lucide-react';
import { apiRequest } from '../api/client';
import { Navbar } from '../components/Navbar';

export const ForgotPasswordPage: React.FC = () => {
  const [params] = useSearchParams();
  const initialRole = (params.get('role') || 'STUDENT').toUpperCase();
  const role: 'ADMIN' | 'TEACHER' | 'STUDENT' =
    initialRole === 'ADMIN' || initialRole === 'TEACHER' ? initialRole : 'STUDENT';
  const [username, setUsername] = useState('');
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await apiRequest<{ message: string }>('/auth/forgot-password', {
        method: 'POST',
        body: JSON.stringify({ username, role }),
      });
      setMsg(res.message);
    } catch (err: any) {
      setError(err.message || 'Unable to process request.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-slate-100">
      <Navbar />
      <main className="flex-1 flex items-center justify-center p-4">
        <div className="w-full max-w-md bg-white rounded-3xl shadow-xl border border-slate-200 p-8">
          <div className="w-12 h-12 rounded-xl bg-royal-100 text-royal-700 flex items-center justify-center mb-4">
            <KeyRound className="w-6 h-6" />
          </div>
          <h1 className="text-2xl font-extrabold text-navy-900">Password Recovery</h1>
          <p className="text-sm text-slate-600 mt-1">
            Submit a secure reset request or contact the JNANASIRI Administrator for immediate reset.
          </p>

          {msg ? (
            <div className="mt-6 p-4 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm space-y-3">
              <div className="flex items-center gap-2 font-bold">
                <CheckCircle2 className="w-5 h-5" />
                Request Recorded
              </div>
              <p>{msg}</p>
              <Link to="/" className="inline-block text-royal-700 font-semibold hover:underline">
                Return to Home
              </Link>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="mt-6 space-y-4">
              {error && <div className="p-3 rounded-xl bg-rose-50 text-rose-800 text-sm">{error}</div>}
              <div>
                <label className="block text-sm font-semibold text-slate-700 mb-1">Username</label>
                <input
                  required
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="w-full px-4 py-2.5 rounded-xl border border-slate-300"
                  placeholder="Enter your username"
                />
              </div>
              <button
                disabled={loading}
                type="submit"
                className="w-full py-3 rounded-xl bg-royal-600 hover:bg-royal-700 text-white font-bold disabled:opacity-60"
              >
                {loading ? 'Submitting...' : 'Request Password Reset'}
              </button>
            </form>
          )}
        </div>
      </main>
    </div>
  );
};
