import React, { useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { BookOpen, GraduationCap, Menu, X } from 'lucide-react';

export const Navbar: React.FC = () => {
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();

  return (
    <header className="sticky top-0 z-40 bg-navy-900/95 backdrop-blur border-b border-navy-700 text-white shadow-md">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
        <Link to="/" className="flex items-center gap-2.5 group">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-royal-600 to-accentPurple-600 flex items-center justify-center shadow-lg">
            <GraduationCap className="w-6 h-6 text-white" />
          </div>
          <div className="leading-tight">
            <div className="text-lg font-extrabold tracking-wide text-white">JNANASIRI</div>
            <div className="text-[11px] text-skyLight-400 font-medium">Quality Education – Bright Future</div>
          </div>
        </Link>

        {/* Desktop Nav: Strictly Student-facing links only */}
        <nav className="hidden md:flex items-center gap-2">
          <Link
            to="/"
            className={`px-3.5 py-2 rounded-lg text-sm font-medium transition ${
              pathname === '/' ? 'bg-white/15 text-white' : 'text-slate-200 hover:bg-white/10'
            }`}
          >
            Home
          </Link>
          <Link
            to="/register"
            className={`px-4 py-2 rounded-lg text-sm font-semibold transition ${
              pathname === '/register'
                ? 'bg-skyLight-500 text-white'
                : 'bg-skyLight-500/20 text-skyLight-100 hover:bg-skyLight-500 hover:text-white border border-skyLight-400/30'
            }`}
          >
            Student Registration
          </Link>
          <Link
            to="/student/login"
            className={`inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm font-semibold transition ${
              pathname === '/student/login'
                ? 'bg-royal-700 text-white ring-2 ring-skyLight-400/50'
                : 'bg-royal-600 hover:bg-royal-700 text-white'
            }`}
          >
            <BookOpen className="w-4 h-4" />
            Student Login
          </Link>
        </nav>

        {/* Mobile menu button */}
        <button
          className="md:hidden p-2 rounded-lg text-slate-200 hover:bg-white/10"
          onClick={() => setOpen(!open)}
          aria-label="Toggle Menu"
        >
          {open ? <X className="w-6 h-6" /> : <Menu className="w-6 h-6" />}
        </button>
      </div>

      {/* Mobile Drawer: Strictly Student-facing links only */}
      {open && (
        <div className="md:hidden bg-navy-900 border-t border-navy-700 px-4 py-3 space-y-2">
          <Link to="/" onClick={() => setOpen(false)} className="block px-3 py-2 rounded-lg hover:bg-white/10">
            Home
          </Link>
          <Link
            to="/register"
            onClick={() => setOpen(false)}
            className="block px-3 py-2 rounded-lg bg-skyLight-500/20 text-skyLight-100 font-medium"
          >
            Student Registration
          </Link>
          <Link
            to="/student/login"
            onClick={() => setOpen(false)}
            className="block px-3 py-2 rounded-lg bg-royal-600 text-white font-medium"
          >
            Student Login
          </Link>
        </div>
      )}
    </header>
  );
};
