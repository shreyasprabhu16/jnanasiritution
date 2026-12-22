from __future__ import annotations

import uuid
from datetime import datetime, date, timezone

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Index,
)
from sqlalchemy.orm import relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


# 1. users
class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    public_id = Column(String(36), unique=True, nullable=False, default=new_uuid, index=True)
    username = Column(String(120), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), nullable=False, index=True)  # ADMIN | TEACHER | STUDENT
    full_name = Column(String(180), nullable=False)
    email = Column(String(180), nullable=True, index=True)
    is_active = Column(Boolean, nullable=False, default=True)
    must_change_password = Column(Boolean, nullable=False, default=False)
    failed_login_attempts = Column(Integer, nullable=False, default=0)
    locked_until = Column(DateTime(timezone=True), nullable=True)
    last_login_at = Column(DateTime(timezone=True), nullable=True)
    password_changed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    student = relationship("Student", back_populates="user", uselist=False, foreign_keys="Student.user_id")
    teacher = relationship("Teacher", back_populates="user", uselist=False, foreign_keys="Teacher.user_id")
    sessions = relationship("UserSession", back_populates="user", cascade="all, delete-orphan")


# 8. academic_years
class AcademicYear(Base):
    __tablename__ = "academic_years"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(40), unique=True, nullable=False)  # e.g., 2026-27
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    is_current = Column(Boolean, nullable=False, default=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


# 5. classes
class ClassRoom(Base):
    __tablename__ = "classes"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(20), unique=True, nullable=False)  # 8TH | 9TH | 10TH
    name = Column(String(60), nullable=False)  # 8th Standard | 9th Standard | 10th Standard
    grade_level = Column(Integer, unique=True, nullable=False)  # 8 | 9 | 10
    materials_enabled = Column(Boolean, nullable=False, default=False)  # TRUE ONLY for 10th!
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


# 6. subjects
class Subject(Base):
    __tablename__ = "subjects"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(80), nullable=False)
    code = Column(String(30), nullable=False)
    class_id = Column(Integer, ForeignKey("classes.id", ondelete="CASCADE"), nullable=False)
    medium = Column(String(20), nullable=False)  # Kannada | English
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    classroom = relationship("ClassRoom")

    __table_args__ = (
        UniqueConstraint("class_id", "medium", "name", name="uq_subject_class_medium_name"),
    )


# 2. students
class Student(Base):
    __tablename__ = "students"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(String(24), unique=True, nullable=False, index=True)  # e.g., JN1001
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), unique=True, nullable=True)

    full_name = Column(String(180), nullable=False, index=True)
    date_of_birth = Column(Date, nullable=False)
    gender = Column(String(20), nullable=False)  # Male | Female | Other
    parent_name = Column(String(180), nullable=False)
    parent_mobile = Column(String(20), nullable=False, index=True)
    address = Column(Text, nullable=False)
    class_id = Column(Integer, ForeignKey("classes.id", ondelete="RESTRICT"), nullable=False, index=True)
    medium = Column(String(20), nullable=False, index=True)  # Kannada | English
    school_name = Column(String(200), nullable=False)
    academic_year_id = Column(Integer, ForeignKey("academic_years.id", ondelete="RESTRICT"), nullable=False, index=True)
    emergency_contact = Column(String(20), nullable=False)
    parent_consent = Column(Boolean, nullable=False, default=False)
    consent_timestamp = Column(DateTime(timezone=True), nullable=True)

    status = Column(String(20), nullable=False, default="PENDING", index=True)  # PENDING | APPROVED | REJECTED | DISABLED
    rejection_reason = Column(Text, nullable=True)
    approved_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    user = relationship("User", back_populates="student", foreign_keys=[user_id])
    approved_by = relationship("User", foreign_keys=[approved_by_id])
    classroom = relationship("ClassRoom")
    academic_year = relationship("AcademicYear")
    admission_history = relationship("StudentAdmissionHistory", back_populates="student", cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_student_class_medium_status", "class_id", "medium", "status"),
    )


class StudentAdmissionHistory(Base):
    __tablename__ = "student_admission_history"

    id = Column(Integer, primary_key=True, index=True)
    student_id_fk = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    action = Column(String(40), nullable=False)  # REGISTERED | APPROVED | REJECTED | UPDATED | DISABLED | ENABLED | PASSWORD_RESET
    notes = Column(Text, nullable=True)
    performed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    student = relationship("Student", back_populates="admission_history")
    performed_by = relationship("User")


# 3. teachers
class Teacher(Base):
    __tablename__ = "teachers"

    id = Column(Integer, primary_key=True, index=True)
    teacher_code = Column(String(24), unique=True, nullable=False, index=True)  # e.g., TCH101
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    full_name = Column(String(180), nullable=False)
    mobile_number = Column(String(20), nullable=False)
    email = Column(String(180), nullable=True)
    status = Column(String(20), nullable=False, default="ACTIVE", index=True)  # ACTIVE | DISABLED
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    user = relationship("User", back_populates="teacher", foreign_keys=[user_id])
    created_by = relationship("User", foreign_keys=[created_by_id])
    assignments = relationship("TeacherClassAssignment", back_populates="teacher", cascade="all, delete-orphan")


