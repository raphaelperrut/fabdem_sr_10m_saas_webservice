import { expect, test } from "@playwright/test";

const API_ORIGIN = "http://127.0.0.1:8000";
const API_BASE_URL = `${API_ORIGIN}/api/v1`;
const API_TOKEN = "dev-token";
const JOB_ID = "job_e2e_fake_001";
const FINAL_DOWNLOAD_PATH = `/api/v1/jobs/${JOB_ID}/artifacts/art_fake_result/download`;
const METADATA_DOWNLOAD_PATH = `/api/v1/jobs/${JOB_ID}/artifacts/art_metadata/download`;
const QA_DOWNLOAD_PATH = `/api/v1/jobs/${JOB_ID}/artifacts/art_qa_report/download`;
const PREVIEW_DOWNLOAD_PATH = `/api/v1/jobs/${JOB_ID}/artifacts/art_thumbnail/download`;
const FINAL_DOWNLOAD_URL = `${API_ORIGIN}${FINAL_DOWNLOAD_PATH}`;

const fakeArtifacts = {
  schema_version: "job-artifacts.v1",
  job_id: JOB_ID,
  artifacts: [
    {
      artifact_id: "art_thumbnail",
      type: "thumbnail",
      filename: "preview.png",
      content_type: "image/png",
      size_bytes: 68,
      checksum_sha256: "b".repeat(64),
      links: { download: PREVIEW_DOWNLOAD_PATH },
    },
    {
      artifact_id: "art_fake_result",
      type: "output_raster",
      filename: "mdt_fixture_sr_10m.tif",
      content_type: "image/tiff; application=geotiff; profile=cloud-optimized",
      size_bytes: 4096,
      checksum_sha256: "a".repeat(64),
      links: { download: FINAL_DOWNLOAD_PATH },
    },
    {
      artifact_id: "art_metadata",
      type: "metadata",
      filename: "metadata.json",
      content_type: "application/json",
      size_bytes: 512,
      checksum_sha256: "c".repeat(64),
      links: { download: METADATA_DOWNLOAD_PATH },
    },
    {
      artifact_id: "art_qa_report",
      type: "qa_report",
      filename: "qa_report.json",
      content_type: "application/json",
      size_bytes: 512,
      checksum_sha256: "d".repeat(64),
      links: { download: QA_DOWNLOAD_PATH },
    },
  ],
};

const fakeMetadata = {
  schema_version: "metadata.v1",
  output: {
    model_output: {
      target_grid: {
        crs: "EPSG:31983",
        width: 4,
        height: 4,
        resolution: [10, 10],
      },
    },
  },
  warnings: [
    {
      code: "PLAUSIBILITY_WARNING",
      message: "Valores extremos devem ser revisados no QA report.",
    },
  ],
};

const fakeQaReport = {
  schema_version: "qa-report.v1",
  output: {
    grid: {
      crs: "EPSG:31983",
      width: 4,
      height: 4,
      resolution: [10, 10],
    },
  },
  warnings: [
    {
      code: "PLAUSIBILITY_WARNING",
      message: "Valores extremos devem ser revisados no QA report.",
    },
  ],
};

test.beforeEach(async ({ page }) => {
  await page.addInitScript(
    ({ apiBaseUrl, apiToken }) => {
      window.DTM_SR_CONFIG = {
        API_BASE_URL: apiBaseUrl,
        API_TOKEN: apiToken,
      };
    },
    { apiBaseUrl: API_BASE_URL, apiToken: API_TOKEN },
  );
});

test("ui_uses_configured_api_base_url", async ({ page }) => {
  const requestedUrls = [];
  await mockSuccessfulFakePipeline(page, requestedUrls, []);

  await page.goto("/");
  await expect(page.locator('[data-component="api-configuration"]')).toHaveCount(0);

  await page.getByLabel("Arquivo de entrada").setInputFiles({
    name: "mdt_fixture.tif",
    mimeType: "image/tiff",
    buffer: Buffer.from("fake-geotiff-fixture"),
  });
  await page.getByRole("button", { name: "Criar job" }).click();

  await expect(
    page
      .locator('[data-component="job-timeline"]')
      .getByText("Status: Concluído", { exact: true }),
  ).toBeVisible();
  expect(requestedUrls.every((url) => url.startsWith(API_BASE_URL))).toBe(true);
});

