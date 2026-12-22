import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Award,
  BookOpen,
  CalendarCheck,
  CheckCircle2,
  GraduationCap,
  Lock,
  Sparkles,
  Users,
} from 'lucide-react';
import { Navbar } from '../components/Navbar';
import { Footer } from '../components/Footer';
import { apiRequest } from '../api/client';
import type { AnnouncementItem } from '../types';

export const HomePage: React.FC = () => {
  const [announcements, setAnnouncements] = useState<AnnouncementItem[]>([]);

  useEffect(() => {
    apiRequest<AnnouncementItem[]>('/public/announcements')
      .then(setAnnouncements)
      .catch(() => {});
  }, []);

  return (
    <div className="min-h-screen flex flex-col bg-slate-50">
      <Navbar />

      {/* Hero Banner */}
      <section className="relative overflow-hidden bg-gradient-to-br from-navy-950 via-navy-900 to-royal-800 text-white">
        <div
          className="absolute inset-0 opacity-20"
          style={{
            backgroundImage:
              'radial-gradient(circle at 18% 25%, #38bdf8 0%, transparent 45%), radial-gradient(circle at 82% 70%, #7c3aed 0%, transparent 45%)',
          }}
        />
        <div className="relative max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-16 sm:py-24 grid grid-cols-1 lg:grid-cols-2 gap-12 items-center">
          <div>
            <span className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-white/10 border border-skyLight-400/30 text-skyLight-100 text-xs font-semibold mb-6">
              <Award className="w-4 h-4 text-skyLight-400" />
              10+ Years of Dedicated Teaching Excellence
            </span>
            <h1 className="text-4xl sm:text-5xl lg:text-6xl font-extrabold tracking-tight leading-tight">
              JNANASIRI
            </h1>
            <p className="mt-3 text-xl sm:text-2xl font-semibold text-skyLight-400">
              Quality Education – Bright Future
            </p>
            <p className="mt-5 text-base sm:text-lg text-slate-200 max-w-xl leading-relaxed">
              Structured, personal coaching for <strong className="text-white">8th, 9th &amp; 10th Standard</strong> students in both{' '}
              <strong className="text-white">Kannada Medium</strong> and <strong className="text-white">English Medium</strong> — backed by smart attendance tracking and secure digital learning.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link
                to="/register"
                className="inline-flex items-center gap-2 px-6 py-3.5 rounded-xl bg-gradient-to-r from-skyLight-500 to-royal-600 hover:from-skyLight-400 hover:to-royal-700 text-white font-bold shadow-lg shadow-skyLight-500/25 transition"
              >
                <Sparkles className="w-5 h-5" />
                Register Student Now
              </Link>
              <Link
                to="/student/login"
                className="inline-flex items-center gap-2 px-6 py-3.5 rounded-xl bg-white/10 hover:bg-white/20 border border-white/25 text-white font-semibold transition"
              >
                <BookOpen className="w-5 h-5" />
                Student Portal Login
              </Link>
            </div>
          </div>

          {/* Highlight Card */}
          <div className="bg-white/10 backdrop-blur-md border border-white/20 rounded-3xl p-6 sm:p-8 shadow-2xl">
            <div className="grid grid-cols-2 gap-4">
              <div className="bg-navy-950/60 rounded-2xl p-4 border border-white/10">
                <div className="text-3xl font-extrabold text-skyLight-400">10+</div>
                <div className="text-xs text-slate-300 mt-1 font-medium">Years Experience</div>
              </div>
              <div className="bg-navy-950/60 rounded-2xl p-4 border border-white/10">
                <div className="text-3xl font-extrabold text-accentPurple-100">3</div>
                <div className="text-xs text-slate-300 mt-1 font-medium">Standards (8th–10th)</div>
              </div>
              <div className="bg-navy-950/60 rounded-2xl p-4 border border-white/10">
                <div className="text-3xl font-extrabold text-emerald-300">2</div>
                <div className="text-xs text-slate-300 mt-1 font-medium">Kannada &amp; English</div>
              </div>
              <div className="bg-navy-950/60 rounded-2xl p-4 border border-white/10">
                <div className="text-3xl font-extrabold text-amber-300">75%</div>
                <div className="text-xs text-slate-300 mt-1 font-medium">Attendance Target</div>
              </div>
            </div>
            <div className="mt-6 pt-5 border-t border-white/15 space-y-2.5 text-sm text-slate-100">
              <div className="flex items-center gap-2.5">
                <CheckCircle2 className="w-4 h-4 text-skyLight-400 shrink-0" />
                Personal Student Progress &amp; Profile Dashboard
              </div>
              <div className="flex items-center gap-2.5">
                <CheckCircle2 className="w-4 h-4 text-skyLight-400 shrink-0" />
                Real-Time Daily Attendance &amp; 75% Eligibility Alerts
              </div>
              <div className="flex items-center gap-2.5">
                <CheckCircle2 className="w-4 h-4 text-skyLight-400 shrink-0" />
                Protected Online Study Materials for 10th Standard
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Announcements Banner */}
      {announcements.length > 0 && (
        <section className="bg-royal-50 border-b border-royal-100 py-6">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <h2 className="text-sm font-bold uppercase tracking-wider text-royal-800 mb-3">
              Latest Announcements
            </h2>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {announcements.map((a) => (
                <div key={a.id} className="bg-white rounded-xl border border-royal-100 p-4 shadow-sm">
                  <div className="flex items-center justify-between gap-2 mb-1">
                    <h3 className="font-bold text-navy-900 text-sm">{a.title}</h3>
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-accentPurple-100 text-accentPurple-700">
                      {a.priority}
                    </span>
                  </div>
                  <p className="text-xs text-slate-600 line-clamp-3">{a.content}</p>
                </div>
              ))}
            </div>
          </div>
        </section>
      )}

      {/* Classes Offered */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-16">
        <div className="text-center max-w-2xl mx-auto mb-12">
          <h2 className="text-3xl font-extrabold text-navy-900">Classes &amp; Mediums</h2>
          <p className="mt-2 text-slate-600">
            Focused curriculum aligned with SSLC foundation and board exam success across both mediums.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          {[
            {
              std: '8th Standard',
              badge: 'Foundation Batch',
              color: 'from-royal-600 to-skyLight-500',
              points: ['Kannada & English Medium', 'Strong basics in Maths & Science', 'Daily attendance tracking'],
            },
            {
              std: '9th Standard',
              badge: 'Pre-Board Preparation',
              color: 'from-accentPurple-600 to-royal-600',
              points: ['Kannada & English Medium', 'Conceptual mastery & tests', '75% attendance monitoring'],
            },
            {
              std: '10th Standard (SSLC)',
              badge: 'Board Exam Excellence',
              color: 'from-navy-800 to-accentPurple-700',
              points: [
                'Kannada & English Medium',
                'Notes, Formulas, Model & PYQ Papers',
                'Secure online study material access',
              ],
            },
          ].map((c) => (
            <div
              key={c.std}
              className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-sm hover:shadow-lg transition"
            >
              <div className={`h-2 bg-gradient-to-r ${c.color}`} />
              <div className="p-6">
                <span className="inline-block px-3 py-1 rounded-full bg-royal-50 text-royal-700 text-xs font-semibold mb-3">
                  {c.badge}
                </span>
                <h3 className="text-xl font-extrabold text-navy-900">{c.std}</h3>
                <ul className="mt-4 space-y-2.5 text-sm text-slate-600">
                  {c.points.map((p) => (
                    <li key={p} className="flex items-start gap-2">
                      <CheckCircle2 className="w-4 h-4 text-emerald-600 mt-0.5 shrink-0" />
                      {p}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Student Portal CTA Section */}
      <section className="bg-white border-y border-slate-200 py-16">
        <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 text-center">
          <div className="w-14 h-14 rounded-2xl bg-gradient-to-br from-royal-600 to-skyLight-500 text-white flex items-center justify-center mx-auto mb-4 shadow-lg">
            <GraduationCap className="w-7 h-7" />
          </div>
          <h2 className="text-3xl font-extrabold text-navy-900">Your Student Learning Portal</h2>
          <p className="mt-2 text-slate-600 max-w-2xl mx-auto">
            Register online in minutes or sign in to view your attendance percentage, history, announcements, and authorized 10th Standard study materials.
          </p>
          <div className="mt-8 flex flex-wrap justify-center gap-4">
            <Link
              to="/register"
              className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-skyLight-500 hover:bg-skyLight-400 text-white font-bold shadow-md transition"
            >
              <Sparkles className="w-4 h-4" />
              New Student Registration
            </Link>
            <Link
              to="/student/login"
              className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-royal-600 hover:bg-royal-700 text-white font-bold shadow-md transition"
            >
              <BookOpen className="w-4 h-4" />
              Student Login
            </Link>
          </div>
        </div>
      </section>

      {/* Why Choose Us */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-16">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
          {[
            { icon: <Users className="w-6 h-6 text-royal-600" />, title: 'Personal Attention', desc: 'Structured batches with regular parent communication.' },
            { icon: <CalendarCheck className="w-6 h-6 text-emerald-600" />, title: '75% Attendance Rule', desc: 'Automated tracking & early warnings below 75%.' },
            { icon: <Lock className="w-6 h-6 text-accentPurple-600" />, title: 'Student Privacy First', desc: 'Argon2id hashing, HttpOnly sessions & strict RBAC.' },
            { icon: <BookOpen className="w-6 h-6 text-skyLight-500" />, title: 'Protected 10th Notes', desc: 'Watermarked online viewing separated by medium.' },
          ].map((f) => (
            <div key={f.title} className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
              <div className="w-11 h-11 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-center mb-3">
                {f.icon}
              </div>
              <h3 className="font-bold text-navy-900">{f.title}</h3>
              <p className="text-sm text-slate-600 mt-1">{f.desc}</p>
            </div>
          ))}
        </div>
      </section>

      <Footer />
    </div>
  );
};
