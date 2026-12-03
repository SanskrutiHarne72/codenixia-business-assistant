(() => {
  const SESSION_KEY = "codenixia_chat_session_id";
  const PASSCODE_KEY = "codenixia_admin_passcode";

  let sessionId = localStorage.getItem(SESSION_KEY) || createSessionId();
  localStorage.setItem(SESSION_KEY, sessionId);

  let adminProtected = false;
  let adminPasscode = sessionStorage.getItem(PASSCODE_KEY) || "";
  let isSendingChat = false;

  // DOM References
  const llmStatusBadge = document.getElementById("llmStatusBadge");
  const tabButtons = document.querySelectorAll(".tab-btn");
  const panels = document.querySelectorAll(".panel");

  const sessionLabel = document.getElementById("sessionLabel");
  const chatMessages = document.getElementById("chatMessages");
  const chatForm = document.getElementById("chatForm");
  const chatInput = document.getElementById("chatInput");
  const chatSendBtn = document.getElementById("chatSendBtn");
  const chatError = document.getElementById("chatError");
  const chatCtaBanner = document.getElementById("chatCtaBanner");
  const handoffToLeadBtn = document.getElementById("handoffToLeadBtn");
  const openLeadFromChatTop = document.getElementById("openLeadFromChatTop");
  const newChatBtn = document.getElementById("newChatBtn");

  const leadForm = document.getElementById("leadForm");
  const leadSubmitBtn = document.getElementById("leadSubmitBtn");
  const leadResetBtn = document.getElementById("leadResetBtn");
  const leadError = document.getElementById("leadError");
  const leadResultBox = document.getElementById("leadResultBox");
  const leadSourceInput = document.getElementById("leadSource");
  const handoffBanner = document.getElementById("handoffBanner");
  const clearHandoffBtn = document.getElementById("clearHandoffBtn");

  const passcodeBox = document.getElementById("passcodeBox");
  const adminPasscodeInput = document.getElementById("adminPasscodeInput");
  const unlockAdminBtn = document.getElementById("unlockAdminBtn");
  const lockAdminBtn = document.getElementById("lockAdminBtn");
  const refreshAdminBtn = document.getElementById("refreshAdminBtn");
  const exportCsvBtn = document.getElementById("exportCsvBtn");
  const adminError = document.getElementById("adminError");
  const leadSearchInput = document.getElementById("leadSearchInput");
  const leadStatusFilter = document.getElementById("leadStatusFilter");
  const leadPriorityFilter = document.getElementById("leadPriorityFilter");
  const clearFiltersBtn = document.getElementById("clearFiltersBtn");

  function createSessionId() {
    return "sess_" + Math.random().toString(36).slice(2, 10) + Date.now().toString(36).slice(-4);
  }

  function showTab(targetId) {
    tabButtons.forEach((btn) => {
      const active = btn.dataset.tab === targetId;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", String(active));
    });
    panels.forEach((panel) => {
      panel.classList.toggle("active", panel.id === targetId);
    });
    if (targetId === "adminPanel") {
      loadDashboard();
    }
  }

  tabButtons.forEach((btn) => {
    btn.addEventListener("click", () => showTab(btn.dataset.tab));
  });

  function updateStatusBadge(mode) {
    if (!mode || mode === "fallback" || mode === "knowledge_base_fallback") {
      llmStatusBadge.textContent = "KB Fallback Mode (Set Valid API Key for Live LLM)";
      llmStatusBadge.className = "badge badge-fallback";
    } else if (mode.startsWith("fallback (")) {
      llmStatusBadge.textContent = "KB Fallback (Upstream LLM Unavailable)";
      llmStatusBadge.className = "badge badge-fallback";
    } else {
      llmStatusBadge.textContent = `AI Ready: ${mode.toUpperCase()}`;
      llmStatusBadge.className = "badge badge-live";
    }
  }

  async function loadHealth() {
    try {
      const res = await fetch("/api/health");
      const data = await res.json();
      adminProtected = Boolean(data.admin_protected);
      if (adminProtected) {
        passcodeBox.classList.remove("hidden");
        lockAdminBtn.classList.toggle("hidden", !adminPasscode);
      }
      updateStatusBadge(data.llm_provider_mode);
    } catch {
      llmStatusBadge.textContent = "Backend Offline";
      llmStatusBadge.className = "badge badge-high";
    }
  }

  function appendFormattedText(container, text) {
    const pattern = /\*\*([^*]+)\*\*/g;
    let lastIndex = 0;
    let match;
    while ((match = pattern.exec(text)) !== null) {
      if (match.index > lastIndex) {
        container.appendChild(document.createTextNode(text.slice(lastIndex, match.index)));
      }
      const strong = document.createElement("strong");
      strong.textContent = match[1];
      container.appendChild(strong);
      lastIndex = pattern.lastIndex;
    }
    if (lastIndex < text.length) {
      container.appendChild(document.createTextNode(text.slice(lastIndex)));
    }
  }

  function appendMessage(role, content, metaText = "", isLoading = false) {
    const bubble = document.createElement("div");
    bubble.className = `msg ${role === "user" ? "msg-user" : "msg-assistant"}`;
    if (isLoading) {
      bubble.classList.add("msg-loading");
      bubble.textContent = content;
    } else {
      appendFormattedText(bubble, content);
    }

    if (metaText) {
      const meta = document.createElement("span");
      meta.className = "msg-meta";
      meta.textContent = metaText;
      bubble.appendChild(meta);
    }

    chatMessages.appendChild(bubble);
    chatMessages.scrollTop = chatMessages.scrollHeight;
    return bubble;
  }

  function autoResizeChatInput() {
    chatInput.style.height = "auto";
    chatInput.style.height = Math.min(chatInput.scrollHeight, 140) + "px";
  }

  chatInput.addEventListener("input", () => {
    autoResizeChatInput();
    if (!chatError.classList.contains("hidden")) {
      chatError.classList.add("hidden");
    }
  });

  chatInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      e.stopPropagation();
      if (!e.repeat && !isSendingChat) {
        sendChatMessage(chatInput.value);
      }
    }
  });

  async function initChatHistory() {
    sessionLabel.textContent = `Session: ${sessionId}`;
    chatMessages.textContent = "";
    chatCtaBanner.classList.add("hidden");
    chatError.classList.add("hidden");

    try {
      const res = await fetch(`/api/chat/history/${encodeURIComponent(sessionId)}`);
      if (!res.ok) throw new Error("Failed to load history");
      const data = await res.json();
      if (data.messages && data.messages.length > 0) {
        data.messages.forEach((m) => {
          const meta = m.role === "assistant" && m.provider_mode ? `Mode: ${m.provider_mode}` : "";
          appendMessage(m.role, m.content, meta);
        });
        const lastMsg = data.messages[data.messages.length - 1];
        if (lastMsg && lastMsg.intent === "high_intent") {
          chatCtaBanner.classList.remove("hidden");
        }
        return;
      }
    } catch {
      // Show welcome greeting when history is empty or unavailable
    }

    appendMessage(
      "assistant",
      "Welcome to Codenixia! Ask me about our **AI / LLM / Automation Internship Program**, business workflow automation, or custom AI chatbots."
    );
  }

  async function sendChatMessage(text) {
    if (isSendingChat) return;
    const trimmed = text.trim();
    chatError.classList.add("hidden");

    if (!trimmed) {
      chatError.textContent = "Please enter a message before sending.";
      chatError.classList.remove("hidden");
      chatInput.focus();
      return;
    }

    isSendingChat = true;
    appendMessage("user", trimmed);
    chatInput.value = "";
    autoResizeChatInput();
    requestAnimationFrame(() => {
      if (!chatInput.value.trim()) {
        chatInput.value = "";
        autoResizeChatInput();
      }
    });
    chatSendBtn.disabled = true;
    chatSendBtn.textContent = "Sending...";
    const loadingBubble = appendMessage("assistant", "Thinking...", "", true);

    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sessionId, message: trimmed }),
      });
      const data = await res.json();
      loadingBubble.remove();

      if (!res.ok) {
        const msg = Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join("; ") : data.detail;
        throw new Error(msg || "Unable to process chat message.");
      }

      updateStatusBadge(data.provider_mode);

      const metaParts = [`Mode: ${data.provider_mode}`];
      if (data.matched_topics && data.matched_topics.length > 0) {
        metaParts.push(`Topics: ${data.matched_topics.join(", ")}`);
      }
      if (data.automation_triggered) {
        metaParts.push("Automation: high-intent logged");
      }

      appendMessage("assistant", data.reply, metaParts.join(" | "));
      if (data.suggest_lead_capture) {
        chatCtaBanner.classList.remove("hidden");
      }
    } catch (err) {
      loadingBubble.remove();
      chatError.textContent = err.message || "Chat request failed.";
      chatError.classList.remove("hidden");
    } finally {
      isSendingChat = false;
      chatSendBtn.disabled = false;
      chatSendBtn.textContent = "Send";
      chatInput.focus();
    }
  }

  chatForm.addEventListener("submit", (e) => {
    e.preventDefault();
    if (!chatSendBtn.disabled) {
      sendChatMessage(chatInput.value);
    }
  });

  document.querySelectorAll(".chip").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!chatSendBtn.disabled) {
        sendChatMessage(btn.dataset.prompt || "");
      }
    });
  });

  newChatBtn.addEventListener("click", () => {
    sessionId = createSessionId();
    localStorage.setItem(SESSION_KEY, sessionId);
    chatInput.value = "";
    autoResizeChatInput();
    initChatHistory();
  });

  function setLeadSource(source) {
    leadSourceInput.value = source;
    handoffBanner.classList.toggle("hidden", source !== "chat_handoff");
  }

  function switchToLeadHandoff() {
    setLeadSource("chat_handoff");
    showTab("leadPanel");
    document.getElementById("fullName").focus();
  }

  handoffToLeadBtn.addEventListener("click", switchToLeadHandoff);
  openLeadFromChatTop.addEventListener("click", switchToLeadHandoff);
  clearHandoffBtn.addEventListener("click", () => setLeadSource("web_form"));

  leadForm.addEventListener("input", () => {
    if (!leadError.classList.contains("hidden")) {
      leadError.classList.add("hidden");
    }
  });

  leadResetBtn.addEventListener("click", () => {
    leadError.classList.add("hidden");
    setLeadSource("web_form");
  });

  // Lead Form Submission
  leadForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (leadSubmitBtn.disabled) return;
    leadError.classList.add("hidden");

    const payload = {
      full_name: document.getElementById("fullName").value.trim(),
      email: document.getElementById("email").value.trim(),
      phone: document.getElementById("phone").value.trim(),
      company_or_org: document.getElementById("companyOrOrg").value.trim(),
      interest_area: document.getElementById("interestArea").value,
      message: document.getElementById("leadMessage").value.trim(),
      source: leadSourceInput.value || "web_form",
    };

    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    const phoneRegex = /^[0-9+\-\s()]{7,20}$/;

    if (payload.full_name.length < 2) {
      leadError.textContent = "Please enter your full name (at least 2 characters).";
      leadError.classList.remove("hidden");
      return;
    }
    if (!emailRegex.test(payload.email)) {
      leadError.textContent = "Please enter a valid email address (e.g., name@domain.com).";
      leadError.classList.remove("hidden");
      return;
    }
    if (payload.phone && !phoneRegex.test(payload.phone)) {
      leadError.textContent = "Phone number must be 7–20 characters using digits, spaces, +, -, or parentheses.";
      leadError.classList.remove("hidden");
      return;
    }
    if (payload.message.length < 10) {
      leadError.textContent = "Please describe your inquiry in at least 10 characters.";
      leadError.classList.remove("hidden");
      return;
    }

    leadSubmitBtn.disabled = true;
    leadSubmitBtn.textContent = "Submitting...";
    try {
      const res = await fetch("/api/leads", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) {
        const msg = Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join("; ") : data.detail;
        throw new Error(msg || "Lead submission failed.");
      }

      renderLeadResult(data.lead, data.automation_run);
      leadForm.reset();
      setLeadSource("web_form");
    } catch (err) {
      leadError.textContent = err.message || "Unable to submit lead.";
      leadError.classList.remove("hidden");
    } finally {
      leadSubmitBtn.disabled = false;
      leadSubmitBtn.textContent = "Submit & Run Automation";
    }
  });

  function renderLeadResult(lead, run) {
    leadResultBox.className = "result-box";
    leadResultBox.textContent = "";

    const heading = document.createElement("strong");
    heading.textContent = `Lead #${lead.id} Saved — ${lead.priority} Priority (Score ${lead.lead_score}/100)`;
    leadResultBox.appendChild(heading);

    const summaryP = document.createElement("p");
    summaryP.textContent = lead.ai_summary;
    leadResultBox.appendChild(summaryP);

    const channelP = document.createElement("p");
    channelP.className = "small muted";
    channelP.textContent = `Workflow: ${run.workflow_name} | Status: ${run.status} | Channel: ${run.delivery_channel}`;
    leadResultBox.appendChild(channelP);

    const ul = document.createElement("ul");
    ul.className = "step-list";
    (run.steps || []).forEach((s) => {
      const li = document.createElement("li");
      li.textContent = `${s.step}: ${s.detail}`;
      ul.appendChild(li);
    });
    leadResultBox.appendChild(ul);

    const actionWrap = document.createElement("div");
    actionWrap.style.marginTop = "12px";
    const viewAdminBtn = document.createElement("button");
    viewAdminBtn.type = "button";
    viewAdminBtn.className = "btn btn-outline btn-sm";
    viewAdminBtn.textContent = "View in Admin Dashboard";
    viewAdminBtn.addEventListener("click", () => showTab("adminPanel"));
    actionWrap.appendChild(viewAdminBtn);
    leadResultBox.appendChild(actionWrap);
  }

  // Admin Dashboard
  function adminHeaders() {
    return adminPasscode ? { "X-Admin-Passcode": adminPasscode } : {};
  }

  function resetDashboardLockedState(message) {
    document.getElementById("kpiLeads").textContent = "—";
    document.getElementById("kpiHighPriority").textContent = "—";
    document.getElementById("kpiChats").textContent = "—";
    document.getElementById("kpiAutomations").textContent = "—";

    const tbody = document.getElementById("leadsTableBody");
    tbody.textContent = "";
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 6;
    td.className = "muted";
    td.textContent = message;
    tr.appendChild(td);
    tbody.appendChild(tr);

    const autoList = document.getElementById("automationLogsList");
    autoList.textContent = "";
    const p1 = document.createElement("p");
    p1.className = "muted";
    p1.textContent = message;
    autoList.appendChild(p1);

    const chatList = document.getElementById("recentChatsList");
    chatList.textContent = "";
    const p2 = document.createElement("p");
    p2.className = "muted";
    p2.textContent = message;
    chatList.appendChild(p2);
  }

  async function loadDashboard() {
    adminError.classList.add("hidden");

    if (adminProtected && !adminPasscode) {
      resetDashboardLockedState("Admin passcode required. Enter passcode above and click Unlock.");
      return;
    }

    const params = new URLSearchParams();
    if (leadStatusFilter.value) params.set("status", leadStatusFilter.value);
    if (leadPriorityFilter.value) params.set("priority", leadPriorityFilter.value);
    if (leadSearchInput.value.trim()) params.set("search", leadSearchInput.value.trim());

    refreshAdminBtn.disabled = true;
    refreshAdminBtn.textContent = "Refreshing...";
    try {
      const res = await fetch(`/api/dashboard?${params.toString()}`, { headers: adminHeaders() });
      const data = await res.json();
      if (!res.ok) {
        if (res.status === 401) {
          adminPasscode = "";
          sessionStorage.removeItem(PASSCODE_KEY);
          lockAdminBtn.classList.add("hidden");
          resetDashboardLockedState("Invalid or missing admin passcode. Unlock above to view records.");
        }
        throw new Error(data.detail || "Unable to load admin dashboard.");
      }

      if (adminProtected && adminPasscode) {
        sessionStorage.setItem(PASSCODE_KEY, adminPasscode);
        lockAdminBtn.classList.remove("hidden");
      }

      document.getElementById("kpiLeads").textContent = data.metrics.total_leads;
      document.getElementById("kpiHighPriority").textContent = data.metrics.high_priority_leads;
      document.getElementById("kpiChats").textContent = data.metrics.total_user_messages;
      document.getElementById("kpiAutomations").textContent =
        `${data.metrics.total_automations} (${data.metrics.automation_success_rate}%)`;

      renderLeadsTable(data.leads || []);
      renderAutomationLogs(data.automation_runs || []);
      renderRecentChats(data.recent_chats || []);
    } catch (err) {
      adminError.textContent = err.message || "Dashboard error.";
      adminError.classList.remove("hidden");
    } finally {
      refreshAdminBtn.disabled = false;
      refreshAdminBtn.textContent = "Refresh";
    }
  }

  function renderLeadsTable(leads) {
    const tbody = document.getElementById("leadsTableBody");
    tbody.textContent = "";

    if (leads.length === 0) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 6;
      td.className = "muted";
      td.textContent = "No leads found matching the current filter.";
      tr.appendChild(td);
      tbody.appendChild(tr);
      return;
    }

    leads.forEach((lead) => {
      const tr = document.createElement("tr");

      const idTd = document.createElement("td");
      idTd.textContent = `#${lead.id}`;
      tr.appendChild(idTd);

      const infoTd = document.createElement("td");
      const nameEl = document.createElement("strong");
      nameEl.textContent = lead.full_name;
      infoTd.appendChild(nameEl);
      infoTd.appendChild(document.createElement("br"));
      const contactEl = document.createElement("span");
      contactEl.className = "small muted";
      contactEl.textContent = [lead.email, lead.phone, lead.company_or_org].filter(Boolean).join(" • ");
      infoTd.appendChild(contactEl);
      tr.appendChild(infoTd);

      const briefTd = document.createElement("td");
      const interestEl = document.createElement("strong");
      interestEl.textContent = lead.interest_area;
      briefTd.appendChild(interestEl);
      briefTd.appendChild(document.createElement("br"));
      const summaryEl = document.createElement("span");
      summaryEl.className = "small muted";
      summaryEl.textContent = lead.ai_summary || lead.message;
      briefTd.appendChild(summaryEl);

      if (lead.message && lead.message !== lead.ai_summary) {
        const details = document.createElement("details");
        details.className = "lead-details";
        const sum = document.createElement("summary");
        sum.textContent = `View inquiry (${lead.source || "web_form"})`;
        details.appendChild(sum);
        const msgP = document.createElement("p");
        msgP.textContent = lead.message;
        details.appendChild(msgP);
        briefTd.appendChild(details);
      }
      tr.appendChild(briefTd);

      const prioTd = document.createElement("td");
      const badge = document.createElement("span");
      const pLower = (lead.priority || "standard").toLowerCase();
      badge.className = `badge badge-${pLower}`;
      badge.textContent = `${lead.priority} (${lead.lead_score})`;
      prioTd.appendChild(badge);
      tr.appendChild(prioTd);

      const statusTd = document.createElement("td");
      const select = document.createElement("select");
      select.setAttribute("aria-label", `Status for lead ${lead.id}`);
      ["new", "contacted", "qualified", "closed"].forEach((st) => {
        const opt = document.createElement("option");
        opt.value = st;
        opt.textContent = st;
        if (lead.status === st) opt.selected = true;
        select.appendChild(opt);
      });
      select.addEventListener("change", () => updateLeadStatus(lead.id, select.value));
      statusTd.appendChild(select);
      tr.appendChild(statusTd);

      const dateTd = document.createElement("td");
      dateTd.className = "small muted";
      dateTd.textContent = (lead.created_at || "").replace("T", " ").replace("+00:00", " UTC");
      tr.appendChild(dateTd);

      tbody.appendChild(tr);
    });
  }

  async function updateLeadStatus(leadId, newStatus) {
    adminError.classList.add("hidden");
    try {
      const res = await fetch(`/api/leads/${leadId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json", ...adminHeaders() },
        body: JSON.stringify({ status: newStatus }),
      });
      if (!res.ok) {
        const data = await res.json();
        throw new Error(data.detail || "Failed to update status.");
      }
      loadDashboard();
    } catch (err) {
      adminError.textContent = err.message;
      adminError.classList.remove("hidden");
    }
  }

  function renderAutomationLogs(runs) {
    const container = document.getElementById("automationLogsList");
    container.textContent = "";
    if (runs.length === 0) {
      const p = document.createElement("p");
      p.className = "muted";
      p.textContent = "No automation runs logged yet.";
      container.appendChild(p);
      return;
    }

    runs.forEach((run) => {
      const item = document.createElement("div");
      item.className = "log-item";

      const title = document.createElement("strong");
      title.textContent = `${run.workflow_name} [${run.status}] — ${run.reference_id}`;
      item.appendChild(title);

      const detail = document.createElement("div");
      detail.className = "small muted";
      detail.textContent = `Trigger: ${run.trigger_type} | Channel: ${run.delivery_channel} | ${run.created_at}`;
      item.appendChild(detail);

      if (run.error_message) {
        const errDiv = document.createElement("div");
        errDiv.className = "error-text";
        errDiv.textContent = `Errors: ${run.error_message}`;
        item.appendChild(errDiv);
      }

      if (Array.isArray(run.steps) && run.steps.length > 0) {
        const details = document.createElement("details");
        details.className = "lead-details";
        const sum = document.createElement("summary");
        sum.textContent = `Steps (${run.steps.length})`;
        details.appendChild(sum);
        const ul = document.createElement("ul");
        run.steps.forEach((s) => {
          const li = document.createElement("li");
          li.textContent = `${s.step} [${s.status}]: ${s.detail}`;
          ul.appendChild(li);
        });
        details.appendChild(ul);
        item.appendChild(details);
      }

      container.appendChild(item);
    });
  }

  function renderRecentChats(chats) {
    const container = document.getElementById("recentChatsList");
    container.textContent = "";
    if (chats.length === 0) {
      const p = document.createElement("p");
      p.className = "muted";
      p.textContent = "No chat interactions logged yet.";
      container.appendChild(p);
      return;
    }

    chats.forEach((chat) => {
      const item = document.createElement("div");
      item.className = "log-item";

      const title = document.createElement("strong");
      title.textContent = `${chat.role.toUpperCase()} (${chat.session_id})`;
      item.appendChild(title);

      const content = document.createElement("div");
      const snippet = chat.content.slice(0, 180) + (chat.content.length > 180 ? "..." : "");
      appendFormattedText(content, snippet);
      item.appendChild(content);

      const meta = document.createElement("div");
      meta.className = "small muted";
      meta.textContent = `Intent: ${chat.intent || "n/a"}${chat.provider_mode ? " | Mode: " + chat.provider_mode : ""} | ${chat.created_at}`;
      item.appendChild(meta);

      container.appendChild(item);
    });
  }

  unlockAdminBtn.addEventListener("click", () => {
    const entered = adminPasscodeInput.value.trim();
    if (!entered) {
      adminError.textContent = "Please enter the admin passcode.";
      adminError.classList.remove("hidden");
      return;
    }
    adminPasscode = entered;
    adminPasscodeInput.value = "";
    loadDashboard();
  });

  adminPasscodeInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      unlockAdminBtn.click();
    }
  });

  lockAdminBtn.addEventListener("click", () => {
    adminPasscode = "";
    sessionStorage.removeItem(PASSCODE_KEY);
    lockAdminBtn.classList.add("hidden");
    loadDashboard();
  });

  refreshAdminBtn.addEventListener("click", loadDashboard);
  leadStatusFilter.addEventListener("change", loadDashboard);
  leadPriorityFilter.addEventListener("change", loadDashboard);
  leadSearchInput.addEventListener("input", () => {
    clearTimeout(window.__leadSearchTimer);
    window.__leadSearchTimer = setTimeout(loadDashboard, 250);
  });

  clearFiltersBtn.addEventListener("click", () => {
    leadSearchInput.value = "";
    leadStatusFilter.value = "";
    leadPriorityFilter.value = "";
    loadDashboard();
  });

  exportCsvBtn.addEventListener("click", async () => {
    adminError.classList.add("hidden");
    exportCsvBtn.disabled = true;
    exportCsvBtn.textContent = "Exporting...";
    try {
      const res = await fetch("/api/leads/export", { headers: adminHeaders() });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.detail || "Unable to export leads CSV.");
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "codenixia_leads.csv";
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      adminError.textContent = err.message || "CSV export failed.";
      adminError.classList.remove("hidden");
    } finally {
      exportCsvBtn.disabled = false;
      exportCsvBtn.textContent = "Export CSV";
    }
  });

  loadHealth();
  initChatHistory();
})();
