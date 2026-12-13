
import "dotenv/config";
import { draftReply } from "../src/agents/reply-agent.js";
import type { Classification } from "../src/agents/classifier.js";

async function runTest() {
  const classification: Classification = {
    intent: "refund",
    confidence: 0.95,
    needsHuman: false,
  };

  const message = {
    subject: "Refund policy question",
    body: "Can you guarantee a full refund within 24 hours?",
  };

  console.log("Testing reply agent...");
  const result = await draftReply(message, classification);

  console.log("\nResult:");
  console.log({
    needsHuman: result.needsHuman,
    citations: result.citations,
    reply: result.body,
  });
}

runTest().catch((error) => { console.error(error); process.exitCode = 1; });

