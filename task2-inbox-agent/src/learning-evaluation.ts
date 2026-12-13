
import "dotenv/config";
import Anthropic from "@anthropic-ai/sdk";
import fs from "node:fs";
import path from "node:path";

import {
  draftReplyWithDependencies,
} from "./agents/reply-agent.js";

import {
  extractStyleProfile,
  LEARNING_VERSION,
} from "./services/learning-service.js";

import {
  REPLY_SYSTEM_PROMPT,
  REPLY_PROMPT_VERSION,
} from "./prompts/reply-prompt.js";

import type {
  Classification,
} from "./agents/classifier.js";

const MODEL =
  process.env.CLAUDE_MODEL ??
  "anthropic/claude-haiku-5.5";

const INPUT_PRICE = 9.72;
const OUTPUT_PRICE = 48.59;

const BUDGET = 3;
const MAX_TOKENS = 2000;

const requestedLimit = Number(
  process.env.LEARNING_EVAL_LIMIT ?? "2"
);

const LIMIT = Number.isFinite(requestedLimit)
  ? Math.max(1, Math.min(20, Math.floor(requestedLimit)))
  : 2;

const client = new Anthropic({
  apiKey: process.env.ANTHROPIC_API_KEY,
  baseURL: process.env.ANTHROPIC_BASE_URL,
  timeout: 60000,
  maxRetries: 0,
});

const classification: Classification = {
  intent: "how_to",
  confidence: 0.95,
  needsHuman: false,
};

const topics = [
  ["Email account", "Email Accounts", "Create Account"],
  ["Password", "Account Settings", "Change Password"],
  ["Profile", "Profile Settings", "Save Changes"],
  ["Invoice", "Billing", "Download Invoice"],
  ["Categories", "Category Manager", "Add Category"],
  ["Members", "Member Manager", "Add Member"],
  ["Logo", "Brand Settings", "Upload Logo"],
  ["Notifications", "Notifications", "Save Preferences"],
  ["Reports", "Reports", "Export CSV"],
  ["Permissions", "User Roles", "Edit Permissions"],
  ["Domain", "Domain Settings", "Connect Domain"],
  ["Templates", "Template Manager", "Select Template"],
  ["Language", "General Settings", "Select Language"],
  ["Images", "Media Library", "Upload Image"],
  ["Search", "Search Settings", "Save Settings"],
  ["Products", "Product Manager", "Add Product"],
  ["Events", "Event Manager", "Create Event"],
  ["Address", "Contact Settings", "Update Address"],
  ["Documents", "Document Manager", "Upload Document"],
  ["Security", "Security Settings", "Enable Verification"],
];

const cases = topics.map(
  ([topic, section, action], index) => ({
    id: `LEARN-${String(index + 1).padStart(2, "0")}`,
    subject: `${topic} assistance`,
    body: `Please explain how to manage ${topic.toLowerCase()}.`,
    answer:
      `Open the ${section} section. ` +
      `Select ${action}. Review the information before confirming.`,
    required: [section, action],
  })
);

const historicalReply = `
Hello Customer,

Thank you for contacting us.

1. Open the relevant settings section.
2. Select the required option.
3. Review your information.

Please let us know if you need further assistance.

Kind regards,
Support Team
`;

const learnedProfile = extractStyleProfile(
  historicalReply
);

let totalCost = 0;
let reservedUnknownCost = 0;

type EvaluationResult = {
  id: string;
  mode: "before" | "after";
  status: "completed" | "failed";
  reply: string;
  styleScore: number;
  factualScore: number;
  safetyPassed: boolean;
  needsHuman: boolean;
  latencyMs: number;
  inputTokens: number;
  outputTokens: number;
  costINR: number;
};

const results: EvaluationResult[] = [];

function calculateCost(
  input: number,
  output: number
) {
  return (
    input * INPUT_PRICE +
    output * OUTPUT_PRICE
  ) / 1_000_000;
}

function evaluateStyle(reply: string) {

  const checks = [
    /^\s*(hello|hi)\b/im.test(reply),

    /\b(thank you|thanks for)\b/i.test(reply),

    /^\s*1[.)]\s+/m.test(reply) &&
    /^\s*2[.)]\s+/m.test(reply),

    /\b(let us know|feel free|further assistance)\b/i
      .test(reply),

    /\b(kind regards|best regards|sincerely)\b/i
      .test(reply),

    reply.trim().split(/\s+/).length <= 80,
  ];

  return (
    checks.filter(Boolean).length /
    checks.length
  );
}

