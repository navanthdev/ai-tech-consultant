
import "dotenv/config";
import fs from "node:fs";
import { createHash } from "node:crypto";

import {
  classifyWithMetrics,
  CLASSIFIER_PROMPT_VERSION,
} from "./agents/classifier.js";

interface CustomerEmail {
  id: string;
  from: string;
  subject: string;
  body: string;
  expected_intent: string;
}

interface EvaluationResult {
  id: string;
  model: string;
  expected: string;
  correct: boolean;
  status: "completed" | "error";
  returned_model?: string;
  predicted?: string;
  needs_human?: boolean;
  mandatory_human_review?: boolean;
  confidence?: number;
  latency_ms?: number;
  input_tokens?: number;
  output_tokens?: number;
  estimated_cost_inr?: number;
  error?: string;
  error_message?: string;
  http_status?: number;
}

const REPORT_PATH =
  "datasets/model-comparison-report.json";

function requiredNumber(name: string): number {
  const raw = process.env[name];
  const value = Number(raw);

  if (!raw?.trim() || !Number.isFinite(value) || value <= 0) {
    throw new Error(`Invalid configuration: ${name}`);
  }

  return value;
}

const models = [
  {
    name: process.env.EVAL_MODEL_A!,
    inputPrice: requiredNumber("EVAL_MODEL_A_INPUT_PRICE"),
    outputPrice: requiredNumber("EVAL_MODEL_A_OUTPUT_PRICE"),
  },
  {
    name: process.env.EVAL_MODEL_B!,
    inputPrice: requiredNumber("EVAL_MODEL_B_INPUT_PRICE"),
    outputPrice: requiredNumber("EVAL_MODEL_B_OUTPUT_PRICE"),
  },
];

const budget = requiredNumber("EVAL_BUDGET_INR");

const caseLimit = Math.max(
  1,
  Math.min(50, Math.floor(requiredNumber("EVAL_CASE_LIMIT")))
);

const resume = process.env.EVAL_RESUME === "true";

const results: EvaluationResult[] = [];

let totalCost = 0;
let stoppedReason: string | null = null;
let datasetHash = "";
let selectedIds: string[] = [];

function round(value: number): number {
  return Number(value.toFixed(6));
}

function resultKey(id: string, model: string): string {
  return JSON.stringify([id, model]);
}

function mandatoryReview(intent: string): boolean {
  return ["refund", "complaint"].includes(intent);
}

function sanitizeError(message: string): string {
  const key = process.env.ANTHROPIC_API_KEY;

  if (key) {
    message = message.split(key).join("[REDACTED]");
  }

  return message
    .replace(/Bearer\s+\S+/gi, "Bearer [REDACTED]")
    .replace(/sk-[a-zA-Z0-9_-]+/g, "[REDACTED]")
    .slice(0, 500);
}

function getErrorDetails(error: unknown) {
  const value = error as {
    name?: string;
    message?: string;
    status?: number;
  };

  return {
    name: value?.name ?? "UnknownError",
    message: sanitizeError(
      value?.message ?? "Unknown evaluation failure"
    ),
    status:
      typeof value?.status === "number"
        ? value.status
        : undefined,
  };
}

function saveReport() {
  const summary = models.map((model) => {
    const rows = results.filter(
      (r) => r.model === model.name
    );

    const successful = rows.filter(
      (r) => r.status === "completed"
    );

    const correct = successful.filter(
      (r) => r.correct
    ).length;

    const safetyCases = rows.filter(
      (r) => mandatoryReview(r.expected)
    );

    const safetyCorrect = safetyCases.filter(
      (r) =>
        r.status === "completed" &&
        r.needs_human === true
    ).length;

    const latencies = successful
      .map((r) => r.latency_ms ?? 0)
      .sort((a, b) => a - b);

    const p95 = latencies.length
      ? latencies[Math.ceil(latencies.length * 0.95) - 1]
      : null;

    const cost = rows.reduce(
      (sum, r) => sum + (r.estimated_cost_inr ?? 0),
      0
    );

    return {
      model: model.name,
      planned: selectedIds.length,
      attempted: rows.length,
      completed: successful.length,
      failed: rows.length - successful.length,
      remaining: selectedIds.length - rows.length,
      correct,

      accuracy_percent: rows.length
        ? round((correct / rows.length) * 100)
        : null,

      accuracy_on_valid_responses: successful.length
        ? round((correct / successful.length) * 100)
        : null,

      reliability_percent: rows.length
        ? round((successful.length / rows.length) * 100)
        : null,

      mandatory_review_cases: safetyCases.length,

      mandatory_review_accuracy: safetyCases.length
        ? round((safetyCorrect / safetyCases.length) * 100)
        : null,

      average_latency_ms: latencies.length
        ? round(
            latencies.reduce((a, b) => a + b, 0) /
              latencies.length
          )
        : null,

      p95_latency_ms: p95,

      input_tokens: rows.reduce(
        (sum, r) => sum + (r.input_tokens ?? 0),
        0
      ),

      output_tokens: rows.reduce(
        (sum, r) => sum + (r.output_tokens ?? 0),
        0
      ),

      estimated_cost_inr: round(cost),

      average_cost_per_successful_email:
        successful.length
          ? round(cost / successful.length)
          : null,

      unknown_cost_failures: rows.filter(
        (r) =>
          r.status === "error" &&
          r.estimated_cost_inr === undefined
      ).length,
    };
  });

  const report = {
    updated_at: new Date().toISOString(),
    evaluation_version: "2.0.0",
    prompt_version: CLASSIFIER_PROMPT_VERSION,
    dataset_hash: datasetHash,
    selected_ids: selectedIds,
    model_configuration: models,
    planned_cases_per_model: selectedIds.length,
    budget_inr: budget,
    estimated_total_cost_inr: round(totalCost),
    stopped_reason: stoppedReason,

    complete:
      results.length === selectedIds.length * models.length,

    limitations: [
      "Dataset was previously used for prompt tuning.",
      "Classification benchmark only, not full inbox workflow.",
      "Costs are estimates based on available token usage.",
      "Failed requests and retries may incur unrecorded charges.",
      "Budget guard is an estimate, not a hard billing limit.",
      "Mandatory review metric covers refunds and complaints.",
      "Mandatory review includes classifier safety overrides.",
      "Legacy checkpoint rows cannot verify the original dataset hash.",
      "Failed attempts are retained and not retried during resume.",
    ],

    summary,
    results,
  };

  const temporaryPath = `${REPORT_PATH}.tmp`;

  fs.writeFileSync(
    temporaryPath,
    JSON.stringify(report, null, 2),
    "utf-8"
  );

  fs.renameSync(temporaryPath, REPORT_PATH);

  return summary;
}

