import React from 'react';

interface StatCardProps {
  label: string;
  value: string | number;
  icon: React.ReactNode;
  accent?: 'navy' | 'royal' | 'purple' | 'sky' | 'emerald' | 'amber' | 'rose';
  subtitle?: string;
}

const ACCENTS = {
  navy: 'bg-navy-50 text-navy-800 border-navy-100',
  royal: 'bg-royal-50 text-royal-700 border-royal-100',
  purple: 'bg-accentPurple-50 text-accentPurple-700 border-accentPurple-100',
  sky: 'bg-skyLight-50 text-skyLight-500 border-skyLight-100',
  emerald: 'bg-emerald-50 text-emerald-700 border-emerald-100',
  amber: 'bg-amber-50 text-amber-700 border-amber-100',
  rose: 'bg-rose-50 text-rose-700 border-rose-100',
};

export const StatCard: React.FC<StatCardProps> = ({ label, value, icon, accent = 'royal', subtitle }) => {
  return (
    <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm hover:shadow-md transition">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</p>
          <p className="mt-1.5 text-2xl sm:text-3xl font-extrabold text-navy-900">{value}</p>
          {subtitle && <p className="mt-1 text-xs text-slate-500">{subtitle}</p>}
        </div>
        <div className={`w-11 h-11 rounded-xl border flex items-center justify-center shrink-0 ${ACCENTS[accent]}`}>
          {icon}
        </div>
      </div>
    </div>
  );
};
