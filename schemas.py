
from typing import List, Optional, Literal
from pydantic import BaseModel, Field


# 1. Action Item Structure
class ActionItem(BaseModel):
    task: str
    owner_mentioned: Optional[str] = None
    original_deadline: Optional[str] = None
    timestamp: Optional[str] = None
    evidence: str

    assignment_status: Literal[
        "confirmed", "tentative", "unassigned"
    ]

    priority: Literal["High", "Medium", "Low"]
    priority_reason: str

    urgency: Literal["Critical", "High", "Medium", "Low"]
    urgency_reason: str

    review_required: bool = False
    review_reason: Optional[str] = None


# 2. Meeting Analysis Structure
class MeetingAnalysis(BaseModel):
    meeting_name: str
    participants: List[str] = Field(default_factory=list)
    main_topics: List[str] = Field(default_factory=list)
    summary: str
    important_points: List[str] = Field(default_factory=list)
    action_items: List[ActionItem] = Field(default_factory=list)
    decisions: List[str] = Field(default_factory=list)
    risks: List[str] = Field(default_factory=list)
    dependencies: List[str] = Field(default_factory=list)
    open_questions: List[str] = Field(default_factory=list)


# 3. Employee Information
class EmployeeInfo(BaseModel):
    full_name: Optional[str] = None
    email: Optional[str] = None
    role: Optional[str] = None
    matched: bool = False


# 4. Final Action Item
class ResolvedActionItem(ActionItem):
    meeting_name: str

    employee: EmployeeInfo = Field(
        default_factory=EmployeeInfo
    )

    resolved_deadline: Optional[str] = None

    deadline_status: Literal[
        "resolved",
        "unspecified",
        "requires_review"
    ] = "unspecified"


# 5. Processed Meeting
class ProcessedMeeting(BaseModel):
    meeting: MeetingAnalysis

    action_items: List[ResolvedActionItem] = Field(
        default_factory=list
    )


# 6. Consolidated Report
class ConsolidatedReport(BaseModel):
    reference_date: str
    meetings: List[ProcessedMeeting] = Field(
        default_factory=list
    )
    generated_at: str
