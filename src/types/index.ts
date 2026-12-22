export type Role = 'ADMIN' | 'TEACHER' | 'STUDENT';
export type Medium = 'Kannada' | 'English';

export interface AssignedClass {
  class_id: number;
  class_code?: string;
  class_name: string;
  grade_level: number;
  medium: Medium;
  student_count?: number;
  today_present?: number;
  today_absent?: number;
}

export interface UserProfile {
  public_id: string;
  username: string;
  role: Role;
  full_name: string;
  email?: string | null;
  must_change_password: boolean;
  is_active: boolean;
  student_id?: string | null;
  class_code?: string | null;
  class_name?: string | null;
  grade_level?: number | null;
  medium?: Medium | null;
  materials_allowed: boolean;
  teacher_code?: string | null;
  assigned_classes: AssignedClass[];
}

export interface StudentRecord {
  id: number;
  student_id: string;
  full_name: string;
  username?: string | null;
  date_of_birth: string;
  gender: string;
  parent_name: string;
  parent_mobile: string;
  address: string;
  class_id: number;
  class_name: string;
  grade_level: number;
  medium: Medium;
  school_name: string;
  academic_year_id: number;
  academic_year_name: string;
  emergency_contact: string;
  parent_consent: boolean;
  status: 'PENDING' | 'APPROVED' | 'REJECTED' | 'DISABLED';
  rejection_reason?: string | null;
  approved_at?: string | null;
  created_at: string;
}

export interface TeacherRecord {
  id: number;
  teacher_code: string;
  username: string;
  full_name: string;
  mobile_number: string;
  email?: string | null;
  status: 'ACTIVE' | 'DISABLED';
  must_change_password: boolean;
  assigned_classes: AssignedClass[];
  last_login_at?: string | null;
  created_at: string;
}

export interface AttendanceSummary {
  student_db_id: number;
  student_id: string;
  full_name: string;
  class_id: number;
  grade_level?: number | null;
  class_name: string;
  medium: Medium;
  total_working_days: number;
  present_days: number;
  absent_days: number;
  holiday_days: number;
  attendance_percentage: number;
  min_required_percentage: number;
  eligibility_status: string;
  is_eligible: boolean;
  is_below_75: boolean;
}

export interface StudyMaterialItem {
  id: string; // opaque UUID only
  title: string;
  description?: string | null;
  medium: Medium;
  subject_id: number;
  subject_name: string;
  category: string;
  chapter_name?: string | null;
  mime_type: string;
  page_count?: number | null;
  is_published?: boolean;
  source_type?: string;
  file_size_bytes?: number | null;
  created_at: string;
}

export interface ViewerWatermark {
  header: string;
  student_name: string;
  student_id: string;
  class_name: string;
  medium: string;
  timestamp: string;
}

export interface AnnouncementItem {
  id: number;
  title: string;
  content: string;
  target_role?: string;
  target_medium?: string | null;
  priority: 'NORMAL' | 'IMPORTANT' | 'URGENT';
  is_published?: boolean;
  created_at: string;
}