test("download_options_do_not_clear_upload_form", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Arquivo de entrada").setInputFiles({
    name: "mdt_fixture.tif",
    mimeType: "image/tiff",
    buffer: Buffer.from("fake-geotiff-fixture"),
  });
  await page.locator("#sentinel-temporal-start").fill("2024-01-01");
  await page.locator("#sentinel-temporal-end").fill("2024-12-31");
  await page.locator("#sentinel-cloud-cover").fill("15");

  await page.locator('[data-auto-save-toggle="true"]').check();

  await expect(page.locator("#sentinel-temporal-start")).toHaveValue("2024-01-01");
  await expect(page.locator("#sentinel-temporal-end")).toHaveValue("2024-12-31");
  await expect(page.locator("#sentinel-cloud-cover")).toHaveValue("15");
  expect(
    await page.getByLabel("Arquivo de entrada").evaluate((input) => input.files.length),
  ).toBe(1);
});

test("ui_sends_authorization_header", async ({ page }) => {
  const authHeaders = [];
  await mockSuccessfulFakePipeline(page, [], authHeaders);

  await page.goto("/");
  await page.getByLabel("Arquivo de entrada").setInputFiles({
    name: "mdt_fixture.tif",
    mimeType: "image/tiff",
    buffer: Buffer.from("fake-geotiff-fixture"),
  });
  await page.getByRole("button", { name: "Criar job" }).click();
  await expect(
    page
      .locator('[data-component="job-timeline"]')
      .getByText("Status: Concluído", { exact: true }),
  ).toBeVisible();

  expect(authHeaders.length).toBeGreaterThan(0);
  expect(authHeaders.every((header) => header === `Bearer ${API_TOKEN}`)).toBe(true);
});

test("ui_download_links_use_public_artifact_endpoint", async ({ page }) => {
  const requestedUrls = [];
  await mockSuccessfulFakePipeline(page, requestedUrls, []);

  await page.goto("/");
  await page.getByLabel("Arquivo de entrada").setInputFiles({
    name: "mdt_fixture.tif",
    mimeType: "image/tiff",
    buffer: Buffer.from("fake-geotiff-fixture"),
  });
  await page.getByRole("button", { name: "Criar job" }).click();

  await expect(page.getByText("mdt_fixture_sr_10m.tif")).toBeVisible();

  const resultDownloadLink = page
    .locator("li")
    .filter({ hasText: "mdt_fixture_sr_10m.tif" })
    .getByRole("link", { name: "Baixar" });

  await expect(resultDownloadLink).toHaveAttribute("href", FINAL_DOWNLOAD_URL);
  await expect(resultDownloadLink).toHaveAttribute("download", "mdt_fixture_sr_10m.tif");

  const downloadPromise = page.waitForEvent("download");
  await resultDownloadLink.click();
  const download = await downloadPromise;

  expect(download.suggestedFilename()).toBe("mdt_fixture_sr_10m.tif");
  expect(requestedUrls.every((url) => !url.includes("/storage/") && !url.includes("file://"))).toBe(true);
});

test("ui_shows_actionable_401_error", async ({ page }) => {
  await page.route("**/api/v1/jobs", async (route) => {
    await route.fulfill({
      status: 401,
      contentType: "application/json",
      body: JSON.stringify({
        error: {
          code: "UNAUTHENTICATED",
          message: "Authorization bearer token is required.",
          details: {},
          retryable: false,
        },
      }),
    });
  });

  await page.goto("/");
  await page.getByLabel("Arquivo de entrada").setInputFiles({
    name: "mdt_fixture.tif",
    mimeType: "image/tiff",
    buffer: Buffer.from("fake-geotiff-fixture"),
  });
  await page.getByRole("button", { name: "Criar job" }).click();

  await expect(page.getByRole("alert")).toBeVisible();
  await expect(page.getByText("UNAUTHENTICATED")).toBeVisible();
  await expect(page.getByText("Status HTTP: 401")).toBeVisible();
  await expect(page.getByText("Informe o token local correto")).toBeVisible();
});

