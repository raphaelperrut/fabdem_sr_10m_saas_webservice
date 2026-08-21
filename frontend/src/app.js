import { createApiClient } from "./api-client.js";
import { loadRuntimeConfig } from "./config.js";
import {
  findJsonArtifact,
  findPreviewArtifact,
  renderErrorState,
  renderJobTimeline,
  renderResultArtifacts,
  renderUploadForm,
  renderWarnings,
} from "./components.js";

const POLL_INTERVAL_MS = 3000;
const ACTIVE_JOB_STORAGE_KEY = "dtm_sr.active_job_id";

const state = {
  config: loadRuntimeConfig(),
  isSubmitting: false,
  job: null,
  artifacts: null,
  metadata: null,
  qaReport: null,
  previewObjectUrl: null,
  isCancelingJob: false,
  isRetryingJob: false,
  cleanupResult: null,
  isCleaningTemporaryFiles: false,
  autoSaveOutputs: false,
  outputDirectoryHandle: null,
  outputDirectoryName: "",
  autoSaveStatus: "",
  isAutoSavingOutputs: false,
  autoSavedJobId: null,
  error: null,
  pollHandle: null,
};

let apiClient = buildApiClient();

const uploadRoot = document.querySelector("#upload-root");
const timelineRoot = document.querySelector("#timeline-root");
const resultRoot = document.querySelector("#result-root");
const errorRoot = document.querySelector("#error-root");

let uploadFormRendered = false;

render();
restoreTrackedJob();

function buildApiClient() {
  return createApiClient(state.config.apiBaseUrl, state.config.apiToken);
}

function render() {
  if (!uploadFormRendered) {
    renderUploadForm(uploadRoot, state);
    attachUploadHandler();
    uploadFormRendered = true;
  }
  renderJobTimeline(timelineRoot, state.job, {
    isCanceling: state.isCancelingJob,
    isRetrying: state.isRetryingJob,
  });
  renderResultArtifacts(resultRoot, state.artifacts, apiClient, {
    metadata: state.metadata,
    qaReport: state.qaReport,
    previewUrl: state.previewObjectUrl,
    cleanupResult: state.cleanupResult,
    isCleaningTemporaryFiles: state.isCleaningTemporaryFiles,
    autoSave: {
      canChooseDirectory: Boolean(window.showDirectoryPicker),
      isEnabled: state.autoSaveOutputs,
      directoryName: state.outputDirectoryName,
      status: state.autoSaveStatus,
      isSaving: state.isAutoSavingOutputs,
    },
  });
  renderErrorState(errorRoot, state.error);
  attachCancelHandler();
  attachRetryHandler();
  attachDownloadHandlers();
  attachAutoSaveHandlers();
  attachCleanupHandler();
}

function attachRetryHandler() {
  const button = document.querySelector("[data-retry-job]");
  if (!button || !state.job?.job_id) return;

  button.addEventListener("click", async () => {
    state.isRetryingJob = true;
    state.error = null;
    render();
    try {
      state.job = await apiClient.retryJob(state.job.job_id);
      state.artifacts = null;
      startPolling(state.job.job_id);
    } catch (error) {
      state.error = error;
    } finally {
      state.isRetryingJob = false;
      render();
    }
  });
}

function attachCancelHandler() {
  const button = document.querySelector("[data-cancel-job]");
  if (!button || !state.job?.job_id) return;

  button.addEventListener("click", async () => {
    state.isCancelingJob = true;
    state.error = null;
    render();

    try {
      state.job = await apiClient.cancelJob(state.job.job_id);
      if (state.job.status === "canceled") {
        stopPolling();
        state.artifacts = await apiClient.listArtifacts(state.job.job_id);
      }
    } catch (error) {
      state.error = error;
    } finally {
      state.isCancelingJob = false;
      render();
    }
  });
}

