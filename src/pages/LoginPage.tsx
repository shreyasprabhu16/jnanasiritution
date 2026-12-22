import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { BookOpen, Eye, EyeOff, Lock, ShieldCheck, UserCheck } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import type { Role } from '../types';
import { Navbar } from '../components/Navbar';

interface LoginPageProps {
  role: Role;
}

const ROLE_CONFIG = {
  ADMIN: {
    title: 'Admin Control Centre',
    subtitle: 'Authorized administrator access only',
    gradient: 'from-navy-950 via-navy-800 to-royal-900',
    btnColor: 'bg-navy-800 hover:bg-navy-900',
    icon: <ShieldCheck className="w-8 h-8 text-white" />,
    usernameHint: 'Administrator username',
    dashboardPath: '/admin/dashboard',
    note: 'Admin credentials are provisioned securely during initial setup.',
  },
  TEACHER: {
    title: 'Teacher Portal Login',
    subtitle: 'Access assigned classes, attendance & 10th notes',
    gradient: 'from-accentPurple-700 via-navy-900 to-royal-800',
    btnColor: 'bg-accentPurple-600 hover:bg-accentPurple-700',
    icon: <UserCheck className="w-8 h-8 text-white" />,
    usernameHint: 'Teacher username assigned by Admin',
    dashboardPath: '/teacher/dashboard',
    note: 'Teacher accounts are created exclusively by the JNANASIRI Administrator.',
  },
  STUDENT: {
    title: 'Student Portal Login',
    subtitle: 'View attendance, announcements & authorized materials',
    gradient: 'from-royal-700 via-royal-600 to-skyLight-500',
    btnColor: 'bg-royal-600 hover:bg-royal-700',
    icon: <BookOpen className="w-8 h-8 text-white" />,
    usernameLabel: 'Student Full Name',
    usernameHint: 'Enter your registered full name (e.g., Rahul Kumar)',
    passwordLabel: 'Date of Birth (DD-MM-YYYY)',
    passwordHint: 'DD-MM-YYYY (e.g., 15-08-2010)',
    forgotLabel: 'Forgot Login Details?',
    dashboardPath: '/student/dashboard',
    note: 'Sign in using your registered Full Name as Username and your Date of Birth in DD-MM-YYYY format as Password.',
  },
};

export const LoginPage: React.FC<LoginPageProps> = ({ role }) => {
  const cfg = ROLE_CONFIG[role];
  const { user, loading: authLoading, login } = useAuth();
  const navigate = useNavigate();

  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPw, setShowPw] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  // Automatic role-based redirect if already authenticated
  useEffect(() => {
    if (authLoading || !user) return;
    if (user.must_change_password) {
      navigate('/change-password', { replace: true });
    } else if (user.role === 'ADMIN') {
      navigate('/admin/dashboard', { replace: true });
    } else if (user.role === 'TEACHER') {
      navigate('/teacher/dashboard', { replace: true });
    } else {
      navigate('/student/dashboard', { replace: true });
    }
  }, [user, authLoading, navigate]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const { user: loggedInUser, mustChangePassword } = await login(role, username.trim(), password);
      if (mustChangePassword) {
        navigate('/change-password', { replace: true });
      } else if (loggedInUser.role === 'ADMIN') {
        navigate('/admin/dashboard', { replace: true });
      } else if (loggedInUser.role === 'TEACHER') {
        navigate('/teacher/dashboard', { replace: true });
      } else {
        navigate('/student/dashboard', { replace: true });
      }
    } catch (err: any) {
      setError(err.message || 'Authentication failed.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-slate-100">
      <Navbar />
      <main className="flex-1 flex items-center justify-center p-4 sm:p-8">
        <div className="w-full max-w-md bg-white rounded-3xl shadow-xl border border-slate-200 overflow-hidden">
          <div className={`bg-gradient-to-br ${cfg.gradient} px-8 py-8 text-white text-center`}>
            <div className="w-16 h-16 rounded-2xl bg-white/15 backdrop-blur flex items-center justify-center mx-auto mb-4 border border-white/20">
              {cfg.icon}
            </div>
            <h1 className="text-2xl font-extrabold">{cfg.title}</h1>
            <p className="text-sm text-skyLight-100 mt-1">{cfg.subtitle}</p>
          </div>

          <form onSubmit={handleSubmit} className="p-8 space-y-5">
            {error && (
              <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-sm font-medium">
                {error}
              </div>
            )}

            <div>
              <label className="block text-sm font-semibold text-slate-700 mb-1.5">
                {(cfg as any).usernameLabel || 'Username'}
              </label>
              <input
                required
                type="text"
                autoComplete="username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder={cfg.usernameHint}
                className="w-full px-4 py-2.5 rounded-xl border border-slate-300 focus:ring-2 focus:ring-royal-500 outline-none"
              />
            </div>

            <div>
              <label className="block text-sm font-semibold text-slate-700 mb-1.5">
                {(cfg as any).passwordLabel || 'Password'}
              </label>
              <div className="relative">
                <input
                  required
                  type={showPw ? 'text' : 'password'}
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={(cfg as any).passwordHint || 'Enter your password'}
                  className="w-full px-4 py-2.5 pr-11 rounded-xl border border-slate-300 focus:ring-2 focus:ring-royal-500 outline-none"
                />
                <button
                  type="button"
                  onClick={() => setShowPw(!showPw)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700"
                  aria-label="Toggle password visibility"
                >
                  {showPw ? <EyeOff className="w-5 h-5" /> : <Eye className="w-5 h-5" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={loading}
              className={`w-full py-3 rounded-xl text-white font-bold shadow-md transition disabled:opacity-60 flex items-center justify-center gap-2 ${cfg.btnColor}`}
            >
              <Lock className="w-4 h-4" />
              {loading ? 'Signing In...' : 'Sign In Securely'}
            </button>

            <div className="flex items-center justify-between text-xs pt-1">
              <Link to={`/forgot-password?role=${role}`} className="text-royal-600 hover:underline font-medium">
                {(cfg as any).forgotLabel || 'Forgot Password?'}
              </Link>
              {role === 'STUDENT' && (
                <Link to="/register" className="text-accentPurple-600 hover:underline font-medium">
                  New Student? Register
                </Link>
              )}
              {role === 'ADMIN' && (
                <Link to="/setup" className="text-slate-500 hover:underline">
                  First-time Setup
                </Link>
              )}
            </div>

            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-600 leading-relaxed">
              {cfg.note}
            </div>
          </form>
        </div>
      </main>
    </div>
  );
};