class TeacherClassAssignment(Base):
    __tablename__ = "teacher_class_assignments"

    id = Column(Integer, primary_key=True, index=True)
    teacher_id = Column(Integer, ForeignKey("teachers.id", ondelete="CASCADE"), nullable=False, index=True)
    class_id = Column(Integer, ForeignKey("classes.id", ondelete="CASCADE"), nullable=False)
    medium = Column(String(20), nullable=False)  # Kannada | English
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    teacher = relationship("Teacher", back_populates="assignments")
    classroom = relationship("ClassRoom")

    __table_args__ = (
        UniqueConstraint("teacher_id", "class_id", "medium", name="uq_teacher_class_medium"),
    )


class Holiday(Base):
    __tablename__ = "holidays"

    id = Column(Integer, primary_key=True, index=True)
    holiday_date = Column(Date, nullable=False, index=True)
    title = Column(String(160), nullable=False)
    class_id = Column(Integer, ForeignKey("classes.id", ondelete="CASCADE"), nullable=True)  # null = all classes
    medium = Column(String(20), nullable=True)  # null = all mediums
    academic_year_id = Column(Integer, ForeignKey("academic_years.id", ondelete="CASCADE"), nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (
        UniqueConstraint("holiday_date", "class_id", "medium", name="uq_holiday_scope"),
    )


# 4. attendance
class Attendance(Base):
    __tablename__ = "attendance"

    id = Column(Integer, primary_key=True, index=True)
    student_id_fk = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    class_id = Column(Integer, ForeignKey("classes.id", ondelete="RESTRICT"), nullable=False, index=True)
    medium = Column(String(20), nullable=False, index=True)
    academic_year_id = Column(Integer, ForeignKey("academic_years.id", ondelete="RESTRICT"), nullable=False)
    attendance_date = Column(Date, nullable=False, index=True)
    status = Column(String(15), nullable=False)  # PRESENT | ABSENT | HOLIDAY
    remarks = Column(String(255), nullable=True)
    marked_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    student = relationship("Student")
    classroom = relationship("ClassRoom")
    marked_by = relationship("User", foreign_keys=[marked_by_id])
    updated_by = relationship("User", foreign_keys=[updated_by_id])

    __table_args__ = (
        UniqueConstraint("student_id_fk", "attendance_date", name="uq_attendance_student_date"),
        Index("ix_attendance_class_medium_date", "class_id", "medium", "attendance_date"),
    )


# 10. attendance_audit_logs
class AttendanceAuditLog(Base):
    __tablename__ = "attendance_audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    attendance_id = Column(Integer, ForeignKey("attendance.id", ondelete="SET NULL"), nullable=True, index=True)
    student_id_fk = Column(Integer, ForeignKey("students.id", ondelete="SET NULL"), nullable=True)
    attendance_date = Column(Date, nullable=False)
    action = Column(String(30), nullable=False)  # MARKED | UPDATED
    old_status = Column(String(15), nullable=True)
    new_status = Column(String(15), nullable=False)
    reason = Column(Text, nullable=True)
    changed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    changed_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    changed_by = relationship("User")


# 7. study_materials (STRICTLY 10th Standard only)
class StudyMaterial(Base):
    __tablename__ = "study_materials"

    id = Column(Integer, primary_key=True, index=True)
    public_id = Column(String(36), unique=True, nullable=False, default=new_uuid, index=True)
    title = Column(String(220), nullable=False)
    description = Column(Text, nullable=True)
    class_id = Column(Integer, ForeignKey("classes.id", ondelete="RESTRICT"), nullable=False, index=True)  # Always 10th
    medium = Column(String(20), nullable=False, index=True)  # Kannada | English
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=False, index=True)
    category = Column(String(60), nullable=False, default="Chapter-wise Notes")
    # Chapter-wise Notes | Mathematics Formula | Model Question Papers | Previous Year Question Papers
    chapter_name = Column(String(180), nullable=True)

    # Backend-ONLY private source fields (NEVER serialized to Student/public APIs!)
    original_filename = Column(String(255), nullable=True)
    academic_year_id = Column(Integer, ForeignKey("academic_years.id", ondelete="SET NULL"), nullable=True, index=True)
    file_sha256 = Column(String(64), nullable=True, index=True)
    folder_path = Column(String(255), nullable=True)
    status = Column(String(24), nullable=False, default="ACTIVE", index=True)  # ACTIVE | ARCHIVED | DRAFT
    source_type = Column(String(20), nullable=False, default="LOCAL")  # LOCAL | GOOGLE_DRIVE
    storage_key = Column(String(255), nullable=True)  # relative path inside private_storage
    drive_file_id = Column(String(255), nullable=True)  # NEVER exposed to frontend/student API!
    mime_type = Column(String(120), nullable=False, default="application/pdf")
    file_size_bytes = Column(Integer, nullable=True)
    page_count = Column(Integer, nullable=True)

    is_published = Column(Boolean, nullable=False, default=True, index=True)
    uploaded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    classroom = relationship("ClassRoom")
    subject = relationship("Subject")
    academic_year = relationship("AcademicYear")
    uploaded_by = relationship("User")

    __table_args__ = (
        Index("ix_materials_medium_subject_pub", "medium", "subject_id", "is_published"),
    )


