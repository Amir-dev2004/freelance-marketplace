from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Date,
    ForeignKey,
    Integer,
    String,
    Unicode,
    func,
)

from app.database import Base


class User(Base):
    __tablename__ = "user"

    id = Column(Integer, primary_key=True)
    name = Column(Unicode(50), nullable=False)
    phone = Column(String(50), nullable=True)
    address = Column(Unicode(250), nullable=False)
    email = Column(String(100), nullable=False)
    codemeli = Column(String(20), nullable=False)
    password_hash = Column("PasswordHash", Unicode(255), nullable=False)

    account_status = Column(
        "AccountStatus", String(10), nullable=False, server_default="Active"
    )
    created_at = Column(
        "CreatedAt", DateTime, nullable=False, server_default=func.getutcdate()
    )
    updated_at = Column(
        "UpdatedAt", DateTime, nullable=False, server_default=func.sysdatetime()
    )


class UserRole(Base):
    __tablename__ = "UserRoles"

    user_id = Column("UserId", Integer, ForeignKey("user.id"), primary_key=True)
    role = Column(String(20), primary_key=True)


class AdminAccount(Base):
    __tablename__ = "AdminAccounts"

    user_id = Column("UserId", Integer, ForeignKey("user.id"), primary_key=True)
    granted_at = Column("GrantedAt", DateTime, nullable=False)


class PasswordResetToken(Base):
    __tablename__ = "PasswordResetTokens"

    id = Column("Id", Integer, primary_key=True)
    user_id = Column("UserId", Integer, ForeignKey("user.id"), nullable=False)
    token_hash = Column("TokenHash", String(64), nullable=False, unique=True)
    expires_at = Column("ExpiresAt", DateTime, nullable=False)
    used_at = Column("UsedAt", DateTime, nullable=True)
    created_at = Column(
        "CreatedAt", DateTime, nullable=False, server_default=func.sysdatetime()
    )


class Category(Base):
    __tablename__ = "Categories"

    id = Column("Id", Integer, primary_key=True, autoincrement=True)
    title = Column("Title", Unicode(100), nullable=False)


class Skill(Base):
    __tablename__ = "Skills"

    id = Column("Id", Integer, primary_key=True, autoincrement=True)
    name = Column("Name", Unicode(100), nullable=False)


class UserProfile(Base):
    __tablename__ = "UserProfiles"

    user_id = Column("UserId", Integer, ForeignKey("user.id"), primary_key=True)
    professional_title = Column("ProfessionalTitle", Unicode(100), nullable=True)
    bio = Column("Bio", Unicode(1000), nullable=True)
    location = Column("Location", Unicode(150), nullable=True)
    # عکس پروفایل (ستون‌های جدید؛ اسکریپت 06_profile_avatar.sql)
    avatar_file = Column("AvatarFileName", String(80), nullable=True)
    avatar_mime = Column("AvatarMimeType", String(50), nullable=True)


class UserSkill(Base):
    __tablename__ = "UserSkills"

    user_id = Column("UserId", Integer, ForeignKey("user.id"), primary_key=True)
    skill_id = Column("SkillId", Integer, ForeignKey("Skills.Id"), primary_key=True)


class Project(Base):
    __tablename__ = "project"
    # جدول تریگر دارد؛ بدون OUTPUT کار می‌کنیم
    __table_args__ = {"implicit_returning": False}

    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(Unicode(50), nullable=False)
    description = Column(Unicode, nullable=False)
    budget = Column(Integer, nullable=False)

    client_id = Column("client-id", Integer, ForeignKey("user.id"), nullable=False)

    pricing_type = Column("PricingType", String(20), nullable=False)
    project_status = Column("ProjectStatus", String(20), nullable=False)
    created_at = Column(
        "CreatedAt", DateTime, nullable=False, server_default=func.sysdatetime()
    )
    updated_at = Column(
        "UpdatedAt", DateTime, nullable=False, server_default=func.sysdatetime()
    )
    deadline = Column("Deadline", Date, nullable=True)
    # ساعات تخمینی (فقط پروژه‌های Hourly؛ ستون جدید فاز دوم)
    estimated_hours = Column("EstimatedHours", Integer, nullable=True)


class ProjectCategory(Base):
    __tablename__ = "ProjectCategories"

    project_id = Column("ProjectId", Integer, ForeignKey("project.id"), primary_key=True)
    category_id = Column(
        "CategoryId", Integer, ForeignKey("Categories.Id"), primary_key=True
    )


