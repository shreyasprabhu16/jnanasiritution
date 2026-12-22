import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { KeyRound, ShieldAlert } from 'lucide-react';
import { apiRequest } from '../api/client';
import { useAuth } from '../context/AuthContext';
import type { UserProfile } from '../types';

export const ForceChangePasswordPage: React.FC = () => {
  const { user, setUser, logout } = useAuth();
  const navigate = useNavigate();
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (newPassword !== confirmPassword) {
      setError('New password and confirmation do not match.');
      return;
    }
    setLoading(true);
    try {
      const res = await apiRequest<{ user: UserProfile }>('/auth/change-password', {
        method: 'POST',
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
        }),
      });
      setUser(res.user);
      if (res.user.role === 'ADMIN') navigate('/admin/dashboard', { replace: true });
      else if (res.user.role === 'TEACHER') navigate('/teacher/dashboard', { replace: true });
      else navigate('/student/dashboard', { replace: true });
    } catch (err: any) {
      setError(err.message || 'Could not update password.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-navy-950 via-navy-900 to-royal-900 flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-white rounded-3xl shadow-2xl overflow-hidden">
        <div className="bg-amber-50 border-b border-amber-200 px-6 py-5 flex items-start gap-3">
          <ShieldAlert className="w-6 h-6 text-amber-600 shrink-0 mt-0.5" />
          <div>
            <h1 className="font-extrabold text-navy-900 text-lg">Password Change Required</h1>
            <p className="text-xs text-slate-600 mt-0.5">
              For your security, you must replace your initial/temporary password before accessing your JNANASIRI dashboard.
            </p>
          </div>
        </div>
        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          {error && (
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-sm">{error}</div>
          )}
          <div className="text-xs text-slate-500">
            Signed in as: <strong className="text-navy-900">{user?.full_name}</strong> ({user?.username})
          </div>
          <div>
            <label className="block text-sm font-semibold text-slate-700 mb-1">Current / Initial Password</label>
            <input
              required
              type="password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              className="w-full px-4 py-2.5 rounded-xl border border-slate-300 focus:ring-2 focus:ring-royal-500 outline-none"
            />
          </div>
          <div>
            <label className="block text-sm font-semibold text-slate-700 mb-1">New Strong Password</label>
            <input
              required
              type="password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="Min 8 chars: uppercase, lowercase & number"
              className="w-full px-4 py-2.5 rounded-xl border border-slate-300 focus:ring-2 focus:ring-royal-500 outline-none"
            />
          </div>
          <div>
            <label className="block text-sm font-semibold text-slate-700 mb-1">Confirm New Password</label>
            <input
              required
              type="password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              className="w-full px-4 py-2.5 rounded-xl border border-slate-300 focus:ring-2 focus:ring-royal-500 outline-none"
            />
          </div>
          <p className="text-[11px] text-slate-500">
            Do not reuse your Date of Birth or username inside your new password.
          </p>
          <button
            type="submit"
            disabled={loading}
            className="w-full py-3 rounded-xl bg-royal-600 hover:bg-royal-700 text-white font-bold flex items-center justify-center gap-2 disabled:opacity-60"
          >
            <KeyRound className="w-4 h-4" />
            {loading ? 'Updating...' : 'Update Password & Continue'}
          </button>
          <button
            type="button"
            onClick={async () => {
              await logout();
              navigate('/');
            }}
            className="w-full py-2 text-xs text-slate-500 hover:text-rose-600"
          >
            Sign Out
          </button>
        </form>
      </div>
    </div>
  );
};
