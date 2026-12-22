from __future__ import annotations

import re
from datetime import date, datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


MediumType = Literal["Kannada", "English"]
GenderType = Literal["Male", "Female", "Other"]
RoleType = Literal["ADMIN", "TEACHER", "STUDENT"]
AttendanceStatusType = Literal["PRESENT", "ABSENT", "HOLIDAY"]
MaterialCategoryType = Literal[
    "Chapter-wise Notes",
    "Mathematics Formula",
    "Model Question Papers",
    "Previous Year Question Papers",
]


# ---------------------------------------------------------------------------
# Auth Schemas
# ---------------------------------------------------------------------------
class LoginRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=1, max_length=200)


class AdminSetupRequest(BaseModel):
    setup_token: str = Field(..., min_length=1, max_length=256)
    full_name: str = Field(..., min_length=2, max_length=180)
    username: str = Field(..., min_length=4, max_length=80)
    email: Optional[str] = Field(None, max_length=180)
    password: str = Field(..., min_length=10, max_length=200)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=200)
    new_password: str = Field(..., min_length=8, max_length=200)


class ForgotPasswordRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=120)
    role: RoleType


class ResetPasswordConfirmRequest(BaseModel):
    token: str = Field(..., min_length=16, max_length=256)
    new_password: str = Field(..., min_length=8, max_length=200)


class UserProfileOut(BaseModel):
    public_id: str
    username: str
    role: str
    full_name: str
    email: Optional[str] = None
    must_change_password: bool
    is_active: bool
    student_id: Optional[str] = None
    class_code: Optional[str] = None
    class_name: Optional[str] = None
    grade_level: Optional[int] = None
    medium: Optional[str] = None
    materials_allowed: bool = False
    teacher_code: Optional[str] = None
    assigned_classes: List[dict] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Student Registration & Management (NEVER expose password or password_hash!)
# ---------------------------------------------------------------------------
PHONE_RE = re.compile(r"^[6-9]\d{9}$")


class StudentRegistrationRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=180)
    date_of_birth: date
    gender: GenderType
    parent_name: str = Field(..., min_length=2, max_length=180)
    parent_mobile: str = Field(..., min_length=10, max_length=15)
    address: str = Field(..., min_length=5, max_length=1000)
    class_grade: Literal[8, 9, 10]
    medium: MediumType
    school_name: str = Field(..., min_length=2, max_length=200)
    academic_year_id: Optional[int] = None
    emergency_contact: str = Field(..., min_length=10, max_length=15)
    parent_consent: bool

    @field_validator("parent_mobile", "emergency_contact")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        digits = re.sub(r"\D", "", v)
        if digits.startswith("91") and len(digits) == 12:
            digits = digits[2:]
        if not PHONE_RE.match(digits):
            raise ValueError("Enter a valid 10-digit Indian mobile number.")
        return digits

    @field_validator("date_of_birth")
    @classmethod
    def validate_dob(cls, v: date) -> date:
        if v >= date.today():
            raise ValueError("Date of birth must be in the past.")
        if v.year < 1995 or v.year > date.today().year - 5:
            raise ValueError("Please enter a valid student date of birth.")
        return v

    @field_validator("parent_consent")
    @classmethod
    def require_consent(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Parent/Guardian consent is required to register.")
        return v


class StudentRegistrationConfirmation(BaseModel):
    student_id: str
    full_name: str
    class_name: str
    medium: str
    academic_year: str
    status: str
    message: str


class StudentAdminCreateRequest(StudentRegistrationRequest):
    auto_approve: bool = True


class StudentUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=180)
    date_of_birth: Optional[date] = None
    gender: Optional[GenderType] = None
    parent_name: Optional[str] = Field(None, min_length=2, max_length=180)
    parent_mobile: Optional[str] = None
    address: Optional[str] = None
    class_grade: Optional[Literal[8, 9, 10]] = None
    medium: Optional[MediumType] = None
    school_name: Optional[str] = None
    emergency_contact: Optional[str] = None
    status: Optional[Literal["PENDING", "APPROVED", "REJECTED", "DISABLED"]] = None


class StudentRejectRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)


class StudentOut(BaseModel):
    id: int
    student_id: str
    full_name: str
    username: Optional[str] = None
    date_of_birth: date
    gender: str
    parent_name: str
    parent_mobile: str
    address: str
    class_id: int
    class_name: str
    grade_level: int
    medium: str
    school_name: str
    academic_year_id: int
    academic_year_name: str
    emergency_contact: str
    parent_consent: bool
    status: str
    rejection_reason: Optional[str] = None
    approved_at: Optional[datetime] = None
    created_at: datetime