class ProjectSkill(Base):
    __tablename__ = "ProjectSkills"

    project_id = Column("ProjectId", Integer, ForeignKey("project.id"), primary_key=True)
    skill_id = Column("SkillId", Integer, ForeignKey("Skills.Id"), primary_key=True)


class Proposal(Base):
    __tablename__ = "proposal"
    # جدول تریگر دارد؛ بدون OUTPUT کار می‌کنیم
    __table_args__ = {"implicit_returning": False}

    id = Column(Integer, primary_key=True, autoincrement=True)
    cover_letter = Column("cover-letter", Unicode, nullable=False)
    estimated_duration_days = Column("EstimatedDurationDays", Integer, nullable=False)
    # فقط برای پروژه‌های Hourly و اختیاری (ستون جدید؛ اسکریپت 02_mvp_changes.sql)
    estimated_hours = Column("EstimatedHours", Integer, nullable=True)

    freelancer_id = Column("freelancer-id", Integer, ForeignKey("user.id"), nullable=False)
    project_id = Column("project-id", Integer, ForeignKey("project.id"), nullable=False)

    budget = Column(Integer, nullable=False)
    status = Column("status", String(20), nullable=False)
    created_at = Column(
        "CreatedAt", DateTime, nullable=False, server_default=func.sysdatetime()
    )


class SavedProject(Base):
    __tablename__ = "SavedProjects"

    user_id = Column("UserId", Integer, ForeignKey("user.id"), primary_key=True)
    project_id = Column("ProjectId", Integer, ForeignKey("project.id"), primary_key=True)
    created_at = Column(
        "CreatedAt", DateTime, nullable=False, server_default=func.sysdatetime()
    )


class PortfolioItem(Base):
    __tablename__ = "PortfolioItems"

    id = Column("Id", Integer, primary_key=True, autoincrement=True)
    user_id = Column("UserId", Integer, ForeignKey("user.id"), nullable=False)
    title = Column("Title", Unicode(150), nullable=False)
    description = Column("Description", Unicode(1000), nullable=True)
    url = Column("Url", Unicode(500), nullable=True)
    is_public = Column("IsPublic", Boolean, nullable=False, server_default="1")
    created_at = Column(
        "CreatedAt", DateTime, nullable=False, server_default=func.sysdatetime()
    )


class PortfolioImage(Base):
    __tablename__ = "PortfolioImages"

    id = Column("Id", Integer, primary_key=True, autoincrement=True)
    portfolio_item_id = Column(
        "PortfolioItemId", Integer, ForeignKey("PortfolioItems.Id"), nullable=False
    )
    stored_name = Column("StoredFileName", String(80), nullable=False)
    original_name = Column("OriginalFileName", Unicode(150), nullable=False)
    mime_type = Column("MimeType", String(50), nullable=False)
    size_bytes = Column("FileSizeBytes", Integer, nullable=False)
    created_at = Column(
        "CreatedAt", DateTime, nullable=False, server_default=func.sysdatetime()
    )


class Certificate(Base):
    __tablename__ = "Certificates"

    id = Column("Id", Integer, primary_key=True, autoincrement=True)
    user_id = Column("UserId", Integer, ForeignKey("user.id"), nullable=False)
    title = Column("Title", Unicode(150), nullable=False)
    issuer = Column("Issuer", Unicode(150), nullable=True)
    issue_date = Column("IssueDate", Date, nullable=True)
    expiry_date = Column("ExpiryDate", Date, nullable=True)
    description = Column("Description", Unicode(4000), nullable=True)
    is_public = Column("IsPublic", Boolean, nullable=False, server_default="1")
    uploaded_at = Column(
        "UploadedAt", DateTime, nullable=False, server_default=func.sysdatetime()
    )


class _FileColumns:
    """ستون‌های مشترک فایل‌های ضمیمه (رزومه و گواهینامه)."""

    stored_name = Column("StoredFileName", String(80), nullable=False)
    original_name = Column("OriginalFileName", Unicode(150), nullable=False)
    mime_type = Column("MimeType", String(50), nullable=False)
    size_bytes = Column("FileSizeBytes", Integer, nullable=False)
    created_at = Column(
        "CreatedAt", DateTime, nullable=False, server_default=func.sysdatetime()
    )


class CertificateFile(_FileColumns, Base):
    __tablename__ = "CertificateFiles"

    id = Column("Id", Integer, primary_key=True, autoincrement=True)
    certificate_id = Column(
        "CertificateId", Integer, ForeignKey("Certificates.Id"), nullable=False
    )


