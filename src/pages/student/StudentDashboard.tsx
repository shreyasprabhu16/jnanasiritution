import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Bell,
  BookOpen,
  CalendarCheck,
  CheckCircle2,
  KeyRound,
  LayoutDashboard,
  Lock,
  User,
} from 'lucide-react';
import { apiRequest } from '../../api/client';
import { DashboardLayout, type NavTab } from '../../components/DashboardLayout';
import { StatCard } from '../../components/StatCard';
import { StatusBadge } from '../../components/StatusBadge';
import { SecureDocumentViewer } from '../../components/SecureDocumentViewer';
import type { AnnouncementItem, AttendanceSummary, StudyMaterialItem } from '../../types';

interface StudentDashboardData {
  profile: {
    student_id: string;
    full_name: string;
    username: string;
    gender: string;
    parent_name: string;
    parent_mobile: string;
    address: string;
    class_name: string;
    grade_level: number;
    medium: 'Kannada' | 'English';
    school_name: string;
    academic_year: string;
    emergency_contact: string;
    materials_allowed: boolean;
  };
  attendance: AttendanceSummary;
  recent_attendance: { attendance_date: string; status: string; remarks?: string | null }[];
  announcements: AnnouncementItem[];
}

export const StudentDashboard: React.FC = () => {
  const [data, setData] = useState<StudentDashboardData | null>(null);
  const [activeTab, setActiveTab] = useState('overview');
  const [attendanceHistory, setAttendanceHistory] = useState<{ attendance_date: string; status: string; remarks?: string | null }[]>([]);
  const [materials, setMaterials] = useState<StudyMaterialItem[]>([]);
  const [subjects, setSubjects] = useState<{ id: number; name: string; medium: string }[]>([]);
  const [selectedSubject, setSelectedSubject] = useState<string>('');
  const [selectedCategory, setSelectedCategory] = useState<string>('');
  const [viewerMaterialId, setViewerMaterialId] = useState<string | null>(null);

  const [pwForm, setPwForm] = useState({ current_password: '', new_password: '', confirm_password: '' });
  const [pwMsg, setPwMsg] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  useEffect(() => {
    apiRequest<StudentDashboardData>('/student/dashboard')
      .then((res) => {
        setData(res);
        setAttendanceHistory(res.recent_attendance);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (activeTab === 'attendance') {
      apiRequest<{ history: any[] }>('/student/attendance')
        .then((res) => setAttendanceHistory(res.history))
        .catch(() => {});
    }
    if (activeTab === 'materials' && data?.profile.materials_allowed) {
      apiRequest<{ id: number; name: string; medium: string }[]>('/materials/subjects')
        .then(setSubjects)
        .catch(() => {});
      const qs = new URLSearchParams();
      if (selectedSubject) qs.set('subject_id', selectedSubject);
      if (selectedCategory) qs.set('category', selectedCategory);
      apiRequest<StudyMaterialItem[]>(`/materials${qs.toString() ? `?${qs}` : ''}`)
        .then(setMaterials)
        .catch(() => {});
    }
  }, [activeTab, data?.profile.materials_allowed, selectedSubject, selectedCategory]);

  // STRICT RULE: Hide Study Materials tab completely for 8th and 9th Standard!
  const tabs: NavTab[] = [
    { key: 'overview', label: 'Dashboard', icon: <LayoutDashboard className="w-4 h-4" /> },
    { key: 'attendance', label: 'My Attendance', icon: <CalendarCheck className="w-4 h-4" /> },
    ...(data?.profile.materials_allowed
      ? [{ key: 'materials', label: 'Study Materials', icon: <BookOpen className="w-4 h-4" /> }]
      : []),
    { key: 'announcements', label: 'Announcements', icon: <Bell className="w-4 h-4" /> },
    { key: 'profile', label: 'My Profile', icon: <User className="w-4 h-4" /> },
    { key: 'password', label: 'Change Password', icon: <KeyRound className="w-4 h-4" /> },
  ];

  const handlePasswordChange = async (e: React.FormEvent) => {
    e.preventDefault();
    setPwMsg(null);
    if (pwForm.new_password !== pwForm.confirm_password) {
      setPwMsg({ type: 'err', text: 'New password and confirmation do not match.' });
      return;
    }
    try {
      await apiRequest('/auth/change-password', {
        method: 'POST',
        body: JSON.stringify({
          current_password: pwForm.current_password,
          new_password: pwForm.new_password,
        }),
      });
      setPwForm({ current_password: '', new_password: '', confirm_password: '' });
      setPwMsg({ type: 'ok', text: 'Password updated successfully.' });
    } catch (err: any) {
      setPwMsg({ type: 'err', text: err.message });
    }
  };

  if (!data) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50">
        <div className="w-10 h-10 border-4 border-royal-600 border-t-transparent rounded-full animate-spin" />
      </div>
    );
  }

  const { profile, attendance } = data;

  return (
    <DashboardLayout
      portalTitle="Student Portal"
      portalSubtitle={`${profile.student_id} • ${profile.class_name} (${profile.medium})`}
      accentGradient="from-royal-600 to-skyLight-500"
      tabs={tabs}
      activeTab={activeTab}
      onSelectTab={setActiveTab}
    >
      {viewerMaterialId && (
        <SecureDocumentViewer materialId={viewerMaterialId} onClose={() => setViewerMaterialId(null)} />
      )}

      {activeTab === 'overview' && (
        <div className="space-y-6">
          {/* Welcome Banner */}
          <div className="rounded-2xl bg-gradient-to-r from-navy-900 via-royal-800 to-skyLight-500 text-white p-6 sm:p-8 shadow-lg">
            <p className="text-skyLight-100 text-xs font-semibold uppercase tracking-wider">Welcome Student</p>
            <h2 className="text-2xl sm:text-3xl font-extrabold mt-1">{profile.full_name}</h2>
            <div className="mt-4 flex flex-wrap gap-2.5 text-xs font-semibold">
              <span className="px-3 py-1 rounded-full bg-white/15 border border-white/20">
                ID: {profile.student_id}
              </span>
              <span className="px-3 py-1 rounded-full bg-white/15 border border-white/20">
                {profile.class_name}
              </span>
              <span className="px-3 py-1 rounded-full bg-white/15 border border-white/20">
                {profile.medium} Medium
              </span>
              <span className="px-3 py-1 rounded-full bg-white/15 border border-white/20">
                AY {profile.academic_year}
              </span>
            </div>
          </div>

          {attendance.is_below_75 && (
            <div className="p-4 rounded-2xl bg-rose-50 border border-rose-200 flex items-start gap-3 text-rose-900">
              <AlertTriangle className="w-6 h-6 text-rose-600 shrink-0 mt-0.5" />
              <div>
                <h4 className="font-bold">Attendance Warning: Below 75%</h4>
                <p className="text-sm text-rose-700 mt-0.5">
                  Your current attendance is <strong>{attendance.attendance_percentage}%</strong> ({attendance.eligibility_status}). Please attend classes regularly to meet the minimum 75% eligibility requirement.
                </p>
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <StatCard
              label="Attendance %"
              value={`${attendance.attendance_percentage}%`}
              icon={<CalendarCheck className="w-5 h-5" />}
              accent={attendance.is_below_75 ? 'rose' : 'emerald'}
              subtitle={attendance.eligibility_status}
            />
            <StatCard label="Working Days" value={attendance.total_working_days} icon={<LayoutDashboard className="w-5 h-5" />} accent="navy" />
            <StatCard label="Present Days" value={attendance.present_days} icon={<CheckCircle2 className="w-5 h-5" />} accent="royal" />
            <StatCard label="Absent Days" value={attendance.absent_days} icon={<AlertTriangle className="w-5 h-5" />} accent="amber" />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm">
              <h3 className="font-bold text-navy-900 mb-4">75% Eligibility Status</h3>
              <div className="w-full h-4 bg-slate-100 rounded-full overflow-hidden">
                <div
                  className={`h-full rounded-full transition-all ${
                    attendance.attendance_percentage >= 90
                      ? 'bg-emerald-500'
                      : attendance.attendance_percentage >= 75
                      ? 'bg-royal-600'
                      : attendance.attendance_percentage >= 60
                      ? 'bg-amber-500'
                      : 'bg-rose-600'
                  }`}
                  style={{ width: `${Math.min(100, attendance.attendance_percentage)}%` }}
                />
              </div>
              <div className="mt-3 flex items-center justify-between text-sm">
                <StatusBadge status={attendance.eligibility_status} />
                <span className="text-slate-600 font-medium">Minimum Required: 75%</span>
              </div>
            </div>

            <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm">
              <h3 className="font-bold text-navy-900 mb-3">Latest Announcements</h3>
              {data.announcements.length === 0 ? (
                <p className="text-sm text-slate-500">No announcements right now.</p>
              ) : (
                <div className="space-y-3">
                  {data.announcements.slice(0, 3).map((an) => (
                    <div key={an.id} className="p-3 rounded-xl bg-slate-50 border border-slate-100">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-sm text-navy-900">{an.title}</span>
                        <StatusBadge status={an.priority} />
                      </div>
                      <p className="text-xs text-slate-600 mt-1">{an.content}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {activeTab === 'attendance' && (
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between flex-wrap gap-2">
            <div>
              <h2 className="font-bold text-navy-900">Attendance History</h2>
              <p className="text-xs text-slate-500">Read-only record &bull; Holidays are not counted as absent</p>
            </div>
            <StatusBadge status={attendance.eligibility_status} />
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-slate-600 text-xs uppercase">
                <tr>
                  <th className="text-left px-6 py-3">Date</th>
                  <th className="text-left px-6 py-3">Status</th>
                  <th className="text-left px-6 py-3">Remarks</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {attendanceHistory.length === 0 ? (
                  <tr>
                    <td colSpan={3} className="px-6 py-8 text-center text-slate-500">
                      No attendance records found yet.
                    </td>
                  </tr>
                ) : (
                  attendanceHistory.map((r, i) => (
                    <tr key={i} className="hover:bg-slate-50">
                      <td className="px-6 py-3 font-medium text-navy-900">{r.attendance_date}</td>
                      <td className="px-6 py-3"><StatusBadge status={r.status} /></td>
                      <td className="px-6 py-3 text-slate-600">{r.remarks || '-'}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* STUDY MATERIALS: STRICTLY 10TH STANDARD ONLY */}
      {activeTab === 'materials' && profile.materials_allowed && (
        <div className="space-y-5">
          <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm flex flex-wrap items-center justify-between gap-4">
            <div>
              <h2 className="text-lg font-extrabold text-navy-900">
                10th Standard – {profile.medium} Medium Study Materials
              </h2>
              <p className="text-xs text-slate-500 flex items-center gap-1.5 mt-0.5">
                <Lock className="w-3.5 h-3.5 text-royal-600" />
                Authorized online viewing only &bull; Watermarked with your Student ID
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <select
                value={selectedSubject}
                onChange={(e) => setSelectedSubject(e.target.value)}
                className="px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white"
              >
                <option value="">All Subjects</option>
                {subjects.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
              <select
                value={selectedCategory}
                onChange={(e) => setSelectedCategory(e.target.value)}
                className="px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white"
              >
                <option value="">All Categories</option>
                <option value="Chapter-wise Notes">Chapter-wise Notes</option>
                <option value="Mathematics Formula">Mathematics Formula</option>
                <option value="Model Question Papers">Model Question Papers</option>
                <option value="Previous Year Question Papers">Previous Year Question Papers</option>
              </select>
            </div>
          </div>

          {materials.length === 0 ? (
            <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center text-slate-500">
              No study materials published yet for your selection.
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {materials.map((m) => (
                <div key={m.id} className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm flex flex-col justify-between">
                  <div>
                    <div className="flex items-center justify-between gap-2 mb-2">
                      <span className="px-2.5 py-0.5 rounded-full bg-royal-50 text-royal-700 text-xs font-semibold">
                        {m.subject_name}
                      </span>
                      <span className="text-[11px] text-slate-500 font-medium">{m.category}</span>
                    </div>
                    <h3 className="font-bold text-navy-900">{m.title}</h3>
                    {m.chapter_name && (
                      <p className="text-xs text-accentPurple-700 font-medium mt-1">{m.chapter_name}</p>
                    )}
                    {m.description && (
                      <p className="text-xs text-slate-600 mt-2 line-clamp-2">{m.description}</p>
                    )}
                  </div>
                  <button
                    onClick={() => setViewerMaterialId(m.id)}
                    className="mt-4 w-full py-2.5 rounded-xl bg-navy-800 hover:bg-royal-700 text-white text-sm font-semibold transition flex items-center justify-center gap-2"
                  >
                    <BookOpen className="w-4 h-4" />
                    Read Online
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {activeTab === 'announcements' && (
        <div className="space-y-4">
          <h2 className="text-lg font-bold text-navy-900">Announcements</h2>
          {data.announcements.length === 0 ? (
            <div className="bg-white rounded-2xl border border-slate-200 p-8 text-center text-slate-500">
              No announcements published.
            </div>
          ) : (
            data.announcements.map((a) => (
              <div key={a.id} className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
                <div className="flex items-center justify-between gap-2 mb-2">
                  <h3 className="font-bold text-navy-900">{a.title}</h3>
                  <StatusBadge status={a.priority} />
                </div>
                <p className="text-sm text-slate-700 whitespace-pre-line">{a.content}</p>
                <p className="text-[11px] text-slate-400 mt-3">{new Date(a.created_at).toLocaleString()}</p>
              </div>
            ))
          )}
        </div>
      )}

      {activeTab === 'profile' && (
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm max-w-3xl">
          <h2 className="text-lg font-bold text-navy-900 mb-5">My Registered Profile</h2>
          <dl className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
            {[
              ['Student ID', profile.student_id],
              ['Full Name', profile.full_name],
              ['Username', profile.username],
              ['Class', profile.class_name],
              ['Medium', `${profile.medium} Medium`],
              ['Academic Year', profile.academic_year],
              ['Gender', profile.gender],
              ['Parent / Guardian', profile.parent_name],
              ['Parent Mobile', profile.parent_mobile],
              ['Emergency Contact', profile.emergency_contact],
              ['School Name', profile.school_name],
            ].map(([k, v]) => (
              <div key={k} className="p-3 rounded-xl bg-slate-50 border border-slate-100">
                <dt className="text-xs font-semibold text-slate-500">{k}</dt>
                <dd className="font-semibold text-navy-900 mt-0.5">{v}</dd>
              </div>
            ))}
            <div className="sm:col-span-2 p-3 rounded-xl bg-slate-50 border border-slate-100">
              <dt className="text-xs font-semibold text-slate-500">Complete Address</dt>
              <dd className="font-medium text-navy-900 mt-0.5">{profile.address}</dd>
            </div>
          </dl>
        </div>
      )}

      {activeTab === 'password' && (
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm max-w-md">
          <h2 className="text-lg font-bold text-navy-900 mb-4">Change Password</h2>
          {pwMsg && (
            <div
              className={`mb-4 p-3 rounded-xl text-sm ${
                pwMsg.type === 'ok' ? 'bg-emerald-50 text-emerald-800 border border-emerald-200' : 'bg-rose-50 text-rose-800 border border-rose-200'
              }`}
            >
              {pwMsg.text}
            </div>
          )}
          <form onSubmit={handlePasswordChange} className="space-y-4">
            <input
              required
              type="password"
              placeholder="Current Password"
              value={pwForm.current_password}
              onChange={(e) => setPwForm({ ...pwForm, current_password: e.target.value })}
              className="w-full px-4 py-2.5 rounded-xl border border-slate-300"
            />
            <input
              required
              type="password"
              placeholder="New Password (8+ chars, Aa1)"
              value={pwForm.new_password}
              onChange={(e) => setPwForm({ ...pwForm, new_password: e.target.value })}
              className="w-full px-4 py-2.5 rounded-xl border border-slate-300"
            />
            <input
              required
              type="password"
              placeholder="Confirm New Password"
              value={pwForm.confirm_password}
              onChange={(e) => setPwForm({ ...pwForm, confirm_password: e.target.value })}
              className="w-full px-4 py-2.5 rounded-xl border border-slate-300"
            />
            <button className="w-full py-2.5 rounded-xl bg-royal-600 hover:bg-royal-700 text-white font-bold">
              Update Password
            </button>
          </form>
        </div>
      )}
    </DashboardLayout>
  );
};
