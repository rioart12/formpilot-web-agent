/**
 * FormPilot Product Mode Logic (Phase 13A)
 * Handles natural language task input, dynamic URL inspection,
 * real-time ASD discovery streaming, pre-submission validation, and safety confirmation.
 */

(function () {
  // DOM Elements
  const inputTargetUrl = document.getElementById("input-target-url");
  const inputTaskInstruction = document.getElementById("input-task-instruction");
  const checkDemoMode = document.getElementById("check-demo-mode");
  const presetPills = document.querySelectorAll(".preset-pill");

  const formTitleDisplay = document.getElementById("form-title-display");
  const formCategoryDisplay = document.getElementById("form-category-display");
  const viewportTargetUrl = document.getElementById("viewport-target-url");
  const liveFormFrame = document.getElementById("live-form-frame");
  const statusBadge = document.getElementById("execution-status-badge");
  const statusText = document.getElementById("status-text");

  // Controls
  const startButtons = document.querySelectorAll(".btn-start-action, #btn-start-product, #btn-start-header");
  const btnStart = document.getElementById("btn-start-product") || startButtons[0];
  const btnStep = document.getElementById("btn-step");
  const btnPause = document.getElementById("btn-pause");
  const btnTakeover = document.getElementById("btn-takeover");

  function setStartButtons(running) {
    startButtons.forEach((btn) => {
      btn.disabled = running;
      btn.textContent = running ? "Running..." : "Start FormPilot";
    });
  }

  // Pre-Submission Confirmation Card
  const confirmationCard = document.getElementById("submission-confirmation-card");
  const confirmationSummaryText = document.getElementById("confirmation-summary-text");
  const btnConfirmSubmit = document.getElementById("btn-confirm-submit");

  // Learned Discovery Section
  const learnedContainer = document.getElementById("product-learned-container");
  const learnedCountBadge = document.getElementById("product-learned-count");

  // State Evidence & Triad
  const btnToggleEvidence = document.getElementById("btn-toggle-evidence");
  const evidenceContainer = document.getElementById("product-evidence-container");
  const triadHypoText = document.getElementById("triad-hypothesis-text");
  const triadDeltaBefore = document.getElementById("triad-delta-before");
  const triadDeltaAfter = document.getElementById("triad-delta-after");
  const triadDeltaSummary = document.getElementById("triad-delta-summary");
  const triadConfirmedText = document.getElementById("triad-confirmed-text");

  // Activity Stream
  const eventStreamContainer = document.getElementById("product-event-stream");
  const mcpToolTag = document.getElementById("mcp-active-tool-tag");
  const mcpToolName = document.getElementById("mcp-active-tool-name");

  function setMcpTool(name) {
    if (!mcpToolTag || !mcpToolName) return;
    if (!name) {
      mcpToolTag.style.display = "none";
    } else {
      mcpToolTag.style.display = "inline-flex";
      mcpToolName.textContent = name;
    }
  }

  async function updateTechStatus() {
    try {
      const res = await fetch("/api/health");
      if (res.ok) {
        const data = await res.json();
        const techBedrock = document.getElementById("tech-bedrock");
        if (techBedrock) {
          if (data.bedrock_available) {
            techBedrock.innerHTML = '<span class="tech-dot active"></span>Bedrock: Active';
          } else {
            techBedrock.innerHTML = '<span class="tech-dot ready"></span>Bedrock: Heuristic Fallback';
          }
        }
      }
    } catch (e) {
      // Offline fallback
    }
  }
  updateTechStatus();

  // Completion & Blocked Modals
  const completionModal = document.getElementById("completion-modal");
  const btnModalClose = document.getElementById("btn-modal-close");
  const modalTaskTitle = document.getElementById("modal-task-title");
  const modalLearnedSummary = document.getElementById("modal-learned-summary");
  const modalMetricsSummary = document.getElementById("modal-metrics-summary");

  const blockedModal = document.getElementById("blocked-modal");
  const blockedModalMessage = document.getElementById("blocked-modal-message");
  const btnModalTakeover = document.getElementById("btn-modal-takeover");
  const btnBlockedModalClose = document.getElementById("btn-blocked-modal-close");

  // Human field label dictionary
  const FIELD_LABELS = {
    academic_track: "Academic Career Track",
    grant_code: "Institutional Lab Grant Code",
    applicant_name: "Principal Investigator Name",
    institution: "Affiliated Institution",
    account_type: "Account Structure",
    routing_code: "Domestic Routing Identifier",
    wire_mandate: "Authorization Mandate",
    annual_revenue: "Gross Annual Volume",
    tier_classification: "Tier Classification Category",
    facility_type: "Facility Type",
    environmental_permit: "Environmental Compliance Permit",
    hazmat_code: "Hazmat Handling Protocol",
    carrier_type: "Motor Carrier Class",
    usdot_number: "USDOT Registration Number",
    clearance_level: "Security Clearance Tier",
    special_access_token: "Access Authorization Token",
  };

  function getFieldLabel(rawId) {
    if (!rawId) return "Form Control";
    return FIELD_LABELS[rawId] || rawId.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
  }

  // State variables
  let currentSessionId = null;
  let websocket = null;
  let isPaused = false;
  let isHumanTakeover = false;
  let totalSteps = 0;
  let totalProbes = 0;
  let discoveredDependencies = [];
  let seenEventIds = new Set();
  let currentFormTitle = "Dynamic Web Form";

  // Reset workspace state cleanly
  function resetWorkspaceState() {
    eventStreamContainer.innerHTML = "";
    discoveredDependencies = [];
    seenEventIds.clear();
    totalSteps = 0;
    totalProbes = 0;
    renderDiscoveredDependencies();
    if (triadHypoText) triadHypoText.textContent = "Awaiting initial observation...";
    if (triadDeltaBefore) triadDeltaBefore.textContent = "None";
    if (triadDeltaAfter) triadDeltaAfter.textContent = "Awaiting state delta...";
    if (triadDeltaSummary) triadDeltaSummary.textContent = "0 fields changed";
    if (triadConfirmedText) triadConfirmedText.textContent = "Awaiting causal verification...";
    if (confirmationCard) confirmationCard.style.display = "none";
    setMcpTool(null);
  }

  // Preset Pills Interaction
  presetPills.forEach((pill) => {
    pill.addEventListener("click", () => {
      presetPills.forEach((p) => p.classList.remove("active"));
      pill.classList.add("active");

      resetWorkspaceState();
      setStatus("READY");

      const url = pill.getAttribute("data-url");
      const task = pill.getAttribute("data-task");
      const title = pill.getAttribute("data-title");
      const cat = pill.getAttribute("data-cat");

      if (url) {
        inputTargetUrl.value = url;
        liveFormFrame.src = url;
        if (viewportTargetUrl) viewportTargetUrl.textContent = url;
      }
      if (task) inputTaskInstruction.value = task;
      if (title && formTitleDisplay) formTitleDisplay.textContent = title;
      if (cat && formCategoryDisplay) formCategoryDisplay.textContent = cat;
    });
  });

  // Clear active preset highlight when inputs are modified directly
  if (inputTargetUrl) {
    inputTargetUrl.addEventListener("input", () => {
      presetPills.forEach((p) => p.classList.remove("active"));
    });
  }
  if (inputTaskInstruction) {
    inputTaskInstruction.addEventListener("input", () => {
      presetPills.forEach((p) => p.classList.remove("active"));
    });
  }

  // Status Badge Updater
  function setStatus(status) {
    const s = (status || "READY").toUpperCase();
    statusText.textContent = s;
    statusBadge.className = `status-badge ${s.toLowerCase().replace(/\s+/g, "-")}`;
  }

  // Activity Stream Logger
  function addActivityRow(timeStr, tag, message, tagClass) {
    const row = document.createElement("div");
    row.className = "event-row";

    const timeSpan = document.createElement("span");
    timeSpan.className = "event-time";
    timeSpan.textContent = timeStr;

    const tagSpan = document.createElement("span");
    tagSpan.className = `event-tag ${tagClass}`;
    tagSpan.textContent = tag;

    const msgSpan = document.createElement("span");
    msgSpan.className = "event-summary";
    msgSpan.textContent = message;

    row.appendChild(timeSpan);
    row.appendChild(tagSpan);
    row.appendChild(msgSpan);

    eventStreamContainer.appendChild(row);
    eventStreamContainer.scrollTop = eventStreamContainer.scrollHeight;
  }

  // Visual Highlight on Form Viewport
  function highlightIframeElement(elementId, isRevealed = false) {
    try {
      const doc = liveFormFrame.contentDocument || liveFormFrame.contentWindow.document;
      if (!doc) return;
      const el = doc.getElementById(elementId);
      if (el) {
        el.scrollIntoView({ behavior: "smooth", block: "nearest" });
        el.style.transition = "box-shadow 0.3s ease, border-color 0.3s ease";
        if (isRevealed) {
          el.style.borderColor = "var(--state-delta-text, #0969da)";
          el.style.boxShadow = "0 0 0 3px rgba(9, 105, 218, 0.25)";
        } else {
          el.style.borderColor = "var(--state-probe-text, #9a6700)";
          el.style.boxShadow = "0 0 0 3px rgba(154, 103, 0, 0.25)";
        }
        setTimeout(() => {
          el.style.boxShadow = "";
        }, 1500);
      }
    } catch (e) {
      // Cross-origin iframe sandbox safety fallback
    }
  }

  // Synchronize field value to iframe
  function syncIframeFieldValue(elementId, value, op = "fill") {
    try {
      const doc = liveFormFrame.contentDocument || liveFormFrame.contentWindow.document;
      if (!doc) return;
      const el = doc.getElementById(elementId);
      if (el) {
        if (op === "select" || el.tagName.toLowerCase() === "select") {
          el.value = value;
          el.dispatchEvent(new Event("change", { bubbles: true }));
        } else if (el.type === "checkbox" || el.type === "radio") {
          el.checked = Boolean(value);
          el.dispatchEvent(new Event("change", { bubbles: true }));
        } else {
          el.value = value;
          el.dispatchEvent(new Event("input", { bubbles: true }));
          el.dispatchEvent(new Event("change", { bubbles: true }));
        }
      }
    } catch (e) {
      // Sandbox fallback
    }
  }

  // Render "What FormPilot Learned"
  function renderDiscoveredDependencies() {
    if (discoveredDependencies.length === 0) {
      learnedCountBadge.textContent = "0 dependencies";
      learnedContainer.innerHTML = `
        <div class="empty-state">
          No hidden dependencies discovered yet. When safe probing reveals dynamic fields, the discovered relationship will be displayed here.
        </div>
      `;
      return;
    }

    const count = discoveredDependencies.length;
    learnedCountBadge.textContent = `${count} ${count === 1 ? "dependency" : "dependencies"} discovered`;
    learnedContainer.innerHTML = "";

    discoveredDependencies.forEach((dep) => {
      const card = document.createElement("div");
      card.className = "product-dependency-card";

      const sourceLabel = getFieldLabel(dep.source);
      const targetLabel = getFieldLabel(dep.target);

      card.innerHTML = `
        <div class="dep-header">
          <span class="dep-trigger-label">${sourceLabel}</span>
          <span class="dep-condition-val">="${dep.condition_value}"</span>
        </div>
        <div class="dep-flow-arrow">
          <span class="dep-arrow-line"></span>
          <span class="dep-badge">${dep.effect || "REVEALS"}</span>
          <span class="dep-arrow-head">▼</span>
        </div>
        <div class="dep-target-container">
          <span class="dep-target-label">${targetLabel}</span>
          <span class="dep-target-badge">REVEALED FIELD</span>
        </div>
      `;
      learnedContainer.appendChild(card);
    });
  }

  // Toggle Evidence Drawer
  btnToggleEvidence.addEventListener("click", () => {
    const isVisible = evidenceContainer.style.display !== "none";
    if (isVisible) {
      evidenceContainer.style.display = "none";
      btnToggleEvidence.textContent = "View Evidence";
    } else {
      evidenceContainer.style.display = "flex";
      btnToggleEvidence.textContent = "Hide Evidence";
    }
  });

  // WebSocket Event Dispatcher
  function handleProductEvent(evt) {
    if (!evt) return;

    // Strict session validation: drop events from other sessions
    if (evt.session_id && currentSessionId && evt.session_id !== currentSessionId) {
      return;
    }

    // Strict exactly-once deduplication by event_id
    if (evt.event_id) {
      if (seenEventIds.has(evt.event_id)) {
        return;
      }
      seenEventIds.add(evt.event_id);
    }

    const type = evt.type;
    const timeStr = evt.timestamp || new Date().toTimeString().slice(0, 8);
    const summary = evt.summary || "";
    const details = evt.details || {};

    if (evt.status) {
      setStatus(evt.status);
    }

    switch (type) {
      case "SESSION_STARTED":
        setMcpTool("session/initialize");
        setStatus("RUNNING");
        addActivityRow(timeStr, "START", `FormPilot started execution for task: ${inputTaskInstruction.value.slice(0, 60)}...`, "tag-start");
        break;

      case "INSPECT":
        setMcpTool("inspect_form");
        setStatus("OBSERVE");
        addActivityRow(timeStr, "INSPECT", summary || "Reading form structure", "tag-inspect");
        triadHypoText.textContent = `Inspected form: ${details.fields_count || 0} controls identified.`;
        if (details.title) {
          currentFormTitle = details.title;
          if (formTitleDisplay) formTitleDisplay.textContent = details.title;
          if (modalTaskTitle) modalTaskTitle.textContent = details.title;
        }
        break;

      case "MAP":
        setMcpTool("map_task_to_fields");
        addActivityRow(timeStr, "MAP", summary || "Matched task values to form fields", "tag-map");
        break;

      case "DISCOVER":
        setMcpTool("generate_probe");
        setStatus("DISCOVER");
        addActivityRow(timeStr, "DISCOVER", summary || "One required field is hidden", "tag-discover");
        triadHypoText.textContent = summary;
        break;

      case "HYPOTHESIS_GENERATED":
        setMcpTool("generate_probe");
        addActivityRow(timeStr, "HYPO", `Hypothesis: Setting ${getFieldLabel(details.source)} may reveal ${getFieldLabel(details.target)}`, "tag-hypo");
        triadHypoText.textContent = `Hypothesis: Selecting "${details.condition_value}" on ${getFieldLabel(details.source)} may reveal ${getFieldLabel(details.target)}.`;
        break;

      case "PROBE":
        setMcpTool("execute_safe_probe");
        totalProbes++;
        highlightIframeElement(details.target, false);
        syncIframeFieldValue(details.target, details.value, details.op);
        addActivityRow(timeStr, "PROBE", `Testing safe candidate: ${getFieldLabel(details.target)} = "${details.value}"`, "tag-probe");
        triadDeltaBefore.textContent = `${getFieldLabel(details.target)}: before probe`;
        break;

      case "CHANGE":
        setMcpTool("observe_state_delta");
        addActivityRow(timeStr, "CHANGE", summary, "tag-change");
        if (details.revealed_fields && details.revealed_fields.length > 0) {
          const names = details.revealed_fields.map(getFieldLabel).join(", ");
          triadDeltaAfter.textContent = `${names}: visible in DOM`;
          triadDeltaSummary.textContent = `+${details.revealed_fields.length} newly visible control`;
          details.revealed_fields.forEach((fId) => highlightIframeElement(fId, true));
        } else {
          triadDeltaAfter.textContent = "No state delta observed";
          triadDeltaSummary.textContent = "0 fields changed";
        }
        break;

      case "VERIFY":
        setMcpTool("confirm_effect");
        setStatus("VERIFY");
        const isCross = details.source !== details.target;
        if (isCross) {
          const ruleKey = `${details.source}->${details.target}@${details.condition_value}`;
          const existingIdx = discoveredDependencies.findIndex((d) => `${d.source}->${d.target}@${d.condition_value}` === ruleKey);
          if (existingIdx === -1) {
            discoveredDependencies.push(details);
            renderDiscoveredDependencies();
            addActivityRow(timeStr, "VERIFY", `State effect confirmed: ${getFieldLabel(details.source)} reveals ${getFieldLabel(details.target)}`, "tag-verify");
            triadConfirmedText.textContent = `${getFieldLabel(details.source)} = "${details.condition_value}" reveals ${getFieldLabel(details.target)}`;
          }
        }
        break;

      case "FILL":
        setMcpTool("fill_field");
        totalSteps++;
        highlightIframeElement(details.target, false);
        syncIframeFieldValue(details.target, details.value, details.op);
        const verNote = details.verified ? " (verified in DOM)" : "";
        addActivityRow(timeStr, "FILL", `Completed field: ${getFieldLabel(details.target)}${verNote}`, "tag-fill");
        break;

      case "VALIDATE":
        setMcpTool("validate_form");
        setStatus("VALIDATE");
        addActivityRow(timeStr, "VALIDATE", summary || "Form validation verified. 0 validation errors.", "tag-validate");
        break;

      case "READY":
        setMcpTool("request_submission_confirmation");
        setStatus("READY TO SUBMIT");
        addActivityRow(timeStr, "READY", "Form is ready to submit. Awaiting user confirmation.", "tag-ready");
        if (confirmationCard) {
          confirmationCard.style.display = "block";
          if (confirmationSummaryText) {
            confirmationSummaryText.textContent = `All required fields completed. ${discoveredDependencies.length} workflow dependency verified. Ready for submission.`;
          }
        }
        break;

      case "SUBMIT":
        setMcpTool("submit_form");
        setStatus("COMPLETE");
        if (confirmationCard) confirmationCard.style.display = "none";
        try {
          const doc = liveFormFrame.contentDocument || liveFormFrame.contentWindow.document;
          if (doc) {
            const form = doc.querySelector("form");
            if (form) {
              const submitBtn = form.querySelector('button[type="submit"], input[type="submit"], button#submit_btn, button.btn-primary');
              if (submitBtn) {
                submitBtn.click();
              } else {
                form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
              }
            }
          }
        } catch (e) {
          console.warn("Could not dispatch submit to iframe:", e);
        }
        addActivityRow(timeStr, "SUBMIT", "Form submitted successfully. Affirmative confirmation banner observed.", "tag-complete");

        // Show completion modal
        modalTaskTitle.textContent = currentFormTitle || "Dynamic Web Form";
        if (discoveredDependencies.length > 0) {
          modalLearnedSummary.innerHTML = discoveredDependencies
            .map((d) => `• ${getFieldLabel(d.source)} = "${d.condition_value}" reveals ${getFieldLabel(d.target)}`)
            .join("<br>");
        } else {
          modalLearnedSummary.textContent = "Direct form completion: all target fields were initially visible.";
        }
        modalMetricsSummary.textContent = `${totalSteps} fields filled • ${totalProbes} safe probes • ${discoveredDependencies.length} dependency discovered`;
        completionModal.style.display = "flex";
        setStartButtons(false);
        break;

      case "VALIDATION_FAILED":
      case "AMBIGUITY_DETECTED":
        setMcpTool(null);
        setStatus("BLOCKED");
        addActivityRow(timeStr, "BLOCKED", summary, "tag-error");
        if (blockedModalMessage) {
          blockedModalMessage.textContent = summary || "FormPilot encountered a capability boundary or ambiguous input.";
        }
        blockedModal.style.display = "flex";
        setStartButtons(false);
        break;

      case "EXECUTION_STOPPED":
        setMcpTool(null);
        setStatus("ERROR");
        addActivityRow(timeStr, "STOP", summary || "Execution paused or stopped.", "tag-error");
        setStartButtons(false);
        break;

      default:
        break;
    }
  }

  // Connect WebSocket
  function connectWebSocket(sessionId) {
    if (websocket) {
      websocket.close();
    }
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${protocol}//${window.location.host}/ws/${sessionId}`;
    websocket = new WebSocket(wsUrl);

    websocket.onmessage = (event) => {
      try {
        const evt = jsonParseSafe(event.data);
        if (evt) handleProductEvent(evt);
      } catch (e) {
        console.error("Error processing ws payload:", e);
      }
    };

    websocket.onclose = () => {
      console.log("Product session WebSocket closed");
    };
  }

  function jsonParseSafe(str) {
    try {
      return JSON.parse(str);
    } catch (e) {
      return null;
    }
  }

  // Start FormPilot Execution
  async function handleStartExecution() {
    const targetUrl = inputTargetUrl.value.trim();
    const taskText = inputTaskInstruction.value.trim();
    const demoMode = checkDemoMode ? checkDemoMode.checked : false;

    if (!targetUrl) {
      alert("Please enter a valid target form URL.");
      return;
    }
    if (!taskText) {
      alert("Please enter what FormPilot should do on this form.");
      return;
    }

    setStartButtons(true);
    btnStep.disabled = false;
    btnPause.disabled = false;
    btnTakeover.disabled = false;
    if (confirmationCard) confirmationCard.style.display = "none";

    // Reset workspace state cleanly from zero
    resetWorkspaceState();
    setStatus("STARTING");

    // Sync viewport target
    liveFormFrame.src = targetUrl;
    if (viewportTargetUrl) viewportTargetUrl.textContent = targetUrl;

    try {
      const res = await fetch("/api/product/execute", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          url: targetUrl,
          task: taskText,
          demo_mode: demoMode,
          mode: "autonomous",
          pacing_delay: window.FORMPILOT_PACING_DELAY || 0.0,
        }),
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || "Failed to start execution session");
      }

      const data = await res.json();
      currentSessionId = data.session_id;
      connectWebSocket(currentSessionId);
    } catch (e) {
      alert(`Could not start FormPilot: ${e.message}`);
      setStartButtons(false);
      setStatus("ERROR");
    }
  }

  startButtons.forEach((btn) => {
    btn.addEventListener("click", handleStartExecution);
  });

  // Pre-Submission Confirmation Button
  if (btnConfirmSubmit) {
    btnConfirmSubmit.addEventListener("click", async () => {
      if (!currentSessionId) return;
      btnConfirmSubmit.disabled = true;
      btnConfirmSubmit.textContent = "Submitting...";

      if (websocket && websocket.readyState === WebSocket.OPEN) {
        websocket.send(JSON.stringify({ action: "CONFIRM_SUBMIT" }));
      } else {
        await fetch(`/api/sessions/${currentSessionId}/confirm-submit`, { method: "POST" });
      }
    });
  }

  // Human Takeover / Stepping Buttons
  btnStep.addEventListener("click", async () => {
    if (!currentSessionId) return;
    if (websocket && websocket.readyState === WebSocket.OPEN) {
      websocket.send(JSON.stringify({ action: "STEP" }));
    } else {
      await fetch(`/api/sessions/${currentSessionId}/step`, { method: "POST" });
    }
  });

  btnPause.addEventListener("click", async () => {
    if (!currentSessionId) return;
    isPaused = !isPaused;
    const action = isPaused ? "PAUSE" : "RESUME";
    btnPause.textContent = isPaused ? "Resume" : "Pause";
    if (websocket && websocket.readyState === WebSocket.OPEN) {
      websocket.send(JSON.stringify({ action }));
    } else {
      await fetch(`/api/sessions/${currentSessionId}/${action.toLowerCase()}`, { method: "POST" });
    }
  });

  btnTakeover.addEventListener("click", async () => {
    if (!currentSessionId) return;
    isHumanTakeover = true;
    setStatus("HUMAN TAKEOVER");
    btnTakeover.disabled = true;
    btnTakeover.textContent = "Human Control Active";
    if (websocket && websocket.readyState === WebSocket.OPEN) {
      websocket.send(JSON.stringify({ action: "TAKEOVER" }));
    } else {
      await fetch(`/api/sessions/${currentSessionId}/takeover`, { method: "POST" });
    }
  });

  // Modal dismiss buttons
  if (btnModalClose) {
    btnModalClose.addEventListener("click", () => {
      completionModal.style.display = "none";
    });
  }

  if (btnBlockedModalClose) {
    btnBlockedModalClose.addEventListener("click", () => {
      blockedModal.style.display = "none";
    });
  }

  if (btnModalTakeover) {
    btnModalTakeover.addEventListener("click", () => {
      blockedModal.style.display = "none";
      btnTakeover.click();
    });
  }

  // Theme Toggle
  const btnThemeToggle = document.getElementById("btn-theme-toggle");
  function applyTheme(theme) {
    document.body.dataset.theme = theme;
    if (btnThemeToggle) {
      btnThemeToggle.textContent = theme === "light" ? "Theme: Light" : "Theme: Dark";
    }
  }

  try {
    const savedTheme = localStorage.getItem("formpilot-theme") || "dark";
    applyTheme(savedTheme);
  } catch (e) {
    applyTheme("dark");
  }

  if (btnThemeToggle) {
    btnThemeToggle.addEventListener("click", () => {
      const nextTheme = document.body.dataset.theme === "light" ? "dark" : "light";
      try {
        localStorage.setItem("formpilot-theme", nextTheme);
      } catch (e) {
        // LocalStorage fallback
      }
      applyTheme(nextTheme);
    });
  }

  // Smooth scroll links
  const btnTryFormpilot = document.getElementById("btn-try-formpilot");
  if (btnTryFormpilot) {
    btnTryFormpilot.addEventListener("click", (e) => {
      e.preventDefault();
      const target = document.getElementById("workspace-section");
      if (target) {
        target.scrollIntoView({ behavior: "smooth" });
        if (inputTaskInstruction) {
          inputTaskInstruction.focus();
        }
      }
    });
  }

  const btnSeeHowItWorks = document.getElementById("btn-see-how-it-works");
  if (btnSeeHowItWorks) {
    btnSeeHowItWorks.addEventListener("click", (e) => {
      e.preventDefault();
      const target = document.getElementById("architecture-section");
      if (target) {
        target.scrollIntoView({ behavior: "smooth" });
      }
    });
  }

  // User Model Knowledge UI
  function escapeHtml(str) {
    if (!str) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  async function updateUserModelUI() {
    const userModelContainer = document.getElementById("user-model-container");
    const userModelCount = document.getElementById("user-model-count");
    if (!userModelContainer || !userModelCount) return;

    try {
      const res = await fetch("/api/agent/knowledge");
      if (!res.ok) return;
      const items = await res.json();
      userModelCount.textContent = `${items.length} item${items.length === 1 ? "" : "s"}`;

      if (!items || items.length === 0) {
        userModelContainer.innerHTML = '<div class="empty-state">No user preferences learned yet.</div>';
        return;
      }

      const confirmed = items.filter((i) => i.status === "CONFIRMED");
      const candidates = items.filter((i) => i.status === "CANDIDATE");

      let html = '<div class="user-model-list" style="display:flex; flex-direction:column; gap:8px; padding:4px 0;">';

      if (confirmed.length > 0) {
        html += '<div style="font-size:10px; font-weight:600; text-transform:uppercase; color:var(--text-muted, #888); margin-top:2px;">Confirmed Preferences</div>';
        confirmed.forEach((item) => {
          html += `<div style="display:flex; justify-content:space-between; align-items:center; background:var(--bg-card-inner, rgba(255,255,255,0.03)); padding:6px 10px; border-radius:4px; font-size:12px;">
            <span><strong>${escapeHtml(item.key)}</strong> &rarr; ${escapeHtml(String(item.value))}</span>
            <span style="font-size:10px; color:var(--accent-green, #4ade80); border:1px solid currentColor; padding:1px 5px; border-radius:3px;">CONFIRMED</span>
          </div>`;
        });
      }

      if (candidates.length > 0) {
        html += '<div style="font-size:10px; font-weight:600; text-transform:uppercase; color:var(--text-muted, #888); margin-top:6px;">Candidate Knowledge (Awaiting Confirmation)</div>';
        candidates.forEach((item) => {
          html += `<div style="display:flex; justify-content:space-between; align-items:center; background:var(--bg-card-inner, rgba(255,255,255,0.03)); padding:6px 10px; border-radius:4px; font-size:12px;">
            <span><strong>${escapeHtml(item.key)}</strong> &rarr; ${escapeHtml(String(item.value))}</span>
            <button type="button" class="btn btn-sm btn-confirm-kn" data-id="${escapeHtml(item.id)}" style="font-size:11px; padding:2px 8px; cursor:pointer;">Confirm</button>
          </div>`;
        });
      }

      html += '</div>';
      userModelContainer.innerHTML = html;

      userModelContainer.querySelectorAll(".btn-confirm-kn").forEach((btn) => {
        btn.addEventListener("click", async (e) => {
          const id = e.target.getAttribute("data-id");
          try {
            const cRes = await fetch(`/api/agent/knowledge/${id}/confirm`, { method: "POST" });
            if (cRes.ok) {
              updateUserModelUI();
            }
          } catch (err) {
            console.error("Error confirming knowledge item:", err);
          }
        });
      });
    } catch (e) {
      console.warn("Could not load user model:", e);
    }
  }

  async function updatePermissionsUI() {
    const permContainer = document.getElementById("permission-container");
    const permCount = document.getElementById("permission-card-count");
    if (!permContainer) return;

    try {
      const res = await fetch("/api/agent/permissions");
      if (!res.ok) return;
      const perms = await res.json();
      if (permCount) {
        permCount.textContent = `${perms.length} item${perms.length === 1 ? "" : "s"}`;
      }

      if (!perms || perms.length === 0) {
        permContainer.innerHTML = '<div class="empty-state">No capability permissions registered.</div>';
        return;
      }

      let html = '<div class="permission-list" style="display:flex; flex-direction:column; gap:8px;">';
      perms.forEach((p) => {
        let badgeColor = "var(--text-muted, #888)";
        let badgeBg = "rgba(255,255,255,0.06)";
        if (p.status === "GRANTED") {
          badgeColor = "var(--accent-green, #4ade80)";
          badgeBg = "rgba(74,222,128,0.12)";
        } else if (p.status === "DENIED") {
          badgeColor = "var(--accent-red, #f87171)";
          badgeBg = "rgba(248,113,113,0.12)";
        }

        html += `<div style="display:flex; justify-content:space-between; align-items:center; background:var(--bg-card-inner, rgba(255,255,255,0.03)); padding:8px 10px; border-radius:4px; font-size:12px;">
          <div>
            <div style="font-weight:600;">${escapeHtml(p.capability)}</div>
            <div style="font-size:10px; color:var(--text-muted, #888);">${escapeHtml(p.description || "Capability execution")}</div>
          </div>
          <div style="display:flex; align-items:center; gap:6px;">
            <span style="font-size:10px; font-weight:600; color:${badgeColor}; background:${badgeBg}; padding:2px 6px; border-radius:3px;">${escapeHtml(p.status)}</span>
            ${p.status !== "GRANTED" ? `<button type="button" class="btn btn-sm btn-grant-perm" data-cap="${escapeHtml(p.capability)}" style="font-size:11px; padding:2px 8px; cursor:pointer;">Grant</button>` : ""}
            ${p.status === "GRANTED" ? `<button type="button" class="btn btn-sm btn-revoke-perm" data-cap="${escapeHtml(p.capability)}" style="font-size:11px; padding:2px 8px; cursor:pointer;">Revoke</button>` : ""}
          </div>
        </div>`;
      });
      html += '</div>';
      permContainer.innerHTML = html;

      permContainer.querySelectorAll(".btn-grant-perm").forEach((btn) => {
        btn.addEventListener("click", async (e) => {
          const cap = e.target.getAttribute("data-cap");
          try {
            const gRes = await fetch(`/api/agent/permissions/${cap}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({}) });
            if (gRes.ok) {
              updatePermissionsUI();
            }
          } catch (err) {
            console.error("Error granting permission:", err);
          }
        });
      });

      permContainer.querySelectorAll(".btn-revoke-perm").forEach((btn) => {
        btn.addEventListener("click", async (e) => {
          const cap = e.target.getAttribute("data-cap");
          try {
            const rRes = await fetch(`/api/agent/permissions/${cap}/revoke`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({}) });
            if (rRes.ok) {
              updatePermissionsUI();
            }
          } catch (err) {
            console.error("Error revoking permission:", err);
          }
        });
      });
    } catch (e) {
      console.warn("Could not load permissions:", e);
    }
  }

  // Load User Model & Permissions UI on start
  updateUserModelUI();
  updatePermissionsUI();
})();

