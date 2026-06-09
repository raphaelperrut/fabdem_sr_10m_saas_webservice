import { DEFAULT_API_BASE_URL, DEFAULT_API_TOKEN } from "./api-client.js";

const API_BASE_URL_STORAGE_KEY = "dtm_sr.api_base_url";
const API_TOKEN_STORAGE_KEY = "dtm_sr.api_token";

export function loadRuntimeConfig() {
  return {
    apiBaseUrl: firstConfiguredValue(
      window.DTM_SR_API_BASE_URL,
      window.DTM_SR_CONFIG?.API_BASE_URL,
      window.localStorage.getItem(API_BASE_URL_STORAGE_KEY),
      DEFAULT_API_BASE_URL,
    ),
    apiToken: firstConfiguredValue(
      window.DTM_SR_API_TOKEN,
      window.DTM_SR_CONFIG?.API_TOKEN,
      window.localStorage.getItem(API_TOKEN_STORAGE_KEY),
      DEFAULT_API_TOKEN,
    ),
  };
}

export function saveRuntimeConfig(config) {
  window.localStorage.setItem(API_BASE_URL_STORAGE_KEY, config.apiBaseUrl);
  window.localStorage.setItem(API_TOKEN_STORAGE_KEY, config.apiToken);
}

function firstConfiguredValue(...values) {
  for (const value of values) {
    const normalized = String(value || "").trim();
    if (normalized) return normalized;
  }
  return "";
}
