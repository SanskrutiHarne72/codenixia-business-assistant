"""Admin & Automation Workflow Dashboard page."""

import secrets

import streamlit as st

from app.models import LEAD_STATUSES
from app.services.runtime import ensure_session_defaults, get_services

ensure_session_defaults()
services = get_services()
settings = services.settings

with st.container(horizontal=True, vertical_alignment="center"):
    st.title("Admin & automation dashboard", anchor=False)
    if st.button("Refresh", icon=":material/refresh:", type="secondary"):
        st.rerun()

# Optional admin passcode gate
if settings.admin_passcode and not st.session_state.admin_unlocked:
    with st.container(border=True):
        st.warning("Admin passcode is enabled for this deployment.", title="Dashboard locked")
        pass_col, btn_col = st.columns([3, 1], vertical_alignment="bottom")
        with pass_col:
            entered = st.text_input("Admin passcode", type="password", key="admin_passcode_input")
        with btn_col:
            unlock_clicked = st.button("Unlock", type="primary", width="stretch")

        if unlock_clicked:
            if entered and secrets.compare_digest(entered.strip(), settings.admin_passcode):
                st.session_state.admin_unlocked = True
                st.rerun()
            else:
                st.error("Invalid admin passcode.")
    st.stop()

if settings.admin_passcode and st.session_state.admin_unlocked:
    if st.button("Lock dashboard", icon=":material/lock:", type="tertiary"):
        st.session_state.admin_unlocked = False
        st.rerun()

# KPI Row
metrics = services.db.get_dashboard_metrics()
with st.container(horizontal=True):
    st.metric("Total leads", str(metrics["total_leads"]), border=True)
    st.metric("High-priority leads", str(metrics["high_priority_leads"]), border=True)
    st.metric("User chat queries", str(metrics["total_user_messages"]), border=True)
    st.metric(
        "Automation runs",
        f"{metrics['total_automations']} ({metrics['automation_success_rate']}%)",
        border=True,
    )

# Filters & CSV Export
def _reset_filters() -> None:
    st.session_state.admin_search = ""
    st.session_state.admin_status_filter = "All"
    st.session_state.admin_priority_filter = "All"


st.session_state.setdefault("admin_search", "")
st.session_state.setdefault("admin_status_filter", "All")
st.session_state.setdefault("admin_priority_filter", "All")

with st.container(border=True):
    st.subheader("Captured leads", anchor=False)

    f1, f2, f3, f4, f5 = st.columns([2.2, 1.2, 1.2, 0.9, 1.2], vertical_alignment="bottom")
    with f1:
        search_term = st.text_input(
            "Search leads",
            key="admin_search",
            placeholder="Name, email, org, message...",
        )
    with f2:
        status_choice = st.selectbox(
            "Status",
            options=["All", *LEAD_STATUSES],
            key="admin_status_filter",
        )
    with f3:
        priority_choice = st.selectbox(
            "Priority",
            options=["All", "High", "Medium", "Standard"],
            key="admin_priority_filter",
        )
    with f4:
        st.button("Clear", on_click=_reset_filters, width="stretch")
    with f5:
        csv_data = services.db.export_leads_csv()
        st.download_button(
            "Export CSV",
            data=csv_data,
            file_name="codenixia_leads.csv",
            mime="text/csv",
            icon=":material/download:",
            width="stretch",
        )

    leads = services.db.list_leads(
        status=None if status_choice == "All" else status_choice,
        priority=None if priority_choice == "All" else priority_choice,
        search=search_term.strip() or None,
        limit=100,
    )

    if not leads:
        st.info("No leads found matching the current filter.")
    else:
        st.dataframe(
            leads,
            column_order=[
                "id",
                "full_name",
                "email",
                "phone",
                "company_or_org",
                "interest_area",
                "priority",
                "lead_score",
                "status",
                "source",
                "ai_summary",
                "message",
                "created_at",
            ],
            hide_index=True,
            width="stretch",
            alt="Captured business and internship leads with priority scores and statuses",
        )

        # Inline lead status management
        st.markdown("**Update lead status**")
        u1, u2, u3 = st.columns([2, 1.5, 1], vertical_alignment="bottom")
        lead_options = {
            f"#{lead['id']} — {lead['full_name']} ({lead['status']})": lead["id"]
            for lead in leads
        }
        with u1:
            selected_label = st.selectbox("Select lead", options=list(lead_options.keys()))
        selected_id = lead_options[selected_label]
        current_lead = next(lead for lead in leads if lead["id"] == selected_id)
        with u2:
            new_status = st.selectbox(
                "New status",
                options=list(LEAD_STATUSES),
                index=list(LEAD_STATUSES).index(current_lead["status"]),
                key=f"status_select_{selected_id}",
            )
        with u3:
            if st.button("Save status", type="primary", width="stretch"):
                updated = services.db.update_lead_status(selected_id, new_status)
                if updated:
                    st.success(f"Lead #{selected_id} updated to '{new_status}'.")
                    st.rerun()
                else:
                    st.error(f"Lead #{selected_id} was not found.")

# Bottom split: Automation Workflow Logs & Recent Chat Activity
left_col, right_col = st.columns(2, gap="large")

with left_col:
    with st.container(border=True):
        st.subheader("Automation workflow logs", anchor=False)
        runs = services.db.list_automation_runs(limit=30)
        if not runs:
            st.info("No automation runs logged yet.")
        else:
            for run in runs:
                label = f"{run['workflow_name']} [{run['status']}] — {run['reference_id']}"
                with st.expander(label):
                    st.caption(
                        f"Trigger: {run['trigger_type']} | Channel: {run['delivery_channel']} | {run['created_at']}"
                    )
                    if run.get("error_message"):
                        st.error(run["error_message"])
                    for step in run.get("steps", []):
                        st.markdown(f"- **{step['step']}** (`{step['status']}`): {step['detail']}")

with right_col:
    with st.container(border=True):
        st.subheader("Recent chat activity", anchor=False)
        chats = services.db.list_recent_chats(limit=25)
        if not chats:
            st.info("No chat interactions logged yet.")
        else:
            for chat in chats:
                with st.container(border=True):
                    st.markdown(f"**{chat['role'].upper()}** (`{chat['session_id']}`)")
                    snippet = chat["content"][:220] + ("..." if len(chat["content"]) > 220 else "")
                    st.markdown(snippet)
                    meta = f"Intent: {chat.get('intent') or 'n/a'}"
                    if chat.get("provider_mode"):
                        meta += f" | Mode: {chat['provider_mode']}"
                    meta += f" | {chat['created_at']}"
                    st.caption(meta)
