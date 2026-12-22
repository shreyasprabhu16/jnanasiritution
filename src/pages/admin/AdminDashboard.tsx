import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Bell,
  BookOpen,
  CalendarCheck,
  CheckCircle2,
  Cloud,
  Download,
  FileText,
  GraduationCap,
  KeyRound,
  LayoutDashboard,
  Plus,
  Settings,
  Shield,
  Trash2,
  Upload,
  UserCheck,
  UserX,
  Users,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { apiDownloadReport, apiRequest } from '../../api/client';
import { DashboardLayout, type NavTab } from '../../components/DashboardLayout';
import { StatCard } from '../../components/StatCard';
import { StatusBadge } from '../../components/StatusBadge';
import { Modal } from '../../components/Modal';
import { SecureDocumentViewer } from '../../components/SecureDocumentViewer';
import { BulkMaterialUploader } from '../../components/BulkMaterialUploader';
import type { StudentRecord, StudyMaterialItem, TeacherRecord } from '../../types';

const PIE_COLORS = ['#1d4ed8', '#7c3aed', '#0ea5e9', '#0f2557'];

export const AdminDashboard: React.FC = () => {
  const [activeTab, setActiveTab] = useState('overview');
  const [dash, setDash] = useState<any>(null);
  const [students, setStudents] = useState<StudentRecord[]>([]);
  const [teachers, setTeachers] = useState<TeacherRecord[]>([]);
  const [attendanceRows, setAttendanceRows] = useState<any[]>([]);
  const [holidays, setHolidays] = useState<any[]>([]);
  const [materials, setMaterials] = useState<StudyMaterialItem[]>([]);
  const [subjects, setSubjects] = useState<any[]>([]);
  const [driveStatus, setDriveStatus] = useState<any>(null);
  const [announcements, setAnnouncements] = useState<any[]>([]);
  const [siteSettings, setSiteSettings] = useState<any[]>([]);
  const [permissions, setPermissions] = useState<any[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [viewerId, setViewerId] = useState<string | null>(null);

  // Filters
  const [studentFilter, setStudentFilter] = useState({ status: '', grade: '', medium: '', search: '' });

  // Teacher Modal
  const [showTeacherModal, setShowTeacherModal] = useState(false);
  const [teacherForm, setTeacherForm] = useState({
    full_name: '',
    username: '',
    password: '',
    mobile_number: '',
    email: '',
    assignments: [{ class_grade: 10, medium: 'English' }] as { class_grade: number; medium: 'Kannada' | 'English' }[],
  });

  // Add Student Modal
  const [showStudentModal, setShowStudentModal] = useState(false);
  const [studentForm, setStudentForm] = useState({
    full_name: '',
    date_of_birth: '2011-05-15',
    gender: 'Male',
    parent_name: '',
    parent_mobile: '',
    address: '',
    class_grade: 10,
    medium: 'English',
    school_name: '',
    emergency_contact: '',
    parent_consent: true,
    auto_approve: true,
  });

  // Material Upload Form
  const [matForm, setMatForm] = useState({
    title: '',
    medium: 'English',
    subject_id: '',
    category: 'Chapter-wise Notes',
    chapter_name: '',
    description: '',
  });
  const [matFile, setMatFile] = useState<File | null>(null);

  // Holiday form
  const [holidayForm, setHolidayForm] = useState({ holiday_date: '', title: '' });

  // Announcement form
  const [annForm, setAnnForm] = useState({
    title: '',
    content: '',
    target_role: 'ALL',
    target_class_grade: '',
    target_medium: '',
    priority: 'NORMAL',
  });

  // Teacher Reset Modal
  const [resetTeacherCode, setResetTeacherCode] = useState<string | null>(null);
  const [resetTeacherPw, setResetTeacherPw] = useState('');

  const flash = (msg: string) => {
    setNotice(msg);
    setTimeout(() => setNotice(null), 5000);
  };

  const loadDash = async () => {
    const d = await apiRequest('/admin/dashboard');
    setDash(d);
  };

  const loadStudents = async () => {
    const qs = new URLSearchParams();
    if (studentFilter.status) qs.set('status', studentFilter.status);
    if (studentFilter.grade) qs.set('class_grade', studentFilter.grade);
    if (studentFilter.medium) qs.set('medium', studentFilter.medium);
    if (studentFilter.search) qs.set('search', studentFilter.search);
    const list = await apiRequest<StudentRecord[]>(`/admin/students${qs.toString() ? `?${qs}` : ''}`);
    setStudents(list);
  };

  useEffect(() => {
    loadDash().catch(() => {});
  }, []);

  useEffect(() => {
    if (activeTab === 'students') loadStudents().catch(() => {});
    else if (activeTab === 'teachers') apiRequest<TeacherRecord[]>('/admin/teachers').then(setTeachers).catch(() => {});
    else if (activeTab === 'attendance') {
      apiRequest('/admin/attendance').then(setAttendanceRows).catch(() => {});
      apiRequest('/admin/holidays').then(setHolidays).catch(() => {});
    } else if (activeTab === 'materials') {
      apiRequest<StudyMaterialItem[]>('/admin/materials').then(setMaterials).catch(() => {});
      apiRequest(`/admin/subjects?class_grade=10&medium=${matForm.medium}`).then((s) => {
        setSubjects(s);
        if (s[0] && !s.some((x: any) => String(x.id) === matForm.subject_id)) {
          setMatForm((f) => ({ ...f, subject_id: String(s[0].id) }));
        }
      }).catch(() => {});
    } else if (activeTab === 'drive') {
      apiRequest('/admin/drive/status').then(setDriveStatus).catch(() => {});
    } else if (activeTab === 'announcements') {
      apiRequest('/admin/announcements').then(setAnnouncements).catch(() => {});
    } else if (activeTab === 'settings') {
      apiRequest('/admin/settings').then(setSiteSettings).catch(() => {});
    } else if (activeTab === 'permissions') {
      apiRequest('/admin/permissions').then(setPermissions).catch(() => {});
    }
  }, [activeTab, matForm.medium]);

  const toggleAssignment = (grade: number, medium: 'Kannada' | 'English') => {
    setTeacherForm((f) => {
      const exists = f.assignments.some((a) => a.class_grade === grade && a.medium === medium);
      return {
        ...f,
        assignments: exists
          ? f.assignments.filter((a) => !(a.class_grade === grade && a.medium === medium))
          : [...f.assignments, { class_grade: grade, medium }],
      };
    });
  };

  const handleCreateTeacher = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiRequest('/admin/teachers', {
        method: 'POST',
        body: JSON.stringify({
          full_name: teacherForm.full_name,
          username: teacherForm.username,
          password: teacherForm.password,
          mobile_number: teacherForm.mobile_number,
          email: teacherForm.email || null,
          assigned_classes: teacherForm.assignments,
          status: 'ACTIVE',
        }),
      });
      setShowTeacherModal(false);
      setTeacherForm({ full_name: '', username: '', password: '', mobile_number: '', email: '', assignments: [{ class_grade: 10, medium: 'English' }] });
      flash('Teacher account created successfully. Password change required on first login.');
      apiRequest<TeacherRecord[]>('/admin/teachers').then(setTeachers);
      loadDash();
    } catch (err: any) {
      flash(`Error: ${err.message}`);
    }
  };

  const handleAddStudent = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await apiRequest('/admin/students', {
        method: 'POST',
        body: JSON.stringify(studentForm),
      });
      setShowStudentModal(false);
      flash(res.message);
      loadStudents();
      loadDash();
    } catch (err: any) {
      flash(`Error: ${err.message}`);
    }
  };

  const handleApproveStudent = async (studentId: string) => {
    try {
      const res = await apiRequest(`/admin/students/${studentId}/approve`, { method: 'POST' });
      flash(res.message);
      loadStudents();
      loadDash();
    } catch (err: any) {
      flash(`Error: ${err.message}`);
    }
  };

  const handleUploadMaterial = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!matFile) return;
    const fd = new FormData();
    Object.entries(matForm).forEach(([k, v]) => fd.append(k, v));
    fd.append('file', matFile);
    try {
      await apiRequest('/admin/materials', { method: 'POST', body: fd });
      flash('Study material uploaded securely.');
      setMatForm({ ...matForm, title: '', chapter_name: '', description: '' });
      setMatFile(null);
      apiRequest<StudyMaterialItem[]>('/admin/materials').then(setMaterials);
    } catch (err: any) {
      flash(`Error: ${err.message}`);
    }
  };

  const tabs: NavTab[] = [
    { key: 'overview', label: 'Control Centre', icon: <LayoutDashboard className="w-4 h-4" /> },
    { key: 'students', label: 'Students', icon: <GraduationCap className="w-4 h-4" />, badge: dash?.metrics?.pending_registrations },
    { key: 'teachers', label: 'Teachers', icon: <UserCheck className="w-4 h-4" /> },
    { key: 'attendance', label: 'Attendance & Holidays', icon: <CalendarCheck className="w-4 h-4" /> },
    { key: 'materials', label: '10th Study Materials', icon: <BookOpen className="w-4 h-4" /> },
    { key: 'drive', label: 'Drive Integration', icon: <Cloud className="w-4 h-4" /> },
    { key: 'reports', label: 'Reports & Export', icon: <FileText className="w-4 h-4" /> },
    { key: 'announcements', label: 'Announcements', icon: <Bell className="w-4 h-4" /> },
    { key: 'settings', label: 'Website Settings', icon: <Settings className="w-4 h-4" /> },
    { key: 'permissions', label: 'User Permissions', icon: <Shield className="w-4 h-4" /> },
  ];

  const m = dash?.metrics;
  const mediumPie = m
    ? [
        { name: 'Kannada Medium', value: m.kannada_medium_students },
        { name: 'English Medium', value: m.english_medium_students },
      ]
    : [];

  return (
    <DashboardLayout
      portalTitle="Admin Control Centre"
      portalSubtitle="Full System Administration"
      accentGradient="from-navy-800 to-royal-600"
      tabs={tabs}
      activeTab={activeTab}
      onSelectTab={setActiveTab}
    >
      {viewerId && <SecureDocumentViewer materialId={viewerId} onClose={() => setViewerId(null)} />}

      {notice && (
        <div className="mb-5 p-4 rounded-xl bg-royal-50 border border-royal-200 text-royal-900 text-sm font-medium flex justify-between items-center">
          <span>{notice}</span>
          <button onClick={() => setNotice(null)} className="text-xs font-bold underline">Dismiss</button>
        </div>
      )}

      {/* OVERVIEW */}
      {activeTab === 'overview' && m && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
            <StatCard label="Total Students" value={m.total_registered_students} icon={<Users className="w-5 h-5" />} accent="navy" subtitle={`${m.pending_registrations} pending approval`} />
            <StatCard label="8th Standard" value={m.class_8_students} icon={<GraduationCap className="w-5 h-5" />} accent="sky" />
            <StatCard label="9th Standard" value={m.class_9_students} icon={<GraduationCap className="w-5 h-5" />} accent="purple" />
            <StatCard label="10th Standard" value={m.class_10_students} icon={<GraduationCap className="w-5 h-5" />} accent="royal" />
            <StatCard label="Total Teachers" value={m.total_teachers} icon={<UserCheck className="w-5 h-5" />} accent="emerald" />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
            <StatCard label="Kannada Medium" value={m.kannada_medium_students} icon={<BookOpen className="w-5 h-5" />} accent="purple" />
            <StatCard label="English Medium" value={m.english_medium_students} icon={<BookOpen className="w-5 h-5" />} accent="royal" />
            <StatCard label="Today's Present" value={m.today_present} icon={<CheckCircle2 className="w-5 h-5" />} accent="emerald" />
            <StatCard label="Today's Absent" value={m.today_absent} icon={<UserX className="w-5 h-5" />} accent="amber" />
            <StatCard label="Below 75% Alert" value={m.below_75_count} icon={<AlertTriangle className="w-5 h-5" />} accent="rose" />
          </div>

          {/* Charts */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="lg:col-span-2 bg-white rounded-2xl border border-slate-200 p-6 shadow-sm">
              <h3 className="font-bold text-navy-900 mb-4">Monthly Attendance Trend</h3>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={dash.monthly_trend}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="month" tick={{ fontSize: 12 }} />
                    <YAxis tick={{ fontSize: 12 }} />
                    <Tooltip />
                    <Legend />
                    <Bar dataKey="present" name="Present" fill="#1d4ed8" radius={[6, 6, 0, 0]} />
                    <Bar dataKey="absent" name="Absent" fill="#e11d48" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm">
              <h3 className="font-bold text-navy-900 mb-4">Medium Distribution</h3>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={mediumPie} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={85} label>
                      {mediumPie.map((_, idx) => (
                        <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip />
                    <Legend />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Below 75% highlight */}
          {dash.below_75_students?.length > 0 && (
            <div className="bg-white rounded-2xl border border-rose-200 shadow-sm overflow-hidden">
              <div className="px-6 py-4 bg-rose-50 border-b border-rose-200 flex items-center gap-2">
                <AlertTriangle className="w-5 h-5 text-rose-600" />
                <h3 className="font-bold text-rose-900">Attention Needed: Students Below 75% Attendance</h3>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="bg-slate-50 text-xs uppercase text-slate-600">
                    <tr>
                      <th className="text-left px-5 py-3">Student ID</th>
                      <th className="text-left px-5 py-3">Name</th>
                      <th className="text-left px-5 py-3">Class &amp; Medium</th>
                      <th className="text-left px-5 py-3">Attendance %</th>
                      <th className="text-left px-5 py-3">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {dash.below_75_students.map((s: any) => (
                      <tr key={s.student_id}>
                        <td className="px-5 py-3 font-semibold text-rose-700">{s.student_id}</td>
                        <td className="px-5 py-3 font-medium">{s.full_name}</td>
                        <td className="px-5 py-3">{s.class_name} • {s.medium}</td>
                        <td className="px-5 py-3 font-bold text-rose-700">{s.attendance_percentage}%</td>
                        <td className="px-5 py-3"><StatusBadge status={s.eligibility_status} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {/* STUDENTS */}
      {activeTab === 'students' && (
        <div className="space-y-4">
          <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-2">
              <input
                placeholder="Search name / ID / phone"
                value={studentFilter.search}
                onChange={(e) => setStudentFilter({ ...studentFilter, search: e.target.value })}
                className="px-3 py-2 rounded-xl border border-slate-300 text-sm"
              />
              <select value={studentFilter.status} onChange={(e) => setStudentFilter({ ...studentFilter, status: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white">
                <option value="">All Status</option>
                <option value="PENDING">Pending</option>
                <option value="APPROVED">Approved</option>
                <option value="REJECTED">Rejected</option>
                <option value="DISABLED">Disabled</option>
              </select>
              <select value={studentFilter.grade} onChange={(e) => setStudentFilter({ ...studentFilter, grade: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white">
                <option value="">All Classes</option>
                <option value="8">8th</option>
                <option value="9">9th</option>
                <option value="10">10th</option>
              </select>
              <select value={studentFilter.medium} onChange={(e) => setStudentFilter({ ...studentFilter, medium: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white">
                <option value="">All Mediums</option>
                <option value="Kannada">Kannada</option>
                <option value="English">English</option>
              </select>
              <button onClick={loadStudents} className="px-4 py-2 rounded-xl bg-slate-800 text-white text-sm font-semibold">Filter</button>
            </div>
            <button onClick={() => setShowStudentModal(true)} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-royal-600 hover:bg-royal-700 text-white text-sm font-bold">
              <Plus className="w-4 h-4" /> Add Student
            </button>
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-xs uppercase text-slate-600">
                  <tr>
                    <th className="text-left px-4 py-3">Student ID</th>
                    <th className="text-left px-4 py-3">Name &amp; Username</th>
                    <th className="text-left px-4 py-3">Class / Medium</th>
                    <th className="text-left px-4 py-3">Parent Mobile</th>
                    <th className="text-left px-4 py-3">Status</th>
                    <th className="text-right px-4 py-3">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {students.map((s) => (
                    <tr key={s.student_id}>
                      <td className="px-4 py-3 font-bold text-royal-700">{s.student_id}</td>
                      <td className="px-4 py-3">
                        <div className="font-semibold text-navy-900">{s.full_name}</div>
                        <div className="text-xs text-slate-500">{s.username ? `User: ${s.username}` : 'Account pending'}</div>
                      </td>
                      <td className="px-4 py-3">{s.class_name} • {s.medium}</td>
                      <td className="px-4 py-3">{s.parent_mobile}</td>
                      <td className="px-4 py-3"><StatusBadge status={s.status} /></td>
                      <td className="px-4 py-3 text-right space-x-2 whitespace-nowrap">
                        {s.status === 'PENDING' && (
                          <>
                            <button onClick={() => handleApproveStudent(s.student_id)} className="px-2.5 py-1 rounded-lg bg-emerald-600 text-white text-xs font-bold">
                              Approve
                            </button>
                            <button
                              onClick={async () => {
                                await apiRequest(`/admin/students/${s.student_id}/reject`, {
                                  method: 'POST',
                                  body: JSON.stringify({ reason: 'Incomplete registration details' }),
                                });
                                loadStudents();
                                loadDash();
                              }}
                              className="px-2.5 py-1 rounded-lg bg-amber-500 text-white text-xs font-bold"
                            >
                              Reject
                            </button>
                          </>
                        )}
                        {s.status === 'APPROVED' && (
                          <button
                            onClick={async () => {
                              const r = await apiRequest(`/admin/students/${s.student_id}/reset-password`, { method: 'POST' });
                              flash(r.message);
                            }}
                            className="px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold"
                            title="Reset password to DOB"
                          >
                            Reset PW
                          </button>
                        )}
                        <button
                          onClick={async () => {
                            if (!confirm(`Delete student ${s.student_id}?`)) return;
                            await apiRequest(`/admin/students/${s.student_id}`, { method: 'DELETE' });
                            loadStudents();
                            loadDash();
                          }}
                          className="p-1.5 text-rose-600 hover:bg-rose-50 rounded"
                        >
                          <Trash2 className="w-4 h-4 inline" />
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

      {/* TEACHERS */}
      {activeTab === 'teachers' && (
        <div className="space-y-4">
          <div className="flex justify-between items-center">
            <h2 className="text-lg font-bold text-navy-900">Teacher Account Management</h2>
            <button onClick={() => setShowTeacherModal(true)} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-accentPurple-600 hover:bg-accentPurple-700 text-white text-sm font-bold">
              <Plus className="w-4 h-4" /> Create Teacher Account
            </button>
          </div>
          <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-xs uppercase text-slate-600">
                  <tr>
                    <th className="text-left px-5 py-3">Code</th>
                    <th className="text-left px-5 py-3">Name &amp; Username</th>
                    <th className="text-left px-5 py-3">Contact</th>
                    <th className="text-left px-5 py-3">Assigned Classes</th>
                    <th className="text-left px-5 py-3">Status</th>
                    <th className="text-right px-5 py-3">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {teachers.map((t) => (
                    <tr key={t.teacher_code}>
                      <td className="px-5 py-3 font-bold text-accentPurple-700">{t.teacher_code}</td>
                      <td className="px-5 py-3">
                        <div className="font-semibold text-navy-900">{t.full_name}</div>
                        <div className="text-xs text-slate-500">User: {t.username}</div>
                      </td>
                      <td className="px-5 py-3 text-xs">{t.mobile_number}<br />{t.email || ''}</td>
                      <td className="px-5 py-3">
                        <div className="flex flex-wrap gap-1">
                          {t.assigned_classes.map((c, i) => (
                            <span key={i} className="px-2 py-0.5 rounded bg-royal-50 text-royal-700 text-[11px] font-semibold">
                              {c.grade_level}th {c.medium}
                            </span>
                          ))}
                        </div>
                      </td>
                      <td className="px-5 py-3"><StatusBadge status={t.status} /></td>
                      <td className="px-5 py-3 text-right space-x-2 whitespace-nowrap">
                        <button
                          onClick={() => {
                            setResetTeacherCode(t.teacher_code);
                            setResetTeacherPw('');
                          }}
                          className="px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-xs font-semibold"
                        >
                          <KeyRound className="w-3 h-3 inline mr-1" />Reset
                        </button>
                        <button
                          onClick={async () => {
                            const nextStatus = t.status === 'ACTIVE' ? 'DISABLED' : 'ACTIVE';
                            await apiRequest(`/admin/teachers/${t.teacher_code}`, {
                              method: 'PUT',
                              body: JSON.stringify({ status: nextStatus }),
                            });
                            apiRequest<TeacherRecord[]>('/admin/teachers').then(setTeachers);
                          }}
                          className={`px-2.5 py-1 rounded-lg text-xs font-bold text-white ${t.status === 'ACTIVE' ? 'bg-rose-600' : 'bg-emerald-600'}`}
                        >
                          {t.status === 'ACTIVE' ? 'Disable' : 'Enable'}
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

      {/* ATTENDANCE & HOLIDAYS */}
      {activeTab === 'attendance' && (
        <div className="space-y-6">
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              await apiRequest('/admin/holidays', { method: 'POST', body: JSON.stringify(holidayForm) });
              setHolidayForm({ holiday_date: '', title: '' });
              apiRequest('/admin/holidays').then(setHolidays);
              flash('Holiday added. Holidays are never counted as absent.');
            }}
            className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm flex flex-wrap items-end gap-3"
          >
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">Holiday Date</label>
              <input required type="date" value={holidayForm.holiday_date} onChange={(e) => setHolidayForm({ ...holidayForm, holiday_date: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-300 text-sm" />
            </div>
            <div className="flex-1 min-w-[200px]">
              <label className="block text-xs font-semibold text-slate-600 mb-1">Holiday Name</label>
              <input required placeholder="e.g., Independence Day" value={holidayForm.title} onChange={(e) => setHolidayForm({ ...holidayForm, title: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" />
            </div>
            <button className="px-5 py-2 rounded-xl bg-royal-600 text-white font-bold text-sm">Add Holiday</button>
          </form>

          <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-200 font-bold text-navy-900">All Attendance Records (Latest 300)</div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-xs uppercase text-slate-600">
                  <tr>
                    <th className="text-left px-5 py-3">Date</th>
                    <th className="text-left px-5 py-3">Student</th>
                    <th className="text-left px-5 py-3">Class / Medium</th>
                    <th className="text-left px-5 py-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {attendanceRows.map((a) => (
                    <tr key={a.id}>
                      <td className="px-5 py-2.5">{a.attendance_date}</td>
                      <td className="px-5 py-2.5 font-medium">{a.student_name} ({a.student_id})</td>
                      <td className="px-5 py-2.5">{a.class_name} • {a.medium}</td>
                      <td className="px-5 py-2.5"><StatusBadge status={a.status} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* STUDY MATERIALS */}
      {activeTab === 'materials' && (
        <div className="space-y-6">
          <BulkMaterialUploader
            onUploaded={() => apiRequest<StudyMaterialItem[]>('/admin/materials').then(setMaterials).catch(() => {})}
          />

          <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-200 font-bold text-navy-900">
              Published 10th Standard Study Materials ({materials.length})
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-xs uppercase text-slate-600">
                  <tr>
                    <th className="text-left px-5 py-3">Title</th>
                    <th className="text-left px-5 py-3">Medium</th>
                    <th className="text-left px-5 py-3">Subject</th>
                    <th className="text-left px-5 py-3">Category</th>
                    <th className="text-left px-5 py-3">Source</th>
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
                      <td className="px-5 py-3 text-xs font-semibold text-slate-600">{m.source_type}</td>
                      <td className="px-5 py-3 text-right space-x-2">
                        <button onClick={() => setViewerId(m.id)} className="text-royal-600 font-semibold text-xs hover:underline">Preview</button>
                        <button
                          onClick={async () => {
                            await apiRequest(`/admin/materials/${m.id}`, { method: 'DELETE' });
                            apiRequest<StudyMaterialItem[]>('/admin/materials').then(setMaterials);
                          }}
                          className="text-rose-600"
                        >
                          <Trash2 className="w-4 h-4 inline" />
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

      {/* GOOGLE DRIVE INTEGRATION */}
      {activeTab === 'drive' && driveStatus && (
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-5 max-w-3xl">
          <div className="flex items-center justify-between flex-wrap gap-3">
            <div className="flex items-center gap-3">
              <div className={`w-12 h-12 rounded-xl flex items-center justify-center ${driveStatus.configured ? 'bg-emerald-100 text-emerald-700' : 'bg-amber-100 text-amber-700'}`}>
                <Cloud className="w-6 h-6" />
              </div>
              <div>
                <h2 className="text-lg font-bold text-navy-900">Google Drive Backend Proxy</h2>
                <p className="text-xs text-slate-500">Auth Mode: {driveStatus.auth_mode}</p>
              </div>
            </div>
            <StatusBadge status={driveStatus.configured ? 'ACTIVE' : 'PENDING'} />
          </div>

          <div className={`p-4 rounded-xl text-sm border ${driveStatus.configured ? 'bg-emerald-50 border-emerald-200 text-emerald-900' : 'bg-amber-50 border-amber-200 text-amber-900'}`}>
            {driveStatus.message}
          </div>

          {driveStatus.service_account_email && (
            <p className="text-xs text-slate-600">
              Share your private folder with Service Account email: <code className="bg-slate-100 px-2 py-0.5 rounded font-semibold">{driveStatus.service_account_email}</code>
            </p>
          )}

          <div className="flex flex-wrap gap-3">
            <button
              onClick={async () => {
                try {
                  const r = await apiRequest('/admin/drive/test', { method: 'POST' });
                  flash(r.message);
                } catch (err: any) {
                  flash(err.message);
                }
              }}
              className="px-4 py-2 rounded-xl bg-navy-800 text-white text-sm font-bold"
            >
              Test Connection
            </button>
            <button
              onClick={async () => {
                try {
                  const r = await apiRequest('/admin/drive/sync', { method: 'POST' });
                  flash(r.message);
                } catch (err: any) {
                  flash(err.message);
                }
              }}
              className="px-4 py-2 rounded-xl bg-royal-600 text-white text-sm font-bold"
            >
              Sync PDFs from Private Folder
            </button>
          </div>

          <div>
            <h3 className="font-bold text-sm text-navy-900 mb-2">Configuration Steps</h3>
            <ul className="space-y-1.5 text-xs text-slate-600 list-disc list-inside">
              {driveStatus.setup_steps?.map((s: string) => <li key={s}>{s}</li>)}
            </ul>
          </div>
        </div>
      )}

      {/* REPORTS */}
      {activeTab === 'reports' && (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {[
            ['daily', 'Daily Attendance'],
            ['weekly', 'Weekly Attendance'],
            ['monthly', 'Monthly Attendance'],
            ['student-wise', 'Student-wise Attendance'],
            ['class-wise', 'Class-wise Attendance'],
            ['medium-wise', 'Medium-wise Attendance'],
            ['below-75', 'Students Below 75%'],
            ['registration', 'Student Registrations'],
            ['materials', '10th Study Materials'],
          ].map(([key, label]) => (
            <div key={key} className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
              <h3 className="font-bold text-navy-900">{label}</h3>
              <p className="text-xs text-slate-500 mt-1">Export formatted Excel or PDF report</p>
              <div className="mt-4 flex gap-2">
                <button onClick={() => apiDownloadReport(`/reports/${key}/export?format=excel`, `jnanasiri_${key}.xlsx`)} className="flex-1 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold inline-flex items-center justify-center gap-1">
                  <Download className="w-3.5 h-3.5" /> Excel
                </button>
                <button onClick={() => apiDownloadReport(`/reports/${key}/export?format=pdf`, `jnanasiri_${key}.pdf`)} className="flex-1 py-2 rounded-lg bg-royal-600 hover:bg-royal-700 text-white text-xs font-bold inline-flex items-center justify-center gap-1">
                  <Download className="w-3.5 h-3.5" /> PDF
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* ANNOUNCEMENTS */}
      {activeTab === 'announcements' && (
        <div className="space-y-6">
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              await apiRequest('/admin/announcements', {
                method: 'POST',
                body: JSON.stringify({
                  ...annForm,
                  target_class_grade: annForm.target_class_grade ? Number(annForm.target_class_grade) : null,
                  target_medium: annForm.target_medium || null,
                }),
              });
              setAnnForm({ title: '', content: '', target_role: 'ALL', target_class_grade: '', target_medium: '', priority: 'NORMAL' });
              apiRequest('/admin/announcements').then(setAnnouncements);
              flash('Announcement published.');
            }}
            className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-4"
          >
            <h2 className="font-bold text-navy-900">Create Announcement</h2>
            <input required placeholder="Title" value={annForm.title} onChange={(e) => setAnnForm({ ...annForm, title: e.target.value })} className="w-full px-4 py-2 rounded-xl border border-slate-300 text-sm" />
            <textarea required rows={3} placeholder="Content" value={annForm.content} onChange={(e) => setAnnForm({ ...annForm, content: e.target.value })} className="w-full px-4 py-2 rounded-xl border border-slate-300 text-sm" />
            <div className="flex flex-wrap gap-3">
              <select value={annForm.target_role} onChange={(e) => setAnnForm({ ...annForm, target_role: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white">
                <option value="ALL">Everyone (incl. Homepage)</option>
                <option value="STUDENT">Students Only</option>
                <option value="TEACHER">Teachers Only</option>
              </select>
              <select value={annForm.priority} onChange={(e) => setAnnForm({ ...annForm, priority: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white">
                <option value="NORMAL">Normal</option>
                <option value="IMPORTANT">Important</option>
                <option value="URGENT">Urgent</option>
              </select>
              <button className="px-6 py-2 rounded-xl bg-navy-800 text-white font-bold text-sm">Publish</button>
            </div>
          </form>

          <div className="space-y-3">
            {announcements.map((a) => (
              <div key={a.id} className="bg-white rounded-2xl border border-slate-200 p-4 flex justify-between gap-4">
                <div>
                  <div className="flex items-center gap-2"><h3 className="font-bold text-navy-900">{a.title}</h3><StatusBadge status={a.priority} /></div>
                  <p className="text-sm text-slate-600 mt-1">{a.content}</p>
                </div>
                <button
                  onClick={async () => {
                    await apiRequest(`/admin/announcements/${a.id}`, { method: 'DELETE' });
                    apiRequest('/admin/announcements').then(setAnnouncements);
                  }}
                  className="text-rose-600 p-2 h-fit"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* SETTINGS */}
      {activeTab === 'settings' && (
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-4 max-w-3xl">
          <h2 className="font-bold text-navy-900">Website Settings</h2>
          {siteSettings.map((s) => (
            <div key={s.key} className="flex flex-wrap items-center gap-3 p-3 rounded-xl bg-slate-50 border border-slate-100">
              <div className="flex-1 min-w-[200px]">
                <div className="text-xs font-bold text-navy-900">{s.key}</div>
                <div className="text-[11px] text-slate-500">{s.description}</div>
              </div>
              <input
                defaultValue={s.value}
                onBlur={async (e) => {
                  if (e.target.value !== s.value) {
                    await apiRequest(`/admin/settings/${s.key}`, {
                      method: 'PUT',
                      body: JSON.stringify({ value: e.target.value }),
                    });
                    flash(`Updated ${s.key}`);
                  }
                }}
                className="px-3 py-1.5 rounded-lg border border-slate-300 text-sm w-64"
              />
            </div>
          ))}
        </div>
      )}

      {/* PERMISSIONS */}
      {activeTab === 'permissions' && (
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden max-w-3xl">
          <div className="px-6 py-4 border-b border-slate-200 font-bold text-navy-900">Role Permissions Matrix</div>
          <div className="divide-y divide-slate-100">
            {permissions.map((p) => (
              <div key={p.id} className="px-6 py-4 flex items-center justify-between gap-4">
                <div>
                  <div className="font-semibold text-sm text-navy-900">{p.role} — {p.permission_key}</div>
                  <div className="text-xs text-slate-500">{p.description}</div>
                </div>
                <button
                  onClick={async () => {
                    await apiRequest(`/admin/permissions/${p.id}`, {
                      method: 'PUT',
                      body: JSON.stringify({ is_allowed: !p.is_allowed }),
                    });
                    apiRequest('/admin/permissions').then(setPermissions);
                  }}
                  className={`px-4 py-1.5 rounded-full text-xs font-bold ${p.is_allowed ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'}`}
                >
                  {p.is_allowed ? 'ALLOWED' : 'BLOCKED'}
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* CREATE TEACHER MODAL */}
      <Modal open={showTeacherModal} title="Create Teacher Account" onClose={() => setShowTeacherModal(false)} maxWidth="max-w-xl">
        <form onSubmit={handleCreateTeacher} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <input required placeholder="Full Name" value={teacherForm.full_name} onChange={(e) => setTeacherForm({ ...teacherForm, full_name: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-300 text-sm" />
            <input required placeholder="Username" value={teacherForm.username} onChange={(e) => setTeacherForm({ ...teacherForm, username: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-300 text-sm" />
            <input required type="password" placeholder="Initial Password (8+ chars, Aa1)" value={teacherForm.password} onChange={(e) => setTeacherForm({ ...teacherForm, password: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-300 text-sm" />
            <input required placeholder="Mobile Number" value={teacherForm.mobile_number} onChange={(e) => setTeacherForm({ ...teacherForm, mobile_number: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-300 text-sm" />
            <input type="email" placeholder="Email Address" value={teacherForm.email} onChange={(e) => setTeacherForm({ ...teacherForm, email: e.target.value })} className="sm:col-span-2 px-3 py-2 rounded-xl border border-slate-300 text-sm" />
          </div>
          <div>
            <p className="text-xs font-bold text-slate-700 mb-2">Assign Classes &amp; Mediums</p>
            <div className="grid grid-cols-2 gap-2">
              {[8, 9, 10].map((g) =>
                (['Kannada', 'English'] as const).map((med) => {
                  const active = teacherForm.assignments.some((a) => a.class_grade === g && a.medium === med);
                  return (
                    <button
                      type="button"
                      key={`${g}-${med}`}
                      onClick={() => toggleAssignment(g, med)}
                      className={`px-3 py-2 rounded-lg text-xs font-semibold border transition ${
                        active ? 'bg-royal-600 text-white border-royal-600' : 'bg-slate-50 text-slate-700 border-slate-200'
                      }`}
                    >
                      {g}th Standard – {med}
                    </button>
                  );
                })
              )}
            </div>
          </div>
          <button className="w-full py-2.5 rounded-xl bg-accentPurple-600 text-white font-bold text-sm">
            Create Teacher Account
          </button>
        </form>
      </Modal>

      {/* RESET TEACHER PASSWORD MODAL */}
      <Modal open={!!resetTeacherCode} title={`Reset Password (${resetTeacherCode})`} onClose={() => setResetTeacherCode(null)}>
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            try {
              const r = await apiRequest(`/admin/teachers/${resetTeacherCode}/reset-password`, {
                method: 'POST',
                body: JSON.stringify({ new_password: resetTeacherPw }),
              });
              flash(r.message);
              setResetTeacherCode(null);
            } catch (err: any) {
              flash(err.message);
            }
          }}
          className="space-y-4"
        >
          <input required type="password" placeholder="New Temporary Password (8+ chars, Aa1)" value={resetTeacherPw} onChange={(e) => setResetTeacherPw(e.target.value)} className="w-full px-4 py-2.5 rounded-xl border border-slate-300 text-sm" />
          <button className="w-full py-2.5 rounded-xl bg-navy-800 text-white font-bold text-sm">Reset Password</button>
        </form>
      </Modal>

      {/* ADD STUDENT MODAL */}
      <Modal open={showStudentModal} title="Add Student" onClose={() => setShowStudentModal(false)} maxWidth="max-w-xl">
        <form onSubmit={handleAddStudent} className="space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <input required placeholder="Student Full Name" value={studentForm.full_name} onChange={(e) => setStudentForm({ ...studentForm, full_name: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-300 text-sm" />
            <input required type="date" value={studentForm.date_of_birth} onChange={(e) => setStudentForm({ ...studentForm, date_of_birth: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-300 text-sm" />
            <select value={studentForm.gender} onChange={(e) => setStudentForm({ ...studentForm, gender: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white">
              <option value="Male">Male</option><option value="Female">Female</option><option value="Other">Other</option>
            </select>
            <input required placeholder="Parent Name" value={studentForm.parent_name} onChange={(e) => setStudentForm({ ...studentForm, parent_name: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-300 text-sm" />
            <input required placeholder="Parent Mobile (10 digits)" value={studentForm.parent_mobile} onChange={(e) => setStudentForm({ ...studentForm, parent_mobile: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-300 text-sm" />
            <input required placeholder="Emergency Contact" value={studentForm.emergency_contact} onChange={(e) => setStudentForm({ ...studentForm, emergency_contact: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-300 text-sm" />
            <select value={studentForm.class_grade} onChange={(e) => setStudentForm({ ...studentForm, class_grade: Number(e.target.value) })} className="px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white">
              <option value={8}>8th Standard</option><option value={9}>9th Standard</option><option value={10}>10th Standard</option>
            </select>
            <select value={studentForm.medium} onChange={(e) => setStudentForm({ ...studentForm, medium: e.target.value })} className="px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white">
              <option value="Kannada">Kannada Medium</option><option value="English">English Medium</option>
            </select>
            <input required placeholder="School Name" value={studentForm.school_name} onChange={(e) => setStudentForm({ ...studentForm, school_name: e.target.value })} className="sm:col-span-2 px-3 py-2 rounded-xl border border-slate-300 text-sm" />
            <textarea required placeholder="Complete Address" value={studentForm.address} onChange={(e) => setStudentForm({ ...studentForm, address: e.target.value })} className="sm:col-span-2 px-3 py-2 rounded-xl border border-slate-300 text-sm" />
          </div>
          <label className="flex items-center gap-2 text-xs text-slate-700">
            <input type="checkbox" checked={studentForm.auto_approve} onChange={(e) => setStudentForm({ ...studentForm, auto_approve: e.target.checked })} />
            Auto-approve and generate student account immediately
          </label>
          <button className="w-full py-2.5 rounded-xl bg-royal-600 text-white font-bold text-sm">Save Student</button>
        </form>
      </Modal>
    </DashboardLayout>
  );
};