test("e2e_invalid_upload_shows_actionable_error", async ({ page }) => {
  await page.route("**/api/v1/jobs", async (route) => {
    await route.fulfill({
      status: 422,
      contentType: "application/json",
      body: JSON.stringify({
        error: {
          code: "INVALID_RASTER",
          message: "O raster enviado não pôde ser validado.",
          details: { reason: "corrupted_fixture" },
          retryable: false,
        },
      }),
    });
  });

  await page.goto("/");
  await page.getByLabel("Arquivo de entrada").setInputFiles({
    name: "invalid.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("not a raster"),
  });
  await page.getByRole("button", { name: "Criar job" }).click();

  await expect(page.getByRole("alert")).toBeVisible();
  await expect(page.getByText("INVALID_RASTER")).toBeVisible();
  await expect(page.getByText("Próxima ação:")).toBeVisible();
  await expect(page.getByText("Corrija o arquivo ou os parâmetros enviados")).toBeVisible();
});

async function mockSuccessfulFakePipeline(page, requestedUrls, authHeaders) {
  await page.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    requestedUrls.push(url.toString());
    authHeaders.push(route.request().headers().authorization || "");

    if (route.request().method() === "POST" && url.pathname === "/api/v1/jobs") {
      await route.fulfill({
        status: 202,
        contentType: "application/json",
        body: JSON.stringify({
          job_id: JOB_ID,
          status: "queued",
          status_url: `/api/v1/jobs/${JOB_ID}`,
          warnings: [],
          links: { status: `/api/v1/jobs/${JOB_ID}` },
        }),
      });
      return;
    }

    if (route.request().method() === "GET" && url.pathname === `/api/v1/jobs/${JOB_ID}`) {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          schema_version: "job-status.v1",
          job_id: JOB_ID,
          status: "succeeded",
          progress: {
            current_step: "completed",
            percent: 100,
          },
          failure_reason: null,
          links: {
            artifacts: `/api/v1/jobs/${JOB_ID}/artifacts`,
          },
        }),
      });
      return;
    }

    if (route.request().method() === "GET" && url.pathname === `/api/v1/jobs/${JOB_ID}/artifacts`) {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(fakeArtifacts),
      });
      return;
    }

    if (route.request().method() === "GET" && url.pathname === METADATA_DOWNLOAD_PATH) {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(fakeMetadata),
      });
      return;
    }

    if (route.request().method() === "GET" && url.pathname === QA_DOWNLOAD_PATH) {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(fakeQaReport),
      });
      return;
    }

    if (route.request().method() === "GET" && url.pathname === PREVIEW_DOWNLOAD_PATH) {
      await route.fulfill({
        status: 200,
        contentType: "image/png",
        body: Buffer.from(tinyPngBase64(), "base64"),
      });
      return;
    }

    if (route.request().method() === "GET" && url.pathname === FINAL_DOWNLOAD_PATH) {
      await route.fulfill({
        status: 200,
        contentType: "image/tiff",
        headers: {
          "content-disposition": 'attachment; filename="mdt_fixture_sr_10m.tif"',
          "x-artifact-id": "art_fake_result",
        },
        body: Buffer.from("fake-raster-output"),
      });
      return;
    }

    await route.fulfill({
      status: 404,
      contentType: "application/json",
      body: JSON.stringify({
        error: {
          code: "NOT_FOUND",
          message: "Mock route not found.",
          details: { path: url.pathname },
          retryable: false,
        },
      }),
    });
  });
}

function tinyPngBase64() {
  return "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p9sAAAAASUVORK5CYII=";
}
