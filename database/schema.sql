-- =============================================================================
-- JNANASIRI - Tuition Management System
-- PostgreSQL 16 Production Database Schema
-- Includes all 13 required tables + supporting audit/config/RBAC tables
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. users
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    public_id VARCHAR(36) NOT NULL UNIQUE DEFAULT gen_random_uuid()::text,
    username VARCHAR(120) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL CHECK (role IN ('ADMIN', 'TEACHER', 'STUDENT')),
    full_name VARCHAR(180) NOT NULL,
    email VARCHAR(180),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    must_change_password BOOLEAN NOT NULL DEFAULT FALSE,
    failed_login_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until TIMESTAMPTZ,
    last_login_at TIMESTAMPTZ,
    password_changed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 8. academic_years
CREATE TABLE IF NOT EXISTS academic_years (
    id SERIAL PRIMARY KEY,
    name VARCHAR(40) NOT NULL UNIQUE,
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    is_current BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (end_date > start_date)
);

-- 5. classes
CREATE TABLE IF NOT EXISTS classes (
    id SERIAL PRIMARY KEY,
    code VARCHAR(20) NOT NULL UNIQUE,
    name VARCHAR(60) NOT NULL,
    grade_level INTEGER NOT NULL UNIQUE CHECK (grade_level IN (8, 9, 10)),
    materials_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 6. subjects
CREATE TABLE IF NOT EXISTS subjects (
    id SERIAL PRIMARY KEY,
    name VARCHAR(80) NOT NULL,
    code VARCHAR(30) NOT NULL,
    class_id INTEGER NOT NULL REFERENCES classes(id) ON DELETE CASCADE,
    medium VARCHAR(20) NOT NULL CHECK (medium IN ('Kannada', 'English')),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (class_id, medium, name)
);

-- 2. students
CREATE TABLE IF NOT EXISTS students (
    id SERIAL PRIMARY KEY,
    student_id VARCHAR(24) NOT NULL UNIQUE,
    user_id INTEGER UNIQUE REFERENCES users(id) ON DELETE SET NULL,
    full_name VARCHAR(180) NOT NULL,
    date_of_birth DATE NOT NULL,
    gender VARCHAR(20) NOT NULL CHECK (gender IN ('Male', 'Female', 'Other')),
    parent_name VARCHAR(180) NOT NULL,
    parent_mobile VARCHAR(20) NOT NULL,
    address TEXT NOT NULL,
    class_id INTEGER NOT NULL REFERENCES classes(id) ON DELETE RESTRICT,
    medium VARCHAR(20) NOT NULL CHECK (medium IN ('Kannada', 'English')),
    school_name VARCHAR(200) NOT NULL,
    academic_year_id INTEGER NOT NULL REFERENCES academic_years(id) ON DELETE RESTRICT,
    emergency_contact VARCHAR(20) NOT NULL,
    parent_consent BOOLEAN NOT NULL DEFAULT FALSE,
    consent_timestamp TIMESTAMPTZ,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'APPROVED', 'REJECTED', 'DISABLED')),
    rejection_reason TEXT,
    approved_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    approved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_student_class_medium_status ON students(class_id, medium, status);

