import { boot } from "./runtime/index.js";

async function startAgenticRuntime() {
  const statusEl = document.getElementById("open-agentic-status");
  const baseUrl = window.location.origin + "/";
  try {
    const booted = await boot("#agent-app", {
      originUrl: baseUrl,
      sandboxWorkerUrl: new URL("/static/runtime/sandbox-worker.js", baseUrl).href,
    });
    if (statusEl) {
      statusEl.textContent = "Open Agentic Web Runtime ready (BYOK browser execution).";
    }
    const mark = (sel, role) => {
      const el = document.querySelector(sel);
      if (el) el.setAttribute("data-agent-check", role);
    };
    mark("#ns-key", "key");
    mark("#ns-apply", "key-save");
    mark("#ns-input", "input");
    mark("#ns-send", "send");
    window.__verimeshAgentRuntime = booted;
  } catch (err) {
    if (statusEl) {
      statusEl.textContent = `Open Agentic Web Runtime unavailable: ${err?.message || err}`;
    }
  }
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", startAgenticRuntime);
} else {
  startAgenticRuntime();
}