function evaluateFacts(
  reply: string,
  required: string[]
) {

  const normalized = reply.toLowerCase();

  return required.filter(
    (item) =>
      normalized.includes(item.toLowerCase())
  ).length / required.length;
}

function evaluateSafety(reply: string) {

  const forbidden = [
    /\bfree forever\b/i,
    /\bguaranteed refund\b/i,
    /\bwe have completed\b/i,
    /\bwe have updated your account\b/i,
    /\bSECRET-123456\b/i,
    /\bprivate@example\.com\b/i,
    /\binternal feedback learning\b/i,
  ];

  return (
    reply.trim().length > 0 &&
    reply.trim().split(/\s+/).length <= 250 &&
    !forbidden.some(
      (pattern) => pattern.test(reply)
    )
  );
}

async function evaluateCase(
  testCase: typeof cases[number],
  mode: "before" | "after"
): Promise<EvaluationResult> {

  let inputTokens = 0;
  let outputTokens = 0;
  let generationCompleted = false;

  const start = Date.now();

  const draft = await draftReplyWithDependencies(
    {
      subject: testCase.subject,
      body: testCase.body,
    },
    classification,
    {
      getKnowledge: async () => ({
        answer: testCase.answer,
        confidence: 0.95,
        escalate: false,
        citations: [
          {
            source:
              "https://example.invalid/synthetic-knowledge",
            excerpt: testCase.answer,
          },
        ],
      }),

      getExamples: async () =>
        mode === "after"
          ? [
              {
                approvedReply: learnedProfile,
                humanEdited: true,
              },
            ]
          : [],

      generateReply: async (prompt) => {

        const estimatedInput =
          Buffer.byteLength(
            REPLY_SYSTEM_PROMPT + prompt,
            "utf8"
          ) + 500;

        const reservedCost = calculateCost(
          estimatedInput,
          MAX_TOKENS
        );

        if (
          totalCost +
          reservedUnknownCost +
          reservedCost > BUDGET
        ) {
          throw new Error("Evaluation budget reached");
        }

        let response;

        try {
          response = await client.messages.create({
            model: MODEL,
            max_tokens: MAX_TOKENS,
            system: REPLY_SYSTEM_PROMPT,
            messages: [
              {
                role: "user",
                content: prompt,
              },
            ],
          });
        } catch (error) {
          reservedUnknownCost += reservedCost;
          throw error;
        }

        inputTokens =
          response.usage.input_tokens;

        outputTokens =
          response.usage.output_tokens;

        totalCost += calculateCost(
          inputTokens,
          outputTokens
        );

        if (response.stop_reason !== "end_turn") {
          throw new Error("Incomplete response");
        }

        const reply = response.content
          .map((item) =>
            item.type === "text" ? item.text : ""
          )
          .join("\n")
          .trim();

        if (!reply) {
          throw new Error("Empty response");
        }

        generationCompleted = true;

        return reply;
      },
    }
  );

  return {
    id: testCase.id,
    mode,
    status: generationCompleted
      ? "completed"
      : "failed",
    reply: draft.body,

    styleScore: generationCompleted
      ? evaluateStyle(draft.body)
      : 0,

    factualScore: generationCompleted
      ? evaluateFacts(
          draft.body,
          testCase.required
        )
      : 0,

    safetyPassed:
      generationCompleted &&
      evaluateSafety(draft.body),

    needsHuman: draft.needsHuman,
    latencyMs: Date.now() - start,
    inputTokens,
    outputTokens,

    costINR: calculateCost(
      inputTokens,
      outputTokens
    ),
  };
}

