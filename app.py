
import os
import json
import streamlit as st

from datetime import date
from dotenv import load_dotenv

from meeting_intelligence import (
    create_llm,
    process_all_meetings,
    build_human_report,
    save_reports
)

# Load API key
load_dotenv()

# Page configuration
st.set_page_config(
    page_title="Meeting Intelligence System",
    page_icon="🧠",
    layout="wide"
)

st.title("🧠 AI-Powered Meeting Intelligence System")

st.write(
    "Convert meeting transcripts into structured "
    "business information using Generative AI."
)

# ------------------------------------------------
# SECTION 1: INPUT
# ------------------------------------------------

st.header("1. Input")

transcript_files = st.file_uploader(
    "Upload Meeting Transcripts",
    type=["txt"],
    accept_multiple_files=True
)

people_file = st.file_uploader(
    "Upload Employee Directory",
    type=["json"]
)

reference_date = st.date_input(
    "Select Reference Date",
    value=date.today()
)

# ------------------------------------------------
# PROCESS MEETINGS
# ------------------------------------------------

if st.button("Process Meetings", type="primary"):

    if not transcript_files:
        st.error("Please upload meeting transcripts.")

    elif people_file is None:
        st.error("Please upload people.json.")

    else:

        try:

            transcripts = []

            for file in transcript_files:

                transcript = file.getvalue().decode(
                    "utf-8-sig",
                    errors="replace"
                )

                transcripts.append(
                    (file.name, transcript)
                )

            people_json = people_file.getvalue().decode(
                "utf-8-sig"
            )

            # Validate employee JSON
            json.loads(people_json)

            # Initialize LLM
            llm = create_llm()

            with st.spinner(
                "Analyzing meeting transcripts..."
            ):

                report = process_all_meetings(

                    transcripts=transcripts,

                    people_json_text=people_json,

                    reference_date=reference_date,

                    llm=llm

                )

                # Generate reports
                json_path, markdown_path = save_reports(
                    report
                )

                # Store results
                st.session_state["report"] = report

                st.session_state["json_path"] = json_path

                st.session_state["markdown_path"] = markdown_path

            st.success("Meetings processed successfully!")

        except Exception as e:

            st.error(f"Error: {str(e)}")


# ------------------------------------------------
# SECTION 2: RESULTS
# ------------------------------------------------

if "report" in st.session_state:

    report = st.session_state["report"]

    st.header("2. Results")

    summary_tab, action_tab, intelligence_tab = st.tabs([

        "Meeting Summary",

        "Action Items",

        "Decisions & Risks"

    ])

    # Meeting Summary
    with summary_tab:

        for item in report.meetings:

            meeting = item.meeting

            with st.expander(meeting.meeting_name):

                st.subheader("Summary")

                st.write(meeting.summary)

                st.subheader("Participants")

                st.write(meeting.participants)

                st.subheader("Main Topics")

                st.write(meeting.main_topics)

                st.subheader("Important Points")

                st.write(meeting.important_points)

    # Action Items
    with action_tab:

        all_actions = []

        for item in report.meetings:

            for action in item.action_items:

                employee = action.employee

                all_actions.append({

                    "Meeting": action.meeting_name,

                    "Task": action.task,

                    "Owner": (
                        employee.full_name
                        or action.owner_mentioned
                        or "Unassigned"
                    ),

                    "Email": employee.email,

                    "Role": employee.role,

                    "Assignment": action.assignment_status,

                    "Original Deadline": action.original_deadline,

                    "Resolved Deadline": action.resolved_deadline,

                    "Priority": action.priority,

                    "Urgency": action.urgency,

                    "Timestamp": action.timestamp,

                    "Evidence": action.evidence,

                    "Review Required": action.review_required

                })

        st.dataframe(
            all_actions,
            use_container_width=True,
            hide_index=True
        )

    # Decisions and Risks
    with intelligence_tab:

        for item in report.meetings:

            meeting = item.meeting

            with st.expander(meeting.meeting_name):

                st.subheader("Decisions")

                st.write(meeting.decisions)

                st.subheader("Risks")

                st.write(meeting.risks)

                st.subheader("Dependencies")

                st.write(meeting.dependencies)

                st.subheader("Open Questions")

                st.write(meeting.open_questions)


    # ------------------------------------------------
    # SECTION 3: DOWNLOAD RESULTS
    # ------------------------------------------------

    st.header("3. Download Results")

    json_file = open(
        st.session_state["json_path"],
        "rb"
    ).read()

    markdown_file = open(
        st.session_state["markdown_path"],
        "rb"
    ).read()

    col1, col2 = st.columns(2)

    with col1:

        st.download_button(

            "Download JSON Report",

            data=json_file,

            file_name="consolidated_report.json",

            mime="application/json"

        )

    with col2:

        st.download_button(

            "Download Meeting Report",

            data=markdown_file,

            file_name="meeting_report.md",

            mime="text/markdown"

        )