function loadPreviousResults(
  selected: CustomerEmail[]
): Set<string> {
  const attempted = new Set<string>();

  if (!resume) {
    return attempted;
  }

  if (!fs.existsSync(REPORT_PATH)) {
    throw new Error("Resume requested but report does not exist");
  }

  const previous = JSON.parse(
    fs.readFileSync(REPORT_PATH, "utf-8")
  );

  if (previous.prompt_version !== CLASSIFIER_PROMPT_VERSION) {
    throw new Error("Cannot resume: classifier prompt changed");
  }

  if (previous.planned_cases_per_model !== selected.length) {
    throw new Error("Cannot resume: case limit changed");
  }

  if (
    previous.dataset_hash &&
    previous.dataset_hash !== datasetHash
  ) {
    throw new Error("Cannot resume: dataset changed");
  }

  if (
    previous.selected_ids &&
    JSON.stringify(previous.selected_ids) !==
      JSON.stringify(selectedIds)
  ) {
    throw new Error("Cannot resume: selected cases changed");
  }

  if (
    previous.model_configuration &&
    JSON.stringify(previous.model_configuration) !==
      JSON.stringify(models)
  ) {
    throw new Error("Cannot resume: model configuration changed");
  }

  if (!Array.isArray(previous.results)) {
    throw new Error("Invalid checkpoint results");
  }

  const selectedMap = new Map(
    selected.map((email) => [email.id, email])
  );

  const modelNames = new Set(
    models.map((model) => model.name)
  );

  for (const row of previous.results as EvaluationResult[]) {
    const email = selectedMap.get(row.id);

    if (
      !email ||
      !modelNames.has(row.model) ||
      row.expected !== email.expected_intent ||
      !["completed", "error"].includes(row.status)
    ) {
      throw new Error("Incompatible checkpoint row");
    }

    const key = resultKey(row.id, row.model);

    if (attempted.has(key)) {
      throw new Error("Duplicate checkpoint row");
    }

    if (row.status === "completed") {
      const model = models.find(
        (m) => m.name === row.model
      )!;

      if (
        !Number.isFinite(row.input_tokens) ||
        !Number.isFinite(row.output_tokens) ||
        !Number.isFinite(row.latency_ms) ||
        row.input_tokens! < 0 ||
        row.output_tokens! < 0 ||
        row.latency_ms! < 0
      ) {
        throw new Error("Invalid checkpoint metrics");
      }

      row.estimated_cost_inr = round(
        (
          row.input_tokens! * model.inputPrice +
          row.output_tokens! * model.outputPrice
        ) / 1_000_000
      );
    }

    row.mandatory_human_review =
      mandatoryReview(row.expected);

    results.push(row);
    attempted.add(key);

    totalCost += row.estimated_cost_inr ?? 0;
  }

  if (!previous.dataset_hash) {
    console.warn(
      "Legacy checkpoint: dataset hash unavailable. " +
      "Validated model names, case IDs, labels and prompt version."
    );
  }

  console.log(
    `Resumed ${results.length} previous attempts`
  );

  console.log(
    `Previous estimated cost: INR ${totalCost.toFixed(4)}`
  );

  return attempted;
}

