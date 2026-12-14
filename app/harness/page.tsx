import type { Metadata } from "next";
import IceCreamHarness from "@/components/site/IceCreamHarness";

export const metadata: Metadata = {
  title: "Agent Harness — Beautiful UI template",
  description:
    "Interactive chat window built from Beautiful UI primitives (thinking, streaming, tool chips, approvals, records/diff tables, prompt bar). Template screen: demo SCENARIOS in IceCreamHarness.tsx are placeholders for a real agent backend — see components/site/agent-adapter.ts.",
};

export default function HarnessPage() {
  return <IceCreamHarness />;
}