function attachUploadHandler() {
  const form = document.querySelector("#job-upload-form");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const file = document.querySelector("#raster-file").files[0];
    const referenceFile = document.querySelector("#reference-dem-file")?.files?.[0] || null;
    if (!file) return;

    state.isSubmitting = true;
    const submitButton = form.querySelector('button[type="submit"]');
    if (submitButton) {
      submitButton.disabled = true;
      submitButton.textContent = "Enviando...";
    }
    state.error = null;
    state.metadata = null;
    state.qaReport = null;
    state.cleanupResult = null;
    state.autoSaveStatus = "";
    state.autoSavedJobId = null;
    revokePreviewObjectUrl();
    render();

    try {
      const formData = new FormData(form);
      const demScaleOperation = String(
        formData.get("demScaleOperation") || "multiply",
      );

      const demScaleFactor = Number.parseInt(
        String(formData.get("demScaleFactor") || "1"),
        10,
      );

      if (!Number.isInteger(demScaleFactor) || demScaleFactor <= 0) {
        throw new Error("O fator de escala deve ser um número inteiro maior que zero.");
      }

      const demVerticalScale =
        demScaleOperation === "divide"
          ? 1 / demScaleFactor
          : demScaleFactor;
      const created = await apiClient.createJob(file, {
        referenceFile,
        sentinelTemporalStart: formData.get("sentinelTemporalStart"),
        sentinelTemporalEnd: formData.get("sentinelTemporalEnd"),
        sentinelMaxCloudCoverPercent: formData.get("sentinelMaxCloudCoverPercent"),
        demVerticalScale,
        demZeroIsNodata: formData.get("demZeroIsNodata") === "on",
      });
      state.job = {
        job_id: created.job_id,
        status: created.status,
        progress: { current_step: "queued", percent: 10 },
      };
      renderWarnings(errorRoot, created.warnings);
      startPolling(created.job_id);
    } catch (error) {
      state.error = error;
    } finally {
      state.isSubmitting = false;
      if (submitButton) {
        submitButton.disabled = false;
        submitButton.textContent = "Criar job";
      }
      render();
    }
  });
}

function attachDownloadHandlers() {
  document.querySelectorAll("[data-download-link]").forEach((link) => {
    link.addEventListener("click", async (event) => {
      event.preventDefault();
      const downloadPath = link.getAttribute("data-download-path");
      const filename = link.getAttribute("data-filename") || link.getAttribute("download");
      try {
        const download = await apiClient.downloadBlob(downloadPath);
        triggerBrowserDownload(download.blob, download.filename || filename || "artifact.bin");
      } catch (error) {
        state.error = error;
        render();
      }
    });
  });
}

function attachAutoSaveHandlers() {
  const toggle = document.querySelector("[data-auto-save-toggle]");
  const chooseButton = document.querySelector("[data-choose-output-directory]");

  if (toggle) {
    toggle.addEventListener("change", () => {
      state.autoSaveOutputs = Boolean(toggle.checked);
      if (!state.autoSaveOutputs) {
        state.autoSaveStatus = "";
      } else if (!window.showDirectoryPicker) {
        state.autoSaveStatus = "Os artifacts serao baixados automaticamente pelo navegador.";
      }
      render();
    });
  }

  if (!chooseButton) return;

  chooseButton.addEventListener("click", async () => {
    if (!window.showDirectoryPicker) {
      state.autoSaveStatus = "Escolha de pasta local indisponivel neste navegador.";
      render();
      return;
    }

    try {
      state.outputDirectoryHandle = await window.showDirectoryPicker({ mode: "readwrite" });
      state.outputDirectoryName = state.outputDirectoryHandle?.name || "pasta selecionada";
      state.autoSaveStatus = "Pasta pronta para receber os artifacts quando o job terminar.";
    } catch (error) {
      if (error?.name !== "AbortError") {
        state.error = error;
      }
    } finally {
      render();
    }
  });
}

function attachCleanupHandler() {
  const button = document.querySelector("[data-clean-temp-files]");
  if (!button) return;

  button.addEventListener("click", async () => {
    state.isCleaningTemporaryFiles = true;
    state.error = null;
    render();

    try {
      state.cleanupResult = await apiClient.cleanupTemporaryFiles();
    } catch (error) {
      state.error = error;
    } finally {
      state.isCleaningTemporaryFiles = false;
      render();
    }
  });
}

function startPolling(jobId) {
  window.localStorage.setItem(ACTIVE_JOB_STORAGE_KEY, jobId);
  stopPolling();
  state.pollHandle = window.setInterval(() => refreshJob(jobId), POLL_INTERVAL_MS);
  refreshJob(jobId);
}

function restoreTrackedJob() {
  const jobId = String(
    new URLSearchParams(window.location.search).get("job_id") ||
      window.localStorage.getItem(ACTIVE_JOB_STORAGE_KEY) ||
      "",
  ).trim();
  if (jobId) startPolling(jobId);
}

function stopPolling() {
  if (state.pollHandle) {
    window.clearInterval(state.pollHandle);
    state.pollHandle = null;
  }
}

async function refreshJob(jobId) {
  try {
    state.job = await apiClient.getJob(jobId);

    if (["succeeded", "failed", "canceled"].includes(state.job.status)) {
      stopPolling();

      window.localStorage.removeItem(ACTIVE_JOB_STORAGE_KEY);

      state.artifacts = await apiClient.listArtifacts(jobId);
      await loadResultReports(state.artifacts);

      if (state.job.status === "succeeded") {
        await autoSaveArtifactsIfEnabled(jobId, state.artifacts);
      }
    }

    render();
  } catch (error) {
    stopPolling();

    window.localStorage.removeItem(ACTIVE_JOB_STORAGE_KEY);

    state.error = error;
    render();
  }
}