class Resume(Base):
    __tablename__ = "Resumes"

    id = Column("Id", Integer, primary_key=True, autoincrement=True)
    user_id = Column("UserId", Integer, ForeignKey("user.id"), nullable=False)
    title = Column("Title", Unicode(150), nullable=False)
    content = Column("Content", Unicode, nullable=True)
    is_public = Column("IsPublic", Boolean, nullable=False, server_default="1")
    created_at = Column(
        "CreatedAt", DateTime, nullable=False, server_default=func.sysdatetime()
    )
    updated_at = Column(
        "UpdatedAt", DateTime, nullable=False, server_default=func.sysdatetime()
    )


class ResumeFile(_FileColumns, Base):
    __tablename__ = "ResumeFiles"

    id = Column("Id", Integer, primary_key=True, autoincrement=True)
    resume_id = Column("ResumeId", Integer, ForeignKey("Resumes.Id"), nullable=False)


class Message(Base):
    __tablename__ = "Messages"

    id = Column("Id", Integer, primary_key=True, autoincrement=True)
    project_id = Column("ProjectId", Integer, ForeignKey("project.id"), nullable=False)
    sender_id = Column("SenderId", Integer, ForeignKey("user.id"), nullable=False)
    body = Column("Body", Unicode(2000), nullable=False)
    created_at = Column(
        "CreatedAt", DateTime, nullable=False, server_default=func.sysdatetime()
    )
    read_at = Column("ReadAt", DateTime, nullable=True)


class Delivery(Base):
    __tablename__ = "Deliveries"

    id = Column("Id", Integer, primary_key=True, autoincrement=True)
    project_id = Column("ProjectId", Integer, ForeignKey("project.id"), nullable=False)
    freelancer_id = Column("FreelancerId", Integer, ForeignKey("user.id"), nullable=False)
    version_number = Column("VersionNumber", Integer, nullable=False)
    description = Column("Description", Unicode(4000), nullable=True)
    link_url = Column("LinkUrl", Unicode(500), nullable=True)
    status = Column("Status", String(20), nullable=False, server_default="Draft")
    revision_note = Column("RevisionNote", Unicode(2000), nullable=True)
    created_at = Column(
        "CreatedAt", DateTime, nullable=False, server_default=func.sysdatetime()
    )
    submitted_at = Column("SubmittedAt", DateTime, nullable=True)
    reviewed_at = Column("ReviewedAt", DateTime, nullable=True)


class DeliveryFile(_FileColumns, Base):
    __tablename__ = "DeliveryFiles"

    id = Column("Id", Integer, primary_key=True, autoincrement=True)
    delivery_id = Column("DeliveryId", Integer, ForeignKey("Deliveries.Id"), nullable=False)


class Review(Base):
    __tablename__ = "Reviews"

    id = Column("Id", Integer, primary_key=True, autoincrement=True)
    project_id = Column("ProjectId", Integer, ForeignKey("project.id"), nullable=False)
    reviewer_id = Column("ReviewerId", Integer, ForeignKey("user.id"), nullable=False)
    reviewee_id = Column("RevieweeId", Integer, ForeignKey("user.id"), nullable=False)
    rating = Column("Rating", Integer, nullable=False)
    comment = Column("Comment", Unicode(1000), nullable=True)
    created_at = Column(
        "CreatedAt", DateTime, nullable=False, server_default=func.sysdatetime()
    )


class Notification(Base):
    __tablename__ = "Notifications"

    id = Column("Id", Integer, primary_key=True, autoincrement=True)
    user_id = Column("UserId", Integer, ForeignKey("user.id"), nullable=False)
    type = Column("Type", String(30), nullable=False)
    message = Column("Message", Unicode(300), nullable=False)
    link = Column("Link", String(200), nullable=True)
    is_read = Column("IsRead", Boolean, nullable=False, server_default="0")
    created_at = Column(
        "CreatedAt", DateTime, nullable=False, server_default=func.sysdatetime()
    )


class UserSession(Base):
    """نشست سمت سرور: هر ورود موفق یک ردیف مستقل دارد (فقط هش توکن ذخیره می‌شود)."""

    __tablename__ = "UserSessions"

    id = Column("Id", Integer, primary_key=True, autoincrement=True)
    user_id = Column("UserId", Integer, ForeignKey("user.id"), nullable=False)
    token_hash = Column("TokenHash", String(64), nullable=False, unique=True)
    created_at = Column("CreatedAt", DateTime, nullable=False)
    expires_at = Column("ExpiresAt", DateTime, nullable=False)
    revoked_at = Column("RevokedAt", DateTime, nullable=True)
    user_agent = Column("UserAgent", Unicode(200), nullable=True)
    ip_address = Column("IpAddress", String(45), nullable=True)
