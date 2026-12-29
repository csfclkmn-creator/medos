"use strict";

(() => {
  const byId = (id) => document.getElementById(id);
  const endpoints = Object.freeze({
    status: "api/status",
    recommendedTarget: "api/recommended-target",
    preflight: "api/preflight",
    verify: "api/verify",
    install: "api/install",
    control: "api/control",
    repair: "api/repair",
    diagnostics: "api/diagnostics",
  });
  const phaseLabels = Object.freeze({
    preparing: "Preparing MedOS",
    "installing-application": "Installing the MedOS application",
    "installing-library": "Installing the medical library",
    verifying: "Verifying the installation",
    starting: "Starting MedOS",
    "verifying-ssd": "Verifying this MedOS SSD",
    repairing: "Repairing MedOS",
    diagnosing: "Checking MedOS",
    diagnostics: "Saving diagnostics",
    "detecting-platform": "Detecting this computer",
    "validating-release": "Validating the portable release",
    "preparing-runtime": "Preparing the portable runtime",
    "creating-shortcut": "Creating the MedOS shortcut",
    "starting-medos": "Starting MedOS",
    "checking-health": "Checking that MedOS is ready",
    complete: "MedOS is ready",
  });
  const state = {
    active: false,
    defaultTarget: "",
    lastSequence: 0,
    lastUpdateAt: null,
    pollTimer: null,
    result: null,
    lastAnnouncedPhase: "",
    lastAnnouncedControl: "",
  };

  const elements = {
    form: byId("setup-form"),
    modePanel: byId("mode-panel"),
    destinationPanel: byId("destination-panel"),
    destination: byId("destination"),
    recommended: byId("use-recommended"),
    installButton: byId("start-install"),
    actionHelp: byId("action-help"),
    progressPanel: byId("progress-panel"),
    resultPanel: byId("result-panel"),
    progress: byId("progress"),
    percent: byId("progress-percent"),
    phase: byId("phase"),
    bytes: byId("bytes"),
    speed: byId("speed"),
    eta: byId("eta"),
    statusMessage: byId("status-message"),
    heartbeat: byId("heartbeat"),
    heartbeatText: byId("heartbeat-text"),
    pause: byId("pause"),
    resume: byId("resume"),
    cancel: byId("cancel"),
    repair: byId("repair"),
    diagnostics: byId("diagnostics"),
    open: byId("open-medos"),
    status: byId("status-announcer"),
    error: byId("error-announcer"),
    platform: byId("detected-platform"),
    release: byId("detected-release"),
    resultTitle: byId("result-title"),
    resultSummary: byId("result-summary"),
    resultTarget: byId("result-target"),
    resultData: byId("result-data"),
    resultHealth: byId("result-health"),
    diagnosticLocation: byId("diagnostic-location"),
    failureDetails: byId("failure-details"),
    failureSummary: byId("failure-summary"),
    failureActions: byId("failure-actions"),
  };

  function selected(name) {
    const input = document.querySelector(`input[name="${name}"]:checked`);
    return input ? input.value : "";
  }

  function payload() {
    return {
      device: selected("device"),
      mode: selected("mode"),
      target: elements.destination.value.trim(),
    };
  }

  async function request(name, options = {}) {
    if (!Object.hasOwn(endpoints, name)) throw new Error("Unknown setup service action.");
    const response = await fetch(endpoints[name], {
      cache: "no-store",
      credentials: "same-origin",
      headers: options.body ? { "Content-Type": "application/json" } : {},
      method: options.method || "GET",
      body: options.body ? JSON.stringify(options.body) : undefined,
    });
    let value;
    try {
      value = await response.json();
    } catch (_error) {
      throw new Error(`Setup service returned ${response.status}.`);
    }
    if (!response.ok) {
      throw new Error(typeof value.error === "string" ? value.error : `Setup service returned ${response.status}.`);
    }
    return value;
  }

  function announce(message, isError = false) {
    const target = isError ? elements.error : elements.status;
    target.textContent = "";
    window.setTimeout(() => { target.textContent = message; }, 20);
  }

  function setText(element, value, fallback = "—") {
    element.textContent = value === null || value === undefined || value === "" ? fallback : String(value);
  }

  function formatBytes(value) {
    const bytes = Number(value);
    if (!Number.isFinite(bytes) || bytes < 0) return "0 B";
    const units = ["B", "KB", "MB", "GB", "TB"];
    let amount = bytes;
    let unit = 0;
    while (amount >= 1024 && unit < units.length - 1) {
      amount /= 1024;
      unit += 1;
    }
    const digits = unit === 0 || amount >= 10 ? 0 : 1;
    return `${amount.toFixed(digits)} ${units[unit]}`;
  }

  function formatEta(value) {
    const seconds = Number(value);
    if (!Number.isFinite(seconds) || seconds < 0) return "Calculating…";
    if (seconds < 60) return `${Math.ceil(seconds)} sec`;
    if (seconds < 3600) return `${Math.ceil(seconds / 60)} min`;
    return `${Math.floor(seconds / 3600)} hr ${Math.ceil((seconds % 3600) / 60)} min`;
  }

  function latestProgress(events) {
    const values = Array.isArray(events) ? events : [];
    for (let index = values.length - 1; index >= 0; index -= 1) {
      if (values[index] && values[index].phase) return values[index];
    }
    return null;
  }

  function phaseLabel(phase) {
    return Object.hasOwn(phaseLabels, phase) ? phaseLabels[phase] : "Working on MedOS";
  }

  function renderProgress(event, terminalSuccess = false) {
    if (!event) return;
    const completed = Math.max(0, Number(event.completed_bytes) || 0);
    const total = Math.max(0, Number(event.total_bytes) || 0);
    const phase = String(event.phase || "");
    const rawPercent = total > 0
      ? Math.min(100, Math.round((completed / total) * 100))
      : (phase === "complete" ? 100 : 0);
    const percent = terminalSuccess ? rawPercent : Math.min(99, rawPercent);
    const sequence = Number(event.sequence);
    if (Number.isFinite(sequence) && sequence > state.lastSequence) {
      state.lastSequence = sequence;
      state.lastUpdateAt = Date.now();
    }
    elements.progress.value = percent;
    elements.progress.textContent = `${percent}%`;
    setText(elements.percent, `${percent}%`);
    setText(elements.phase, phaseLabel(phase));
    setText(elements.bytes, `${formatBytes(completed)} of ${formatBytes(total)}`);
    setText(
      elements.speed,
      Number(event.bytes_per_second) > 0 ? `${formatBytes(event.bytes_per_second)}/s` : "Calculating…",
    );
    setText(elements.eta, formatEta(event.eta_seconds));
    setText(elements.statusMessage, event.message, phaseLabel(phase));
    if (phase && phase !== state.lastAnnouncedPhase) {
      state.lastAnnouncedPhase = phase;
      announce(phaseLabel(phase));
    }
  }

  function updateHeartbeat(operation, connected = true) {
    if (!connected) {
      setText(elements.heartbeatText, "Connection interrupted — setup keeps running. Reconnecting…");
      return;
    }
    if (!operation || operation.status !== "running") {
      setText(elements.heartbeatText, "Connected to the local setup service.");
      return;
    }
    if (operation.control === "paused") {
      setText(elements.heartbeatText, "Paused safely. Select Resume when you are ready.");
      return;
    }
    if (operation.control === "waiting-for-drive") {
      setText(elements.heartbeatText, "MedOS setup drive disconnected. Reconnect the same drive, then select Resume.");
      return;
    }
    if (operation.control.endsWith("-requested")) {
      setText(elements.heartbeatText, "Waiting for a safe checkpoint…");
      return;
    }
    const elapsed = state.lastUpdateAt === null ? 0 : Math.max(0, Date.now() - state.lastUpdateAt);
    const age = elapsed < 5000 ? "just now" : `${Math.floor(elapsed / 1000)} seconds ago`;
    setText(elements.heartbeatText, `Still working — connected. Progress updated ${age}.`);
  }

  function announceControlTransition(operation) {
    if (!operation || operation.status !== "running") return;
    const control = String(operation.control || "running");
    if (control === state.lastAnnouncedControl) return;
    const previous = state.lastAnnouncedControl;
    state.lastAnnouncedControl = control;
    if (!previous && control === "running") return;
    const messages = {
      "pause-requested": "Pause requested. Waiting for a safe checkpoint.",
      paused: "Setup paused safely. Select Resume when you are ready.",
      "waiting-for-drive": "MedOS setup drive disconnected. Reconnect the same drive, then select Resume.",
      "resume-requested": "Resume requested. Waiting for setup to continue.",
      running: "Setup resumed.",
      "cancel-requested": "Cancel requested. Waiting for a safe checkpoint.",
    };
    if (Object.hasOwn(messages, control)) announce(messages[control]);
  }

  function safeOpenUrl(value) {
    if (typeof value !== "string" || !value) return null;
    try {
      const url = new URL(value, window.location.href);
      const loopback = url.hostname === "127.0.0.1" || url.hostname === "localhost" || url.hostname === "[::1]";
      return loopback && (url.protocol === "http:" || url.protocol === "https:") ? url.href : null;
    } catch (_error) {
      return null;
    }
  }

  function updateStartAvailability() {
    const device = selected("device");
    const portable = device === "desktop" && selected("mode") === "portable";
    const needsDestination = (device === "desktop" && !portable) || device === "repair";
    elements.installButton.disabled = state.active || (needsDestination && !elements.destination.value.trim());
  }

  function renderResult(operation) {
    const result = operation && operation.result && typeof operation.result === "object" ? operation.result : {};
    const kind = operation && operation.kind;
    state.result = result;
    state.active = false;
    elements.progress.value = 100;
    elements.progress.textContent = "100%";
    setText(elements.percent, "100%");
    elements.resultPanel.hidden = false;
    elements.failureDetails.hidden = true;
    setText(elements.resultTitle, "MedOS is ready");
    setText(
      elements.resultSummary,
      result.summary,
      kind === "verify" ? "This MedOS SSD passed verification." : "Setup and verification completed.",
    );
    setText(elements.resultTarget, result.target || elements.destination.value, kind === "verify" ? "This SSD" : "Selected location");
    setText(elements.resultData, result.data_root || "Preserved");
    setText(elements.resultHealth, result.health || result.phase || "Verified");
    elements.open.disabled = !safeOpenUrl(result.open_url);
    if (result.path) setText(elements.diagnosticLocation, `Diagnostics saved at ${result.path}`);
    const reducedMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    elements.resultPanel.scrollIntoView({ behavior: reducedMotion ? "auto" : "smooth", block: "start" });
    announce(kind === "verify" ? "SSD verification completed." : "MedOS setup completed and verified.");
    updateStartAvailability();
  }

  function renderFailure(operation) {
    const failure = operation && operation.failure && typeof operation.failure === "object"
      ? operation.failure
      : {
          summary: operation && operation.error,
          actions: ["Correct the reported issue, then choose Resume setup", "Save diagnostics"],
        };
    state.active = false;
    elements.resultPanel.hidden = false;
    elements.failureDetails.hidden = false;
    setText(elements.resultTitle, "Setup needs attention");
    setText(elements.resultSummary, "Verified copied work is preserved and can be resumed.");
    setText(elements.failureSummary, failure.summary || "Setup stopped before MedOS became healthy.");
    const actions = Array.isArray(failure.actions)
      ? failure.actions.filter((item) => typeof item === "string")
      : [];
    setText(
      elements.failureActions,
      actions.join(" · "),
      "Correct the reported issue, then save diagnostics or resume setup.",
    );
    setText(elements.resultHealth, failure.code || "Needs attention");
    elements.open.disabled = true;
    const reducedMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    elements.resultPanel.scrollIntoView({ behavior: reducedMotion ? "auto" : "smooth", block: "start" });
    updateStartAvailability();
  }

  function renderSnapshot(snapshot) {
    const operation = snapshot && snapshot.operation;
    renderProgress(
      latestProgress(snapshot && snapshot.events),
      Boolean(operation && operation.status === "succeeded"),
    );
    if (!operation) {
      state.active = false;
      updateHeartbeat(null);
      updateStartAvailability();
      return;
    }
    elements.progressPanel.hidden = false;
    const active = operation.status === "running";
    state.active = active;
    elements.pause.disabled = !active || ["paused", "waiting-for-drive", "pause-requested", "cancel-requested", "cancelled"].includes(operation.control);
    elements.resume.disabled = !active || !["paused", "waiting-for-drive"].includes(operation.control);
    elements.cancel.disabled = !active || ["cancel-requested", "cancelled"].includes(operation.control);
    announceControlTransition(operation);
    updateHeartbeat(operation);
    updateStartAvailability();
    if (operation.status === "succeeded") {
      stopPolling();
      renderResult(operation);
    } else if (operation.status === "failed") {
      stopPolling();
      announce(operation.error || "Setup stopped. Your existing data was not removed.", true);
      setText(elements.phase, "Setup needs attention");
      setText(elements.statusMessage, "Correct the reported issue, then start again. Verified copied work can be resumed.");
      renderFailure(operation);
    } else if (operation.status === "cancelled") {
      stopPolling();
      announce("Setup was cancelled safely. You can restart and resume later.");
      setText(elements.phase, "Cancelled safely");
      setText(elements.statusMessage, "No completed file was left partially published.");
    } else {
      startPolling();
    }
  }

  async function connect() {
    try {
      const snapshot = await request("status");
      renderSnapshot(snapshot);
      return snapshot;
    } catch (error) {
      updateHeartbeat(null, false);
      announce(error.message || "Cannot connect to the local setup service.", true);
      throw error;
    }
  }

  async function preflight() {
    const result = await request("preflight", { method: "POST", body: payload() });
    if (result.platform) setText(elements.platform, result.platform);
    if (result.release_id) setText(elements.release, result.release_id);
    if (result.default_target) state.defaultTarget = String(result.default_target);
    if (result.device === "android") {
      renderResult({
        kind: "android",
        result: {
          summary: result.summary || "The Android app and phone-data kit are ready to copy.",
          target: result.kit_root || result.target,
          data_root: result.guide || "Android copy-to-phone kit",
          health: result.ready === false ? "Needs attention" : "Android kit ready",
        },
      });
    }
    updateStartAvailability();
    return result;
  }

  async function loadRecommendedTarget() {
    elements.recommended.disabled = true;
    setText(
      elements.actionHelp,
      "Finding the recommended folder — no payload files are being scanned.",
    );
    try {
      const result = await request("recommendedTarget");
      if (result.default_target) state.defaultTarget = String(result.default_target);
      if (result.platform) setText(elements.platform, result.platform);
      if (!state.defaultTarget) throw new Error("The recommended folder is not available.");
      elements.destination.value = state.defaultTarget;
      elements.destination.focus();
      updateStartAvailability();
      setText(elements.actionHelp, "Recommended local folder selected. Start setup when you are ready.");
      announce("Recommended local folder selected.");
    } finally {
      elements.recommended.disabled = false;
    }
  }

  async function begin(name, body = payload()) {
    elements.resultPanel.hidden = true;
    elements.failureDetails.hidden = true;
    elements.progressPanel.hidden = false;
    state.active = true;
    state.lastSequence = 0;
    state.lastUpdateAt = Date.now();
    state.lastAnnouncedControl = "running";
    updateStartAvailability();
    setText(elements.phase, name === "verify" ? phaseLabels["verifying-ssd"] : phaseLabels.preparing);
    setText(elements.statusMessage, name === "verify" ? "Starting the optional full SSD verification…" : "Starting MedOS setup…");
    updateHeartbeat({ status: "running", control: "running" });
    try {
      const result = await request(name, { method: "POST", body });
      announce(`${name === "verify" ? "SSD verification" : "MedOS setup"} started. You can close and reopen this page without stopping it.`);
      startPolling();
      await connect();
      return result;
    } catch (error) {
      state.active = false;
      updateStartAvailability();
      throw error;
    }
  }

  async function install() {
    return begin("install");
  }

  async function submitSelectedDevice() {
    const device = selected("device");
    if (device === "verify") return begin("verify", { device: "verify" });
    if (device === "android") return preflight();
    if (device === "repair") return begin("repair");
    return install();
  }

  async function control(action) {
    const snapshot = await request("control", { method: "POST", body: { action } });
    renderSnapshot(snapshot);
    return snapshot;
  }

  async function repair() {
    return begin("repair");
  }

  async function downloadDiagnostics() {
    return begin("diagnostics");
  }

  async function poll() {
    try {
      const snapshot = await request("status");
      renderSnapshot(snapshot);
    } catch (_error) {
      updateHeartbeat({ status: "running", control: "running" }, false);
    }
  }

  function startPolling() {
    if (state.pollTimer === null) state.pollTimer = window.setInterval(poll, 750);
  }

  function stopPolling() {
    if (state.pollTimer !== null) {
      window.clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
  }

  function configureDevice() {
    const device = selected("device");
    const desktop = device === "desktop";
    const needsDestination = desktop || device === "repair";
    elements.modePanel.hidden = !desktop;
    elements.destinationPanel.hidden = !needsDestination;
    elements.destination.required = needsDestination;
    elements.resultPanel.hidden = true;
    const labels = {
      desktop: "Start MedOS setup",
      android: "Check Android kit",
      repair: "Start repair",
      verify: "Verify this SSD",
    };
    const help = {
      desktop: "One press continues through preparation, installation, verification, startup, and launch. The SSD can be removed when setup is complete.",
      android: "Check the signed Android app and phone-data kit before copying them to the phone.",
      repair: "Repair safely restores managed application files while preserving your work.",
      verify: "This optional full SSD check runs separately and is not required before installation.",
    };
    setText(elements.installButton, labels[device], "Start MedOS setup");
    setText(elements.actionHelp, help[device], help.desktop);
    if (desktop) configureMode();
    updateStartAvailability();
  }

  function configureMode() {
    if (selected("device") !== "desktop") return;
    const portable = selected("mode") === "portable";
    elements.destinationPanel.hidden = portable;
    elements.destination.required = !portable;
    if (portable) {
      setText(
        elements.actionHelp,
        "MedOS will run from this verified folder. No medical data will be copied; only small user state and one shortcut are created.",
      );
    } else {
      setText(
        elements.actionHelp,
        "One press continues through preparation, installation, verification, startup, and launch.",
      );
    }
    updateStartAvailability();
  }

  elements.recommended.addEventListener("click", () => {
    loadRecommendedTarget().catch((error) => {
      setText(elements.actionHelp, "The recommended folder could not be selected. Enter a full folder path instead.");
      announce(error.message || "The recommended folder could not be selected.", true);
    });
  });
  elements.destination.addEventListener("input", updateStartAvailability);
  for (const input of document.querySelectorAll('input[name="device"]')) {
    input.addEventListener("change", configureDevice);
  }
  for (const input of document.querySelectorAll('input[name="mode"]')) {
    input.addEventListener("change", configureMode);
  }
  elements.form.addEventListener("submit", (event) => {
    event.preventDefault();
    const device = selected("device");
    const portable = device === "desktop" && selected("mode") === "portable";
    if (((device === "desktop" && !portable) || device === "repair") && !elements.destination.value.trim()) {
      elements.destination.focus();
      announce("Choose an install location first.", true);
      return;
    }
    submitSelectedDevice().catch((error) => {
      announce(error.message || "The requested operation could not start.", true);
    });
  });
  function reportControlError(error) {
    announce(error.message || "The setup control was not acknowledged at a safe checkpoint.", true);
  }
  elements.pause.addEventListener("click", () => { control("pause").catch(reportControlError); });
  elements.resume.addEventListener("click", () => { control("resume").catch(reportControlError); });
  elements.cancel.addEventListener("click", () => { control("cancel").catch(reportControlError); });
  elements.repair.addEventListener("click", () => { repair().catch(() => {}); });
  elements.diagnostics.addEventListener("click", () => { downloadDiagnostics().catch(() => {}); });
  elements.open.addEventListener("click", () => {
    const target = safeOpenUrl(state.result && state.result.open_url);
    if (target) window.open(target, "_blank", "noopener,noreferrer");
  });

  window.MedOSSetup = Object.freeze({
    connect,
    preflight,
    install,
    submitSelectedDevice,
    control,
    repair,
    downloadDiagnostics,
  });

  configureDevice();
  connect().catch(() => {});
})();