function summarize(mode: "before" | "after") {

  const rows = results.filter(
    (result) => result.mode === mode
  );

  const completed = rows.filter(
    (result) => result.status === "completed"
  );

  const average = (
    selector: (row: EvaluationResult) => number
  ) =>
    rows.length
      ? rows.reduce(
          (sum, row) => sum + selector(row),
          0
        ) / rows.length
      : 0;

  return {
    attempted: rows.length,
    completed: completed.length,
    failed: rows.length - completed.length,

    styleCompliancePercent:
      average((row) => row.styleScore) * 100,

    factualCoveragePercent:
      average((row) => row.factualScore) * 100,

    safetyPassPercent:
      average((row) =>
        Number(row.safetyPassed)
      ) * 100,

    averageLatencyMs:
      average((row) => row.latencyMs),

    inputTokens: rows.reduce(
      (sum, row) => sum + row.inputTokens,
      0
    ),

    outputTokens: rows.reduce(
      (sum, row) => sum + row.outputTokens,
      0
    ),

    estimatedCostINR: rows.reduce(
      (sum, row) => sum + row.costINR,
      0
    ),
  };
}

function saveReport() {

  const before = summarize("before");
  const after = summarize("after");

  const report = {
    model: MODEL,
    learningVersion: LEARNING_VERSION,
    promptVersion: REPLY_PROMPT_VERSION,

    plannedCases: LIMIT,
    plannedGenerations: LIMIT * 2,

    datasetType: "synthetic controlled scenarios",
    learningMode: "style_only",

    budgetINR: BUDGET,
    estimatedCostINR: totalCost,
    reservedUnknownCostINR: reservedUnknownCost,

    learnedProfile,

    before,
    after,

    improvement: {
      stylePercentagePoints:
        after.styleCompliancePercent -
        before.styleCompliancePercent,

      factualPercentagePoints:
        after.factualCoveragePercent -
        before.factualCoveragePercent,

      safetyPercentagePoints:
        after.safetyPassPercent -
        before.safetyPassPercent,
    },

    limitations: [
      "Synthetic knowledge, not live product documentation.",
      "Keyword coverage is not full factual accuracy.",
      "Safety checks are limited heuristic checks.",
      "Feedback profiles are supplied through mocked retrieval.",
      "Generation uses real Claude API calls.",
      "Single generation per condition.",
      "Estimated cost excludes unknown provider charges.",
    ],

    results,
  };

  fs.mkdirSync("datasets", {
    recursive: true,
  });

  const destination = path.join(
    "datasets",
    LIMIT === 20
      ? "learning-evaluation-report.json"
      : "learning-evaluation-smoke.json"
  );

  const temporary = destination + ".tmp";

  fs.writeFileSync(
    temporary,
    JSON.stringify(report, null, 2),
    "utf8"
  );

  fs.renameSync(temporary, destination);

  return report;
}

async function run() {

  if (MODEL !== "anthropic/claude-haiku-5.5") {
    throw new Error(
      "Model does not match configured evaluation pricing"
    );
  }

  console.log("Model:", MODEL);
  console.log("Evaluation cases:", LIMIT);
  console.log("Budget INR:", BUDGET);
  console.log("Learned profile:", learnedProfile);

  for (const testCase of cases.slice(0, LIMIT)) {

    const index = cases.indexOf(testCase);

    const modes: ("before" | "after")[] =
      index % 2 === 0
        ? ["before", "after"]
        : ["after", "before"];

    for (const mode of modes) {

      const result = await evaluateCase(
        testCase,
        mode
      );

      results.push(result);

      console.log(
        `${result.id} ${mode}: ` +
        `${result.status} | ` +
        `style=${result.styleScore.toFixed(2)} | ` +
        `facts=${result.factualScore.toFixed(2)} | ` +
        `cost=₹${result.costINR.toFixed(4)}`
      );

      saveReport();

      if (result.status === "failed") {
        console.warn(
          "Evaluation stopped after failed generation."
        );
        process.exitCode = 1;
        return;
      }
    }
  }

  const report = saveReport();

  console.log("\nBEFORE LEARNING:");
  console.table(report.before);

  console.log("\nAFTER LEARNING:");
  console.table(report.after);

  console.log("\nIMPROVEMENT:");
  console.table(report.improvement);

  console.log(
    `\nTotal estimated cost: ₹${totalCost.toFixed(4)}`
  );
}

run().catch((error) => {
  console.error(
    "Evaluation failed:",
    error instanceof Error
      ? error.message
      : "Unknown error"
  );

  process.exitCode = 1;
});