CREATE TABLE IF NOT EXISTS student_admission_history (
    id SERIAL PRIMARY KEY,
    student_id_fk INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    action VARCHAR(40) NOT NULL,
    notes TEXT,
    performed_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. teachers
CREATE TABLE IF NOT EXISTS teachers (
    id SERIAL PRIMARY KEY,
    teacher_code VARCHAR(24) NOT NULL UNIQUE,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    full_name VARCHAR(180) NOT NULL,
    mobile_number VARCHAR(20) NOT NULL,
    email VARCHAR(180),
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'DISABLED')),
    created_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS teacher_class_assignments (
    id SERIAL PRIMARY KEY,
    teacher_id INTEGER NOT NULL REFERENCES teachers(id) ON DELETE CASCADE,
    class_id INTEGER NOT NULL REFERENCES classes(id) ON DELETE CASCADE,
    medium VARCHAR(20) NOT NULL CHECK (medium IN ('Kannada', 'English')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (teacher_id, class_id, medium)
);

CREATE TABLE IF NOT EXISTS holidays (
    id SERIAL PRIMARY KEY,
    holiday_date DATE NOT NULL,
    title VARCHAR(160) NOT NULL,
    class_id INTEGER REFERENCES classes(id) ON DELETE CASCADE,
    medium VARCHAR(20) CHECK (medium IS NULL OR medium IN ('Kannada', 'English')),
    academic_year_id INTEGER NOT NULL REFERENCES academic_years(id) ON DELETE CASCADE,
    created_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (holiday_date, class_id, medium)
);

-- 4. attendance
CREATE TABLE IF NOT EXISTS attendance (
    id SERIAL PRIMARY KEY,
    student_id_fk INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    class_id INTEGER NOT NULL REFERENCES classes(id) ON DELETE RESTRICT,
    medium VARCHAR(20) NOT NULL CHECK (medium IN ('Kannada', 'English')),
    academic_year_id INTEGER NOT NULL REFERENCES academic_years(id) ON DELETE RESTRICT,
    attendance_date DATE NOT NULL,
    status VARCHAR(15) NOT NULL CHECK (status IN ('PRESENT', 'ABSENT', 'HOLIDAY')),
    remarks VARCHAR(255),
    marked_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (student_id_fk, attendance_date)
);
CREATE INDEX IF NOT EXISTS ix_attendance_class_medium_date ON attendance(class_id, medium, attendance_date);

-- 10. attendance_audit_logs
CREATE TABLE IF NOT EXISTS attendance_audit_logs (
    id SERIAL PRIMARY KEY,
    attendance_id INTEGER REFERENCES attendance(id) ON DELETE SET NULL,
    student_id_fk INTEGER REFERENCES students(id) ON DELETE SET NULL,
    attendance_date DATE NOT NULL,
    action VARCHAR(30) NOT NULL,
    old_status VARCHAR(15),
    new_status VARCHAR(15) NOT NULL,
    reason TEXT,
    changed_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    changed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 7. study_materials (10th Standard only)
CREATE TABLE IF NOT EXISTS study_materials (
    id SERIAL PRIMARY KEY,
    public_id VARCHAR(36) NOT NULL UNIQUE DEFAULT gen_random_uuid()::text,
    title VARCHAR(220) NOT NULL,
    description TEXT,
    class_id INTEGER NOT NULL REFERENCES classes(id) ON DELETE RESTRICT,
    medium VARCHAR(20) NOT NULL CHECK (medium IN ('Kannada', 'English')),
    subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE RESTRICT,
    category VARCHAR(60) NOT NULL DEFAULT 'Chapter-wise Notes',
    chapter_name VARCHAR(180),
    original_filename VARCHAR(255),
    academic_year_id INTEGER REFERENCES academic_years(id) ON DELETE SET NULL,
    file_sha256 VARCHAR(64),
    folder_path VARCHAR(255),
    status VARCHAR(24) NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'ARCHIVED', 'DRAFT')),
    source_type VARCHAR(20) NOT NULL DEFAULT 'LOCAL' CHECK (source_type IN ('LOCAL', 'GOOGLE_DRIVE')),
    storage_key VARCHAR(255),
    drive_file_id VARCHAR(255),
    mime_type VARCHAR(120) NOT NULL DEFAULT 'application/pdf',
    file_size_bytes INTEGER,
    page_count INTEGER,
    is_published BOOLEAN NOT NULL DEFAULT TRUE,
    uploaded_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_materials_medium_subject_pub ON study_materials(medium, subject_id, is_published);
CREATE INDEX IF NOT EXISTS ix_materials_sha256 ON study_materials(file_sha256);

CREATE TABLE IF NOT EXISTS material_upload_history (
    id SERIAL PRIMARY KEY,
    batch_id VARCHAR(36) NOT NULL,
    material_id INTEGER REFERENCES study_materials(id) ON DELETE SET NULL,
    original_filename VARCHAR(255) NOT NULL,
    title VARCHAR(220) NOT NULL,
    medium VARCHAR(20) NOT NULL,
    subject_name VARCHAR(80) NOT NULL,
    category VARCHAR(60) NOT NULL,
    academic_year VARCHAR(40),
    file_size_bytes INTEGER,
    storage_destination VARCHAR(20) NOT NULL DEFAULT 'LOCAL' CHECK (storage_destination IN ('LOCAL', 'GOOGLE_DRIVE')),
    folder_path VARCHAR(255),
    upload_status VARCHAR(24) NOT NULL CHECK (upload_status IN ('SUCCESS', 'FAILED', 'DUPLICATE')),
    error_message TEXT,
    uploaded_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    uploaded_by_name VARCHAR(180),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_upload_history_batch ON material_upload_history(batch_id);

-- 11. material_access_logs
CREATE TABLE IF NOT EXISTS material_access_logs (
    id SERIAL PRIMARY KEY,
    material_id INTEGER REFERENCES study_materials(id) ON DELETE SET NULL,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    student_code VARCHAR(24),
    action VARCHAR(40) NOT NULL,
    ip_address VARCHAR(64),
    user_agent VARCHAR(255),
    details TEXT,
    accessed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 9. announcements
CREATE TABLE IF NOT EXISTS announcements (
    id SERIAL PRIMARY KEY,
    title VARCHAR(200) NOT NULL,
    content TEXT NOT NULL,
    target_role VARCHAR(20) NOT NULL DEFAULT 'ALL' CHECK (target_role IN ('ALL', 'STUDENT', 'TEACHER')),
    target_class_id INTEGER REFERENCES classes(id) ON DELETE SET NULL,
    target_medium VARCHAR(20) CHECK (target_medium IS NULL OR target_medium IN ('Kannada', 'English')),
    priority VARCHAR(20) NOT NULL DEFAULT 'NORMAL' CHECK (priority IN ('NORMAL', 'IMPORTANT', 'URGENT')),
    is_published BOOLEAN NOT NULL DEFAULT TRUE,
    created_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 12. user_sessions
CREATE TABLE IF NOT EXISTS user_sessions (
    id SERIAL PRIMARY KEY,
    session_token_hash VARCHAR(128) NOT NULL UNIQUE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    ip_address VARCHAR(64),
    user_agent VARCHAR(255),
    is_revoked BOOLEAN NOT NULL DEFAULT FALSE,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 13. password_reset_tokens
CREATE TABLE IF NOT EXISTS password_reset_tokens (
    id SERIAL PRIMARY KEY,
    token_hash VARCHAR(128) NOT NULL UNIQUE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    requested_by_role VARCHAR(20) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'USED', 'EXPIRED')),
    expires_at TIMESTAMPTZ NOT NULL,
    used_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Supporting Admin Tables
CREATE TABLE IF NOT EXISTS site_settings (
    id SERIAL PRIMARY KEY,
    key VARCHAR(100) NOT NULL UNIQUE,
    value TEXT NOT NULL,
    description VARCHAR(255),
    updated_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS role_permissions (
    id SERIAL PRIMARY KEY,
    role VARCHAR(20) NOT NULL CHECK (role IN ('ADMIN', 'TEACHER', 'STUDENT')),
    permission_key VARCHAR(80) NOT NULL,
    is_allowed BOOLEAN NOT NULL DEFAULT TRUE,
    description VARCHAR(200),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (role, permission_key)
);

CREATE TABLE IF NOT EXISTS security_audit_logs (
    id SERIAL PRIMARY KEY,
    event_type VARCHAR(60) NOT NULL,
    severity VARCHAR(20) NOT NULL DEFAULT 'INFO' CHECK (severity IN ('INFO', 'WARNING', 'CRITICAL')),
    actor_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    actor_username VARCHAR(120),
    actor_role VARCHAR(20),
    target_type VARCHAR(50),
    target_id VARCHAR(60),
    ip_address VARCHAR(64),
    summary TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
