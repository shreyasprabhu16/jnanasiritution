import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CheckCircle2, ClipboardList, ShieldCheck } from 'lucide-react';
import { Navbar } from '../components/Navbar';
import { Footer } from '../components/Footer';
import { apiRequest } from '../api/client';

interface AcademicYearOption {
  id: number;
  name: string;
  is_current: boolean;
}

interface Confirmation {
  student_id: string;
  full_name: string;
  class_name: string;
  medium: string;
  academic_year: string;
  status: string;
  message: string;
}

export const RegisterPage: React.FC = () => {
  const [years, setYears] = useState<AcademicYearOption[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmation, setConfirmation] = useState<Confirmation | null>(null);

  const [form, setForm] = useState({
    full_name: '',
    date_of_birth: '',
    gender: 'Male',
    parent_name: '',
    parent_mobile: '',
    address: '',
    class_grade: 10,
    medium: 'English',
    school_name: '',
    academic_year_id: '' as string | number,
    emergency_contact: '',
    parent_consent: false,
  });

  useEffect(() => {
    apiRequest<{ academic_years: AcademicYearOption[] }>('/public/info')
      .then((info) => {
        setYears(info.academic_years);
        const cur = info.academic_years.find((y) => y.is_current) || info.academic_years[0];
        if (cur) setForm((f) => ({ ...f, academic_year_id: cur.id }));
      })
      .catch(() => {});
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!form.parent_consent) {
      setError('Parent/Guardian consent is required before submitting.');
      return;
    }
    setSubmitting(true);
    try {
      const res = await apiRequest<Confirmation>('/public/register-student', {
        method: 'POST',
        body: JSON.stringify({
          ...form,
          class_grade: Number(form.class_grade),
          academic_year_id: form.academic_year_id ? Number(form.academic_year_id) : undefined,
        }),
      });
      setConfirmation(res);
    } catch (err: any) {
      setError(err.message || 'Registration failed. Please check all fields.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-slate-50">
      <Navbar />
      <main className="flex-1 max-w-4xl w-full mx-auto px-4 sm:px-6 py-10">
        {confirmation ? (
          <div className="bg-white rounded-3xl border border-emerald-200 shadow-lg p-8 sm:p-10 text-center">
            <div className="w-16 h-16 rounded-full bg-emerald-100 text-emerald-600 flex items-center justify-center mx-auto mb-5">
              <CheckCircle2 className="w-10 h-10" />
            </div>
            <h1 className="text-2xl sm:text-3xl font-extrabold text-navy-900">Registration Submitted!</h1>
            <p className="mt-2 text-slate-600 max-w-lg mx-auto">{confirmation.message}</p>

            <div className="mt-6 bg-royal-50 border border-royal-100 rounded-2xl p-5 max-w-md mx-auto text-left space-y-2 text-sm">
              <div className="flex justify-between">
                <span className="text-slate-600">Student ID</span>
                <span className="font-extrabold text-royal-700">{confirmation.student_id}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-600">Full Name</span>
                <span className="font-semibold text-navy-900">{confirmation.full_name}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-600">Class</span>
                <span className="font-semibold text-navy-900">{confirmation.class_name}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-600">Medium</span>
                <span className="font-semibold text-navy-900">{confirmation.medium} Medium</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-600">Academic Year</span>
                <span className="font-semibold text-navy-900">{confirmation.academic_year}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-600">Application Status</span>
                <span className="px-2.5 py-0.5 rounded-full bg-amber-100 text-amber-800 font-bold text-xs">
                  {confirmation.status}
                </span>
              </div>
            </div>

            <p className="mt-5 text-xs text-slate-500">
              For your privacy, login passwords are never shown on public pages. Please keep your Student ID for reference.
            </p>
            <div className="mt-6 flex flex-wrap justify-center gap-3">
              <Link to="/" className="px-5 py-2.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-800 font-semibold text-sm">
                Back to Home
              </Link>
              <Link to="/student/login" className="px-5 py-2.5 rounded-xl bg-royal-600 hover:bg-royal-700 text-white font-semibold text-sm">
                Go to Student Login
              </Link>
            </div>
          </div>
        ) : (
          <div className="bg-white rounded-3xl border border-slate-200 shadow-lg overflow-hidden">
            <div className="bg-gradient-to-r from-navy-900 via-royal-800 to-accentPurple-700 px-6 sm:px-10 py-8 text-white">
              <div className="flex items-center gap-3">
                <div className="w-11 h-11 rounded-xl bg-white/15 flex items-center justify-center">
                  <ClipboardList className="w-6 h-6" />
                </div>
                <div>
                  <h1 className="text-2xl sm:text-3xl font-extrabold">Student Registration</h1>
                  <p className="text-skyLight-100 text-sm">
                    8th, 9th &amp; 10th Standard &bull; Kannada &amp; English Medium
                  </p>
                </div>
              </div>
            </div>

            <form onSubmit={handleSubmit} className="p-6 sm:p-10 space-y-6">
              {error && (
                <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-sm font-medium">
                  {error}
                </div>
              )}

              <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
                <div className="md:col-span-2">
                  <label className="block text-sm font-semibold text-slate-700 mb-1.5">1. Student Full Name *</label>
                  <input
                    required
                    type="text"
                    value={form.full_name}
                    onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                    placeholder="Enter student's full name"
                    className="w-full px-4 py-2.5 rounded-xl border border-slate-300 focus:ring-2 focus:ring-royal-500 focus:border-royal-500 outline-none"
                  />
                </div>

                <div>
                  <label className="block text-sm font-semibold text-slate-700 mb-1.5">2. Date of Birth *</label>
                  <input
                    required
                    type="date"
                    value={form.date_of_birth}
                    onChange={(e) => setForm({ ...form, date_of_birth: e.target.value })}
                    className="w-full px-4 py-2.5 rounded-xl border border-slate-300 focus:ring-2 focus:ring-royal-500 outline-none"
                  />
                </div>

                <div>
                  <label className="block text-sm font-semibold text-slate-700 mb-1.5">3. Gender *</label>
                  <select
                    value={form.gender}
                    onChange={(e) => setForm({ ...form, gender: e.target.value })}
                    className="w-full px-4 py-2.5 rounded-xl border border-slate-300 focus:ring-2 focus:ring-royal-500 outline-none bg-white"
                  >
                    <option value="Male">Male</option>
                    <option value="Female">Female</option>
                    <option value="Other">Other</option>
                  </select>
                </div>

                <div>
                  <label className="block text-sm font-semibold text-slate-700 mb-1.5">4. Parent / Guardian Name *</label>
                  <input
                    required
                    type="text"
                    value={form.parent_name}
                    onChange={(e) => setForm({ ...form, parent_name: e.target.value })}
                    placeholder="Parent or guardian full name"
                    className="w-full px-4 py-2.5 rounded-xl border border-slate-300 focus:ring-2 focus:ring-royal-500 outline-none"
                  />
                </div>

                <div>
                  <label className="block text-sm font-semibold text-slate-700 mb-1.5">5. Parent Mobile Number *</label>
                  <input
                    required
                    type="tel"
                    value={form.parent_mobile}
                    onChange={(e) => setForm({ ...form, parent_mobile: e.target.value })}
                    placeholder="10-digit mobile number"
                    className="w-full px-4 py-2.5 rounded-xl border border-slate-300 focus:ring-2 focus:ring-royal-500 outline-none"
                  />
                </div>

                <div className="md:col-span-2">
                  <label className="block text-sm font-semibold text-slate-700 mb-1.5">6. Complete Address *</label>
                  <textarea
                    required
                    rows={2}
                    value={form.address}
                    onChange={(e) => setForm({ ...form, address: e.target.value })}
                    placeholder="House no., street, locality, city, PIN code"
                    className="w-full px-4 py-2.5 rounded-xl border border-slate-300 focus:ring-2 focus:ring-royal-500 outline-none"
                  />
                </div>

                <div>
                  <label className="block text-sm font-semibold text-slate-700 mb-1.5">7. Class *</label>
                  <select
                    value={form.class_grade}
                    onChange={(e) => setForm({ ...form, class_grade: Number(e.target.value) })}
                    className="w-full px-4 py-2.5 rounded-xl border border-slate-300 focus:ring-2 focus:ring-royal-500 outline-none bg-white"
                  >
                    <option value={8}>8th Standard</option>
                    <option value={9}>9th Standard</option>
                    <option value={10}>10th Standard</option>
                  </select>
                </div>

                <div>
                  <label className="block text-sm font-semibold text-slate-700 mb-1.5">8. Medium *</label>
                  <select
                    value={form.medium}
                    onChange={(e) => setForm({ ...form, medium: e.target.value })}
                    className="w-full px-4 py-2.5 rounded-xl border border-slate-300 focus:ring-2 focus:ring-royal-500 outline-none bg-white"
                  >
                    <option value="Kannada">Kannada Medium</option>
                    <option value="English">English Medium</option>
                  </select>
                </div>

                <div>
                  <label className="block text-sm font-semibold text-slate-700 mb-1.5">9. School Name *</label>
                  <input
                    required
                    type="text"
                    value={form.school_name}
                    onChange={(e) => setForm({ ...form, school_name: e.target.value })}
                    placeholder="Current school name"
                    className="w-full px-4 py-2.5 rounded-xl border border-slate-300 focus:ring-2 focus:ring-royal-500 outline-none"
                  />
                </div>

                <div>
                  <label className="block text-sm font-semibold text-slate-700 mb-1.5">10. Academic Year *</label>
                  <select
                    value={form.academic_year_id}
                    onChange={(e) => setForm({ ...form, academic_year_id: e.target.value })}
                    className="w-full px-4 py-2.5 rounded-xl border border-slate-300 focus:ring-2 focus:ring-royal-500 outline-none bg-white"
                  >
                    {years.map((y) => (
                      <option key={y.id} value={y.id}>
                        {y.name} {y.is_current ? '(Current)' : ''}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="md:col-span-2">
                  <label className="block text-sm font-semibold text-slate-700 mb-1.5">11. Emergency Contact Number *</label>
                  <input
                    required
                    type="tel"
                    value={form.emergency_contact}
                    onChange={(e) => setForm({ ...form, emergency_contact: e.target.value })}
                    placeholder="10-digit emergency contact number"
                    className="w-full px-4 py-2.5 rounded-xl border border-slate-300 focus:ring-2 focus:ring-royal-500 outline-none"
                  />
                </div>
              </div>

              <label className="flex items-start gap-3 p-4 rounded-xl bg-royal-50 border border-royal-100 cursor-pointer">
                <input
                  type="checkbox"
                  checked={form.parent_consent}
                  onChange={(e) => setForm({ ...form, parent_consent: e.target.checked })}
                  className="mt-1 w-4 h-4 accent-royal-600 rounded"
                />
                <span className="text-sm text-slate-700">
                  <strong>12. Parent/Guardian Consent *:</strong> I confirm that the information provided is accurate and I give consent for JNANASIRI to store my child&apos;s educational and attendance details securely in accordance with applicable child data protection standards.
                </span>
              </label>

              <div className="flex items-center justify-between flex-wrap gap-3 pt-2">
                <p className="text-xs text-slate-500 flex items-center gap-1.5">
                  <ShieldCheck className="w-4 h-4 text-emerald-600" />
                  Stored securely in PostgreSQL &bull; Admin approval required
                </p>
                <button
                  type="submit"
                  disabled={submitting}
                  className="px-8 py-3 rounded-xl bg-gradient-to-r from-royal-600 to-accentPurple-600 hover:from-royal-700 hover:to-accentPurple-700 text-white font-bold shadow-lg transition disabled:opacity-60"
                >
                  {submitting ? 'Submitting...' : 'Submit Registration'}
                </button>
              </div>
            </form>
          </div>
        )}
      </main>
      <Footer />
    </div>
  );
};
