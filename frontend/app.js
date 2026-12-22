/**
 * FormPilot Frontend Application Logic (Phase 12B)
 * Manages WebSocket event streaming, live DOM synchronization, epistemic triad rendering,
 * and keyboard shortcuts (Space=Step, Ctrl+P=Pause, Ctrl+T=Takeover).
 */

(function () {
  // DOM Elements
  const scenarioSelector = document.getElementById("scenario-selector");
  const taskInstructionDisplay = document.getElementById("task-instruction-display");
  const targetUrlPill = document.getElementById("target-url-pill");
  const liveFormFrame = document.getElementById("live-form-frame");
  const actionOverlay = document.getElementById("action-overlay");
  const statusBadge = document.getElementById("execution-status-badge");
  const statusText = document.getElementById("status-text");
  const metricsDisplay = document.getElementById("metrics-display");

  // Controls
  const btnStart = document.getElementById("btn-start");
  const btnStep = document.getElementById("btn-step");
  const btnPause = document.getElementById("btn-pause");
  const btnTakeover = document.getElementById("btn-takeover");

  // Triad Cards
  const triadHypoText = document.getElementById("triad-hypothesis-text");
  const triadDeltaText = document.getElementById("triad-delta-text");
  const triadConfirmedText = document.getElementById("triad-confirmed-text");

  // Graph & Events
  const rulesList = document.getElementById("behavioral-rules-list");
  const rulesCount = document.getElementById("rules-count");
  const eventStreamContainer = document.getElementById("event-stream-container");
  const eventsCount = document.getElementById("events-count");

  // Modals
  const completionModal = document.getElementById("completion-modal");
  const btnModalClose = document.getElementById("btn-modal-close");
  const btnExportGraph = document.getElementById("btn-export-graph");
  const modalSummaryMetrics = document.getElementById("modal-summary-metrics");
  const modalSummaryRules = document.getElementById("modal-summary-rules");

  const blockedModal = document.getElementById("blocked-modal");
  const btnBlockedModalClose = document.getElementById("btn-blocked-modal-close");
  const btnModalTakeover = document.getElementById("btn-modal-takeover");
  const blockedModalMessage = document.getElementById("blocked-modal-message");

  // Developer Diagnostic Elements (Research Mode Only)
  const diagSession = document.getElementById("diag-session");
  const diagForm = document.getElementById("diag-form");
  const diagTask = document.getElementById("diag-task");
  const diagEvent = document.getElementById("diag-event");
  const diagUrl = document.getElementById("diag-url");

  // State Variables
  let currentSessionId = null;
  let websocket = null;
  let isPaused = false;
  let isHumanTakeover = false;
  let confirmedRules = [];
  let totalSteps = 0;
  let totalProbes = 0;
  let totalEvents = 0;
  let scenariosCache = {};
  let seenEventIds = new Set();

  function resetResearchState() {
    confirmedRules = [];
    seenEventIds.clear();
    totalSteps = 0;
    totalProbes = 0;
    totalEvents = 0;
    eventStreamContainer.innerHTML = "";
    renderBehavioralGraph();
    updateMetrics();
    triadHypoText.textContent = "Scanning visible DOM for goals...";
    triadDeltaText.textContent = "Awaiting probe execution...";
    triadConfirmedText.textContent = "No verified causal rule in this step.";
  }

  // Initialize Scenarios
  async function loadScenarios() {
    try {
      const res = await fetch("/api/scenarios");
      const list = await res.json();
      scenarioSelector.innerHTML = "";
      list.forEach((sc, idx) => {
        scenariosCache[sc.id] = sc;
        const opt = document.createElement("option");
        opt.value = sc.id;
        opt.textContent = `${sc.id}: ${sc.title} (${sc.subclass})`;
        if (idx === 0) opt.selected = true;
        scenarioSelector.appendChild(opt);
      });
      updateSelectedScenario();
    } catch (e) {
      console.warn("Could not fetch scenarios from backend, using defaults:", e);
    }
  }

  function updateSelectedScenario() {
    resetResearchState();
    const scId = scenarioSelector.value;
    const sc = scenariosCache[scId];
    if (sc) {
      taskInstructionDisplay.textContent = `Task: ${sc.task_instruction}`;
      targetUrlPill.textContent = sc.form_url;
      liveFormFrame.src = sc.form_url;
      if (diagForm) diagForm.textContent = sc.id;
      if (diagTask) diagTask.textContent = sc.task_instruction.slice(0, 30);
      if (diagUrl) diagUrl.textContent = sc.form_url;
    }
  }

  scenarioSelector.addEventListener("change", updateSelectedScenario);

  // Status Updates
  function setStatus(status) {
    statusText.textContent = status;
    statusBadge.className = `status-badge ${status.toLowerCase()}`;
  }

  function updateMetrics() {
    metricsDisplay.textContent = `Steps: ${totalSteps} | Probes: ${totalProbes} | Rules: ${confirmedRules.length}`;
  }

  // Activity Stream Logger
  function addEventRow(timeStr, tag, summaryText, tagClass) {
    totalEvents++;
    eventsCount.textContent = `${totalEvents} events`;

    const row = document.createElement("div");
    row.className = "event-row";

    const timeSpan = document.createElement("span");
    timeSpan.className = "event-time";
    timeSpan.textContent = timeStr;

    const tagSpan = document.createElement("span");
    tagSpan.className = `event-tag ${tagClass}`;
    tagSpan.textContent = tag;

    const sumSpan = document.createElement("span");
    sumSpan.className = "event-summary";
    sumSpan.textContent = summaryText;

    row.appendChild(timeSpan);
    row.appendChild(tagSpan);
    row.appendChild(sumSpan);

    eventStreamContainer.appendChild(row);
    eventStreamContainer.scrollTop = eventStreamContainer.scrollHeight;
  }

  // Behavioral Graph Rendering
  function renderBehavioralGraph() {
    rulesCount.textContent = `${confirmedRules.length} confirmed`;
    if (confirmedRules.length === 0) {
      rulesList.innerHTML = `<div class="empty-state">No causal relationships discovered yet. The graph updates empirically following browser state deltas.</div>`;
      return;
    }

    rulesList.innerHTML = "";
    confirmedRules.forEach((r) => {
      const item = document.createElement("div");
      item.className = "rule-item";

      const left = document.createElement("div");
      left.innerHTML = `<span style="font-weight: 600;">${r.source}</span> = "${r.condition_value}"`;

      const mid = document.createElement("span");
      mid.className = "rule-token";
      mid.textContent = `──[${r.effect}]──>`;

      const right = document.createElement("div");
      right.innerHTML = `<span style="font-weight: 600;">${r.target}</span>`;

      item.appendChild(left);
      item.appendChild(mid);
      item.appendChild(right);
      rulesList.appendChild(item);
    });
  }

  // Live Iframe Highlight & Value Synchronization
  function highlightIframeElement(targetId, isRevealedPulse = false) {
    try {
      const frameDoc = liveFormFrame.contentDocument || liveFormFrame.contentWindow.document;
      if (!frameDoc) return;

      const el = frameDoc.getElementById(targetId) || frameDoc.querySelector(`[name="${targetId}"]`);
      if (el) {
        el.scrollIntoView({ behavior: "smooth", block: "center" });
        if (isRevealedPulse) {
          el.style.outline = "2px solid var(--state-confirmed-border, #10b981)";
          el.style.backgroundColor = "rgba(16, 185, 129, 0.1)";
          setTimeout(() => {
            el.style.outline = "";
            el.style.backgroundColor = "";
          }, 800);
        } else {
          el.style.outline = "2px solid var(--state-probe-border, #3b82f6)";
          setTimeout(() => {
            el.style.outline = "";
          }, 600);
        }
      }
    } catch (e) {
      // Cross-origin or sandbox restriction safeguard
    }
  }

  function syncIframeFieldValue(targetId, value, op) {
    try {
      const frameDoc = liveFormFrame.contentDocument || liveFormFrame.contentWindow.document;
      if (!frameDoc) return;

      const el = frameDoc.getElementById(targetId) || frameDoc.querySelector(`[name="${targetId}"]`);
      if (el) {
        if (el.tagName.toLowerCase() === "select") {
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
      // Cross-origin safeguard
    }
  }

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

    // Update Developer Diagnostics
    if (diagSession) diagSession.textContent = evt.session_id || currentSessionId || "none";
    if (diagForm) diagForm.textContent = evt.form_fingerprint || "none";
    if (diagTask) diagTask.textContent = evt.task_fingerprint || "none";
    if (diagEvent) diagEvent.textContent = `${evt.event_id || ""} ${evt.type || ""}`;
    if (diagUrl) diagUrl.textContent = (liveFormFrame && liveFormFrame.src) ? liveFormFrame.src : "none";

    const type = evt.type;
    const timeStr = evt.timestamp || "--:--:--";
    const summary = evt.summary || "";
    const details = evt.details || {};

    if (evt.status) {
      setStatus(evt.status);
    }

    switch (type) {
      case "SESSION_STARTED":
        addEventRow(timeStr, "INIT", summary, "tag-init");
        break;

      case "FORM_INSPECTED":
        addEventRow(timeStr, "INSPECT", summary, "tag-inspect");
        if (details.missing_goals && details.missing_goals.length > 0) {
          triadHypoText.textContent = `Missing required goals: ${details.missing_goals.join(", ")}. Scanning for potential controls...`;
        }
        break;

      case "HYPOTHESIS_GENERATED":
        addEventRow(timeStr, "HYPO", summary, "tag-hypo");
        triadHypoText.textContent = `Suspects "${details.source}" = "${details.condition_value}" reveals "${details.target}". Confidence: ${Math.round((details.confidence || 0.8) * 100)}%`;
        break;

      case "PROBE_SELECTED":
        addEventRow(timeStr, "PROBE", summary, "tag-probe");
        totalProbes++;
        updateMetrics();
        highlightIframeElement(details.target, false);
        syncIframeFieldValue(details.target, details.value, details.op);
        break;

      case "PROBE_EXECUTED":
        addEventRow(timeStr, "RESTORE", summary, "tag-probe");
        break;

      case "STATE_CHANGED":
        addEventRow(timeStr, "DELTA", summary, "tag-delta");
        if (details.delta_fields && details.delta_fields.length > 0) {
          triadDeltaText.textContent = `+${details.delta_fields.length} visible field(s) appeared: ${details.delta_fields.join(", ")}`;
          details.delta_fields.forEach((fId) => highlightIframeElement(fId, true));
        } else {
          triadDeltaText.textContent = "0 state change observed (no new elements).";
        }
        break;

      case "EFFECT_INFERRED":
        addEventRow(timeStr, "INFER", summary, "tag-confirm");
        break;

      case "EFFECT_CONFIRMED":
        addEventRow(timeStr, "CONFIRM", summary, "tag-confirm");
        triadConfirmedText.textContent = `${details.source} = "${details.condition_value}" ──[${details.effect}]──> ${details.target}`;
        confirmedRules.push(details);
        renderBehavioralGraph();
        updateMetrics();
        break;

      case "GRAPH_UPDATED":
        addEventRow(timeStr, "GRAPH", summary, "tag-confirm");
        break;

      case "REPLAN_STARTED":
        addEventRow(timeStr, "REPLAN", summary, "tag-replan");
        break;

      case "FIELD_FILLED":
        totalSteps++;
        updateMetrics();
        addEventRow(timeStr, "FILL", summary, "tag-fill");
        highlightIframeElement(details.target, false);
        syncIframeFieldValue(details.target, details.value, details.op);
        break;

      case "SUBMISSION_SUCCEEDED":
        setStatus("COMPLETE");
        addEventRow(timeStr, "SUCCESS", summary, "tag-success");
        // Open completion modal
        modalSummaryMetrics.textContent = `Total Steps: ${totalSteps} | Probes Executed: ${totalProbes} | Confirmed Rules: ${confirmedRules.length}`;
        modalSummaryRules.innerHTML = confirmedRules.length > 0
          ? confirmedRules.map((r) => `• ${r.source} = "${r.condition_value}" ──[${r.effect}]──> ${r.target}`).join("<br>")
          : "• Direct completion without prerequisite gating";
        completionModal.style.display = "flex";
        btnStart.disabled = false;
        btnStep.disabled = true;
        btnPause.disabled = true;
        btnTakeover.disabled = true;
        break;

      case "VALIDATION_FAILED":
        setStatus("BLOCKED");
        addEventRow(timeStr, "BLOCKED", summary, "tag-blocked");
        blockedModalMessage.textContent = summary;
        blockedModal.style.display = "flex";
        break;

      case "EXECUTION_STOPPED":
        setStatus("IDLE");
        addEventRow(timeStr, "STOP", summary, "tag-blocked");
        btnStart.disabled = false;
        break;
    }
  }

  // Session Initiation
  async function startAutomation() {
    const scId = scenarioSelector.value;
    btnStart.disabled = true;
    btnStep.disabled = false;
    btnPause.disabled = false;
    btnTakeover.disabled = false;

    // Reset state
    confirmedRules = [];
    totalSteps = 0;
    totalProbes = 0;
    totalEvents = 0;
    eventStreamContainer.innerHTML = "";
    renderBehavioralGraph();
    updateMetrics();
    setStatus("OBSERVE");

    triadHypoText.textContent = "Scanning visible DOM for goals...";
    triadDeltaText.textContent = "Awaiting probe execution...";
    triadConfirmedText.textContent = "No verified causal rule in this step.";

    try {
      const res = await fetch("/api/sessions/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          scenario_id: scId,
          mode: "autonomous",
        }),
      });

      if (!res.ok) {
        throw new Error(`Failed to start session: ${res.statusText}`);
      }

      const data = await res.json();
      currentSessionId = data.session_id;

      // Connect WebSocket
      const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
      const wsUrl = `${protocol}//${window.location.host}/ws/${currentSessionId}`;
      websocket = new WebSocket(wsUrl);

      websocket.onopen = () => {
        console.log("WebSocket connected to session:", currentSessionId);
      };

      websocket.onmessage = (evt) => {
        try {
          const parsed = JSON.parse(evt.data);
          handleProductEvent(parsed);
        } catch (e) {
          console.error("Error parsing WS event:", e);
        }
      };

      websocket.onerror = (e) => {
        console.error("WebSocket error:", e);
      };

      websocket.onclose = () => {
        console.log("WebSocket connection closed");
      };
    } catch (e) {
      console.error("Error starting automation:", e);
      setStatus("ERROR");
      btnStart.disabled = false;
    }
  }

  // Controls Handlers
  async function sendAction(actionName) {
    if (websocket && websocket.readyState === WebSocket.OPEN) {
      websocket.send(JSON.stringify({ action: actionName }));
    } else if (currentSessionId) {
      await fetch(`/api/sessions/${currentSessionId}/${actionName.toLowerCase()}`, { method: "POST" });
    }
  }

  btnStart.addEventListener("click", startAutomation);

  btnStep.addEventListener("click", () => {
    sendAction("STEP");
  });

  btnPause.addEventListener("click", () => {
    if (isPaused) {
      sendAction("RESUME");
      btnPause.innerHTML = 'Pause <span class="kbd-hint">^P</span>';
      isPaused = false;
      setStatus("EXECUTE");
    } else {
      sendAction("PAUSE");
      btnPause.innerHTML = 'Resume <span class="kbd-hint">^P</span>';
      isPaused = true;
      setStatus("PAUSED");
    }
  });

  btnTakeover.addEventListener("click", () => {
    isHumanTakeover = !isHumanTakeover;
    if (isHumanTakeover) {
      sendAction("TAKEOVER");
      btnTakeover.style.backgroundColor = "var(--state-hypo-border)";
      btnTakeover.style.color = "#ffffff";
      setStatus("PAUSED");
      addEventRow(new Date().toLocaleTimeString(), "USER", "Human takeover enabled. Automation paused for manual editing.", "tag-replan");
    } else {
      sendAction("RESUME");
      btnTakeover.style.backgroundColor = "";
      btnTakeover.style.color = "";
      setStatus("EXECUTE");
      addEventRow(new Date().toLocaleTimeString(), "AGENT", "Resumed autonomous execution.", "tag-init");
    }
  });

  // Modal Handlers
  btnModalClose.addEventListener("click", () => {
    completionModal.style.display = "none";
  });

  btnExportGraph.addEventListener("click", () => {
    const exportData = {
      session_id: currentSessionId,
      scenario: scenarioSelector.value,
      timestamp: new Date().toISOString(),
      confirmed_rules: confirmedRules,
    };
    const blob = new Blob([JSON.stringify(exportData, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `formpilot_behavioral_graph_${currentSessionId}.json`;
    a.click();
    URL.revokeObjectURL(url);
  });

  btnBlockedModalClose.addEventListener("click", () => {
    blockedModal.style.display = "none";
  });

  btnModalTakeover.addEventListener("click", () => {
    blockedModal.style.display = "none";
    btnTakeover.click();
  });

  // Keyboard Shortcuts
  window.addEventListener("keydown", (e) => {
    // Ignore when user is actively typing in an input
    if (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA" || e.target.tagName === "SELECT") {
      return;
    }

    if (e.code === "Space") {
      e.preventDefault();
      if (!btnStep.disabled) btnStep.click();
    } else if (e.key === "p" && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      if (!btnPause.disabled) btnPause.click();
    } else if (e.key === "t" && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      if (!btnTakeover.disabled) btnTakeover.click();
    } else if (e.key === "Escape") {
      completionModal.style.display = "none";
      blockedModal.style.display = "none";
    }
  });

  // Start initialization
  loadScenarios();
})();
