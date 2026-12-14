
import json
import os
import re

from datetime import date, datetime, timedelta

from dotenv import load_dotenv

from langchain.chat_models import init_chat_model
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import PydanticOutputParser

from schemas import (
    MeetingAnalysis,
    ResolvedActionItem,
    EmployeeInfo,
    ProcessedMeeting,
    ConsolidatedReport
)


# Load API keys and settings from .env
load_dotenv()


# --------------------------------------------------
# STEP 1: Create Gemini or Groq LLM
# --------------------------------------------------

def create_llm():

    provider = os.getenv(
        "LLM_PROVIDER",
        "google_genai"
    ).lower()

    if provider == "google_genai":

        model_name = os.getenv(
            "LLM_MODEL",
            "gemini-3.5-flash-lite"
        )

        llm = init_chat_model(
            model=model_name,
            model_provider="google_genai",
            temperature=0
        )

    elif provider == "groq":

        model_name = os.getenv(
            "LLM_MODEL",
            "llama-3.3-70b-versatile"
        )

        llm = init_chat_model(
            model=model_name,
            model_provider="groq",
            temperature=0
        )

    else:
        raise ValueError(
            "Unsupported LLM provider. "
            "Use google_genai or groq."
        )

    return llm


# --------------------------------------------------
# STEP 2: Meeting Analysis Prompt
# --------------------------------------------------

SYSTEM_PROMPT = """
You are an expert Meeting Intelligence Analyst.

Analyze the provided meeting transcript.

Extract the following information:

1. Meeting name
2. Meeting participants
3. Main topics
4. Meeting summary
5. Important discussion points
6. Action items
7. Decisions
8. Risks
9. Dependencies
10. Open questions

ACTION ITEM RULES:

- Extract only actual agreed or tentatively assigned tasks.
- Do not treat every suggestion as an action item.
- Identify the responsible employee when mentioned.
- Preserve the original deadline expression.
- Preserve the original timestamp.
- Include supporting evidence from the transcript.
- Do not invent employee names or deadlines.
- If information is missing, use an appropriate empty or null value.

ASSIGNMENT STATUS:

Choose only one:
- confirmed
- tentative
- unassigned

PRIORITY:

Choose only one:
- High
- Medium
- Low

URGENCY:

Choose only one:
- Critical
- High
- Medium
- Low

Provide a short reason for priority and urgency.

IMPORTANT:

- Do not invent decisions.
- Keep decisions, risks, dependencies and open questions separate.
- Flag uncertain information for human review.
- Return information in the requested structured format.
"""


# --------------------------------------------------
# STEP 3: Analyze One Meeting
# --------------------------------------------------

def analyze_meeting(transcript, filename, llm):

    parser = PydanticOutputParser(
        pydantic_object=MeetingAnalysis
    )

    prompt = ChatPromptTemplate.from_messages([

        ("system", SYSTEM_PROMPT),

        ("human", """
Analyze the following meeting transcript.

Filename: {filename}

Transcript:
{transcript}

{format_instructions}
""")

    ])

    chain = prompt | llm

    response = chain.invoke({

        "filename": filename,

        "transcript": transcript,

        "format_instructions":
            parser.get_format_instructions()

    })

    content = response.content

    # Handle different response content formats
    if isinstance(content, list):

        content = "\n".join(

            part.get("text", "")
            if isinstance(part, dict)
            else str(part)

            for part in content

        )

    # Convert response into Pydantic object
    result = parser.parse(str(content))

    return result


# --------------------------------------------------
# STEP 4: Read Employee Directory
# --------------------------------------------------

def load_employee_directory(json_text):

    employees = json.loads(json_text)

    # Support both JSON formats:
    # [ {...}, {...} ]
    # {"employees": [ {...}, {...} ]}

    if isinstance(employees, dict):

        employees = employees.get("employees", [])

    if not isinstance(employees, list):

        raise ValueError(
            "Invalid employee directory format. "
            "Expected a list of employees."
        )

    return employees


# --------------------------------------------------
# STEP 5: Employee Mapping
# --------------------------------------------------

