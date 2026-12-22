import React from 'react';

export const StatusBadge: React.FC<{ status: string }> = ({ status }) => {
  const s = status.toUpperCase();
  let classes = 'bg-slate-100 text-slate-700';
  if (['APPROVED', 'ACTIVE', 'PRESENT', 'EXCELLENT', 'PUBLISHED', 'SUCCESS'].includes(s)) {
    classes = 'bg-emerald-100 text-emerald-800';
  } else if (['ELIGIBLE', 'NORMAL', 'INFO', 'UPLOADING'].includes(s)) {
    classes = 'bg-royal-100 text-royal-800';
  } else if (['PENDING', 'WARNING', 'IMPORTANT', 'HOLIDAY', 'DUPLICATE', 'CANCELLED'].includes(s)) {
    classes = 'bg-amber-100 text-amber-800';
  } else if (['REJECTED', 'DISABLED', 'ABSENT', 'CRITICAL WARNING', 'CRITICAL', 'URGENT', 'FAILED'].includes(s)) {
    classes = 'bg-rose-100 text-rose-800';
  }
  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold ${classes}`}>
      {status}
    </span>
  );
};