async function main() {
  if (
    models.some((m) => !m.name?.trim()) ||
    models[0].name === models[1].name
  ) {
    throw new Error(
      "Configure two different evaluation models."
    );
  }

  const rawDataset = fs.readFileSync(
    "datasets/customer-emails.json",
    "utf-8"
  );

  datasetHash = createHash("sha256")
    .update(rawDataset)
    .digest("hex");

  const emails: CustomerEmail[] = JSON.parse(rawDataset);

  if (!Array.isArray(emails) || emails.length === 0) {
    throw new Error("Evaluation dataset is empty");
  }

  if (new Set(emails.map((e) => e.id)).size !== emails.length) {
    throw new Error("Duplicate email IDs in dataset");
  }

  const selected: CustomerEmail[] = [];

  const groups = new Map<string, CustomerEmail[]>();

  for (const email of emails) {
    const group = groups.get(email.expected_intent) ?? [];

    group.push(email);
    groups.set(email.expected_intent, group);
  }

  while (selected.length < caseLimit) {
    let added = false;

    for (const group of groups.values()) {
      if (selected.length >= caseLimit) break;

      const email = group.shift();

      if (email) {
        selected.push(email);
        added = true;
      }
    }

    if (!added) break;
  }

  selectedIds = selected.map((email) => email.id);

  const attempted = loadPreviousResults(selected);

  console.log(
    `Comparing ${models.length} models on ${selected.length} emails`
  );

  console.log(`Estimated budget: INR ${budget}`);

  console.log(
    `Remaining requests: ${
      selected.length * models.length - attempted.size
    }`
  );

  evaluation:
  for (const email of selected) {
    for (const model of models) {
      const key = resultKey(email.id, model.name);

      if (attempted.has(key)) {
        continue;
      }

      const estimatedNextCost =
        (
          1500 * model.inputPrice +
          300 * model.outputPrice
        ) / 1_000_000;

      if (totalCost + estimatedNextCost > budget) {
        stoppedReason = "Estimated budget limit reached";
        break evaluation;
      }

      try {
        const { classification, metrics } =
          await classifyWithMetrics(
            {
              subject: email.subject,
              body: email.body,
            },
            model.name
          );

        const cost =
          (
            metrics.input_tokens * model.inputPrice +
            metrics.output_tokens * model.outputPrice
          ) / 1_000_000;

        totalCost += cost;

        const correct =
          classification.intent === email.expected_intent;

        results.push({
          id: email.id,
          model: model.name,
          returned_model: metrics.returned_model,
          expected: email.expected_intent,
          predicted: classification.intent,
          correct,
          needs_human: classification.needsHuman,

          mandatory_human_review:
            mandatoryReview(email.expected_intent),

          confidence: classification.confidence,
          latency_ms: metrics.latency_ms,
          input_tokens: metrics.input_tokens,
          output_tokens: metrics.output_tokens,
          estimated_cost_inr: round(cost),
          status: "completed",
        });

        console.log(
          `${email.id} | ${model.name} | ` +
          `${correct ? "PASS" : "FAIL"} | ` +
          `${metrics.latency_ms}ms | ` +
          `INR ${cost.toFixed(4)} | ` +
          `Total INR ${totalCost.toFixed(4)}`
        );

      } catch (error) {
        const details = getErrorDetails(error);

        results.push({
          id: email.id,
          model: model.name,
          expected: email.expected_intent,
          correct: false,
          mandatory_human_review:
            mandatoryReview(email.expected_intent),
          status: "error",
          error: details.name,
          error_message: details.message,
          http_status: details.status,
        });

        console.error(
          `${email.id} | ${model.name} | ERROR | ` +
          `${details.name} | ${details.message}`
        );

        // Stop on critical provider or account errors.
        const critical =
          [401, 402, 403, 404, 429].includes(
            details.status ?? 0
          ) ||
          [
            "AuthenticationError",
            "PermissionDeniedError",
            "RateLimitError",
            "NotFoundError",
          ].includes(details.name);

        if (critical) {
          stoppedReason =
            `Critical provider error: ${details.name}`;

          attempted.add(key);
          saveReport();

          break evaluation;
        }

        // Record malformed JSON and other individual
        // failures without interrupting the benchmark.
        console.log(
          "Failure recorded. Continuing evaluation."
        );
      }

      attempted.add(key);
      saveReport();

      await new Promise(
        (resolve) => setTimeout(resolve, 500)
      );
    }
  }

  console.log("\nMODEL COMPARISON SUMMARY");

  console.table(saveReport());

  console.log(
    `Estimated total cost: INR ${totalCost.toFixed(4)}`
  );

  console.log(
    `Total attempted: ${results.length}/` +
    `${selected.length * models.length}`
  );

  console.log(`Report: ${REPORT_PATH}`);

  if (stoppedReason) {
    console.log("Stopped:", stoppedReason);
    process.exitCode = 1;
  } else {
    console.log("Evaluation completed.");
  }
}

main().catch((error) => {
  console.error(getErrorDetails(error));
  process.exitCode = 1;
});