def map_employee(owner_mentioned, employees):

    if not owner_mentioned:

        return EmployeeInfo(matched=False)

    owner = owner_mentioned.strip().casefold()

    matches = []

    for employee in employees:

        full_name = (
            employee.get("name")
            or employee.get("full_name")
            or employee.get("employee_name")
        )

        if not full_name:
            continue

        employee_name = full_name.strip().casefold()

        # Match full name or first name
        if (
            employee_name == owner
            or employee_name.split()[0] == owner
        ):

            matches.append(employee)

    # Do not guess if zero or multiple employees match
    if len(matches) != 1:

        return EmployeeInfo(matched=False)

    employee = matches[0]

    return EmployeeInfo(

        full_name=(
            employee.get("name")
            or employee.get("full_name")
            or employee.get("employee_name")
        ),

        email=(
            employee.get("email")
            or employee.get("email_address")
        ),

        role=(
            employee.get("role")
            or employee.get("job_role")
            or employee.get("designation")
        ),

        matched=True

    )


# --------------------------------------------------
# STEP 6: Deadline Resolution
# --------------------------------------------------

def resolve_deadline(expression, reference_date):

    if not expression:

        return None, "unspecified"

    raw = expression.strip().lower()

    # Tomorrow
    if "tomorrow" in raw:

        resolved = reference_date + timedelta(days=1)

        return resolved.isoformat(), "resolved"

    # Today
    if raw in ["today", "today eod", "by today"]:

        return reference_date.isoformat(), "resolved"

    # End of this week
    if (
        "end of this week" in raw
        or raw == "eow"
    ):

        days = (6 - reference_date.weekday()) % 7

        resolved = reference_date + timedelta(days=days)

        return resolved.isoformat(), "resolved"

    # Weekday mapping
    weekdays = {

        "monday": 0,
        "tuesday": 1,
        "wednesday": 2,
        "thursday": 3,
        "friday": 4,
        "saturday": 5,
        "sunday": 6

    }

    match = re.search(

        r"\b(next\s+)?"
        r"(monday|tuesday|wednesday|thursday|"
        r"friday|saturday|sunday)\b",

        raw

    )

    if match:

        next_word = match.group(1)

        day_name = match.group(2)

        target = weekdays[day_name]

        if next_word:

            monday = reference_date - timedelta(
                days=reference_date.weekday()
            )

            resolved = monday + timedelta(
                days=target + 7
            )

        else:

            days = (
                target - reference_date.weekday()
            ) % 7

            resolved = reference_date + timedelta(
                days=days
            )

        return resolved.isoformat(), "resolved"

    # Explicit date formats
    formats = [

        "%Y-%m-%d",
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%d %B %Y",
        "%d %b %Y"

    ]

    for fmt in formats:

        try:

            resolved = datetime.strptime(
                expression.strip(),
                fmt
            ).date()

            return resolved.isoformat(), "resolved"

        except ValueError:

            continue

    # Unknown or ambiguous deadline
    return None, "requires_review"


# --------------------------------------------------
# STEP 7: Process Action Items
# --------------------------------------------------

def process_action_items(
    meeting,
    employees,
    reference_date
):

    processed_actions = []

    for action in meeting.action_items:

        # Employee mapping
        employee = map_employee(
            action.owner_mentioned,
            employees
        )

        # Deadline resolution
        resolved_date, deadline_status = resolve_deadline(
            action.original_deadline,
            reference_date
        )

        review_reasons = []

        if (
            action.owner_mentioned
            and not employee.matched
        ):

            review_reasons.append(
                "Employee could not be uniquely matched."
            )

        if deadline_status == "requires_review":

            review_reasons.append(
                "Deadline requires manual verification."
            )

        if action.review_required:

            review_reasons.append(
                action.review_reason
                or "LLM requested manual review."
            )

        # Convert Pydantic model into dictionary
        action_data = action.model_dump()

        # Add employee and deadline information
        action_data.update({

            "meeting_name": meeting.meeting_name,

            "employee": employee.model_dump(),

            "resolved_deadline": resolved_date,

            "deadline_status": deadline_status,

            "review_required": bool(review_reasons),

            "review_reason": (
                " ".join(review_reasons)
                if review_reasons
                else None
            )

        })

        processed_actions.append(
            ResolvedActionItem(**action_data)
        )

    return processed_actions


