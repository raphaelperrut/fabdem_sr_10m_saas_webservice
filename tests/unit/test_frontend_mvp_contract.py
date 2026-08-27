"""Contract tests for the static frontend MVP."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
INDEX_HTML = FRONTEND / "index.html"
API_CLIENT = FRONTEND / "src" / "api-client.js"
COMPONENTS = FRONTEND / "src" / "components.js"
CONFIG = FRONTEND / "src" / "config.js"
APP = FRONTEND / "src" / "app.js"
README = FRONTEND / "README.md"

PUBLIC_ENDPOINTS = (
    "/api/v1",
    "/jobs",
    "/artifacts",
    "/download",
)
FORBIDDEN_ENDPOINT_FRAGMENTS = (
    "/internal",
    "/storage",
    "local://",
    "file://",
    "artifact_storage",
)


def read_text(path: Path) -> str:
    """Read a frontend source file."""
    return path.read_text(encoding="utf-8")


def test_component_upload_form() -> None:
    """The MVP exposes a public API upload form and honest limitation copy."""
    html = read_text(INDEX_HTML)
    components = read_text(COMPONENTS)
    app = read_text(APP)

    assert 'id="upload-root"' in html
    assert 'data-component="upload-form"' in components
    assert 'type="file"' in components
    assert 'accept=".tif,.tiff"' in components
    assert 'aria-label="Arquivo de entrada"' in components
    assert "multiple" in components
    assert "required" in components
    assert "sentinelTemporalStart" in components
    assert "sentinelTemporalEnd" in components
    assert "sentinelMaxCloudCoverPercent" in components
    assert "apiClient.createJob(file" in app
    assert "não substitui LiDAR" in components
    assert "MDT oficial" in components


def test_component_job_timeline() -> None:
    """The timeline polls public job status without requiring manual refresh."""
    components = read_text(COMPONENTS)
    app = read_text(APP)
    api_client = read_text(API_CLIENT)

    assert 'data-component="job-timeline"' in components
    assert "window.setInterval" in app
    assert "apiClient.getJob(item.job_id)" in app
    assert "apiClient.listArtifacts(item.job_id)" in app
    assert "apiClient.cancelJob(state.job.job_id)" in app
    assert "getJob(jobId)" in api_client
    assert "cancelJob(jobId)" in api_client
    assert "stage_percent" in components
    assert "Progresso global" in components
    assert "Etapa atual" in components
    assert "sentinel_temporal_start" in api_client
    assert "sentinel_temporal_end" in api_client
    assert "sentinel_max_cloud_cover_percent" in api_client
    assert 'data-cancel-job="true"' in components
    assert "Cancelar job" in components
    assert "eta_seconds" in components
    assert "renderFailureReasonMarkup" in components
    assert "failure_reason" in components
    assert "Fila de processamento" in components
    assert "JOB_QUEUE_STORAGE_KEY" in app
    assert "GET" not in app or "fetch" not in app


def test_ui_exposes_auto_save_to_local_directory() -> None:
    """Large outputs can be streamed to a user-selected local folder."""
    api_client = read_text(API_CLIENT)
    components = read_text(COMPONENTS)
    app = read_text(APP)

    assert 'data-component="auto-save-panel"' in components
    assert 'data-auto-save-toggle="true"' in components
    assert 'data-choose-output-directory="true"' in components
    assert "Baixar outputs automaticamente pelo navegador" in components
    assert "canChooseDirectory" in components
    assert "window.showDirectoryPicker" in app
    assert "outputDirectoryHandle.getFileHandle" in app
    assert "apiClient.downloadToFile" in app
    assert "triggerBrowserDownload(download.blob" in app
    assert "downloadToFile(downloadPath, fileHandle)" in api_client
    assert "response.body.pipeTo(writable)" in api_client
    assert "autoSavingJobIds" in app
    assert "isRefreshingQueue" in app


def test_component_error_state() -> None:
    """Standard API errors are rendered with a recommended next action."""
    components = read_text(COMPONENTS)
    api_client = read_text(API_CLIENT)

    assert 'data-component="error-state"' in components
    assert "Próxima ação" in components
    assert "ApiClientError" in api_client
    assert "payload.error" in api_client
    assert "retryable" in components


def test_frontend_uses_only_public_api_contracts() -> None:
    """The UI must not call internal endpoints or expose storage paths."""
    combined = "\n".join(
        read_text(path) for path in (INDEX_HTML, API_CLIENT, CONFIG, COMPONENTS, APP, README)
    )

    for endpoint in PUBLIC_ENDPOINTS:
        assert endpoint in combined
    for forbidden in FORBIDDEN_ENDPOINT_FRAGMENTS:
        assert forbidden not in combined
    assert "artifact.links.download" in combined
    assert 'resolved.pathname.startsWith("/api/v1/jobs/")' in combined


def test_frontend_result_screen_uses_download_links_from_api() -> None:
    """Artifact downloads are based on public links returned by the API."""
    components = read_text(COMPONENTS)
    api_client = read_text(API_CLIENT)

    assert 'data-component="result-artifacts"' in components
    assert "artifact.links.download" in components
    assert "apiClient.downloadUrl" in components
    assert "downloadUrl(downloadPath)" in api_client
    assert "encodeURIComponent(jobId)" in api_client


def test_preview_renders_when_thumbnail_available() -> None:
    """The result screen renders a lightweight backend-generated preview artifact."""
    components = read_text(COMPONENTS)
    app = read_text(APP)
    readme = read_text(README)

    assert 'data-component="result-preview"' in components
    assert "findPreviewArtifact" in components
    assert "thumbnail" in components
    assert "hillshade" in components
    assert 'contentType.startsWith("image/")' in components
    assert "previewContext.previewUrl" in components
    assert "Preview simples" in components
    assert "Não há ferramentas de edição cartográfica" in components
    assert "loadPreviewObjectUrl(previewArtifact.links.download)" in app
    assert "metadata.json" in app
    assert "qa_report.json" in app
    assert "preview leve" in readme


def test_metadata_panel_shows_resolution_and_warnings() -> None:
    """The metadata panel exposes CRS, resolution, area and warnings before download."""
    components = read_text(COMPONENTS)
    app = read_text(APP)

    assert 'data-component="metadata-panel"' in components
    assert "Metadados essenciais" in components
    assert "Área" in components
    assert "Resolução" in components
    assert "CRS" in components
    assert "Warnings antes do download" in components
    assert "extractGrid" in components
    assert "extractWarnings" in components
    assert "apiClient.downloadJson(metadataArtifact.links.download)" in app
    assert "apiClient.downloadJson(qaReportArtifact.links.download)" in app


def test_playwright_e2e_is_configured_for_fake_pipeline() -> None:
    """Playwright E2E covers fake pipeline success and validation failure offline."""
    package_json = read_text(FRONTEND / "package.json")
    config = read_text(FRONTEND / "playwright.config.js")
    spec = read_text(FRONTEND / "e2e" / "frontend-mvp.spec.js")
    server = read_text(FRONTEND / "e2e" / "serve.mjs")

    assert '"@playwright/test"' in package_json
    assert '"test:e2e": "playwright test"' in package_json
    assert "webServer" in config
    assert 'screenshot: "only-on-failure"' in config
    assert 'trace: "retain-on-failure"' in config
    assert "frontend-e2e-server listening" in server
    assert "ui_uses_configured_api_base_url" in spec
    assert "ui_sends_authorization_header" in spec
    assert "ui_download_links_use_public_artifact_endpoint" in spec
    assert "ui_shows_actionable_401_error" in spec
    assert "e2e_invalid_upload_shows_actionable_error" in spec
    assert "page.route" in spec
    assert "copernicus" not in spec.lower()
    assert "checkpoint" not in spec


def test_pull_request_workflow_runs_frontend_e2e() -> None:
    """Pull request CI executes Playwright and uploads diagnostics on failure."""
    workflow = read_text(ROOT / ".github" / "workflows" / "pull-request.yml")

    assert "frontend-e2e:" in workflow
    assert "npm install" in workflow
    assert "npx playwright install --with-deps chromium" in workflow
    assert "npm run test:e2e" in workflow
    assert "playwright-diagnostics" in workflow
    assert "frontend/playwright-report" in workflow
    assert "frontend/test-results" in workflow


def test_ui_uses_configured_api_base_url() -> None:
    """The UI can target a local API running on a different origin."""
    index = read_text(INDEX_HTML)
    config = read_text(CONFIG)
    app = read_text(APP)
    readme = read_text(README)

    assert 'id="config-root"' not in index
    assert "DTM_SR_API_BASE_URL" in config
    assert "DTM_SR_CONFIG?.API_BASE_URL" in config
    assert "dtm_sr.api_base_url" in config
    assert "createApiClient(state.config.apiBaseUrl" in app
    assert "http://127.0.0.1:8000/api/v1" in readme


def test_ui_sends_authorization_header() -> None:
    """The frontend sends local bearer tokens on all API fetch requests."""
    api_client = read_text(API_CLIENT)
    config = read_text(CONFIG)
    components = read_text(COMPONENTS)

    assert "DTM_SR_API_TOKEN" in config
    assert "dtm_sr.api_token" in config
    assert 'headers.set("Authorization", `Bearer ${bearerToken}`)' in api_client
    assert "withAuth(options, bearerToken)" in api_client
    assert "withAuth({}, bearerToken)" in api_client
    assert "Authorization: Bearer &lt;token&gt;" in components


def test_ui_download_links_use_public_artifact_endpoint() -> None:
    """Downloads resolve public API artifact URLs and fetch blobs with auth."""
    api_client = read_text(API_CLIENT)
    components = read_text(COMPONENTS)
    app = read_text(APP)

    assert "resolveDownloadUrl(downloadPath, baseUrl)" in api_client
    assert 'resolved.pathname.startsWith("/api/v1/jobs/")' in api_client
    assert "downloadBlob(downloadPath)" in api_client
    assert "data-download-path" in components
    assert "apiClient.downloadBlob(downloadPath)" in app
    assert "triggerBrowserDownload" in app
    assert "/storage/" not in components
    assert "file://" not in components


def test_ui_shows_actionable_401_error() -> None:
    """401 responses explain token/auth configuration instead of generic failure."""
    api_client = read_text(API_CLIENT)
    components = read_text(COMPONENTS)
    spec = read_text(FRONTEND / "e2e" / "frontend-mvp.spec.js")

    assert "status === 401" in api_client
    assert 'return "Token local ausente ou inválido."' in api_client
    assert "error.status === 401" in components
    assert "Informe o token local correto" in components
    assert "ui_shows_actionable_401_error" in spec


def test_ui_exposes_temporary_cleanup_action() -> None:
    """The frontend exposes an authenticated cleanup button for leftover temp files."""
    api_client = read_text(API_CLIENT)
    components = read_text(COMPONENTS)
    app = read_text(APP)

    assert "cleanupTemporaryFiles()" in api_client
    assert 'request("/maintenance/temporary-files/cleanup", { method: "POST" })' in api_client
    assert 'data-clean-temp-files="true"' in components
    assert "Limpar temporários" in components
    assert "apiClient.cleanupTemporaryFiles()" in app
    assert "attachCleanupHandler" in app
