"""چرخهٔ حیات پروژه: وضعیت‌ها و گذارهای مجاز (بدون وابستگی؛ قابل تست مستقل)."""

STATUSES = (
    "Draft",
    "Open",
    "In Progress",
    "Submitted",
    "Revision Requested",
    "Completed",
    "Cancelled",
)

# هر وضعیت فقط می‌تواند به وضعیت‌های فهرست‌شدهٔ خودش برود
TRANSITIONS: dict[str, frozenset[str]] = {
    "Draft": frozenset({"Open"}),
    "Open": frozenset({"In Progress", "Cancelled"}),
    # بعد از پذیرش پیشنهاد، پروژه تا زمان تکمیل نه حذف می‌شود و نه لغو
    "In Progress": frozenset({"Submitted"}),
    "Submitted": frozenset({"Completed", "Revision Requested"}),
    "Revision Requested": frozenset({"Submitted"}),
    "Completed": frozenset(),
    "Cancelled": frozenset(),
}

# وضعیت‌هایی که فضای کاری دارند (بعد از پذیرش پیشنهاد)
WORKSPACE_STATUSES = ("In Progress", "Submitted", "Revision Requested", "Completed")

# کارفرما فقط تا قبل از پذیرش پیشنهاد می‌تواند پروژه را لغو کند
CANCELLABLE_STATUSES = ("Open",)


def can_transition(current: str, target: str) -> bool:
    return target in TRANSITIONS.get(current, frozenset())


def sources_for(target: str) -> list[str]:
    """همهٔ وضعیت‌هایی که طبق چرخهٔ حیات مجازند به target بروند."""
    return [status for status, targets in TRANSITIONS.items() if target in targets]