# --------------------------------------------------
# STEP 8: Process All Meeting Transcripts
# --------------------------------------------------

def process_all_meetings(
    transcripts,
    people_json_text,
    reference_date,
    llm
):

    # Ensure reference_date is a date object
    if isinstance(reference_date, datetime):

        reference_date = reference_date.date()

    employees = load_employee_directory(
        people_json_text
    )

    processed_meetings = []

    for filename, transcript in transcripts:

        if not transcript.strip():
            continue

        # Analyze meeting
        meeting = analyze_meeting(
            transcript,
            filename,
            llm
        )

        # Process action items
        actions = process_action_items(
            meeting,
            employees,
            reference_date
        )

        # Create processed meeting
        processed = ProcessedMeeting(

            meeting=meeting,

            action_items=actions

        )

        processed_meetings.append(processed)

    # Create consolidated report
    report = ConsolidatedReport(

        reference_date=reference_date.isoformat(),

        meetings=processed_meetings,

        generated_at=datetime.now().isoformat(
            timespec="seconds"
        )

    )

    return report


# --------------------------------------------------
# STEP 9: Generate Human-Readable Report
# --------------------------------------------------

def build_human_report(report):

    lines = [

        "# AI-Powered Meeting Intelligence Report",

        f"Reference Date: {report.reference_date}",

        f"Generated At: {report.generated_at}",

        ""

    ]

    for processed in report.meetings:

        meeting = processed.meeting

        lines.extend([

            f"## {meeting.meeting_name}",

            f"Summary: {meeting.summary}",

            "",

            "### Participants",

            ", ".join(meeting.participants),

            "",

            "### Main Topics"

        ])

        for topic in meeting.main_topics:

            lines.append(f"- {topic}")

        lines.extend(["", "### Important Discussion Points"])

        for point in meeting.important_points:

            lines.append(f"- {point}")

        lines.extend(["", "### Action Items"])

        for action in processed.action_items:

            employee = action.employee

            owner = (

                employee.full_name
                if employee.matched
                else action.owner_mentioned or "Unassigned"

            )

            lines.extend([

                f"- Task: {action.task}",

                f"  Owner: {owner}",

                f"  Email: {employee.email or 'Not available'}",

                f"  Role: {employee.role or 'Not available'}",

                f"  Assignment: {action.assignment_status}",

                f"  Original Deadline: "
                f"{action.original_deadline or 'Unspecified'}",

                f"  Resolved Deadline: "
                f"{action.resolved_deadline or 'Not resolved'}",

                f"  Priority: {action.priority}",

                f"  Priority Reason: {action.priority_reason}",

                f"  Urgency: {action.urgency}",

                f"  Urgency Reason: {action.urgency_reason}",

                f"  Timestamp: {action.timestamp or 'Unavailable'}",

                f"  Evidence: {action.evidence}",

                f"  Review Required: {action.review_required}",

                f"  Review Reason: "
                f"{action.review_reason or 'None'}"

            ])

        # Decisions, risks and other meeting information
        for title, values in [

            ("Decisions", meeting.decisions),

            ("Risks", meeting.risks),

            ("Dependencies", meeting.dependencies),

            ("Open Questions", meeting.open_questions)

        ]:

            lines.extend(["", f"### {title}"])

            for value in values:

                lines.append(f"- {value}")

    return "\n".join(lines)


# --------------------------------------------------
# STEP 10: Save Output Files
# --------------------------------------------------

def save_reports(report):

    os.makedirs("outputs", exist_ok=True)

    # Save JSON report
    json_path = "outputs/consolidated_report.json"

    with open(
        json_path,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(

            report.model_dump(mode="json"),

            file,

            indent=4,

            ensure_ascii=False

        )

    # Save Markdown report
    markdown_path = "outputs/meeting_report.md"

    markdown = build_human_report(report)

    with open(
        markdown_path,
        "w",
        encoding="utf-8"
    ) as file:

        file.write(markdown)

    return json_path, markdown_path