async function loadResultReports(artifactsResponse) {
  const artifacts = artifactsResponse?.artifacts || [];
  const metadataArtifact = findJsonArtifact(artifacts, "metadata.json");
  const qaReportArtifact = findJsonArtifact(artifacts, "qa_report.json");
  const previewArtifact = findPreviewArtifact(artifacts);

  state.metadata = metadataArtifact
    ? await apiClient.downloadJson(metadataArtifact.links.download)
    : null;
  state.qaReport = qaReportArtifact
    ? await apiClient.downloadJson(qaReportArtifact.links.download)
    : null;
  state.previewObjectUrl = previewArtifact
    ? await loadPreviewObjectUrl(previewArtifact.links.download)
    : null;
}

async function autoSaveArtifactsIfEnabled(jobId, artifactsResponse) {
  const artifacts = autoSaveArtifactList(artifactsResponse?.artifacts || []);
  if (!state.autoSaveOutputs || !artifacts.length) return;
  if (state.autoSavedJobId === jobId) return;
  const canChooseDirectory = Boolean(window.showDirectoryPicker);
  if (canChooseDirectory && !state.outputDirectoryHandle) {
    state.autoSaveStatus = "Escolha uma pasta para salvar automaticamente os artifacts.";
    render();
    return;
  }

  state.isAutoSavingOutputs = true;
  state.autoSaveStatus = canChooseDirectory
    ? `Salvando ${artifacts.length} artifact(s) na pasta selecionada...`
    : `Baixando automaticamente ${artifacts.length} artifact(s) pelo navegador...`;
  render();

  try {
    for (const artifact of artifacts) {
      const filename = safeFilename(artifact.filename || `${artifact.artifact_id || "artifact"}.bin`);
      if (canChooseDirectory) {
        const fileHandle = await state.outputDirectoryHandle.getFileHandle(filename, { create: true });
        await apiClient.downloadToFile(artifact.links.download, fileHandle);
      } else {
        const download = await apiClient.downloadBlob(artifact.links.download);
        triggerBrowserDownload(download.blob, download.filename || filename);
      }
    }
    state.autoSavedJobId = jobId;
    state.autoSaveStatus = canChooseDirectory
      ? `${artifacts.length} artifact(s) salvos em ${state.outputDirectoryName}.`
      : `${artifacts.length} artifact(s) enviados para os downloads do navegador.`;
  } catch (error) {
    state.error = error;
    state.autoSaveStatus = "Falha ao salvar automaticamente. Os links de download continuam disponiveis.";
  } finally {
    state.isAutoSavingOutputs = false;
    render();
  }
}

async function loadPreviewObjectUrl(downloadPath) {
  revokePreviewObjectUrl();
  const download = await apiClient.downloadBlob(downloadPath);
  return window.URL.createObjectURL(download.blob);
}

function revokePreviewObjectUrl() {
  if (state.previewObjectUrl) {
    window.URL.revokeObjectURL(state.previewObjectUrl);
    state.previewObjectUrl = null;
  }
}

function triggerBrowserDownload(blob, filename) {
  const objectUrl = window.URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => window.URL.revokeObjectURL(objectUrl), 0);
}

function safeFilename(filename) {
  return String(filename || "artifact.bin").replace(/[\\/:*?"<>|]+/g, "_");
}

function autoSaveArtifactList(artifacts) {
  return [...artifacts]
    .filter((artifact) => {
      const type = String(artifact.type || "").toLowerCase();
      const filename = String(artifact.filename || "").toLowerCase();
      if (type === "input_raster") return false;
      if (filename.includes("input") && filename.includes(".tif")) return false;
      if (type.includes("thumbnail") || filename.includes("thumbnail") || filename.includes("preview")) {
        return false;
      }
      return true;
    })
    .sort((left, right) => autoSavePriority(left) - autoSavePriority(right));
}

function autoSavePriority(artifact) {
  const type = String(artifact.type || "").toLowerCase();
  const filename = String(artifact.filename || "").toLowerCase();
  if (type === "fabdem_sr_10m" || filename.includes("fabdem_sr_10m")) return 0;
  if (type.includes("output") || filename.endsWith(".tif") || filename.endsWith(".tiff")) return 1;
  if (filename === "metadata.json") return 2;
  if (filename === "qa_report.json") return 3;
  return 10;
}
