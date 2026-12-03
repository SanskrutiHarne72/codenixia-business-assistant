"""Lead Capture System and Automation Execution page."""

from pydantic import ValidationError
import streamlit as st

from app.models import ALLOWED_INTEREST_AREAS, LeadCreateRequest
from app.services.runtime import ensure_session_defaults, get_services

ensure_session_defaults()
services = get_services()

st.title("Submit your inquiry", anchor=False)
st.caption(
    "Submitting this form triggers our automated pipeline: lead scoring, AI qualification drafting, "
    "SQLite persistence, and notification dispatch."
)

if st.session_state.lead_source == "chat_handoff":
    with st.container(horizontal=True, vertical_alignment="center"):
        st.info("Linked from your AI Assistant conversation (`chat_handoff`).", icon=":material/link:")
        if st.button("Switch to web form", type="secondary"):
            st.session_state.lead_source = "web_form"
            st.rerun()

form_col, result_col = st.columns([1.35, 1.0], gap="large")

with form_col:
    with st.form("lead_capture_form", border=True):
        row1_col1, row1_col2 = st.columns(2)
        with row1_col1:
            full_name = st.text_input("Full name *", max_chars=100, placeholder="Aarav Sharma")
        with row1_col2:
            email = st.text_input("Email address *", placeholder="aarav@example.com")

        row2_col1, row2_col2 = st.columns(2)
        with row2_col1:
            phone = st.text_input("Phone number", max_chars=20, placeholder="+91 98765 43210")
        with row2_col2:
            company_or_org = st.text_input(
                "Company / College", max_chars=120, placeholder="Pune Institute / Acme Tech"
            )

        interest_area = st.selectbox("Area of interest *", options=list(ALLOWED_INTEREST_AREAS))
        message = st.text_area(
            "How can we help? *",
            height=130,
            max_chars=2000,
            placeholder="Share your goals, timeline, or project details (minimum 10 characters)...",
        )

        submitted = st.form_submit_button(
            "Submit & run automation",
            type="primary",
            icon=":material/send:",
            width="stretch",
        )

    if submitted:
        try:
            validated = LeadCreateRequest(
                full_name=full_name,
                email=email,
                phone=phone,
                company_or_org=company_or_org,
                interest_area=interest_area,
                message=message,
                source=st.session_state.lead_source or "web_form",
            )
        except ValidationError as exc:
            errors = "; ".join(err["msg"] for err in exc.errors())
            st.error(errors, title="Please check your form details")
        else:
            with st.spinner("Running lead intake automation workflow..."):
                lead_record, automation_run = services.automation.execute_lead_intake_workflow(
                    validated.model_dump()
                )
            st.session_state.last_lead_result = {
                "lead": lead_record,
                "automation_run": automation_run,
            }
            st.session_state.lead_source = "web_form"
            st.success(f"Lead #{lead_record['id']} captured and workflow completed.")

with result_col:
    with st.container(border=True):
        st.subheader("Automation result", anchor=False)
        result = st.session_state.get("last_lead_result")
        if not result:
            st.info(
                "Submit the form to view automated lead scoring, AI summary generation, "
                "database ID, and notification status."
            )
        else:
            lead = result["lead"]
            run = result["automation_run"]

            priority_color = {"High": "red", "Medium": "orange", "Standard": "blue"}.get(
                lead["priority"], "gray"
            )
            st.badge(
                f"Lead #{lead['id']} • {lead['priority']} priority ({lead['lead_score']}/100)",
                color=priority_color,
            )
            st.markdown(lead["ai_summary"])
            st.caption(
                f"Workflow: `{run['workflow_name']}` | Status: `{run['status']}` | "
                f"Channel: `{run['delivery_channel']}`"
            )
            if run.get("error_message"):
                st.warning(run["error_message"])

            for step in run.get("steps", []):
                st.markdown(f"- **{step['step']}**: {step['detail']}")

            if st.button("View in Admin Dashboard", icon=":material/dashboard:", width="stretch"):
                st.switch_page("app_pages/admin_dashboard.py")