# ---------------------------------------------------------------------------
# Teacher Schemas (NEVER return passwords!)
# ---------------------------------------------------------------------------
class ClassAssignmentIn(BaseModel):
    class_grade: Literal[8, 9, 10]
    medium: MediumType


class TeacherCreateRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=180)
    username: str = Field(..., min_length=4, max_length=80)
    password: str = Field(..., min_length=8, max_length=200)
    mobile_number: str = Field(..., min_length=10, max_length=15)
    email: Optional[str] = Field(None, max_length=180)
    assigned_classes: List[ClassAssignmentIn] = Field(default_factory=list)
    status: Literal["ACTIVE", "DISABLED"] = "ACTIVE"


class TeacherUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=180)
    mobile_number: Optional[str] = None
    email: Optional[str] = None
    assigned_classes: Optional[List[ClassAssignmentIn]] = None
    status: Optional[Literal["ACTIVE", "DISABLED"]] = None


class TeacherPasswordResetRequest(BaseModel):
    new_password: str = Field(..., min_length=8, max_length=200)


class TeacherOut(BaseModel):
    id: int
    teacher_code: str
    username: str
    full_name: str
    mobile_number: str
    email: Optional[str] = None
    status: str
    must_change_password: bool
    assigned_classes: List[dict]
    last_login_at: Optional[datetime] = None
    created_at: datetime


# ---------------------------------------------------------------------------
# Attendance Schemas
# ---------------------------------------------------------------------------
class AttendanceEntryIn(BaseModel):
    student_id: str  # JN1001
    status: AttendanceStatusType
    remarks: Optional[str] = Field(None, max_length=255)


class AttendanceBulkSaveRequest(BaseModel):
    class_grade: Literal[8, 9, 10]
    medium: MediumType
    attendance_date: date
    entries: List[AttendanceEntryIn] = Field(..., min_length=1)
    edit_reason: Optional[str] = Field(None, max_length=500)


class HolidayCreateRequest(BaseModel):
    holiday_date: date
    title: str = Field(..., min_length=2, max_length=160)
    class_grade: Optional[Literal[8, 9, 10]] = None
    medium: Optional[MediumType] = None


# ---------------------------------------------------------------------------
# Study Materials (STRICTLY NO drive_url, NO drive_file_id, NO storage_key!)
# ---------------------------------------------------------------------------
class StudentMaterialOut(BaseModel):
    id: str  # opaque public_id UUID only
    title: str
    description: Optional[str] = None
    medium: str
    subject_id: int
    subject_name: str
    category: str
    chapter_name: Optional[str] = None
    mime_type: str
    page_count: Optional[int] = None
    created_at: datetime


class AdminMaterialOut(StudentMaterialOut):
    class_grade: int
    is_published: bool
    source_type: str  # LOCAL | GOOGLE_DRIVE (never exposes URL or Drive ID!)
    file_size_bytes: Optional[int] = None
    uploaded_by_name: Optional[str] = None


class MaterialUpdateRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=2, max_length=220)
    description: Optional[str] = None
    subject_id: Optional[int] = None
    category: Optional[MaterialCategoryType] = None
    chapter_name: Optional[str] = None
    is_published: Optional[bool] = None


# ---------------------------------------------------------------------------
# Announcements & Admin Config
# ---------------------------------------------------------------------------
class AnnouncementCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    content: str = Field(..., min_length=3, max_length=4000)
    target_role: Literal["ALL", "STUDENT", "TEACHER"] = "ALL"
    target_class_grade: Optional[Literal[8, 9, 10]] = None
    target_medium: Optional[MediumType] = None
    priority: Literal["NORMAL", "IMPORTANT", "URGENT"] = "NORMAL"
    is_published: bool = True


class SiteSettingUpdateRequest(BaseModel):
    value: str = Field(..., max_length=2000)
    description: Optional[str] = None


class RolePermissionUpdateRequest(BaseModel):
    is_allowed: bool


class SubjectCreateRequest(BaseModel):
    class_grade: Literal[8, 9, 10]
    medium: MediumType
    name: str = Field(..., min_length=2, max_length=80)
    code: str = Field(..., min_length=2, max_length=30)


class AcademicYearCreateRequest(BaseModel):
    name: str = Field(..., min_length=4, max_length=40)
    start_date: date
    end_date: date
    is_current: bool = False
