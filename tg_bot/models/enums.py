from enum import Enum


class UserRole(str, Enum):
    STUDENT = "student"
    PARENT = "parent"
    TEACHER = "teacher"
    ADMIN = "admin"


class TeacherLevel(str, Enum):
    TEACHER = "teacher"
    LEAD = "lead_teacher"
    EXPERT = "expert_teacher"


class AvailabilityStatus(str, Enum):
    AVAILABLE = "available"
    RESERVED = "reserved"
    BLOCKED = "blocked"


class BookingStatus(str, Enum):
    PENDING_PAYMENT = "pending_payment"
    PAID = "paid"
    IN_PROGRESS = "in_progress"
    CANCELLED = "cancelled"
    COMPLETED = "completed"
    NO_SHOW = "no_show"


class PaymentStatus(str, Enum):
    NEW = "new"
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    REFUNDED = "refunded"


class ChatStatus(str, Enum):
    ACTIVE = "active"
    CLOSED = "closed"


class LegalDocType(str, Enum):
    OFFER = "offer"
    RULES = "rules"


class ServiceKind(str, Enum):
    LESSON = "lesson"
    HOMEWORK_REVIEW = "homework_review"


class RestrictionReason(str, Enum):
    WEEKLY_QUOTA_MISS = "weekly_quota_miss"
    MANUAL = "manual"
    FRAUD = "fraud"


class RequestStatus(str, Enum):
    NEW = "new"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    CANCELLED = "cancelled"
    COMPLETED = "completed"
