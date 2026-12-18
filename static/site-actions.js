export function registerActions(actions) {
  actions.register({
    name: "list_demo_cases",
    description:
      "List built-in Hong Kong cross-border financial & regulatory verification scenarios available on VeriMesh. Changes nothing.",
    effect: "read",
    inputSchema: {
      type: "object",
      properties: {},
      additionalProperties: false,
    },
    execute: async () => {
      const resp = await fetch("/api/demo-cases");
      if (!resp.ok) {
        return { ok: false, reason: `HTTP ${resp.status}` };
      }
      return await resp.json();
    },
  });

  actions.register({
    name: "get_demo_case",
    description:
      "Fetch full source-graded verification evidence, conflict findings, and citations for a specific VeriMesh demo scenario by case_id.",
    effect: "read",
    inputSchema: {
      type: "object",
      properties: {
        case_id: {
          type: "string",
          description: "The demo case ID returned by list_demo_cases.",
        },
      },
      required: ["case_id"],
      additionalProperties: false,
    },
    execute: async ({ case_id }) => {
      if (!case_id || typeof case_id !== "string") {
        return { ok: false, reason: "case_id is required", field: "case_id" };
      }
      const resp = await fetch(`/api/demo-cases/${encodeURIComponent(case_id)}`);
      if (!resp.ok) {
        return { ok: false, reason: `Case '${case_id}' not found`, field: "case_id" };
      }
      return await resp.json();
    },
  });
}

export default { registerActions };
