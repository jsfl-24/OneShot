(() => {
  "use strict";

  const $ = (selector) => document.querySelector(selector);
  const $$ = (selector) => [...document.querySelectorAll(selector)];
  const ACTIVITY_KEY = "oneshot.activity";
  const ACTION_TIP_ATTRIBUTE = "data-tip";
  const STAGES = ["script", "scenes", "constraints", "shots", "storyboard"];

  const state = {
    activeTab: "script",
    activityDrawerOpen: false,
    projects: [],
    selectedProjectId: null,
    screenplays: [],
    selectedScreenplayId: null,
    scenes: [],
    health: null,
    shotsByScene: {},
    shotWarningsByScene: {},
    projectConstraints: null,
    projectConstraintsLoaded: false,
    sceneConstraintsLoaded: {},
    sceneEffectiveConstraints: {},
    screenplaysLoadedFor: null,
    screenplaysLoadingFor: null,
    scenesLoadedFor: null,
    shotsLoadedFor: null,
    scenesLoading: false,
    shotsLoading: false,
    pipelineInProgress: false,
    shotGenerationInProgress: false,
    preparingGeneration: false,
    selectionVersion: 0,
    activeShotSceneId: null,
    shotEditingId: null,
    shotActionInProgress: null,
    pendingConstraintsSceneId: null,
    openConstraintsSceneId: null,
    sceneConstraintsLoading: {},
    projectConstraintsLoading: false,
    projectConstraintSaveInProgress: false,
    settingsDirty: false,
    sceneConstraintSaveInProgress: null,
    activityEntries: [],
    lastErrorMessage: null,
  };

  const els = {
    appContext: $("#app-context"),
    stageRail: $("#stage-rail"),
    healthChip: $("#health-chip"),
    healthText: $("#health-text"),
    settingsToggle: $("#settings-toggle"),
    settingsPanel: $("#settings-panel"),
    llmProvider: $("#llm-provider"),
    embedProvider: $("#embedding-provider"),
    pingBtn: $("#ping-btn"),
    error: $("#error-banner"),
    projectForm: $("#project-form"),
    projectName: $("#project-name"),
    projectDesc: $("#project-desc"),
    projectList: $("#project-list"),
    projectEmpty: $("#project-empty"),
    projectCount: $("#project-count"),
    uploadForm: $("#upload-form"),
    uploadBtn: $("#upload-btn"),
    screenplayFile: $("#screenplay-file"),
    filePicker: $(".file-picker"),
    screenplayNote: $("#screenplay-note"),
    screenplayList: $("#screenplay-list"),
    screenplayEmpty: $("#screenplay-empty"),
    screenplayCount: $("#screenplay-count"),
    pipelineNote: $("#pipeline-note"),
    screenplayMeta: $("#screenplay-meta"),
    screenplayMetaEmpty: $("#screenplay-meta-empty"),
    btnDetect: $("#btn-detect"),
    btnFullPipeline: $("#btn-full-pipeline"),
    sceneNote: $("#scene-note"),
    sceneList: $("#scene-list"),
    sceneEmpty: $("#scene-empty"),
    btnGenerateAll: $("#btn-generate-all"),
    batchReplace: $("#batch-replace"),
    shotConstraintsSummary: $("#shot-constraints-summary"),
    shotWarnings: $("#shot-warnings"),
    shotSceneList: $("#shot-scene-list"),
    shotEmpty: $("#shot-empty"),
    projectConstraints: $("#project-constraints"),
    projectConstraintsForm: $("#project-constraints-form"),
    saveProjectConstraints: $("#save-project-constraints"),
    btnContinueToShots: $("#btn-continue-to-shots"),
    sceneConstraintsList: $("#scene-constraints-list"),
    sceneConstraintsEmpty: $("#scene-constraints-empty"),
    activityConsole: $("#activity-console"),
    activityToggle: $("#activity-toggle"),
    activityClose: $("#activity-close"),
    activityScrim: $("#drawer-scrim"),
    activityCount: $("#activity-count"),
    activityLog: $("#activity-log"),
    activityEmpty: $("#activity-empty"),
    taskCard: $("#task-card"),
    taskLabel: $("#task-label"),
    taskBar: $("#task-bar"),
    taskPercent: $("#task-percent"),
    taskDetail: $("#task-detail"),
    taskElapsed: $("#task-elapsed"),
  };

  const taskRuntime = {
    nextId: 0,
    active: new Map(),
    displayedId: null,
  };

  const CONSTRAINT_FIELDS = [
    "location_constraints",
    "camera_movement_allowed",
    "high_angle_possible",
    "low_angle_possible",
    "available_lenses",
    "equipment_constraints",
    "director_preferences",
    "additional_notes",
  ];
  const CAMERA_MOVEMENTS = ["Static", "Pan", "Tilt", "Dolly", "Track", "Crane", "Handheld"];
  const SHOT_TYPES = [
    "Extreme Wide",
    "Wide",
    "Medium Wide",
    "Medium",
    "Medium Close-Up",
    "Close-Up",
    "Extreme Close-Up",
  ];
  const CAMERA_ANGLES = ["Eye Level", "High Angle", "Low Angle", "Bird's Eye", "Dutch Angle", "Worm's Eye"];
  const BOOLEAN_CONSTRAINT_FIELDS = new Set(["high_angle_possible", "low_angle_possible"]);
  function asArray(value) {
    return Array.isArray(value) ? value : [];
  }

  function sameId(left, right) {
    return left != null && right != null && String(left) === String(right);
  }

  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (character) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    })[character]);
  }

  function formatDate(value) {
    if (!value) return "";
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? "" : date.toLocaleDateString();
  }

  function jsonRequest(method, body) {
    return {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    };
  }

  async function api(path, options = {}) {
    clearError();
    const response = await fetch(path, options);
    const data = await response.json().catch(() => null);
    if (!response.ok) {
      const detail =
        data && data.detail
          ? typeof data.detail === "string"
            ? data.detail
            : JSON.stringify(data.detail)
          : `Request failed with ${response.status}`;
      throw new Error(detail);
    }
    return data;
  }

  function clearError() {
    if (!els.error) return;
    els.error.hidden = true;
    els.error.textContent = "";
  }

  function logEvent(kind, message, options = {}) {
    const normalizedKind = ["ok", "error", "info"].includes(kind) ? kind : "info";
    const text = String(message ?? "").trim();
    if (!text) return;
    const dedupeKey = options.dedupeKey || text;
    if (normalizedKind === "error" && state.lastErrorMessage === dedupeKey) return;
    if (normalizedKind === "error") {
      state.lastErrorMessage = dedupeKey;
    } else {
      state.lastErrorMessage = null;
    }
    const entry = {
      kind: normalizedKind,
      message: text,
      timestamp: new Date().toISOString(),
    };
    state.activityEntries.unshift(entry);
    state.activityEntries = state.activityEntries.slice(0, 100);
    try {
      sessionStorage.setItem(ACTIVITY_KEY, JSON.stringify(state.activityEntries));
    } catch (error) {
      state.lastErrorMessage = null;
    }
    renderActivity();
  }

  function formatTimestamp(value) {
    const date = value ? new Date(value) : new Date();
    return Number.isNaN(date.getTime()) ? "--:--:--" : date.toTimeString().slice(0, 8);
  }

  function renderActivity() {
    if (!els.activityLog) return;
    els.activityLog.textContent = "";
    for (const entry of state.activityEntries) {
      const item = document.createElement("li");
      item.className = `activity-entry is-${entry.kind}`;
      const time = document.createElement("time");
      time.className = "activity-time";
      time.dateTime = entry.timestamp;
      time.textContent = formatTimestamp(entry.timestamp);
      const message = document.createElement("span");
      message.className = "activity-message";
      message.textContent = entry.message;
      item.append(time, message);
      els.activityLog.appendChild(item);
    }
    if (els.activityEmpty) els.activityEmpty.hidden = state.activityEntries.length > 0;
    renderActivityCount();
  }

  function renderActivityCount() {
    if (!els.activityCount) return;
    const count = state.activityEntries.length;
    els.activityCount.textContent = String(count);
    els.activityCount.hidden = count === 0;
  }

  function hydrateActivity() {
    try {
      const stored = JSON.parse(sessionStorage.getItem(ACTIVITY_KEY) || "[]");
      if (Array.isArray(stored)) {
        state.activityEntries = stored
          .filter((entry) => entry && typeof entry.message === "string")
          .slice(0, 100)
          .map((entry) => ({
            kind: ["ok", "error", "info"].includes(entry.kind) ? entry.kind : "info",
            message: entry.message,
            timestamp: entry.timestamp || new Date().toISOString(),
          }));
      }
    } catch (error) {
      state.activityEntries = [];
    }
    renderActivity();
    logEvent("info", "[session start]");
  }

  function showError(message) {
    const text = String(message ?? "").trim();
    if (!text || !els.error) return;
    els.error.textContent = text;
    els.error.hidden = false;
    logEvent("error", text);
  }

  function formatElapsed(seconds) {
    const total = Math.max(0, Math.floor(Number(seconds) || 0));
    const minutes = Math.floor(total / 60);
    const remainder = total % 60;
    return `${String(minutes).padStart(2, "0")}:${String(remainder).padStart(2, "0")}`;
  }

  function formatDuration(seconds) {
    return `${Math.max(0, Number(seconds) || 0).toFixed(1)}s`;
  }

  function paintTask(task) {
    if (!task || !els.taskCard) return;
    els.taskCard.hidden = false;
    els.taskCard.setAttribute("aria-busy", "true");
    els.taskLabel.textContent = task.label;
    els.taskPercent.textContent = task.indeterminate ? "…" : `${Math.round(task.percent)}%`;
    els.taskBar.classList.toggle("is-indeterminate", task.indeterminate);
    els.taskBar.style.width = task.indeterminate ? "34%" : `${task.percent}%`;
    els.taskDetail.textContent = task.detail || "Working…";
    els.taskElapsed.textContent = formatElapsed(task.elapsedSeconds);
  }

  function startTask(label) {
    const id = ++taskRuntime.nextId;
    const task = {
      id,
      label: String(label || "Working"),
      startedAt: Date.now(),
      elapsedSeconds: 0,
      percent: 0,
      detail: "Working…",
      indeterminate: false,
      timer: null,
    };
    taskRuntime.active.set(id, task);
    taskRuntime.displayedId = id;
    paintTask(task);
    task.timer = setInterval(() => {
      task.elapsedSeconds = (Date.now() - task.startedAt) / 1000;
      if (taskRuntime.displayedId === id) {
        els.taskElapsed.textContent = formatElapsed(task.elapsedSeconds);
      }
    }, 1000);
    return id;
  }

  function updateTask(percent, detail, taskId = taskRuntime.displayedId) {
    const task = taskRuntime.active.get(taskId);
    if (!task) return;
    const numeric = Number(percent);
    if (percent == null || !Number.isFinite(numeric)) {
      task.indeterminate = true;
      task.percent = 0;
    } else {
      task.indeterminate = false;
      task.percent = Math.min(100, Math.max(0, numeric));
    }
    if (detail !== undefined && detail !== null) task.detail = String(detail);
    task.elapsedSeconds = (Date.now() - task.startedAt) / 1000;
    if (taskRuntime.displayedId === taskId) paintTask(task);
  }

  function hideTaskCard() {
    if (!els.taskCard) return;
    els.taskCard.hidden = true;
    els.taskCard.setAttribute("aria-busy", "false");
    els.taskBar.classList.remove("is-indeterminate");
  }

  function withDuration(message, seconds) {
    const text = String(message || "Complete").trim();
    if (/\(\d+(?:\.\d+)?s\)$/i.test(text)) return text;
    return `${text} (${formatDuration(seconds)})`;
  }

  function endTask(ok, message, elapsedOverride, taskId = taskRuntime.displayedId) {
    const task = taskRuntime.active.get(taskId);
    if (!task) return false;
    if (task.timer) clearInterval(task.timer);
    const elapsed = elapsedOverride == null ? (Date.now() - task.startedAt) / 1000 : Number(elapsedOverride);
    const rawMessage = String(message || (ok ? "Complete" : "Failed")).trim();
    const finalMessage = withDuration(rawMessage, elapsed);
    taskRuntime.active.delete(taskId);
    logEvent(ok ? "ok" : "error", finalMessage, ok ? {} : { dedupeKey: rawMessage });
    if (taskRuntime.displayedId === taskId) {
      const next = [...taskRuntime.active.keys()].pop();
      if (next == null) {
        taskRuntime.displayedId = null;
        hideTaskCard();
      } else {
        taskRuntime.displayedId = next;
        paintTask(taskRuntime.active.get(next));
      }
    }
    return true;
  }

  function failTask(error, taskId) {
    const message = error instanceof Error ? error.message : String(error || "Request failed");
    endTask(false, message, undefined, taskId);
    showError(message);
    return message;
  }

  function setActionState(btn, enabled, reason = "") {
    if (!btn) return;
    btn.disabled = !enabled;
    const text = String(reason || "");
    btn.dataset.tip = enabled ? "" : text;
    btn.setAttribute(ACTION_TIP_ATTRIBUTE, enabled ? "" : text);
    btn.title = enabled ? "" : text;
    if (enabled) {
      btn.removeAttribute("aria-label");
    } else if (text) {
      btn.setAttribute("aria-label", text);
    }
  }

  function refreshActionStates() {
    const hasProject = state.selectedProjectId != null;
    const hasScreenplay = state.selectedScreenplayId != null;
    const hasScenes = state.scenes.length > 0;
    const pipelineReason = !hasScreenplay
      ? "Select a screenplay first."
      : state.pipelineInProgress
        ? "Pipeline is already running…"
        : "";
    setActionState(els.btnFullPipeline, hasScreenplay && !state.pipelineInProgress, pipelineReason);
    setActionState(els.btnDetect, hasScreenplay && !state.pipelineInProgress, pipelineReason);

    const generationBusy = state.preparingGeneration || state.shotGenerationInProgress ||
      state.activeShotSceneId != null || state.shotsLoading || state.projectConstraintSaveInProgress || state.sceneConstraintSaveInProgress != null;
    let generateAllReason = "";
    if (!hasScenes) {
      generateAllReason = "No scenes detected — run the pipeline first.";
    } else if (generationBusy) {
      generateAllReason = "Generating shots — please wait…";
    }
    setActionState(els.btnGenerateAll, hasScenes && !generationBusy, generateAllReason);
    setActionState(
      els.btnContinueToShots,
      hasScenes && state.projectConstraints?.confirmed && !state.settingsDirty,
      hasScenes ? "Confirm project constraints first." : "No scenes detected — run the pipeline first.",
    );

    for (const button of $$('[data-shot-generate="true"]')) {
      setActionState(button, !generationBusy, generationBusy ? "Generating shots — please wait…" : "");
    }

    const projectReady = hasProject && state.projectConstraintsLoaded && !state.projectConstraintSaveInProgress;
    for (const button of [els.saveProjectConstraints, $("#confirm-project-constraints"), $("#no-restrictions")]) {
      setActionState(button, projectReady, hasProject ? "Wait for settings to load or save." : "Select a project first.");
    }
    for (const button of $$('[data-scene-constraint-submit="true"]')) {
      const loaded = state.sceneConstraintsLoaded[button.dataset.sceneId];
      setActionState(button, projectReady && loaded && !state.sceneConstraintSaveInProgress, "Wait for scene settings to load or save.");
    }

    els.uploadForm.hidden = !hasProject;
    setActionState(els.uploadBtn, true);
    els.pipelineNote.textContent = hasScreenplay
      ? "Detect and analyze scenes first; shot generation is a separate step after constraints are configured."
      : "Select a screenplay to detect and analyze scenes. Shot generation happens later, once constraints are configured.";
    if (els.projectCount) els.projectCount.textContent = String(state.projects.length);
    if (els.screenplayCount) els.screenplayCount.textContent = String(state.screenplays.length);
    renderAppContext();
    renderStageStatus();
  }

  function renderEmptyState(element, { title, detail, ctaLabel, ctaHandler } = {}) {
    if (!element) return;
    element.textContent = "";
    if (!title) {
      element.hidden = true;
      return;
    }
    const heading = document.createElement("strong");
    heading.className = "empty-state-title";
    heading.textContent = title;
    element.appendChild(heading);
    if (detail) {
      const description = document.createElement("span");
      description.className = "empty-state-detail";
      description.textContent = detail;
      element.appendChild(description);
    }
    if (ctaLabel && ctaHandler) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "btn ghost";
      button.textContent = ctaLabel;
      button.addEventListener("click", ctaHandler);
      element.appendChild(button);
    }
    element.hidden = false;
  }

  function focusScreenplayList() {
    const first = els.screenplayList.querySelector(".entry-item");
    if (first) {
      first.focus();
      return;
    }
    if (state.selectedProjectId != null) {
      els.screenplayFile.focus();
      return;
    }
    els.projectName.focus();
  }

  function focusProjectForm() {
    els.projectName.focus();
  }

  function stageFromHash() {
    const value = window.location.hash.replace(/^#\/?/, "").toLowerCase();
    return STAGES.includes(value) ? value : null;
  }

  function focusPipelineActions() {
    goToTab("scenes");
    if (!els.btnFullPipeline) return;
    els.btnFullPipeline.scrollIntoView({ block: "center", behavior: "auto" });
    els.btnFullPipeline.focus({ preventScroll: true });
  }

  function renderAppContext() {
    if (!els.appContext) return;
    els.appContext.textContent = "";
    const project = state.projects.find((item) => sameId(item.id, state.selectedProjectId));
    const screenplay = state.screenplays.find((item) => sameId(item.id, state.selectedScreenplayId));
    if (!project) {
      els.appContext.hidden = true;
      return;
    }
    const addSegment = (label, value) => {
      const segment = document.createElement("span");
      segment.className = "context-segment";
      const strong = document.createElement("strong");
      strong.textContent = value;
      segment.append(document.createTextNode(`${label} `), strong);
      els.appContext.appendChild(segment);
    };
    addSegment("Project", project.name);
    if (screenplay) addSegment("Script", screenplay.filename);
    els.appContext.hidden = false;
  }

  function renderStageStatus() {
    const shots = Object.values(state.shotsByScene).flat();
    const hasApproved = shots.some((shot) => shot && shot.status === "approved");
    const scenesAnalyzed = state.scenes.length > 0 && state.scenes.every((scene) => scene.analyzed);
    const hasScenes = state.scenes.length > 0;
    const status = {
      script: state.selectedScreenplayId != null ? "done" : state.selectedProjectId != null ? "ready" : "",
      scenes: scenesAnalyzed ? "done" : hasScenes ? "ready" : "",
      constraints: hasScenes ? "ready" : "",
      shots: hasApproved ? "done" : hasScenes ? "ready" : "",
      storyboard: "locked",
    };
    for (const stage of $$(".stage")) {
      const dot = stage.querySelector(".stage-dot");
      if (dot) dot.dataset.state = status[stage.dataset.tab] || "";
    }
  }

  function setActivityDrawer(open, { restoreFocus = true } = {}) {
    if (!els.activityConsole) return;
    const isOpen = Boolean(open);
    state.activityDrawerOpen = isOpen;
    els.activityConsole.classList.toggle("is-open", isOpen);
    els.activityConsole.setAttribute("aria-hidden", String(!isOpen));
    if (els.activityScrim) els.activityScrim.classList.toggle("is-open", isOpen);
    if (els.activityToggle) els.activityToggle.setAttribute("aria-expanded", String(isOpen));
    if (isOpen) {
      window.requestAnimationFrame(() => els.activityClose?.focus());
    } else if (restoreFocus) {
      els.activityToggle?.focus();
    }
  }

  function highlightSelected(list, selectedId) {
    for (const item of list.querySelectorAll(".entry-item")) {
      const selected = sameId(item.dataset.entryId, selectedId);
      item.classList.toggle("is-selected", selected);
      item.setAttribute("aria-pressed", String(selected));
    }
  }

  function renderProjects() {
    els.projectList.textContent = "";
    els.projectEmpty.hidden = state.projects.length > 0;
    if (!state.projects.length) els.projectEmpty.textContent = "No projects yet. Create one to begin.";
    for (const project of state.projects) {
      const item = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.className = "entry-item";
      button.dataset.entryId = String(project.id);
      button.innerHTML = `<span class="entry-from">${escapeHtml(project.name)}</span>`;
      if (project.description) {
        button.innerHTML += `<span class="entry-meta">${escapeHtml(project.description)}</span>`;
      }
      button.addEventListener("click", () => void selectProject(project.id));
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "entry-delete";
      remove.textContent = "✕";
      remove.setAttribute("aria-label", `Delete project "${project.name}"`);
      remove.addEventListener("click", (event) => {
        event.stopPropagation();
        void deleteProject(project);
      });
      item.append(button, remove);
      els.projectList.appendChild(item);
    }
    highlightSelected(els.projectList, state.selectedProjectId);
    refreshActionStates();
  }

  async function deleteProject(project) {
    if (!window.confirm(`Delete project "${project.name}" and all its data?`)) return;
    const taskId = startTask(`Deleting project "${project.name}"…`);
    try {
      await api(`/projects/${project.id}`, { method: "DELETE" });
      state.projects = state.projects.filter((item) => !sameId(item.id, project.id));
      if (sameId(state.selectedProjectId, project.id)) {
        state.selectedProjectId = null;
        state.screenplays = [];
        state.selectedScreenplayId = null;
        state.scenes = [];
        state.scenesLoadedFor = null;
        state.screenplaysLoadedFor = null;
        state.screenplaysLoadingFor = null;
        state.projectConstraints = null;
        state.projectConstraintsLoaded = false;
        state.sceneConstraintsLoaded = {};
        state.sceneEffectiveConstraints = {};
        state.projectConstraintsLoading = false;
        resetShotState();
        fillConstraintForm(els.projectConstraintsForm, {});
        els.screenplayNote.textContent = "Select a project first.";
      }
      renderProjects();
      renderScreenplays();
      renderScreenplayMeta();
      renderScenes();
      renderShotScenes();
      renderSceneConstraints();
      refreshActionStates();
      endTask(true, `Project "${project.name}" deleted`, undefined, taskId);
    } catch (error) {
      failTask(error, taskId);
    }
  }

  function renderScreenplays() {
    els.screenplayList.textContent = "";
    const hasScreenplays = state.screenplays.length > 0;
    els.screenplayEmpty.hidden = hasScreenplays;
    if (!hasScreenplays) {
      if (state.screenplaysLoadingFor) {
        els.screenplayEmpty.textContent = "Loading screenplays…";
      } else if (state.selectedProjectId == null) {
        els.screenplayEmpty.hidden = true;
      } else {
        els.screenplayEmpty.textContent = "No screenplays in this project yet. Upload one below.";
      }
    }
    for (const screenplay of state.screenplays) {
      const item = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.className = "entry-item";
      button.dataset.entryId = String(screenplay.id);
      button.innerHTML = `<span class="entry-from">${escapeHtml(screenplay.filename)}</span><span class="entry-meta">.${escapeHtml(screenplay.format)} — ${escapeHtml(formatDate(screenplay.created_at))}${screenplay.analyzed ? " — metadata ready" : ""}</span>`;
      button.addEventListener("click", () => void selectScreenplay(screenplay.id));
      item.appendChild(button);
      els.screenplayList.appendChild(item);
    }
    highlightSelected(els.screenplayList, state.selectedScreenplayId);
    refreshActionStates();
  }

  function renderScreenplayMeta() {
    els.screenplayMeta.textContent = "";
    const screenplay = state.screenplays.find((item) => sameId(item.id, state.selectedScreenplayId));
    if (!screenplay) {
      els.screenplayMeta.hidden = true;
      renderEmptyState(els.screenplayMetaEmpty, {
        title: "No screenplay selected.",
        detail: "Choose a screenplay in the Script stage to see its metadata.",
        ctaLabel: "Choose a screenplay",
        ctaHandler: focusScreenplayList,
      });
      return;
    }
    els.screenplayMeta.hidden = false;
    els.screenplayMetaEmpty.hidden = true;
    const meta = document.createElement("div");
    meta.className = "meta-block";
    meta.innerHTML = `<div><strong>One-liner:</strong> ${escapeHtml(screenplay.one_liner ?? "—")}</div><div><strong>Genre:</strong> ${escapeHtml(screenplay.genre ?? "—")}</div><div><strong>Story abstract:</strong> ${escapeHtml(screenplay.story_abstract ?? "—")}</div><div><strong>Characters:</strong> ${escapeHtml(asArray(screenplay.characters).join(", ") || "—")}</div>`;
    els.screenplayMeta.appendChild(meta);
    if (!screenplay.analyzed) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "btn ghost";
      button.textContent = "Analyze screenplay";
      button.addEventListener("click", () => void analyzeScreenplay(screenplay));
      els.screenplayMeta.appendChild(button);
    } else {
      const tag = document.createElement("span");
      tag.className = "analyzed-tag";
      tag.textContent = "analyzed";
      els.screenplayMeta.appendChild(tag);
    }
  }

  function renderScenes() {
    els.sceneList.textContent = "";
    const hasScreenplay = state.selectedScreenplayId != null;
    const hasScenes = state.scenes.length > 0;
    if (!hasScreenplay) {
      renderEmptyState(els.sceneEmpty, {
        title: "Select a screenplay first.",
        detail: "Its detected scenes will appear here.",
        ctaLabel: "Choose a screenplay",
        ctaHandler: focusScreenplayList,
      });
      els.sceneNote.textContent = "Select a screenplay to see its detected scenes.";
    } else if (state.scenesLoading) {
      renderEmptyState(els.sceneEmpty, { title: "Reading scenes…" });
      els.sceneNote.textContent = "Loading the selected screenplay…";
    } else if (!hasScenes) {
      renderEmptyState(els.sceneEmpty, {
        title: "No scenes detected yet.",
        detail: "Run detection or the full pipeline to build the scene list.",
        ctaLabel: "Run the pipeline",
        ctaHandler: focusPipelineActions,
      });
      els.sceneNote.textContent = "No scenes detected in this screenplay.";
    } else {
      els.sceneEmpty.hidden = true;
      const screenplay = state.screenplays.find((item) => sameId(item.id, state.selectedScreenplayId));
      els.sceneNote.textContent = `${state.scenes.length} scene${state.scenes.length === 1 ? "" : "s"} detected${screenplay ? ` in “${screenplay.filename}”` : ""}.`;
    }

    for (const [index, scene] of state.scenes.entries()) {
      const details = document.createElement("details");
      details.className = "scene";
      details.dataset.sceneId = String(scene.id);
      const summary = document.createElement("summary");
      const number = scene.scene_number ?? index + 1;
      summary.innerHTML = `<span class="scene-number">${escapeHtml(number)}</span><span class="scene-heading">${escapeHtml(scene.heading || `Scene ${number}`)}</span><span class="scene-slug">${escapeHtml(scene.location ?? "")}${scene.time_of_day ? " — " + escapeHtml(scene.time_of_day) : ""}</span>`;
      const pre = document.createElement("pre");
      pre.textContent = scene.raw_text ?? "";
      if (scene.location_unresolved) summary.querySelector(".scene-heading").append(" — Resolve location");
      details.append(summary, locationForm(scene), pre);
      if (scene.analyzed) {
        const meta = document.createElement("div");
        meta.className = "scene-meta";
        meta.innerHTML = `<div class="meta-block"><strong>Characters:</strong> ${escapeHtml(asArray(scene.characters).join(", "))}</div><div class="meta-block"><strong>Actions:</strong> ${escapeHtml(asArray(scene.actions).join(" | "))}</div><div class="meta-block"><strong>Dialogue:</strong> ${escapeHtml(asArray(scene.dialogue).join(" | "))}</div>${scene.narrative_context ? `<div class="meta-block"><strong>Context:</strong> ${escapeHtml(scene.narrative_context)}</div>` : ""}<span class="analyzed-tag">analyzed</span>`;
        details.appendChild(meta);
        details.appendChild(createSceneShortcuts(scene));
      } else {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "btn ghost scene-analyze-btn";
        button.textContent = "Analyze scene";
        button.addEventListener("click", () => void analyzeScene(scene));
        details.appendChild(button);
      }
      els.sceneList.appendChild(details);
    }
    refreshActionStates();
  }

  function locationForm(scene) {
    const form = document.createElement("form");
    form.className = "location-form";
    form.innerHTML = `
      <label class="field">Main location
        <input name="main_location" required value="${escapeHtml(scene.main_location || scene.location || "")}">
      </label>
      <label class="field">Setting
        <select name="setting" required><option value="">Choose setting</option>${shotSelectOptions(["INT", "EXT"], scene.setting)}</select>
      </label>
      <button class="btn ghost">Save location</button>
      <button class="btn ghost" value="reset" formnovalidate>Use heading</button>`;
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const selection = state.selectionVersion;
      const screenplayId = state.selectedScreenplayId;
      const reset = event.submitter?.value === "reset";
      const values = new FormData(form);
      const body = {
        main_location: reset ? null : values.get("main_location").trim(),
        setting: reset ? null : values.get("setting"),
      };
      const taskId = startTask("Updating location");
      for (const control of form.elements) control.disabled = true;
      try {
        await api(`/scenes/${scene.id}/location`, jsonRequest("PUT", body));
        if (selection === state.selectionVersion) {
          state.scenesLoadedFor = null;
          await selectScreenplay(screenplayId);
          const updated = els.sceneList.querySelector(`[data-scene-id="${scene.id}"]`);
          if (updated) updated.open = true;
        }
        endTask(true, "Location saved", undefined, taskId);
      } catch (error) {
        failTask(error, taskId);
      } finally {
        for (const control of form.elements) control.disabled = false;
      }
    });
    return form;
  }

  function createSceneShortcuts(scene) {
    const row = document.createElement("div");
    row.className = "scene-shortcuts";
    const constraintsButton = document.createElement("button");
    constraintsButton.type = "button";
    constraintsButton.className = "btn ghost";
    constraintsButton.textContent = "Set constraints";
    constraintsButton.addEventListener("click", () => openConstraintsTabForScene(scene.id));
    const shotsButton = document.createElement("button");
    shotsButton.type = "button";
    shotsButton.className = "btn ghost";
    shotsButton.textContent = "Plan shots";
    shotsButton.addEventListener("click", () => goToTab("shots"));
    row.append(constraintsButton, shotsButton);
    return row;
  }

  function openConstraintsTabForScene(sceneId) {
    state.pendingConstraintsSceneId = String(sceneId);
    goToTab("constraints");
  }

  function renderWarnings(container, warnings) {
    if (!container) return;
    container.textContent = "";
    const values = asArray(warnings).map((warning) => String(warning)).filter(Boolean);
    if (!values.length) {
      container.hidden = true;
      return;
    }
    const list = document.createElement("ul");
    list.className = "shot-warning-list";
    for (const warning of values) {
      const item = document.createElement("li");
      item.textContent = warning;
      list.appendChild(item);
    }
    container.appendChild(list);
    container.hidden = false;
  }

  function appendShotChip(parent, label, value) {
    const chip = document.createElement("span");
    chip.className = "shot-chip";
    const chipLabel = document.createElement("span");
    chipLabel.className = "shot-chip-label";
    chipLabel.textContent = label;
    const chipValue = document.createElement("span");
    chipValue.className = "shot-chip-value";
    chipValue.textContent = value == null || value === "" ? "—" : String(value);
    chip.append(chipLabel, chipValue);
    parent.appendChild(chip);
  }

  function appendShotText(parent, label, value) {
    if (value == null || value === "") return;
    const line = document.createElement("p");
    line.className = "shot-text";
    const strong = document.createElement("strong");
    strong.textContent = `${label}: `;
    line.append(strong, document.createTextNode(String(value)));
    parent.appendChild(line);
  }

  function isApprovedShot(shot) {
    return String(shot?.status || "draft").toLowerCase() === "approved";
  }

  function playbackOrder(shots) {
    return [...asArray(shots)].sort(
      (left, right) => left.position - right.position || left.id - right.id,
    );
  }

  function sceneShots(sceneId) {
    return state.shotsByScene[String(sceneId)] ?? [];
  }

  function sceneDrafts(shots) {
    return playbackOrder(shots).filter((shot) => !isApprovedShot(shot));
  }

  function replaceShotInState(sceneId, nextShot) {
    const key = String(sceneId);
    const shots = sceneShots(sceneId);
    const index = shots.findIndex((shot) => sameId(shot.id, nextShot.id));
    const next = index === -1 ? [...shots, nextShot] : shots.map(
      (shot) => (sameId(shot.id, nextShot.id) ? nextShot : shot),
    );
    state.shotsByScene[key] = playbackOrder(next);
    return state.shotsByScene[key];
  }

  function updateSceneShotCount(sceneId) {
    const key = String(sceneId);
    const details = [...els.shotSceneList.querySelectorAll(".shot-scene")].find(
      (item) => item.dataset.sceneId === key,
    );
    const count = details?.querySelector(".shot-count");
    if (!count) return;
    const total = sceneShots(sceneId).length;
    count.textContent = `${total} shot${total === 1 ? "" : "s"}`;
  }

  function applySceneShots(sceneId, shots) {
    const key = String(sceneId);
    state.shotsByScene[key] = playbackOrder(shots);
    if (
      state.shotEditingId != null &&
      !state.shotsByScene[key].some((shot) => sameId(shot.id, state.shotEditingId))
    ) {
      state.shotEditingId = null;
    }
    renderShots(sceneId, state.shotsByScene[key]);
    updateSceneShotCount(sceneId);
    refreshActionStates();
  }

  function shotActionButton(label, action, { enabled = true, reason = "", title = "" } = {}) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "btn ghost shot-card-action";
    button.dataset.shotAction = action;
    button.textContent = label;
    if (title) button.setAttribute("aria-label", title);
    setActionState(button, enabled, reason);
    return button;
  }

  function renderShotCard(sceneId, shot, drafts, approvalBlock, requiredOpener) {
    const card = document.createElement("article");
    card.className = "shot-card";
    card.dataset.shotId = String(shot.id);
    const head = document.createElement("div");
    head.className = "shot-card-head";
    const ref = document.createElement("span");
    ref.className = "shot-ref";
    ref.textContent = shot.ref || `Scene ${shot.scene_number ?? ""} - Shot ${shot.shot_number ?? ""}`;
    const status = document.createElement("span");
    const statusText = String(shot.status || "draft").toLowerCase();
    status.className = `analyzed-tag shot-status is-${statusText === "approved" ? "approved" : "draft"}`;
    status.textContent = statusText;
    head.append(ref, status);
    const meta = document.createElement("div");
    meta.className = "shot-meta";
    appendShotChip(meta, "Playback", shot.position);
    if (shot.is_establishing) appendShotChip(meta, "Purpose", "Establishing");
    appendShotChip(meta, "Type", shot.shot_type);
    appendShotChip(meta, "Angle", shot.camera_angle);
    appendShotChip(meta, "Lens", shot.lens);
    appendShotChip(meta, "Movement", shot.camera_movement);
    appendShotChip(meta, "Duration", shot.duration == null ? null : `${shot.duration}s`);
    card.append(head, meta);
    appendShotText(card, "Characters", asArray(shot.characters).join(", "));
    appendShotText(card, "Action", shot.action);
    appendShotText(card, "Visual description", shot.visual_description);
    appendShotText(card, "Dialogue", shot.dialogue);
    appendShotText(card, "Continuity", shot.continuity_notes);
    appendShotText(card, "Director notes", shot.director_notes);

    for (const warning of asArray(shot.constraint_warnings)) appendShotText(card, "Review constraints", warning);

    const busy = state.shotActionInProgress != null;
    const busyReason = "Another shot action is running…";
    const draftIndex = drafts.findIndex((item) => sameId(item.id, shot.id));
    const actions = document.createElement("div");
    actions.className = "shot-card-actions";

    const editButton = shotActionButton("Edit", "edit", {
      enabled: !busy,
      reason: busyReason,
      title: `Edit ${shot.ref || "shot"}`,
    });
    editButton.addEventListener("click", () => startShotEdit(sceneId, shot));
    actions.append(editButton);
    card.appendChild(actions);
    if (isApprovedShot(shot)) return card;

    const upButton = shotActionButton("↑ Move up", "move-up", {
      enabled: !busy && draftIndex > 0,
      reason: busy ? busyReason : "This is already the first draft shot.",
      title: "Move this draft shot up",
    });
    upButton.addEventListener("click", () => void moveShot(sceneId, shot, -1));

    const downButton = shotActionButton("↓ Move down", "move-down", {
      enabled: !busy && draftIndex > -1 && draftIndex < drafts.length - 1,
      reason: busy ? busyReason : "This is already the last draft shot.",
      title: "Move this draft shot down",
    });
    downButton.addEventListener("click", () => void moveShot(sceneId, shot, 1));

    const approveButton = shotActionButton("Approve", "approve", {
      enabled: !busy && !approvalBlock,
      reason: busy ? busyReason : approvalBlock,
      title: `Approve ${shot.ref || "shot"}`,
    });
    approveButton.addEventListener("click", () => {
      if (requiredOpener && !window.confirm("Does the visual description establish the setting and show how the spaces relate? Approve this opening shot?")) return;
      void approveShot(sceneId, shot);
    });

    const deleteButton = shotActionButton("Delete", "delete", {
      enabled: !busy,
      reason: busyReason,
      title: `Delete ${shot.ref || "shot"}`,
    });
    deleteButton.addEventListener("click", () => void deleteShot(sceneId, shot));

    actions.append(upButton, downButton, approveButton, deleteButton);
    return card;
  }

  function shotSelectOptions(values, selected) {
    return values
      .map(
        (value) =>
          `<option value="${escapeHtml(value)}"${value === selected ? " selected" : ""}>${escapeHtml(value)}</option>`,
      )
      .join("");
  }

  function renderShotEditCard(sceneId, shot, opening = null) {
    const card = document.createElement("article");
    card.className = "shot-card is-editing";
    card.dataset.shotId = String(shot.id);
    const head = document.createElement("div");
    head.className = "shot-card-head";
    const ref = document.createElement("span");
    ref.className = "shot-ref";
    ref.textContent = opening ? "New opening draft" : `${shot.ref || `Scene ${shot.scene_number ?? ""} - Shot ${shot.shot_number ?? ""}`} — editing`;
    head.appendChild(ref);

    const form = document.createElement("form");
    form.className = "shot-edit-form";
    form.dataset.shotEditForm = String(shot.id);
    form.innerHTML = `
      ${isApprovedShot(shot) ? "<p>Saving changes returns this shot to draft. Approve it again after review.</p>" : ""}
      <label class="choice-label"><input type="checkbox" name="is_establishing" ${shot.is_establishing ? "checked" : ""} ${opening ? "disabled" : ""}> Establishing shot</label>
      <div class="shot-edit-grid">
        <label class="field"><span class="field-label">Shot type</span><select name="shot_type">${shotSelectOptions(opening ? ["Wide", "Extreme Wide"] : SHOT_TYPES, shot.shot_type)}</select></label>
        <label class="field"><span class="field-label">Camera angle</span><select name="camera_angle">${shotSelectOptions(CAMERA_ANGLES, shot.camera_angle)}</select></label>
        <label class="field"><span class="field-label">Camera movement</span><select name="camera_movement">${shotSelectOptions(CAMERA_MOVEMENTS, shot.camera_movement)}</select></label>
        <label class="field"><span class="field-label">Lens</span><input type="text" name="lens" value="${escapeHtml(shot.lens ?? "")}"></label>
        <label class="field"><span class="field-label">Duration (seconds)</span><input type="number" name="duration" min="1" max="120" step="1" value="${escapeHtml(shot.duration ?? "")}"></label>
        <label class="field"><span class="field-label">Characters (comma-separated)</span><input type="text" name="characters" value="${escapeHtml(asArray(shot.characters).join(", "))}"></label>
      </div>
      <label class="field"><span class="field-label">Action</span><textarea name="action" rows="2">${escapeHtml(shot.action ?? "")}</textarea></label>
      <label class="field"><span class="field-label">Visual description</span><textarea name="visual_description" rows="2">${escapeHtml(shot.visual_description ?? "")}</textarea></label>
      <label class="field"><span class="field-label">Dialogue</span><textarea name="dialogue" rows="2">${escapeHtml(shot.dialogue ?? "")}</textarea></label>
      <label class="field"><span class="field-label">Continuity notes</span><textarea name="continuity_notes" rows="2">${escapeHtml(shot.continuity_notes ?? "")}</textarea></label>
      <label class="field"><span class="field-label">Director notes</span><textarea name="director_notes" rows="2">${escapeHtml(shot.director_notes ?? "")}</textarea></label>
      <div class="shot-edit-actions">
        <button type="submit" class="btn primary">${opening ? "Insert opening draft" : "Save changes"}</button>
        <button type="button" class="btn ghost" data-shot-cancel>Cancel</button>
      </div>`;
    if (opening) {
      for (const key of ["lens", "duration", "action", "visual_description", "camera_angle", "camera_movement"]) {
        const field = form.elements.namedItem(key);
        field.required = true;
        if (field.tagName === "SELECT") field.add(new Option("Choose…", "", true, true), 0);
      }
    }
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      if (opening) {
        const values = { ...collectShotUpdates(form, {}), is_establishing: true };
        void saveOpening(sceneId, opening, values, form);
      } else {
        void saveShotEdit(sceneId, shot, form);
      }
    });
    form.querySelector("[data-shot-cancel]").addEventListener("click", () => cancelShotEdit(sceneId));
    card.append(head, form);
    return card;
  }

  async function saveOpening(sceneId, opening, newShot, form) {
    if (state.shotActionInProgress != null) return;
    const selection = state.selectionVersion;
    state.shotActionInProgress = opening.first_shot_id;
    const taskId = startTask("Saving opening shot");
    for (const button of form.querySelectorAll("button")) button.disabled = true;
    try {
      await api(`/scenes/${sceneId}/opening`, jsonRequest("POST", {
        version: opening.version,
        first_shot_id: opening.first_shot_id,
        new_shot: newShot,
      }));
      if (selection === state.selectionVersion) {
        const saved = await api(`/scenes/${sceneId}/shots`);
        if (selection === state.selectionVersion) {
          state.shotActionInProgress = null;
          applySceneShots(sceneId, saved);
        }
      }
      endTask(true, newShot ? "Opening draft inserted" : "Opening shot confirmed", undefined, taskId);
    } catch (error) {
      failTask(error, taskId);
    } finally {
      state.shotActionInProgress = null;
      for (const button of form.querySelectorAll("button")) button.disabled = false;
    }
  }

  function eligibleOpening(shot) {
    return ["Wide", "Extreme Wide"].includes(shot.shot_type)
      && Boolean(shot.visual_description?.trim()) && !shot.constraint_warnings?.length;
  }

  async function reviewOpening(scene, first, panel) {
    const sceneId = scene.id;
    panel.textContent = "Checking the opening shot…";
    try {
      const opening = await api(`/scenes/${sceneId}/opening`);
      if (!panel.isConnected) return;
      // The displayed shot may predate the version just fetched, even with the same ID.
      const current = playbackOrder(await api(`/scenes/${sceneId}/shots`));
      if (!panel.isConnected) return;
      if (!sameId(opening.first_shot_id, first.id) || JSON.stringify(current[0]) !== JSON.stringify(first)) {
        applySceneShots(sceneId, current);
        showError("The first shot has changed. Review the refreshed shot plan.");
        return;
      }
      const note = document.createElement("p");
      note.textContent = opening.reason || (opening.approved ? "Opening shot approved." : "Review and approve the establishing shot first.");
      panel.replaceChildren(note);
      if (opening.approved) return;
      const eligible = eligibleOpening(first);
      appendShotText(panel, "Opening view", first.visual_description);
      if (eligible && first.is_establishing) return;
      if (eligible && !first.is_establishing) {
        const confirm = shotActionButton("Confirm first shot as establishing", "confirm-opening");
        confirm.addEventListener("click", () => {
          if (window.confirm("Does this shot describe the setting and spatial relationships? Confirming keeps its current approval status.")) {
            void saveOpening(sceneId, opening, null, panel);
          }
        });
        panel.append(confirm);
      }
      const add = shotActionButton("Add opening draft", "insert-opening");
      add.addEventListener("click", () => {
        panel.replaceChildren(renderShotEditCard(sceneId, { is_establishing: true }, opening));
      });
      panel.append(add);
    } catch (error) {
      panel.textContent = error.message;
    }
  }

  function renderShots(sceneId, shots) {
    const container = [...els.shotSceneList.querySelectorAll("[data-shot-container-for]")].find(
      (item) => item.dataset.shotContainerFor === String(sceneId),
    );
    if (!container) return;
    container.textContent = "";
    const values = playbackOrder(shots);
    const scene = state.scenes.find(item => sameId(item.id, sceneId));
    if (scene?.location_unresolved) {
      const correct = shotActionButton("Resolve location in Scenes", "resolve-location");
      correct.addEventListener("click", () => {
        goToTab("scenes");
        const target = els.sceneList.querySelector(`[data-scene-id="${sceneId}"]`);
        target.open = true;
        target.querySelector("[name=main_location]").focus();
      });
      container.append(correct);
    }
    if (!values.length) {
      const empty = document.createElement("p");
      empty.className = "empty-state shot-empty-inline";
      empty.textContent = "No shots generated yet.";
      container.appendChild(empty);
      return;
    }
    const first = values[0];
    const required = scene?.requires_establishing && !scene.location_unresolved;
    const valid = first.is_establishing && eligibleOpening(first);
    const pending = required && !(valid && isApprovedShot(first));
    if (pending) {
      const panel = document.createElement("div");
      panel.className = "opening-review";
      panel.setAttribute("role", "status");
      panel.textContent = "Review the opening shot. Establish this location in a Wide or Extreme Wide shot before approving later shots.";
      const review = shotActionButton("Review opening", "review-opening");
      review.addEventListener("click", () => void reviewOpening(scene, first, panel));
      panel.append(review);
      container.append(panel);
    }
    const drafts = sceneDrafts(values);
    for (const shot of values) {
      if (state.shotEditingId != null && sameId(shot.id, state.shotEditingId)) {
        container.appendChild(renderShotEditCard(sceneId, shot));
      } else {
        let block = "";
        if (scene?.location_unresolved) block = "Resolve the location in Scenes first.";
        else if (pending && shot !== first) block = "Approve the opening shot first.";
        else if (pending && !valid) block = "Review and correct the establishing shot first.";
        container.appendChild(renderShotCard(sceneId, shot, drafts, block, required && shot === first));
      }
    }
  }

  function normalizeCharactersInput(value) {
    return String(value ?? "")
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean);
  }

  function collectShotUpdates(form, shot) {
    const data = new FormData(form);
    const updates = {};
    if (data.has("is_establishing") !== Boolean(shot.is_establishing)) updates.is_establishing = data.has("is_establishing");
    for (const field of ["shot_type", "camera_angle", "camera_movement"]) {
      const value = String(data.get(field) ?? "").trim();
      if (value && value !== shot[field]) updates[field] = value;
    }
    const lens = String(data.get("lens") ?? "").trim();
    if (lens !== (shot.lens ?? "")) updates.lens = lens;
    const durationRaw = String(data.get("duration") ?? "").trim();
    if (durationRaw !== "") {
      const duration = Number(durationRaw);
      if (Number.isFinite(duration) && duration !== Number(shot.duration)) updates.duration = duration;
    }
    const characters = normalizeCharactersInput(data.get("characters"));
    if (JSON.stringify(characters) !== JSON.stringify(asArray(shot.characters))) {
      updates.characters = characters;
    }
    for (const field of [
      "action",
      "visual_description",
      "dialogue",
      "continuity_notes",
      "director_notes",
    ]) {
      const value = String(data.get(field) ?? "").trim();
      if (value !== String(shot[field] ?? "")) updates[field] = value || null;
    }
    return updates;
  }

  function startShotEdit(sceneId, shot) {
    if (state.shotActionInProgress != null) return;
    state.shotEditingId = shot.id;
    renderShots(sceneId, sceneShots(sceneId));
  }

  function cancelShotEdit(sceneId) {
    state.shotEditingId = null;
    renderShots(sceneId, sceneShots(sceneId));
  }

  async function saveShotEdit(sceneId, shot, form) {
    if (state.shotActionInProgress != null) return;
    const updates = collectShotUpdates(form, shot);
    if (!Object.keys(updates).length) {
      cancelShotEdit(sceneId);
      return;
    }
    state.shotActionInProgress = shot.id;
    const submit = form.querySelector("button[type='submit']");
    const cancel = form.querySelector("[data-shot-cancel]");
    for (const control of form.querySelectorAll("input, textarea, select")) {
      control.disabled = true;
    }
    setActionState(submit, false, "Saving…");
    setActionState(cancel, false, "Saving…");
    const taskId = startTask(`Saving ${shot.ref || "shot"}…`);
    let saved = false;
    try {
      const data = await api(`/shots/${shot.id}`, jsonRequest("PATCH", updates));
      replaceShotInState(sceneId, data);
      state.shotEditingId = null;
      saved = true;
      const message = isApprovedShot(shot) && !isApprovedShot(data) ? "saved as draft. Review and approve again." : "saved";
      endTask(true, `${data.ref || "Shot"} ${message}`, undefined, taskId);
    } catch (error) {
      failTask(error, taskId);
    } finally {
      state.shotActionInProgress = null;
      if (saved) {
        renderShots(sceneId, sceneShots(sceneId));
      } else {
        for (const control of form.querySelectorAll("input, textarea, select")) {
          control.disabled = false;
        }
        setActionState(submit, true);
        setActionState(cancel, true);
      }
      refreshActionStates();
    }
  }

  async function refreshSceneShots(sceneId) {
    const data = await api(`/scenes/${sceneId}/shots`);
    applySceneShots(sceneId, data);
    return data;
  }

  async function approveShot(sceneId, shot) {
    if (isApprovedShot(shot) || state.shotActionInProgress != null) return;
    state.shotActionInProgress = shot.id;
    renderShots(sceneId, sceneShots(sceneId));
    const taskId = startTask(`Approving ${shot.ref || "shot"}…`);
    try {
      const data = await api(`/shots/${shot.id}/approve`, { method: "POST" });
      replaceShotInState(sceneId, data);
      endTask(true, `${data.ref || "Shot"} approved`, undefined, taskId);
    } catch (error) {
      failTask(error, taskId);
    } finally {
      state.shotActionInProgress = null;
      renderShots(sceneId, sceneShots(sceneId));
      refreshActionStates();
    }
  }

  async function deleteShot(sceneId, shot) {
    if (isApprovedShot(shot) || state.shotActionInProgress != null) return;
    if (!window.confirm(`Delete draft shot ${shot.ref || shot.shot_number}?`)) return;
    state.shotActionInProgress = shot.id;
    renderShots(sceneId, sceneShots(sceneId));
    const taskId = startTask(`Deleting ${shot.ref || "shot"}…`);
    try {
      await api(`/shots/${shot.id}`, { method: "DELETE" });
      updateTask(60, "Refreshing shot order and continuity…", taskId);
      await refreshSceneShots(sceneId);
      endTask(true, `${shot.ref || "Shot"} deleted`, undefined, taskId);
    } catch (error) {
      failTask(error, taskId);
    } finally {
      state.shotActionInProgress = null;
      renderShots(sceneId, sceneShots(sceneId));
      refreshActionStates();
    }
  }

  async function moveShot(sceneId, shot, delta) {
    if (isApprovedShot(shot) || state.shotActionInProgress != null) return;
    const drafts = sceneDrafts(sceneShots(sceneId));
    const index = drafts.findIndex((item) => sameId(item.id, shot.id));
    const target = index + delta;
    if (index === -1 || target < 0 || target >= drafts.length) return;
    const reordered = [...drafts];
    [reordered[index], reordered[target]] = [reordered[target], reordered[index]];
    state.shotActionInProgress = shot.id;
    renderShots(sceneId, sceneShots(sceneId));
    const taskId = startTask(`Reordering ${shot.ref || "shot"}…`);
    try {
      const data = await api(
        `/shots/${shot.id}/reorder`,
        jsonRequest("PUT", { shot_ids: reordered.map((item) => item.id) }),
      );
      applySceneShots(sceneId, data);
      endTask(true, "Shot order updated", undefined, taskId);
    } catch (error) {
      failTask(error, taskId);
    } finally {
      state.shotActionInProgress = null;
      renderShots(sceneId, sceneShots(sceneId));
      refreshActionStates();
    }
  }

  function renderShotScenes() {
    els.shotSceneList.textContent = "";
    renderWarnings(els.shotWarnings, []);
    renderShotConstraintsSummary();
    const hasScreenplay = state.selectedScreenplayId != null;
    const hasScenes = state.scenes.length > 0;
    if (!hasScreenplay) {
      renderEmptyState(els.shotEmpty, {
        title: "Select a screenplay first.",
        detail: "Choose a screenplay before generating a shot plan.",
        ctaLabel: "Choose a screenplay",
        ctaHandler: focusScreenplayList,
      });
      refreshActionStates();
      return;
    }
    if (state.shotsLoading) {
      renderEmptyState(els.shotEmpty, { title: "Loading shots…" });
      refreshActionStates();
      return;
    }
    if (!hasScenes) {
      renderEmptyState(els.shotEmpty, {
        title: "No scenes detected yet.",
        detail: "Run the pipeline first, then return here to generate coverage.",
        ctaLabel: "Run the pipeline",
        ctaHandler: focusPipelineActions,
      });
      refreshActionStates();
      return;
    }
    els.shotEmpty.hidden = true;
    const collectiveWarnings = [];
    for (const [index, scene] of state.scenes.entries()) {
      const key = String(scene.id);
      const shots = state.shotsByScene[key] ?? [];
      const number = scene.scene_number ?? index + 1;
      const details = document.createElement("details");
      details.className = "scene shot-scene";
      details.dataset.sceneId = key;
      const summary = document.createElement("summary");
      summary.innerHTML = `<span class="scene-number">${escapeHtml(number)}</span><span class="scene-heading">${escapeHtml(scene.heading || `Scene ${number}`)}</span>`;
      const count = document.createElement("span");
      count.className = "shot-count";
      count.textContent = `${shots.length} shot${shots.length === 1 ? "" : "s"}`;
      if (scene.location_unresolved) summary.querySelector(".scene-heading").append(" — Resolve location");
      else if (scene.requires_establishing) summary.querySelector(".scene-heading").append(" — Establish location");
      summary.appendChild(count);
      details.appendChild(summary);

      const actions = document.createElement("div");
      actions.className = "shot-actions";
      const generateButton = document.createElement("button");
      generateButton.type = "button";
      generateButton.className = "btn ghost";
      generateButton.dataset.shotGenerate = "true";
      generateButton.dataset.sceneId = key;
      generateButton.textContent = "Generate shots";
      const replaceLabel = document.createElement("label");
      replaceLabel.className = "checkbox-label";
      const replaceInput = document.createElement("input");
      replaceInput.type = "checkbox";
      replaceInput.className = "scene-replace";
      replaceInput.setAttribute("aria-label", "Replace existing drafts");
      replaceLabel.append(replaceInput, document.createTextNode(" Replace existing drafts"));
      generateButton.addEventListener("click", () => void prepareGeneration(scene, replaceInput.checked, generateButton));
      actions.append(generateButton, replaceLabel);
      details.appendChild(actions);

      const warnings = document.createElement("div");
      warnings.className = "scene-warnings";
      renderWarnings(warnings, state.shotWarningsByScene[key] ?? []);
      for (const warning of state.shotWarningsByScene[key] ?? []) {
        collectiveWarnings.push(`Scene ${number}: ${warning}`);
      }
      details.appendChild(warnings);
      const inlineConstraints = document.createElement("details");
      inlineConstraints.className = "constraints-panel scene-inline-constraints";
      inlineConstraints.dataset.sceneConstraintsId = key;
      const inlineSummary = document.createElement("summary");
      inlineSummary.textContent = "Effective constraints";
      const summaryBody = document.createElement("div");
      summaryBody.className = "scene-constraint-summary";
      inlineConstraints.append(inlineSummary, summaryBody);
      inlineConstraints.addEventListener("toggle", () => {
        if (inlineConstraints.open) {
          void ensureSceneConstraintsLoaded(scene.id).then(() => {
            renderSceneConstraintSummary(summaryBody, scene);
            renderShotConstraintsSummary();
          });
        }
      });
      renderSceneConstraintSummary(summaryBody, scene);
      details.appendChild(inlineConstraints);
      const shotContainer = document.createElement("div");
      shotContainer.className = "shot-cards";
      shotContainer.dataset.shotContainerFor = key;
      details.appendChild(shotContainer);
      els.shotSceneList.appendChild(details);
      renderShots(scene.id, shots);
    }
    renderWarnings(els.shotWarnings, collectiveWarnings);
    refreshActionStates();
  }

  const CONSTRAINT_SUMMARY_FIELDS = [
    ["available_lenses", "Lenses"],
    ["camera_movement_allowed", "Movement"],
    ["location_constraints", "Location"],
  ];

  const CONSTRAINT_OVERRIDE_LABELS = {
    available_lenses: "lenses",
    camera_movement_allowed: "movement",
    location_constraints: "location",
    high_angle_possible: "high angle",
    low_angle_possible: "low angle",
    equipment_constraints: "equipment",
    director_preferences: "director preferences",
    additional_notes: "notes",
  };

  function formatConstraintValue(value) {
    if (Array.isArray(value)) return value.length ? value.join(", ") : "unrestricted";
    if (typeof value === "boolean") return value ? "yes" : "no";
    return value == null || value === "" ? "" : String(value);
  }

  function constraintSummaryLine(values) {
    const parts = CONSTRAINT_SUMMARY_FIELDS.map(([field, label]) => {
      const text = formatConstraintValue(values?.[field]);
      return `${label}: ${text || "not set"}`;
    });
    for (const field of BOOLEAN_CONSTRAINT_FIELDS) {
      parts.push(`${CONSTRAINT_OVERRIDE_LABELS[field]}: ${formatConstraintValue(values?.[field]) || "unanswered"}`);
    }
    return parts.join(" · ");
  }

  function sceneOverrideFields(values) {
    return Object.keys(values?.overrides ?? {}).map(key => CONSTRAINT_OVERRIDE_LABELS[key]);
  }

  function renderSceneConstraintSummary(container, scene) {
    if (!container) return;
    container.textContent = "";
    const key = String(scene.id);
    const loaded = Boolean(state.sceneConstraintsLoaded[key]);
    const values = loaded ? state.sceneEffectiveConstraints[key] : state.projectConstraints;
    const line = document.createElement("p");
    line.className = "constraint-summary-line";
    const strong = document.createElement("strong");
    strong.textContent = "Effective: ";
    line.append(strong, document.createTextNode(constraintSummaryLine(values)));
    container.appendChild(line);
    if (!state.projectConstraintsLoaded) {
      const note = document.createElement("p");
      note.className = "constraint-summary-line";
      note.textContent = "Project constraints have not been loaded yet.";
      container.appendChild(note);
    }
    const overrides = loaded ? sceneOverrideFields(values) : [];
    if (overrides.length) {
      const note = document.createElement("p");
      note.className = "constraint-summary-line";
      note.textContent = `Scene overrides: ${overrides.join(", ")}.`;
      container.appendChild(note);
    }
    const actions = document.createElement("div");
    actions.className = "constraint-summary-actions";
    const editButton = document.createElement("button");
    editButton.type = "button";
    editButton.className = "btn ghost";
    editButton.textContent = "Edit in Constraints";
    editButton.addEventListener("click", () => openConstraintsTabForScene(scene.id));
    actions.appendChild(editButton);
    container.appendChild(actions);
  }

  function renderShotConstraintsSummary() {
    const container = els.shotConstraintsSummary;
    if (!container) return;
    if (state.selectedScreenplayId == null || state.scenes.length === 0) {
      container.hidden = true;
      container.textContent = "";
      return;
    }
    container.textContent = "";
    const strong = document.createElement("strong");
    strong.textContent = "Generation constraints: ";
    container.appendChild(strong);
    if (!state.projectConstraints?.confirmed || state.settingsDirty) {
      const review = document.createElement("button");
      review.type = "button";
      review.className = "btn ghost";
      review.textContent = "Review and confirm settings";
      review.addEventListener("click", reviewProjectSettings);
      container.appendChild(review);
    }
    if (!state.projectConstraintsLoaded || !state.projectConstraints) {
      container.appendChild(document.createTextNode("loading project constraints…"));
    } else {
      container.appendChild(document.createTextNode(constraintSummaryLine(state.projectConstraints)));
      const overridden = state.scenes.filter((scene) => {
        const key = String(scene.id);
        return (
          state.sceneConstraintsLoaded[key] &&
          sceneOverrideFields(state.sceneEffectiveConstraints[key]).length > 0
        );
      });
      if (overridden.length) {
        container.appendChild(
          document.createTextNode(
            ` · scene overrides: ${overridden.length} scene${overridden.length === 1 ? "" : "s"} loaded`,
          ),
        );
      }
    }
    container.hidden = false;
  }

  const LIST_FIELDS = ["available_lenses", "camera_movement_allowed"];

  function constraintGridMarkup({ override = false } = {}) {
    const fields = Object.entries(CONSTRAINT_OVERRIDE_LABELS).map(([field, label]) => {
      const attrs = `aria-label="${label}" data-constraint-field="${field}" name="${field}"`;
      let control;
      if (LIST_FIELDS.includes(field)) {
        const options = field === "available_lenses"
          ? `<input type="text" ${attrs} placeholder="Comma-separated lenses">`
          : CAMERA_MOVEMENTS.map((movement) => `<label class="choice-label"><input type="checkbox" name="${field}" data-constraint-field="${field}" value="${movement}"> ${movement}</label>`).join("");
        control = `<select data-limit="${field}" aria-label="${label} limit">
          <option value="">Unanswered</option><option value="restricted">Restricted</option>
          <option value="unrestricted">Unrestricted</option></select>
          <div data-options="${field}" class="choice-grid" hidden>${options}</div>`;
      } else if (BOOLEAN_CONSTRAINT_FIELDS.has(field)) {
        control = `<select ${attrs}><option value="">Unanswered</option><option value="true">Yes</option><option value="false">No</option></select>`;
      } else {
        control = field === "additional_notes" ? `<textarea ${attrs} rows="3"></textarea>` : `<input type="text" ${attrs}>`;
      }
      return `<fieldset class="constraint-field"><legend class="field-label">${label}</legend>
        ${override ? `<span class="constraint-hint" data-inherited="${field}"></span>
        <label class="constraint-override"><input type="checkbox" data-override-field="${field}"> Override</label>` : ""}
        ${control}</fieldset>`;
    });
    return `<div class="constraint-grid">${fields.join("")}</div>`;
  }

  function fillField(form, field, value) {
    const input = form.querySelector(`[data-constraint-field="${field}"]`);
    const limit = form.querySelector(`[data-limit="${field}"]`);
    if (limit) {
      limit.value = value == null ? "" : value.length ? "restricted" : "unrestricted";
      form.querySelector(`[data-options="${field}"]`).hidden = limit.value !== "restricted";
    }
    if (field === "camera_movement_allowed") {
      for (const box of form.querySelectorAll(`[data-constraint-field="${field}"]`)) {
        box.checked = asArray(value).includes(box.value);
      }
    } else {
      input.value = Array.isArray(value) ? value.join(", ") : value ?? "";
    }
  }

  function syncOverride(form, toggle) {
    const field = toggle.dataset.overrideField;
    const inherited = state.projectConstraints?.[field];
    form.querySelector(`[data-inherited="${field}"]`).textContent = `Project: ${formatConstraintValue(inherited) || "not set"}`;
    if (!toggle.checked) fillField(form, field, inherited);
    for (const input of form.querySelectorAll(`[data-limit="${field}"], [data-constraint-field="${field}"]`)) {
      input.disabled = !toggle.checked;
    }
  }

  function fillConstraintForm(form, values) {
    for (const field of CONSTRAINT_FIELDS) {
      fillField(form, field, values[field]);
      const toggle = form.querySelector(`[data-override-field="${field}"]`);
      if (toggle) {
        toggle.checked = values.overrides?.[field] != null;
        syncOverride(form, toggle);
      }
    }
    if (form === els.projectConstraintsForm) {
      state.settingsDirty = false;
      const missing = asArray(values.missing_fields).map(field => CONSTRAINT_OVERRIDE_LABELS[field]).join(", ");
      $("#constraint-review").textContent = !state.projectConstraintsLoaded ? "Select a project to load its settings."
        : values.confirmed ? "Project settings confirmed."
        : `Review saved settings and scene overrides before confirming. Empty saved lists mean unrestricted.${missing ? " Still needed: " + missing + "." : ""}`;
      renderOverrideReview(values);
    }
  }

  function renderOverrideReview(values) {
    const review = $("#saved-overrides");
    const list = review.querySelector("ul");
    list.replaceChildren();
    for (const item of asArray(values.scene_overrides)) {
      const row = document.createElement("li");
      const fields = Object.entries(item.overrides).map(([key, value]) => `${CONSTRAINT_OVERRIDE_LABELS[key]}: ${formatConstraintValue(value)}`);
      row.textContent = `Screenplay ${item.screenplay_id}, scene ${item.scene_number} — ${fields.join(", ")}`;
      list.append(row);
    }
    review.hidden = !list.childElementCount;
    review.open = !values.confirmed;
  }

  function serializeConstraintForm(form, confirm = false) {
    const body = {};
    for (const field of CONSTRAINT_FIELDS) {
      const toggle = form.querySelector(`[data-override-field="${field}"]`);
      const limit = form.querySelector(`[data-limit="${field}"]`);
      const value = form.querySelector(`[data-constraint-field="${field}"]`).value.trim();
      if (toggle && !toggle.checked) {
        body[field] = null;
        continue;
      }
      if (limit?.value === "restricted") {
        body[field] = field === "available_lenses" ? value.split(",").map(item => item.trim()).filter(Boolean)
          : [...form.querySelectorAll(`[data-constraint-field="${field}"]:checked`)].map(box => box.value);
        if (!body[field].length) throw new Error(`Select at least one option for ${CONSTRAINT_OVERRIDE_LABELS[field]}.`);
      } else if (limit) {
        body[field] = limit.value === "unrestricted" ? [] : null;
      } else if (BOOLEAN_CONSTRAINT_FIELDS.has(field)) {
        body[field] = value ? value === "true" : null;
      } else {
        body[field] = value || null;
      }
      if (body[field] == null && (toggle || (confirm && (limit || BOOLEAN_CONSTRAINT_FIELDS.has(field))))) {
        throw new Error(`Choose a value for ${CONSTRAINT_OVERRIDE_LABELS[field]}.`);
      }
    }
    if (confirm) body.confirm = true;
    return body;
  }

  function sceneConstraintActionsMarkup(sceneId) {
    return `<div class="constraint-actions"><button type="submit" class="btn primary" data-scene-constraint-submit="true" data-scene-id="${escapeHtml(sceneId)}">Save scene constraints</button></div>`;
  }

  function createSceneConstraintForm(sceneId) {
    const form = document.createElement("form");
    form.className = "constraint-form scene-constraint-form";
    form.dataset.constraintForm = "scene";
    form.dataset.sceneId = String(sceneId);
    form.innerHTML = `${constraintGridMarkup({ override: true })}${sceneConstraintActionsMarkup(sceneId)}`;
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      const scene = state.scenes.find((item) => sameId(item.id, sceneId));
      if (scene) void saveSceneConstraints(scene);
    });
    return form;
  }

  function renderSceneConstraints() {
    els.sceneConstraintsList.textContent = "";
    const pendingSceneId = state.pendingConstraintsSceneId;
    if (pendingSceneId != null) {
      state.pendingConstraintsSceneId = null;
      state.openConstraintsSceneId = String(pendingSceneId);
    }
    const hasProject = state.selectedProjectId != null;
    const hasScenes = state.scenes.length > 0;
    if (!hasProject) {
      renderEmptyState(els.sceneConstraintsEmpty, {
        title: "Select a project first.",
        detail: "Project constraints become available after you choose a project.",
        ctaLabel: "Create a project",
        ctaHandler: focusProjectForm,
      });
      refreshActionStates();
      return;
    }
    if (!hasScenes) {
      renderEmptyState(els.sceneConstraintsEmpty, {
        title: "No scenes detected yet.",
        detail: "Scene-specific overrides appear after the pipeline creates a scene list.",
        ctaLabel: "Run the pipeline",
        ctaHandler: focusPipelineActions,
      });
      refreshActionStates();
      return;
    }
    els.sceneConstraintsEmpty.hidden = true;
    for (const [index, scene] of state.scenes.entries()) {
      const key = String(scene.id);
      const number = scene.scene_number ?? index + 1;
      const details = document.createElement("details");
      details.className = "constraints-panel scene-constraint-card";
      details.dataset.sceneConstraintsId = key;
      const summary = document.createElement("summary");
      summary.innerHTML = `<span class="scene-number">${escapeHtml(number)}</span><span class="scene-heading">${escapeHtml(scene.heading || `Scene ${number}`)}</span><span class="scene-slug">${state.sceneConstraintsLoaded[key] ? "Override loaded" : "Load effective values"}</span>`;
      const form = createSceneConstraintForm(scene.id);
      if (state.sceneConstraintsLoaded[key]) {
        fillConstraintForm(form, state.sceneEffectiveConstraints[key]);
      } else {
        fillConstraintForm(form, {});
      }
      details.append(summary, form);
      details.addEventListener("toggle", () => {
        if (details.open) {
          state.openConstraintsSceneId = key;
          void loadSceneConstraintsForm(details, scene.id);
        } else if (state.openConstraintsSceneId === key) {
          state.openConstraintsSceneId = null;
        }
      });
      if (state.openConstraintsSceneId === key) details.open = true;
      els.sceneConstraintsList.appendChild(details);
    }
    renderShotConstraintsSummary();
    refreshActionStates();
    if (pendingSceneId != null) {
      const target = [...els.sceneConstraintsList.querySelectorAll("[data-scene-constraints-id]")].find(
        (item) => item.dataset.sceneConstraintsId === String(pendingSceneId),
      );
      if (target) target.scrollIntoView({ block: "start" });
    }
  }

  async function loadProjectConstraints() {
    if (state.selectedProjectId == null) {
      renderSceneConstraints();
      return;
    }
    if (state.projectConstraintsLoaded || state.projectConstraintsLoading) {
      renderSceneConstraints();
      return;
    }
    const projectId = state.selectedProjectId;
    state.projectConstraintsLoading = true;
    renderSceneConstraints();
    const taskId = startTask("Loading project constraints");
    try {
      const data = await api(`/projects/${projectId}/constraints`);
      if (!sameId(state.selectedProjectId, projectId)) {
        endTask(true, "Project selection changed", undefined, taskId);
        return;
      }
      state.projectConstraints = data;
      state.projectConstraintsLoaded = true;
      fillConstraintForm(els.projectConstraintsForm, data);
      renderSceneConstraints();
      endTask(true, "Project constraints loaded", undefined, taskId);
    } catch (error) {
      failTask(error, taskId);
    } finally {
      if (sameId(state.selectedProjectId, projectId)) state.projectConstraintsLoading = false;
      refreshActionStates();
    }
  }

  async function ensureSceneConstraintsLoaded(sceneId) {
    const key = String(sceneId);
    if (state.sceneConstraintsLoaded[key]) {
      return state.sceneEffectiveConstraints[key];
    }
    if (state.sceneConstraintsLoading[key]) {
      return state.sceneConstraintsLoading[key];
    }
    if (state.selectedProjectId == null) {
      refreshActionStates();
      return null;
    }
    const pendingLoad = fetchSceneConstraints(sceneId);
    state.sceneConstraintsLoading[key] = pendingLoad;
    try {
      return await pendingLoad;
    } finally {
      delete state.sceneConstraintsLoading[key];
    }
  }

  async function fetchSceneConstraints(sceneId) {
    const key = String(sceneId);
    const projectId = state.selectedProjectId;
    const scene = state.scenes.find((item) => sameId(item.id, sceneId));
    const sceneNumber = scene?.scene_number ?? sceneId;
    const taskId = startTask(`Loading constraints for scene ${sceneNumber}`);
    try {
      const projectData = state.projectConstraints ?? (await api(`/projects/${projectId}/constraints`));
      if (!sameId(state.selectedProjectId, projectId)) {
        endTask(true, "Project selection changed", undefined, taskId);
        return null;
      }
      if (!state.projectConstraintsLoaded) {
        state.projectConstraints = projectData;
        state.projectConstraintsLoaded = true;
        fillConstraintForm(els.projectConstraintsForm, projectData);
      }
      const sceneData = await api(`/projects/${projectId}/scenes/${sceneId}/constraints`);
      if (!sameId(state.selectedProjectId, projectId)) {
        endTask(true, "Project selection changed", undefined, taskId);
        return null;
      }
      state.sceneEffectiveConstraints[key] = sceneData;
      state.sceneConstraintsLoaded[key] = true;
      renderShotConstraintsSummary();
      endTask(true, `Scene ${sceneNumber} constraints loaded`, undefined, taskId);
      return sceneData;
    } catch (error) {
      failTask(error, taskId);
      return null;
    } finally {
      refreshActionStates();
    }
  }

  async function loadSceneConstraintsForm(detailsEl, sceneId) {
    const key = String(sceneId);
    if (state.sceneConstraintsLoaded[key]) {
      const form = detailsEl.querySelector("[data-constraint-form]");
      if (form) fillConstraintForm(form, state.sceneEffectiveConstraints[key]);
      return;
    }
    const sceneData = await ensureSceneConstraintsLoaded(sceneId);
    if (!sceneData) return;
    const form = detailsEl.querySelector("[data-constraint-form]");
    if (form) fillConstraintForm(form, sceneData);
    refreshActionStates();
  }

  async function saveProjectConstraints(confirm) {
    if (state.selectedProjectId == null) return;
    const projectId = state.selectedProjectId;
    state.projectConstraintSaveInProgress = true;
    refreshActionStates();
    const taskId = startTask("Saving project constraints");
    try {
      const data = await api(
        `/projects/${projectId}/constraints`,
        jsonRequest("PUT", serializeConstraintForm(els.projectConstraintsForm, confirm)),
      );
      if (!sameId(state.selectedProjectId, projectId)) {
        endTask(true, "Project selection changed", undefined, taskId);
        return;
      }
      state.projectConstraints = data;
      state.projectConstraintsLoaded = true;
      state.sceneConstraintsLoaded = {};
      state.sceneEffectiveConstraints = {};
      state.shotsLoadedFor = null;
      fillConstraintForm(els.projectConstraintsForm, data);
      renderSceneConstraints();
      endTask(true, "Project constraints saved", undefined, taskId);
    } catch (error) {
      failTask(error, taskId);
    } finally {
      if (sameId(state.selectedProjectId, projectId)) state.projectConstraintSaveInProgress = false;
      refreshActionStates();
    }
  }

  async function saveSceneConstraintForm(scene, formElement) {
    if (state.selectedProjectId == null || !formElement) return;
    const key = String(scene.id);
    const projectId = state.selectedProjectId;
    state.sceneConstraintSaveInProgress = key;
    refreshActionStates();
    const taskId = startTask(`Saving constraints for scene ${scene.scene_number ?? scene.id}`);
    try {
      const data = await api(
        `/projects/${projectId}/scenes/${scene.id}/constraints`,
        jsonRequest("PUT", serializeConstraintForm(formElement)),
      );
      if (!sameId(state.selectedProjectId, projectId)) {
        endTask(true, "Project selection changed", undefined, taskId);
        return;
      }
      state.shotsLoadedFor = null;
      state.sceneEffectiveConstraints[key] = data;
      state.sceneConstraintsLoaded[key] = true;
      fillConstraintForm(formElement, data);
      const project = state.projectConstraints;
      project.scene_overrides = asArray(project.scene_overrides).filter(item => !sameId(item.scene_id, scene.id));
      if (sceneOverrideFields(data).length) {
        project.scene_overrides.push({ scene_id: scene.id, scene_number: scene.scene_number, screenplay_id: state.selectedScreenplayId, overrides: data.overrides });
      }
      renderOverrideReview(project);
      endTask(true, `Scene ${scene.scene_number ?? scene.id} constraints saved`, undefined, taskId);
    } catch (error) {
      failTask(error, taskId);
    } finally {
      if (String(state.sceneConstraintSaveInProgress) === key) state.sceneConstraintSaveInProgress = null;
      refreshActionStates();
    }
  }

  async function saveSceneConstraints(scene) {
    const key = String(scene.id);
    const formElement = [...els.sceneConstraintsList.querySelectorAll("[data-constraint-form='scene']")].find(
      (form) => form.dataset.sceneId === key,
    );
    if (!formElement) {
      showError("Open the scene constraints form before saving.");
      return;
    }
    await saveSceneConstraintForm(scene, formElement);
  }

  async function consumeSse(response, { onProgress, onComplete, onError } = {}) {
    if (!response.ok) {
      let message = `HTTP ${response.status}`;
      try {
        const data = await response.json();
        if (data?.detail) message = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
      } catch (error) {
        message = `HTTP ${response.status}`;
      }
      throw new Error(message);
    }
    if (!response.body) throw new Error("Streaming response has no body.");

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    const processFrame = (raw) => {
      const normalized = raw.replace(/\r\n/g, "\n").trim();
      if (!normalized) return;
      const lines = normalized.split("\n");
      const eventType = lines.find((line) => line.startsWith("event:"))?.slice(6).trim() || "message";
      const dataLines = lines.filter((line) => line.startsWith("data:"));
      if (!dataLines.length) return;
      let data;
      try {
        data = JSON.parse(dataLines.map((line) => line.slice(5).trim()).join("\n"));
      } catch (error) {
        throw new Error("The stream returned invalid JSON.");
      }
      if (eventType === "progress" && onProgress) onProgress(data);
      if (eventType === "complete" && onComplete) onComplete(data);
      if (eventType === "error") {
        const message = data.message || "Stream request failed.";
        if (onError) onError(message);
        throw new Error(message);
      }
    };

    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        buffer = buffer.replace(/\r\n/g, "\n");
        const frames = buffer.split("\n\n");
        buffer = frames.pop() || "";
        for (const raw of frames) processFrame(raw);
      }
      buffer += decoder.decode();
      processFrame(buffer);
    } finally {
      reader.releaseLock();
    }
  }

  function resetShotState() {
    state.selectionVersion++;
    const dialog = $("#replacement-dialog");
    if (dialog.open) dialog.close("cancel");
    state.shotsByScene = {};
    state.shotWarningsByScene = {};
    state.sceneConstraintsLoaded = {};
    state.sceneEffectiveConstraints = {};
    state.sceneConstraintsLoading = {};
    state.shotsLoadedFor = null;
    state.shotEditingId = null;
    state.shotActionInProgress = null;
    state.pendingConstraintsSceneId = null;
    state.openConstraintsSceneId = null;
    els.shotSceneList.textContent = "";
    renderWarnings(els.shotWarnings, []);
  }

  function confirmReplacement(scenes) {
    const dialog = $("#replacement-dialog");
    const list = $("#replacement-scenes");
    list.replaceChildren();
    for (const scene of scenes) {
      const row = document.createElement("li");
      row.innerHTML = `<span>Scene <b>${escapeHtml(scene.scene_number)}</b></span>
        <span><b>${escapeHtml(scene.edited_count)}</b> edited</span>
        <span><b>${escapeHtml(scene.unknown_count)}</b> unknown history</span>`;
      list.append(row);
    }
    dialog.returnValue = "cancel";
    dialog.showModal();
    list.scrollTop = 0;
    return new Promise((resolve) => {
      dialog.addEventListener("close", () => resolve(dialog.returnValue === "replace"), { once: true });
    });
  }

  function reviewProjectSettings() {
    goToTab("constraints");
    els.projectConstraints.open = true;
    els.projectConstraints.querySelector("summary").focus();
  }

  async function prepareGeneration(scene, replaceExisting, trigger) {
    if (state.preparingGeneration || state.shotGenerationInProgress || state.activeShotSceneId != null || state.shotsLoading) return;
    if (!state.projectConstraints?.confirmed || state.settingsDirty) {
      reviewProjectSettings();
      return;
    }
    const screenplay = state.screenplays.find((item) => sameId(item.id, state.selectedScreenplayId));
    if (!screenplay || !state.scenes.length) return;
    const selection = state.selectionVersion;
    const payload = { replace_existing: replaceExisting };
    state.preparingGeneration = true;
    refreshActionStates();
    try {
      if (replaceExisting) {
        const scope = scene ? { scene_id: scene.id } : { screenplay_id: screenplay.id };
        const preview = await api("/shots/replacement-preview", jsonRequest("POST", scope));
        if (selection !== state.selectionVersion) return;
        if (!Array.isArray(preview?.scenes) || !preview.snapshot_id) throw new Error("Could not verify drafts. Refresh and try again.");
        if (preview.scenes.length) {
          if (!await confirmReplacement(preview.scenes)) return;
          payload.confirmed_snapshot_id = preview.snapshot_id;
        }
      }
      if (selection !== state.selectionVersion) return;
      if (scene) await runSceneGeneration(scene, payload, selection);
      else await runBatchGeneration(screenplay, payload, selection);
    } catch (error) {
      if (selection === state.selectionVersion) showError(error.message);
    } finally {
      state.preparingGeneration = false;
      refreshActionStates();
      if (selection === state.selectionVersion && trigger.isConnected) trigger.focus();
    }
  }

  async function runSceneGeneration(scene, payload, selection) {
    const key = String(scene.id);
    state.activeShotSceneId = key;
    state.shotEditingId = null;
    refreshActionStates();
    const taskId = startTask(`Generating shots for scene ${scene.scene_number ?? scene.id}`);
    try {
      updateTask(10, "Sending scene to the shot generator…", taskId);
      const data = await api(
        "/shots/generate",
        jsonRequest("POST", { scene_id: scene.id, ...payload }),
      );
      if (selection !== state.selectionVersion) {
        endTask(true, "Screenplay selection changed", undefined, taskId);
        return;
      }
      state.shotsByScene[key] = asArray(data.shots);
      state.shotWarningsByScene[key] = asArray(data.warnings);
      state.shotsLoadedFor = state.selectedScreenplayId;
      updateTask(100, "Shots generated.", taskId);
      renderShotScenes();
      endTask(true, `Shots generated for scene ${scene.scene_number ?? scene.id}`, undefined, taskId);
    } catch (error) {
      failTask(error, taskId);
    } finally {
      if (String(state.activeShotSceneId) === key) state.activeShotSceneId = null;
      refreshActionStates();
    }
  }

  async function runBatchGeneration(screenplay, payload, selection) {
    state.shotGenerationInProgress = true;
    state.shotEditingId = null;
    state.shotActionInProgress = null;
    refreshActionStates();
    const taskId = startTask(`Generating shots for all scenes in “${screenplay.filename}”`);
    let completed = false;
    try {
      const response = await fetch(`/screenplays/${screenplay.id}/generate-shots-stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      await consumeSse(response, {
        onProgress: (data) => updateTask(data.percent ?? null, data.detail || data.step || "", taskId),
        onComplete: (data) => {
          if (selection !== state.selectionVersion) {
            endTask(true, "Screenplay selection changed", undefined, taskId);
            completed = true;
            return;
          }
          const nextWarnings = {};
          const collectiveWarnings = [];
          for (const plan of asArray(data.plans)) {
            const key = String(plan.scene_id);
            state.shotsByScene[key] = asArray(plan.shots);
            nextWarnings[key] = asArray(plan.warnings);
            const scene = state.scenes.find((item) => sameId(item.id, plan.scene_id));
            const sceneNumber = scene?.scene_number ?? plan.scene_number ?? key;
            collectiveWarnings.push(...asArray(plan.warnings).map((warning) => `Scene ${sceneNumber}: ${warning}`));
          }
          state.shotWarningsByScene = nextWarnings;
          state.shotsLoadedFor = screenplay.id;
          updateTask(100, "Shots generated.", taskId);
          renderShotScenes();
          renderWarnings(els.shotWarnings, collectiveWarnings);
          endTask(true, "Shots generated for all scenes", undefined, taskId);
          completed = true;
        },
      });
      if (!completed) throw new Error("Shot generation ended before completion. Review saved shots before retrying.");
    } catch (error) {
      const message = failTask(error, taskId);
      if (selection === state.selectionVersion) {
        state.shotGenerationInProgress = false;
        state.shotsLoadedFor = null;
        await loadShotsForScenes();
        if (selection === state.selectionVersion) showError(message);
      }
    } finally {
      state.shotGenerationInProgress = false;
      refreshActionStates();
    }
  }

  async function runDetection(sp) {
    await runLlmAction(sp, `/screenplays/${sp.id}/detect-scenes`, "Scene detection complete");
  }

  async function runFullPipeline(sp) {
    if (state.pipelineInProgress) return;
    state.pipelineInProgress = true;
    refreshActionStates();
    const taskId = startTask(`Running full pipeline for “${sp.filename}”`);
    let completed = false;
    try {
      const response = await fetch(`/screenplays/${sp.id}/full-pipeline-stream?generate_shots=false`, { method: "POST" });
      await consumeSse(response, {
        onProgress: (data) => updateTask(data.percent ?? null, data.detail || data.step || "", taskId),
        onComplete: (data) => {
          if (sameId(state.selectedScreenplayId, sp.id)) {
            state.scenes = asArray(data.scenes);
            state.scenesLoadedFor = sp.id;
            state.screenplaysLoadingFor = null;
            if (data.screenplay) {
              const index = state.screenplays.findIndex((item) => sameId(item.id, sp.id));
              if (index !== -1) state.screenplays[index] = data.screenplay;
            }
            resetShotState();
            renderScreenplays();
            renderScenes();
            renderScreenplayMeta();
            renderShotScenes();
          }
          updateTask(100, "Pipeline complete.", taskId);
          endTask(true, "Full pipeline complete", undefined, taskId);
          completed = true;
        },
        onError: (message) => {
          endTask(false, message, undefined, taskId);
          showError(message);
        },
      });
      if (!completed) endTask(true, "Full pipeline complete", undefined, taskId);
    } catch (error) {
      failTask(error, taskId);
    } finally {
      state.pipelineInProgress = false;
      refreshActionStates();
    }
  }

  async function runLlmAction(sp, path, doneText) {
    const taskId = startTask(`Running ${doneText.toLowerCase()} for “${sp.filename}”`);
    try {
      updateTask(25, "Sending request…", taskId);
      const data = await api(path, { method: "POST" });
      if (sameId(state.selectedScreenplayId, sp.id)) {
        state.scenes = asArray(data.scenes);
        state.scenesLoadedFor = sp.id;
        resetShotState();
        renderScenes();
        renderShotScenes();
        const index = state.screenplays.findIndex((item) => sameId(item.id, sp.id));
        if (index !== -1) {
          const refreshed = await api(`/screenplays/${sp.id}`);
          state.screenplays[index] = refreshed;
          renderScreenplays();
          renderScreenplayMeta();
        }
      }
      updateTask(100, doneText, taskId);
      endTask(true, doneText, undefined, taskId);
    } catch (error) {
      failTask(error, taskId);
    }
  }

  async function analyzeScreenplay(sp) {
    const taskId = startTask(`Analyzing “${sp.filename}”`);
    try {
      updateTask(30, "Extracting screenplay metadata…", taskId);
      const data = await api(`/screenplays/${sp.id}/analyze`, { method: "POST" });
      const index = state.screenplays.findIndex((item) => sameId(item.id, data.id));
      if (index !== -1) state.screenplays[index] = data;
      renderScreenplays();
      renderScreenplayMeta();
      updateTask(100, "Screenplay analysis complete.", taskId);
      endTask(true, "Screenplay analysis complete", undefined, taskId);
    } catch (error) {
      failTask(error, taskId);
    }
  }

  async function analyzeScene(scene) {
    const taskId = startTask(`Analyzing scene ${scene.scene_number ?? scene.id}`);
    try {
      updateTask(30, "Extracting scene structure…", taskId);
      const data = await api(`/scenes/${scene.id}/analyze`, { method: "POST" });
      const index = state.scenes.findIndex((item) => sameId(item.id, data.id));
      if (index !== -1) state.scenes[index] = data;
      renderScenes();
      updateTask(100, "Scene analysis complete.", taskId);
      endTask(true, `Scene ${scene.scene_number ?? scene.id} analysis complete`, undefined, taskId);
    } catch (error) {
      failTask(error, taskId);
    }
  }

  async function selectProject(id) {
    const projectKey = String(id);
    if (sameId(state.selectedProjectId, id) && state.screenplaysLoadedFor === projectKey) {
      renderProjects();
      renderScreenplays();
      renderScreenplayMeta();
      renderScenes();
      renderShotScenes();
      renderSceneConstraints();
      refreshActionStates();
      return;
    }
    if (state.screenplaysLoadingFor === projectKey) return;
    state.selectedProjectId = id;
    state.screenplays = [];
    state.selectedScreenplayId = null;
    state.scenes = [];
    state.scenesLoadedFor = null;
    state.screenplaysLoadedFor = null;
    state.screenplaysLoadingFor = projectKey;
    state.projectConstraints = null;
    state.projectConstraintsLoaded = false;
    state.sceneConstraintsLoaded = {};
    state.sceneEffectiveConstraints = {};
    state.projectConstraintsLoading = false;
    state.projectConstraintSaveInProgress = false;
    resetShotState();
    fillConstraintForm(els.projectConstraintsForm, {});
    const project = state.projects.find((item) => sameId(item.id, id));
    els.screenplayNote.textContent = project ? `Screenplays in “${project.name}”.` : "Select a project first.";
    renderProjects();
    renderScreenplays();
    renderScreenplayMeta();
    renderScenes();
    renderShotScenes();
    renderSceneConstraints();
    const taskId = startTask(`Loading screenplays for “${project?.name || "project"}”`);
    try {
      const data = await api(`/screenplays/projects/${id}`);
      if (!sameId(state.selectedProjectId, id)) {
        endTask(true, "Project selection changed", undefined, taskId);
        return;
      }
      state.screenplays = asArray(data);
      state.screenplaysLoadedFor = projectKey;
      renderScreenplays();
      endTask(true, "Screenplays loaded", undefined, taskId);
    } catch (error) {
      if (sameId(state.selectedProjectId, id)) {
        state.screenplays = [];
        renderScreenplays();
        failTask(error, taskId);
      } else {
        endTask(true, "Project selection changed", undefined, taskId);
      }
    } finally {
      if (state.screenplaysLoadingFor === projectKey) state.screenplaysLoadingFor = null;
      renderScreenplays();
      refreshActionStates();
    }
  }

  async function selectScreenplay(id) {
    const screenplayKey = String(id);
    if (sameId(state.selectedScreenplayId, id) && state.scenesLoadedFor === screenplayKey) {
      renderScreenplays();
      renderScreenplayMeta();
      renderScenes();
      renderShotScenes();
      refreshActionStates();
      return;
    }
    if (state.scenesLoading && sameId(state.selectedScreenplayId, id)) return;
    state.selectedScreenplayId = id;
    state.scenes = [];
    state.scenesLoadedFor = null;
    state.scenesLoading = true;
    state.shotsLoadedFor = null;
    resetShotState();
    const screenplay = state.screenplays.find((item) => sameId(item.id, id));
    els.sceneNote.textContent = screenplay ? `Scenes detected in “${screenplay.filename}”.` : "Select a screenplay to see its detected scenes.";
    renderScreenplays();
    renderScreenplayMeta();
    renderScenes();
    renderShotScenes();
    const taskId = startTask(`Loading scenes from “${screenplay?.filename || "screenplay"}”`);
    try {
      const data = await api(`/screenplays/${id}/scenes`);
      if (!sameId(state.selectedScreenplayId, id)) {
        endTask(true, "Screenplay selection changed", undefined, taskId);
        return;
      }
      state.scenes = asArray(data.scenes);
      state.scenesLoadedFor = screenplayKey;
      els.sceneNote.textContent = `${data.total_scenes ?? state.scenes.length} scene${(data.total_scenes ?? state.scenes.length) === 1 ? "" : "s"} detected${screenplay ? ` in “${screenplay.filename}”` : ""}.`;
      renderScenes();
      renderShotScenes();
      endTask(true, "Scenes loaded", undefined, taskId);
    } catch (error) {
      if (sameId(state.selectedScreenplayId, id)) {
        state.scenes = [];
        renderScenes();
        renderShotScenes();
        failTask(error, taskId);
      } else {
        endTask(true, "Screenplay selection changed", undefined, taskId);
      }
    } finally {
      if (sameId(state.selectedScreenplayId, id)) state.scenesLoading = false;
      renderScenes();
      renderShotScenes();
      refreshActionStates();
      if (state.activeTab === "shots") void loadShotsForScenes();
      if (state.activeTab === "constraints") {
        void loadProjectConstraints();
      }
    }
  }

  async function loadProjects() {
    const taskId = startTask("Loading projects");
    try {
      const data = await api("/projects");
      state.projects = asArray(data);
      renderProjects();
      if (state.projects.length === 1 && !sameId(state.selectedProjectId, state.projects[0].id)) {
        await selectProject(state.projects[0].id);
      }
      endTask(true, "Projects loaded", undefined, taskId);
    } catch (error) {
      renderProjects();
      els.projectEmpty.textContent = "Could not load projects.";
      failTask(error, taskId);
    } finally {
      refreshActionStates();
    }
  }

  async function onProjectCreate(event) {
    event.preventDefault();
    const name = els.projectName.value.trim();
    if (!name) return;
    const description = els.projectDesc.value.trim() || null;
    const button = els.projectForm.querySelector("button[type='submit']");
    setActionState(button, false, "Creating project…");
    const taskId = startTask(`Creating project “${name}”`);
    try {
      await api("/projects", jsonRequest("POST", { name, description }));
      els.projectName.value = "";
      els.projectDesc.value = "";
      await loadProjects();
      const created = [...state.projects].reverse().find((project) => project.name === name);
      if (created) {
        await selectProject(created.id);
        goToTab("script");
      }
      endTask(true, "Project created", undefined, taskId);
    } catch (error) {
      failTask(error, taskId);
    } finally {
      setActionState(button, true);
      refreshActionStates();
    }
  }

  async function onUpload(event) {
    event.preventDefault();
    const file = els.screenplayFile.files[0];
    if (state.selectedProjectId == null || !file) return;
    const projectId = state.selectedProjectId;
    const formData = new FormData();
    formData.append("file", file);
    setActionState(els.uploadBtn, false, "Uploading screenplay…");
    const taskId = startTask(`Uploading “${file.name}”`);
    try {
      updateTask(15, "Uploading screenplay…", taskId);
      const data = await api(`/screenplays/projects/${projectId}/upload`, {
        method: "POST",
        body: formData,
      });
      if (!sameId(state.selectedProjectId, projectId)) {
        endTask(true, "Project selection changed", undefined, taskId);
        return;
      }
      state.screenplays.push(data);
      state.screenplaysLoadedFor = String(projectId);
      els.screenplayFile.value = "";
      if (els.filePicker) els.filePicker.textContent = "Choose screenplay…";
      await selectScreenplay(data.id);
      goToTab("scenes");
      updateTask(100, "Upload complete.", taskId);
      endTask(true, "Screenplay uploaded", undefined, taskId);
    } catch (error) {
      failTask(error, taskId);
    } finally {
      setActionState(els.uploadBtn, true);
      refreshActionStates();
    }
  }

  function renderHealth(data) {
    const llm = data?.llm ?? {};
    const embeddings = data?.embeddings ?? {};
    els.healthText.textContent = `${llm.provider || "unknown"} — ${llm.model || "unknown model"}`;
    if (embeddings.provider && embeddings.provider !== "ollama") els.healthText.textContent += ` · embeddings: ${embeddings.provider}`;
    if (llm.provider) els.llmProvider.value = llm.provider;
    if (embeddings.provider) els.embedProvider.value = embeddings.provider;
    els.healthChip.classList.add("is-ok");
    els.healthChip.classList.remove("is-error");
    state.health = data;
  }

  async function loadHealth() {
    const taskId = startTask("Checking provider health");
    try {
      const data = await api("/health");
      renderHealth(data);
      endTask(true, "Provider health checked", undefined, taskId);
    } catch (error) {
      els.healthText.textContent = "health check failed";
      els.healthChip.classList.remove("is-ok");
      els.healthChip.classList.add("is-error");
      failTask(error, taskId);
    }
  }

  async function switchProvider(which, value) {
    const taskId = startTask(`Switching ${which === "llm" ? "LLM" : "embedding"} provider`);
    try {
      const body = which === "llm" ? { llm_provider: value } : { embedding_provider: value };
      const status = await api("/providers", jsonRequest("POST", body));
      renderHealth(status);
      endTask(true, "Provider updated", undefined, taskId);
    } catch (error) {
      failTask(error, taskId);
    }
  }

  async function pingProviders() {
    const taskId = startTask("Pinging providers");
    setActionState(els.pingBtn, false, "Pinging providers…");
    els.pingBtn.textContent = "Pinging…";
    try {
      const data = await api("/providers/ping", { method: "POST" });
      const errors = [];
      const latencies = [];
      if (data.llm.latency_ms != null) latencies.push(`LLM ${data.llm.latency_ms}ms`);
      else errors.push(`LLM: ${data.llm.error || "failed"}`);
      if (data.embeddings.latency_ms != null) latencies.push(`embeddings ${data.embeddings.latency_ms}ms`);
      else errors.push(`embeddings: ${data.embeddings.error || "failed"}`);
      if (state.health) renderHealth(state.health);
      if (latencies.length) els.healthText.textContent += ` · ping ${latencies.join(" · ")}`;
      els.healthChip.classList.toggle("is-ok", !errors.length);
      if (errors.length) {
        const message = `Ping failed — ${errors.join(" · ")}`;
        endTask(false, message, undefined, taskId);
        showError(message);
      } else {
        endTask(true, "Providers responded", undefined, taskId);
      }
    } catch (error) {
      failTask(error, taskId);
    } finally {
      setActionState(els.pingBtn, true);
      els.pingBtn.textContent = "Ping";
    }
  }

  function goToTab(name, options = {}) {
    const target = STAGES.includes(name) ? name : "script";
    state.activeTab = target;
    for (const tab of $$(".stage")) {
      const active = tab.dataset.tab === target;
      tab.classList.toggle("is-active", active);
      tab.setAttribute("aria-selected", String(active));
      tab.tabIndex = active ? 0 : -1;
    }
    for (const panel of $$("[data-tab-panel]")) {
      const active = panel.dataset.tabPanel === target;
      panel.classList.toggle("is-active", active);
      panel.hidden = !active;
      panel.setAttribute("aria-hidden", String(!active));
    }
    if (options.syncHash !== false) {
      const hash = `#/${target}`;
      if (window.location.hash !== hash) {
        if (options.replace) window.history.replaceState(null, "", hash);
        else window.location.hash = hash;
      }
    }
    if (target === "script") {
      renderScreenplayMeta();
    } else if (target === "scenes") {
      renderScenes();
    } else if (target === "shots") {
      renderShotScenes();
      void loadProjectConstraints();
      void loadShotsForScenes();
    } else if (target === "constraints") {
      renderSceneConstraints();
      void loadProjectConstraints();
    }
    refreshActionStates();
  }

  async function loadShotsForScenes() {
    if (state.shotGenerationInProgress) return;
    if (state.selectedScreenplayId == null || state.scenes.length === 0) {
      renderShotScenes();
      return;
    }
    if (state.shotsLoadedFor != null && sameId(state.shotsLoadedFor, state.selectedScreenplayId) && !state.shotsLoading) {
      renderShotScenes();
      return;
    }
    const screenplayId = state.selectedScreenplayId;
    const scenes = [...state.scenes];
    state.shotsLoading = true;
    state.shotsByScene = {};
    state.shotWarningsByScene = {};
    renderShotScenes();
    refreshActionStates();
    const taskId = startTask("Loading existing shots");
    let firstError = null;
    try {
      for (const scene of scenes) {
        const data = await api(`/scenes/${scene.id}/shots`);
        if (!sameId(state.selectedScreenplayId, screenplayId)) {
          endTask(true, "Screenplay selection changed", undefined, taskId);
          return;
        }
        state.shotsByScene[String(scene.id)] = asArray(data);
      }
      state.shotsLoadedFor = screenplayId;
      updateTask(100, "Shots loaded.", taskId);
      endTask(true, "Shots loaded", undefined, taskId);
    } catch (error) {
      firstError = error instanceof Error ? error.message : String(error);
      if (sameId(state.selectedScreenplayId, screenplayId)) {
        failTask(error, taskId);
      } else {
        endTask(true, "Screenplay selection changed", undefined, taskId);
      }
    } finally {
      state.shotsLoading = false;
      if (sameId(state.selectedScreenplayId, screenplayId)) {
        renderShotScenes();
        if (firstError) els.shotEmpty.hidden = false;
      }
      refreshActionStates();
    }
  }

  hydrateActivity();
  els.projectForm.addEventListener("submit", onProjectCreate);
  els.uploadForm.addEventListener("submit", onUpload);
  $("#project-fields").innerHTML = constraintGridMarkup();
  fillConstraintForm(els.projectConstraintsForm, {});
  $("#panel-constraints").addEventListener("change", ({ target }) => {
    if (target.dataset.limit) {
      target.form.querySelector(`[data-options="${target.dataset.limit}"]`).hidden = target.value !== "restricted";
    }
    if (target.dataset.overrideField) syncOverride(target.form, target);
    if (target.form === els.projectConstraintsForm) {
      state.settingsDirty = true;
      refreshActionStates();
      $("#constraint-review").textContent = "Unsaved changes. Confirm settings to use them for generation.";
    }
  });
  $("#no-restrictions").addEventListener("click", () => {
    state.settingsDirty = true;
    refreshActionStates();
    for (const field of LIST_FIELDS) fillField(els.projectConstraintsForm, field, []);
    for (const field of BOOLEAN_CONSTRAINT_FIELDS) fillField(els.projectConstraintsForm, field, true);
    $("#constraint-review").textContent = "Both angles allowed. Lenses and movement unrestricted. Confirm to save.";
  });
  els.projectConstraintsForm.addEventListener("submit", (event) => {
    event.preventDefault();
    void saveProjectConstraints(event.submitter?.id === "confirm-project-constraints");
  });
  els.btnContinueToShots.addEventListener("click", () => goToTab("shots"));
  els.btnGenerateAll.addEventListener("click", () => void prepareGeneration(null, els.batchReplace.checked, els.btnGenerateAll));
  els.llmProvider.addEventListener("change", (event) => void switchProvider("llm", event.target.value));
  els.embedProvider.addEventListener("change", (event) => void switchProvider("embeddings", event.target.value));
  els.pingBtn.addEventListener("click", () => void pingProviders());
  els.screenplayFile.addEventListener("change", () => {
    const file = els.screenplayFile.files[0];
    if (els.filePicker) els.filePicker.textContent = file ? file.name : "Choose screenplay…";
  });
  for (const tab of $$(".stage")) {
    tab.addEventListener("click", () => goToTab(tab.dataset.tab));
  }
  els.stageRail?.addEventListener("keydown", (event) => {
    if (!["ArrowRight", "ArrowLeft", "Home", "End"].includes(event.key)) return;
    const stages = $$(".stage");
    const current = stages.indexOf(document.activeElement);
    if (current === -1) return;
    event.preventDefault();
    let next = current;
    if (event.key === "ArrowRight") next = (current + 1) % stages.length;
    if (event.key === "ArrowLeft") next = (current - 1 + stages.length) % stages.length;
    if (event.key === "Home") next = 0;
    if (event.key === "End") next = stages.length - 1;
    stages[next].focus();
    goToTab(stages[next].dataset.tab);
  });
  els.activityToggle?.addEventListener("click", () => setActivityDrawer(!state.activityDrawerOpen));
  els.activityClose?.addEventListener("click", () => setActivityDrawer(false));
  els.activityScrim?.addEventListener("click", () => setActivityDrawer(false));
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && state.activityDrawerOpen) setActivityDrawer(false);
  });
  window.addEventListener("hashchange", () => {
    const target = stageFromHash() || "script";
    if (target !== state.activeTab) goToTab(target, { syncHash: false });
  });
  els.settingsToggle.addEventListener("click", () => {
    const open = els.settingsPanel.hidden;
    els.settingsPanel.hidden = !open;
    els.settingsToggle.setAttribute("aria-expanded", String(open));
  });
  els.btnDetect.addEventListener("click", () => {
    const screenplay = state.screenplays.find((item) => sameId(item.id, state.selectedScreenplayId));
    if (screenplay) void runDetection(screenplay);
  });
  els.btnFullPipeline.addEventListener("click", () => {
    const screenplay = state.screenplays.find((item) => sameId(item.id, state.selectedScreenplayId));
    if (screenplay) void runFullPipeline(screenplay);
  });

  renderProjects();
  renderScreenplays();
  renderScreenplayMeta();
  renderScenes();
  renderShotScenes();
  renderSceneConstraints();
  refreshActionStates();
  goToTab(stageFromHash() || "script", { replace: true });
  void loadProjects();
  void loadHealth();
})();
