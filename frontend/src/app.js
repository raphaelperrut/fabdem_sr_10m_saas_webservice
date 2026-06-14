import { createApiClient } from "./api-client.js";
import { loadRuntimeConfig, saveRuntimeConfig } from "./config.js";
import {
  findJsonArtifact,
  findPreviewArtifact,
  renderApiConfiguration,
  renderErrorState,
  renderJobTimeline,
  renderResultArtifacts,
  renderUploadForm,
  renderWarnings,
} from "./components.js";

const POLL_INTERVAL_MS = 3000;

const state = {
  config: loadRuntimeConfig(),
  isSubmitting: false,
  job: null,
  artifacts: null,
  metadata: null,
  qaReport: null,
  previewObjectUrl: null,
  isCancelingJob: false,
  cleanupResult: null,
  isCleaningTemporaryFiles: false,
  error: null,
  pollHandle: null,
};

let apiClient = buildApiClient();

const configRoot = document.querySelector("#config-root");
const uploadRoot = document.querySelector("#upload-root");
const timelineRoot = document.querySelector("#timeline-root");
const resultRoot = document.querySelector("#result-root");
const errorRoot = document.querySelector("#error-root");

render();

function buildApiClient() {
  return createApiClient(state.config.apiBaseUrl, state.config.apiToken);
}

function render() {
  renderApiConfiguration(configRoot, state.config);
  renderUploadForm(uploadRoot, state);
  renderJobTimeline(timelineRoot, state.job, { isCanceling: state.isCancelingJob });
  renderResultArtifacts(resultRoot, state.artifacts, apiClient, {
    metadata: state.metadata,
    qaReport: state.qaReport,
    previewUrl: state.previewObjectUrl,
    cleanupResult: state.cleanupResult,
    isCleaningTemporaryFiles: state.isCleaningTemporaryFiles,
  });
  renderErrorState(errorRoot, state.error);
  attachConfigHandler();
  attachUploadHandler();
  attachCancelHandler();
  attachDownloadHandlers();
  attachCleanupHandler();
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

function attachConfigHandler() {
  const form = document.querySelector("#api-config-form");
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const formData = new FormData(form);
    state.config = {
      apiBaseUrl: String(formData.get("apiBaseUrl") || "").trim(),
      apiToken: String(formData.get("apiToken") || "").trim(),
    };
    saveRuntimeConfig(state.config);
    apiClient = buildApiClient();
    state.error = null;
    render();
  });
}

function attachUploadHandler() {
  const form = document.querySelector("#job-upload-form");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const file = document.querySelector("#raster-file").files[0];
    if (!file) return;

    state.isSubmitting = true;
    state.error = null;
    state.metadata = null;
    state.qaReport = null;
    state.cleanupResult = null;
    revokePreviewObjectUrl();
    render();

    try {
      const formData = new FormData(form);
      const created = await apiClient.createJob(file, {
        sentinelTemporalStart: formData.get("sentinelTemporalStart"),
        sentinelTemporalEnd: formData.get("sentinelTemporalEnd"),
        sentinelMaxCloudCoverPercent: formData.get("sentinelMaxCloudCoverPercent"),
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
  stopPolling();
  state.pollHandle = window.setInterval(() => refreshJob(jobId), POLL_INTERVAL_MS);
  refreshJob(jobId);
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
      state.artifacts = await apiClient.listArtifacts(jobId);
      await loadResultReports(state.artifacts);
    }
    render();
  } catch (error) {
    stopPolling();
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
