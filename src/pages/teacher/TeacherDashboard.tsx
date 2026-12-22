import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Bell,
  BookOpen,
  CalendarCheck,
  CheckCircle2,
  Download,
  FileText,
  LayoutDashboard,
  Trash2,
  Upload,
  Users,
} from 'lucide-react';
import { apiDownloadReport, apiRequest } from '../../api/client';
import { DashboardLayout, type NavTab } from '../../components/DashboardLayout';
import { StatCard } from '../../components/StatCard';
import { StatusBadge } from '../../components/StatusBadge';
import { SecureDocumentViewer } from '../../components/SecureDocumentViewer';
import { BulkMaterialUploader } from '../../components/BulkMaterialUploader';
import type { AssignedClass, AttendanceSummary, StudyMaterialItem } from '../../types';

export const TeacherDashboard: React.FC = () => {
  const [activeTab, setActiveTab] = useState('overview');
  const [dash, setDash] = useState<any>(null);
  const [students, setStudents] = useState<any[]>([]);
  const [below75, setBelow75] = useState<AttendanceSummary[]>([]);
  const [materials, setMaterials] = useState<StudyMaterialItem[]>([]);
  const [subjects, setSubjects] = useState<{ id: number; name: string; medium: string }[]>([]);
  const [announcements, setAnnouncements] = useState<any[]>([]);
  const [viewerId, setViewerId] = useState<string | null>(null);

  // Attendance taking state
  const [attGrade, setAttGrade] = useState<number>(10);
  const [attMedium, setAttMedium] = useState<string>('English');
  const [attDate, setAttDate] = useState<string>(new Date().toISOString().split('T')[0]);
  const [attSheet, setAttSheet] = useState<any>(null);
  const [attMarks, setAttMarks] = useState<Record<string, 'PRESENT' | 'ABSENT'>>({});
  const [attMsg, setAttMsg] = useState<string | null>(null);

  // Material upload state
  const [matForm, setMatForm] = useState({
    title: '',
    medium: 'English',
    subject_id: '',
    category: 'Chapter-wise Notes',
    chapter_name: '',
    description: '',
  });
  const [matFile, setMatFile] = useState<File | null>(null);
  const [matMsg, setMatMsg] = useState<string | null>(null);

  // Announcement state
  const [annForm, setAnnForm] = useState({
    title: '',
    content: '',
    target_role: 'STUDENT',
    target_class_grade: '',
    target_medium: '',
    priority: 'NORMAL',
  });

  const loadDash = async () => {
    const d = await apiRequest('/teacher/dashboard');
    setDash(d);
    if (d.assigned_classes?.length > 0) {
      setAttGrade(d.assigned_classes[0].grade_level);
      setAttMedium(d.assigned_classes[0].medium);
    }
  };

  useEffect(() => {
    loadDash().catch(() => {});
  }, []);

  useEffect(() => {
    if (activeTab === 'students') {
      apiRequest('/teacher/students').then(setStudents).catch(() => {});
    } else if (activeTab === 'below75') {
      apiRequest('/teacher/below-75').then(setBelow75).catch(() => {});
    } else if (activeTab === 'materials') {
      apiRequest('/teacher/materials').then(setMaterials).catch(() => {});
      apiRequest(`/materials/subjects?medium=${matForm.medium}`).then((s) => {
        setSubjects(s);
        if (s[0] && !s.some((x: any) => String(x.id) === matForm.subject_id)) {
          setMatForm((f) => ({ ...f, subject_id: String(s[0].id) }));
        }
      }).catch(() => {});
    } else if (activeTab === 'announcements') {
      apiRequest('/teacher/announcements').then(setAnnouncements).catch(() => {});
    }
  }, [activeTab, matForm.medium]);

  const loadSheet = async () => {
    setAttMsg(null);
    try {
      const sheet = await apiRequest(
        `/teacher/attendance?class_grade=${attGrade}&medium=${attMedium}&attendance_date=${attDate}`
      );
      setAttSheet(sheet);
      const map: Record<string, 'PRESENT' | 'ABSENT'> = {};
      sheet.students.forEach((st: any) => {
        map[st.student_id] = st.status === 'ABSENT' ? 'ABSENT' : 'PRESENT';
      });
      setAttMarks(map);
    } catch (err: any) {
      setAttSheet(null);
      setAttMsg(err.message);
    }
  };

  const saveAttendance = async () => {
    setAttMsg(null);
    const entries = Object.entries(attMarks).map(([student_id, status]) => ({ student_id, status }));
    if (entries.length === 0) return;
    try {
      const res = await apiRequest('/teacher/attendance', {
        method: 'POST',
        body: JSON.stringify({
          class_grade: attGrade,
          medium: attMedium,
          attendance_date: attDate,
          entries,
        }),
      });
      setAttMsg(res.message);
      loadDash();
    } catch (err: any) {
      setAttMsg(err.message);
    }
  };

  const uploadMaterial = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!matFile) return;
    setMatMsg(null);
    const fd = new FormData();
    Object.entries(matForm).forEach(([k, v]) => fd.append(k, v));
    fd.append('file', matFile);
    try {
      await apiRequest('/teacher/materials', { method: 'POST', body: fd });
      setMatMsg('Study material uploaded successfully.');
      setMatForm({ ...matForm, title: '', chapter_name: '', description: '' });
      setMatFile(null);
      apiRequest('/teacher/materials').then(setMaterials);
    } catch (err: any) {
      setMatMsg(err.message);
    }
  };

  const publishAnnouncement = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiRequest('/teacher/announcements', {
      method: 'POST',
      body: JSON.stringify({
        ...annForm,
        target_class_grade: annForm.target_class_grade ? Number(annForm.target_class_grade) : null,
        target_medium: annForm.target_medium || null,
      }),
    });
    setAnnForm({ title: '', content: '', target_role: 'STUDENT', target_class_grade: '', target_medium: '', priority: 'NORMAL' });
    apiRequest('/teacher/announcements').then(setAnnouncements);
  };

  const tabs: NavTab[] = [
    { key: 'overview', label: 'Overview', icon: <LayoutDashboard className="w-4 h-4" /> },
    { key: 'attendance', label: 'Take Attendance', icon: <CalendarCheck className="w-4 h-4" /> },
    { key: 'students', label: 'Assigned Students', icon: <Users className="w-4 h-4" /> },
    { key: 'below75', label: 'Below 75% Alert', icon: <AlertTriangle className="w-4 h-4" />, badge: dash?.stats?.below_75_count },
    { key: 'materials', label: '10th Study Materials', icon: <BookOpen className="w-4 h-4" /> },
    { key: 'reports', label: 'Reports & Export', icon: <FileText className="w-4 h-4" /> },
    { key: 'announcements', label: 'Announcements', icon: <Bell className="w-4 h-4" /> },
  ];

  return (
    <DashboardLayout
      portalTitle="Teacher Dashboard"
      portalSubtitle={dash?.teacher?.teacher_code || 'Faculty Portal'}
      accentGradient="from-accentPurple-600 to-royal-600"
      tabs={tabs}
      activeTab={activeTab}
      onSelectTab={setActiveTab}
    >
      {viewerId && <SecureDocumentViewer materialId={viewerId} onClose={() => setViewerId(null)} />}

      {activeTab === 'overview' && dash && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <StatCard label="Assigned Students" value={dash.stats.total_assigned_students} icon={<Users className="w-5 h-5" />} accent="purple" />
            <StatCard label="Today's Present" value={dash.stats.today_present} icon={<CheckCircle2 className="w-5 h-5" />} accent="emerald" />
            <StatCard label="Today's Absent" value={dash.stats.today_absent} icon={<AlertTriangle className="w-5 h-5" />} accent="amber" />
            <StatCard label="Below 75% Attendance" value={dash.stats.below_75_count} icon={<AlertTriangle className="w-5 h-5" />} accent="rose" />
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm">
            <h2 className="font-bold text-navy-900 mb-4">My Assigned Classes &amp; Mediums</h2>
            {dash.assigned_classes.length === 0 ? (
              <p className="text-sm text-slate-500">No classes assigned yet. Contact Admin.</p>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                {dash.assigned_classes.map((c: AssignedClass) => (
                  <div key={`${c.class_id}-${c.medium}`} className="p-4 rounded-xl bg-slate-50 border border-slate-200">
                    <div className="font-bold text-navy-900">{c.class_name}</div>
                    <div className="text-xs font-semibold text-accentPurple-700">{c.medium} Medium</div>
                    <div className="mt-3 flex justify-between text-xs text-slate-600">
                      <span>Students: <strong>{c.student_count}</strong></span>
                      <span>P: <strong className="text-emerald-700">{c.today_present}</strong> / A: <strong className="text-rose-700">{c.today_absent}</strong></span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {activeTab === 'attendance' && (
        <div className="space-y-5">
          <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm flex flex-wrap items-end gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">Class</label>
              <select
                value={attGrade}
                onChange={(e) => setAttGrade(Number(e.target.value))}
                className="px-3 py-2 rounded-xl border border-slate-300 bg-white text-sm"
              >
                <option value={8}>8th Standard</option>
                <option value={9}>9th Standard</option>
                <option value={10}>10th Standard</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">Medium</label>
              <select
                value={attMedium}
                onChange={(e) => setAttMedium(e.target.value)}
                className="px-3 py-2 rounded-xl border border-slate-300 bg-white text-sm"
              >
                <option value="Kannada">Kannada Medium</option>
                <option value="English">English Medium</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">Date</label>
              <input
                type="date"
                value={attDate}
                max={new Date().toISOString().split('T')[0]}
                onChange={(e) => setAttDate(e.target.value)}
                className="px-3 py-2 rounded-xl border border-slate-300 text-sm"
              />
            </div>
            <button
              onClick={loadSheet}
              className="px-5 py-2 rounded-xl bg-royal-600 hover:bg-royal-700 text-white font-semibold text-sm"
            >
              Load Students
            </button>
          </div>

          {attMsg && (
            <div className="p-3.5 rounded-xl bg-royal-50 border border-royal-200 text-royal-900 text-sm font-medium">
              {attMsg}
            </div>
          )}

          {attSheet && (
            <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
              <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between flex-wrap gap-2">
                <div>
                  <h3 className="font-bold text-navy-900">
                    {attSheet.class_name} ({attSheet.medium} Medium) — {attSheet.attendance_date}
                  </h3>
                  {attSheet.is_holiday && (
                    <p className="text-xs text-amber-700 font-semibold mt-0.5">
                      Holiday: {attSheet.holiday_title} (Not counted as absent)
                    </p>
                  )}
                </div>
                {!attSheet.is_holiday && attSheet.students.length > 0 && (
                  <button
                    onClick={saveAttendance}
                    className="px-5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-sm"
                  >
                    Save Attendance
                  </button>
                )}
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="bg-slate-50 text-xs uppercase text-slate-600">
                    <tr>
                      <th className="text-left px-6 py-3">Student ID</th>
                      <th className="text-left px-6 py-3">Student Name</th>
                      <th className="text-left px-6 py-3">Mark Attendance</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {attSheet.students.length === 0 ? (
                      <tr><td colSpan={3} className="px-6 py-8 text-center text-slate-500">No approved students in this class/medium.</td></tr>
                    ) : (
                      attSheet.students.map((st: any) => (
                        <tr key={st.student_id}>
                          <td className="px-6 py-3 font-semibold text-royal-700">{st.student_id}</td>
                          <td className="px-6 py-3 font-medium text-navy-900">{st.full_name}</td>
                          <td className="px-6 py-3">
                            {attSheet.is_holiday ? (
                              <StatusBadge status="HOLIDAY" />
                            ) : (
                              <div className="flex gap-2">
                                <button
                                  type="button"
                                  onClick={() => setAttMarks({ ...attMarks, [st.student_id]: 'PRESENT' })}
                                  className={`px-4 py-1.5 rounded-lg text-xs font-bold transition ${
                                    attMarks[st.student_id] === 'PRESENT'
                                      ? 'bg-emerald-600 text-white'
                                      : 'bg-slate-100 text-slate-600 hover:bg-emerald-50'
                                  }`}
                                >
                                  Present
                                </button>
                                <button
                                  type="button"
                                  onClick={() => setAttMarks({ ...attMarks, [st.student_id]: 'ABSENT' })}
                                  className={`px-4 py-1.5 rounded-lg text-xs font-bold transition ${
                                    attMarks[st.student_id] === 'ABSENT'
                                      ? 'bg-rose-600 text-white'
                                      : 'bg-slate-100 text-slate-600 hover:bg-rose-50'
                                  }`}
                                >
                                  Absent
                                </button>
                              </div>
                            )}
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {activeTab === 'students' && (
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="px-6 py-4 border-b border-slate-200">
            <h2 className="font-bold text-navy-900">Assigned Students</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-xs uppercase text-slate-600">
                <tr>
                  <th className="text-left px-5 py-3">ID</th>
                  <th className="text-left px-5 py-3">Name</th>
                  <th className="text-left px-5 py-3">Class / Medium</th>
                  <th className="text-left px-5 py-3">Parent Mobile</th>
                  <th className="text-left px-5 py-3">Attendance</th>
                  <th className="text-left px-5 py-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {students.map((s) => (
                  <tr key={s.student_id} className={s.is_below_75 ? 'bg-rose-50/50' : ''}>
                    <td className="px-5 py-3 font-semibold text-royal-700">{s.student_id}</td>
                    <td className="px-5 py-3 font-medium">{s.full_name}</td>
                    <td className="px-5 py-3">{s.class_name} • {s.medium}</td>
                    <td className="px-5 py-3">{s.parent_mobile}</td>
                    <td className="px-5 py-3 font-bold">{s.attendance_percentage}%</td>
                    <td className="px-5 py-3"><StatusBadge status={s.eligibility_status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {activeTab === 'below75' && (
        <div className="bg-white rounded-2xl border border-rose-200 shadow-sm overflow-hidden">
          <div className="px-6 py-4 bg-rose-50 border-b border-rose-200">
            <h2 className="font-bold text-rose-900">Students Below 75% Attendance</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-xs uppercase text-slate-600">
                <tr>
                  <th className="text-left px-5 py-3">ID</th>
                  <th className="text-left px-5 py-3">Name</th>
                  <th className="text-left px-5 py-3">Class / Medium</th>
                  <th className="text-left px-5 py-3">Present / Working</th>
                  <th className="text-left px-5 py-3">%</th>
                  <th className="text-left px-5 py-3">Severity</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {below75.length === 0 ? (
                  <tr><td colSpan={6} className="px-5 py-8 text-center text-slate-500">Great! No assigned students are below 75%.</td></tr>
                ) : (
                  below75.map((s) => (
                    <tr key={s.student_id}>
                      <td className="px-5 py-3 font-semibold text-rose-700">{s.student_id}</td>
                      <td className="px-5 py-3 font-medium">{s.full_name}</td>
                      <td className="px-5 py-3">{s.class_name} • {s.medium}</td>
                      <td className="px-5 py-3">{s.present_days} / {s.total_working_days}</td>
                      <td className="px-5 py-3 font-bold text-rose-700">{s.attendance_percentage}%</td>
                      <td className="px-5 py-3"><StatusBadge status={s.eligibility_status} /></td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {activeTab === 'materials' && (
        <div className="space-y-6">
          <BulkMaterialUploader
            onUploaded={() => apiRequest('/teacher/materials').then(setMaterials).catch(() => {})}
          />

          <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-200 font-bold text-navy-900">
              Published 10th Standard Materials ({materials.length})
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-xs uppercase text-slate-600">
                  <tr>
                    <th className="text-left px-5 py-3">Title</th>
                    <th className="text-left px-5 py-3">Medium</th>
                    <th className="text-left px-5 py-3">Subject</th>
                    <th className="text-left px-5 py-3">Category</th>
                    <th className="text-right px-5 py-3">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {materials.map((m) => (
                    <tr key={m.id}>
                      <td className="px-5 py-3 font-medium">{m.title}</td>
                      <td className="px-5 py-3">{m.medium}</td>
                      <td className="px-5 py-3">{m.subject_name}</td>
                      <td className="px-5 py-3">{m.category}</td>
                      <td className="px-5 py-3 text-right space-x-2">
                        <button onClick={() => setViewerId(m.id)} className="text-royal-600 hover:underline text-xs font-semibold">Preview</button>
                        <button
                          onClick={async () => {
                            await apiRequest(`/teacher/materials/${m.id}`, { method: 'DELETE' });
                            apiRequest('/teacher/materials').then(setMaterials);
                          }}
                          className="text-rose-600 hover:text-rose-800 inline-flex items-center"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {activeTab === 'reports' && (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {[
            ['daily', 'Daily Attendance Report'],
            ['weekly', 'Weekly Attendance Report'],
            ['monthly', 'Monthly Attendance Report'],
            ['student-wise', 'Student-wise Attendance'],
            ['class-wise', 'Class-wise Attendance'],
            ['below-75', 'Students Below 75%'],
          ].map(([key, label]) => (
            <div key={key} className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
              <h3 className="font-bold text-navy-900">{label}</h3>
              <div className="mt-4 flex gap-2">
                <button
                  onClick={() => apiDownloadReport(`/reports/${key}/export?format=excel`, `jnanasiri_${key}.xlsx`)}
                  className="flex-1 inline-flex items-center justify-center gap-1.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold"
                >
                  <Download className="w-3.5 h-3.5" /> Excel
                </button>
                <button
                  onClick={() => apiDownloadReport(`/reports/${key}/export?format=pdf`, `jnanasiri_${key}.pdf`)}
                  className="flex-1 inline-flex items-center justify-center gap-1.5 py-2 rounded-lg bg-royal-600 hover:bg-royal-700 text-white text-xs font-bold"
                >
                  <Download className="w-3.5 h-3.5" /> PDF
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {activeTab === 'announcements' && (
        <div className="space-y-6">
          <form onSubmit={publishAnnouncement} className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-4">
            <h2 className="font-bold text-navy-900">Publish Announcement</h2>
            <input required placeholder="Announcement Title" value={annForm.title} onChange={(e) => setAnnForm({ ...annForm, title: e.target.value })} className="w-full px-4 py-2 rounded-xl border border-slate-300 text-sm" />
            <textarea required rows={3} placeholder="Message content..." value={annForm.content} onChange={(e) => setAnnForm({ ...annForm, content: e.target.value })} className="w-full px-4 py-2 rounded-xl border border-slate-300 text-sm" />
            <div className="flex flex-wrap gap-3">
              <select value={annForm.target_class_grade} onChange={(e) => setAnnForm({ ...annForm, target_class_grade: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white">
                <option value="">All Classes</option>
                <option value="8">8th Standard</option>
                <option value="9">9th Standard</option>
                <option value="10">10th Standard</option>
              </select>
              <select value={annForm.target_medium} onChange={(e) => setAnnForm({ ...annForm, target_medium: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white">
                <option value="">All Mediums</option>
                <option value="Kannada">Kannada Medium</option>
                <option value="English">English Medium</option>
              </select>
              <select value={annForm.priority} onChange={(e) => setAnnForm({ ...annForm, priority: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white">
                <option value="NORMAL">Normal</option>
                <option value="IMPORTANT">Important</option>
                <option value="URGENT">Urgent</option>
              </select>
              <button className="px-6 py-2 rounded-xl bg-accentPurple-600 text-white font-bold text-sm">Publish</button>
            </div>
          </form>

          <div className="space-y-3">
            {announcements.map((a) => (
              <div key={a.id} className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm">
                <div className="flex justify-between items-center"><h3 className="font-bold text-navy-900">{a.title}</h3><StatusBadge status={a.priority} /></div>
                <p className="text-sm text-slate-600 mt-1">{a.content}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </DashboardLayout>
  );
};