class MaterialUploadHistory(Base):
    __tablename__ = "material_upload_history"

    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(String(36), nullable=False, index=True)
    material_id = Column(Integer, ForeignKey("study_materials.id", ondelete="SET NULL"), nullable=True)
    original_filename = Column(String(255), nullable=False)
    title = Column(String(220), nullable=False)
    medium = Column(String(20), nullable=False)
    subject_name = Column(String(80), nullable=False)
    category = Column(String(60), nullable=False)
    academic_year = Column(String(40), nullable=True)
    file_size_bytes = Column(Integer, nullable=True)
    storage_destination = Column(String(20), nullable=False, default="LOCAL")  # LOCAL | GOOGLE_DRIVE
    folder_path = Column(String(255), nullable=True)
    upload_status = Column(String(24), nullable=False)  # SUCCESS | FAILED | DUPLICATE
    error_message = Column(Text, nullable=True)
    uploaded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    uploaded_by_name = Column(String(180), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)


# 11. material_access_logs
class MaterialAccessLog(Base):
    __tablename__ = "material_access_logs"

    id = Column(Integer, primary_key=True, index=True)
    material_id = Column(Integer, ForeignKey("study_materials.id", ondelete="SET NULL"), nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    student_code = Column(String(24), nullable=True)
    action = Column(String(40), nullable=False)  # VIEW_LIST | VIEW_CONTENT | DENIED_CLASS | DENIED_MEDIUM | DENIED_DISABLED | UPLOAD | DELETE
    ip_address = Column(String(64), nullable=True)
    user_agent = Column(String(255), nullable=True)
    details = Column(Text, nullable=True)
    accessed_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    user = relationship("User")
    material = relationship("StudyMaterial")


# 9. announcements
class Announcement(Base):
    __tablename__ = "announcements"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=False)
    content = Column(Text, nullable=False)
    target_role = Column(String(20), nullable=False, default="ALL")  # ALL | STUDENT | TEACHER
    target_class_id = Column(Integer, ForeignKey("classes.id", ondelete="SET NULL"), nullable=True)
    target_medium = Column(String(20), nullable=True)  # Kannada | English | None (all)
    priority = Column(String(20), nullable=False, default="NORMAL")  # NORMAL | IMPORTANT | URGENT
    is_published = Column(Boolean, nullable=False, default=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    classroom = relationship("ClassRoom")
    created_by = relationship("User")


# 12. user_sessions
class UserSession(Base):
    __tablename__ = "user_sessions"

    id = Column(Integer, primary_key=True, index=True)
    session_token_hash = Column(String(128), unique=True, nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    ip_address = Column(String(64), nullable=True)
    user_agent = Column(String(255), nullable=True)
    is_revoked = Column(Boolean, nullable=False, default=False)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    last_seen_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    user = relationship("User", back_populates="sessions")


# 13. password_reset_tokens
class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id = Column(Integer, primary_key=True, index=True)
    token_hash = Column(String(128), unique=True, nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    requested_by_role = Column(String(20), nullable=False)
    status = Column(String(20), nullable=False, default="ACTIVE")  # ACTIVE | USED | EXPIRED
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    user = relationship("User")


# Supporting tables for Admin Control Centre
class SiteSetting(Base):
    __tablename__ = "site_settings"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(100), unique=True, nullable=False, index=True)
    value = Column(Text, nullable=False)
    description = Column(String(255), nullable=True)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class RolePermission(Base):
    __tablename__ = "role_permissions"

    id = Column(Integer, primary_key=True, index=True)
    role = Column(String(20), nullable=False, index=True)  # ADMIN | TEACHER | STUDENT
    permission_key = Column(String(80), nullable=False)
    is_allowed = Column(Boolean, nullable=False, default=True)
    description = Column(String(200), nullable=True)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        UniqueConstraint("role", "permission_key", name="uq_role_permission"),
    )


class SecurityAuditLog(Base):
    __tablename__ = "security_audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    event_type = Column(String(60), nullable=False, index=True)
    severity = Column(String(20), nullable=False, default="INFO")  # INFO | WARNING | CRITICAL
    actor_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_username = Column(String(120), nullable=True)
    actor_role = Column(String(20), nullable=True)
    target_type = Column(String(50), nullable=True)
    target_id = Column(String(60), nullable=True)
    ip_address = Column(String(64), nullable=True)
    summary = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)
