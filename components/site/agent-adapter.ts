/**
 * TEMPLATE STUB — wire your agent here.
 *
 * This pass intentionally installs the Beautiful UI harness as a design /
 * template screen only: `IceCreamHarness.tsx` still runs its demo
 * `SCENARIOS` (fake data, `matchScenario()` keyword routing, `send()`).
 * Nothing in the harness calls this file yet.
 *
 * To connect a real backend later:
 *   1. Implement `HarnessAgent.send()` against your endpoint
 *      (SSE / WebSocket / plain JSON — your choice).
 *   2. Map your events onto the `AgentEvent` union below.
 *   3. In `IceCreamHarness.tsx`, replace the `send(text, scenarioId)` /
 *      `matchScenario(text)` wiring with calls to this adapter, and render
 *      each event with the existing primitives:
 *        thinking    -> components/primitives/ThinkingState.tsx
 *        text-delta  -> components/primitives/StreamingText.tsx
 *        tool        -> components/primitives/ToolChips.tsx
 *        approval    -> components/primitives/ApprovalCard.tsx
 *                       (resolve via the `respond` callback below)
 *        records/diff-> components/primitives/RecordsTable.tsx /
 *                       components/primitives/DiffTable.tsx
 * Keep the design tokens in app/globals.css intact when you do.
 */

export type AgentEvent =
  | { type: "thinking"; text?: string }
  | { type: "text-delta"; delta: string }
  | { type: "text-done"; text: string }
  | {
      type: "tool";
      id: string;
      label: string;
      status: "running" | "done" | "error";
      detail?: string;
    }
  | {
      type: "approval";
      id: string;
      title: string;
      description?: string;
      /** Call with the user's decision to resolve the pending approval. */
      respond: (approved: boolean) => void;
    }
  | { type: "error"; message: string }
  | { type: "done" };

export interface HarnessAgent {
  send(
    prompt: string,
    handlers: { onEvent: (event: AgentEvent) => void; signal?: AbortSignal },
  ): Promise<void>;
}

/** Placeholder adapter. Throws until wired to a real backend (see above). */
export const demoAgentAdapter: HarnessAgent = {
  async send() {
    throw new Error(
      "agent-adapter: not wired yet. Implement HarnessAgent.send() against your backend, then replace SCENARIOS/matchScenario in IceCreamHarness.tsx.",
    );
  },
};
