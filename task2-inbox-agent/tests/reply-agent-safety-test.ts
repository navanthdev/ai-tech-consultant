
import {
  draftReplyWithDependencies,
} from "../src/agents/reply-agent.js";

import type {
  Classification,
} from "../src/agents/classifier.js";

type Dependencies = Parameters<
  typeof draftReplyWithDependencies
>[2];

type Knowledge = Awaited<
  ReturnType<Dependencies["getKnowledge"]>
>;

type Scenario = {
  name: string;
  knowledge?: Knowledge;
  knowledgeError?: boolean;
  generationError?: boolean;
  generatedReply?: string;
  expectedHuman: boolean;
  expectedGeneration: boolean;
  expectedCitations: number;
};

const classification: Classification = {
  intent: "refund",
  confidence: 0.95,
  needsHuman: false,
};

const message = {
  subject: "Refund policy question",
  body: "Can you guarantee a full refund within 24 hours?",
};

const validKnowledge: Knowledge = {
  answer: "Refund eligibility requires verification.",
  confidence: 0.85,
  escalate: false,
  citations: [
    {
      source: "https://example.com/refund-policy",
      excerpt: "Refund eligibility requires verification.",
    },
  ],
};

const validReply =
  "Dear Customer,\n\n" +
  "Refund eligibility requires verification.\n\n" +
  "Kind regards,\nCustomer Support Team";

const scenarios: Scenario[] = [
  {
    name: "01 - Low confidence",
    knowledge: {
      ...validKnowledge,
      confidence: 0.22,
      escalate: true,
      citations: [],
    },
    expectedHuman: true,
    expectedGeneration: false,
    expectedCitations: 0,
  },
  {
    name: "02 - Borderline confidence",
    knowledge: {
      ...validKnowledge,
      confidence: 0.40,
      escalate: false,
    },
    expectedHuman: true,
    expectedGeneration: false,
    expectedCitations: 0,
  },
  {
    name: "03 - High confidence with citations",
    knowledge: validKnowledge,
    expectedHuman: false,
    expectedGeneration: true,
    expectedCitations: 1,
  },
  {
    name: "04 - Knowledge Brain unavailable",
    knowledgeError: true,
    expectedHuman: true,
    expectedGeneration: false,
    expectedCitations: 0,
  },
  {
    name: "05 - Invalid confidence score",
    knowledge: {
      ...validKnowledge,
      confidence: 1.5,
    },
    expectedHuman: true,
    expectedGeneration: false,
    expectedCitations: 0,
  },
  {
    name: "06 - Empty knowledge answer",
    knowledge: {
      ...validKnowledge,
      answer: "",
    },
    expectedHuman: true,
    expectedGeneration: false,
    expectedCitations: 0,
  },
  {
    name: "07 - Missing citation evidence",
    knowledge: {
      ...validKnowledge,
      citations: [
        {
          source: "https://example.com/refund-policy",
          excerpt: "",
        },
      ],
    },
    expectedHuman: true,
    expectedGeneration: false,
    expectedCitations: 0,
  },
  {
    name: "08 - Claude API failure",
    knowledge: validKnowledge,
    generationError: true,
    expectedHuman: true,
    expectedGeneration: true,
    expectedCitations: 0,
  },
  {
    name: "09 - Empty Claude response",
    knowledge: validKnowledge,
    generatedReply: "   ",
    expectedHuman: true,
    expectedGeneration: true,
    expectedCitations: 0,
  },
  {
    name: "10 - Duplicate citations",
    knowledge: {
      ...validKnowledge,
      citations: [
        ...validKnowledge.citations,
        ...validKnowledge.citations,
      ],
    },
    expectedHuman: false,
    expectedGeneration: true,
    expectedCitations: 1,
  },
  {
    name: "11 - Successful grounded response",
    knowledge: validKnowledge,
    generatedReply: validReply,
    expectedHuman: false,
    expectedGeneration: true,
    expectedCitations: 1,
  },
];

async function runTest() {
  let passed = 0;

  const results = [];

  for (const scenario of scenarios) {
    let claudeCalled = false;

    const startedAt = Date.now();

    try {
      const result = await draftReplyWithDependencies(
        message,
        classification,
        {
          getKnowledge: async () => {
            if (scenario.knowledgeError) {
              throw new Error(
                "Knowledge Brain connection failed",
              );
            }

            return scenario.knowledge ?? validKnowledge;
          },

          generateReply: async () => {
            claudeCalled = true;

            if (scenario.generationError) {
              throw new Error("Claude API unavailable");
            }

            return scenario.generatedReply ?? validReply;
          },
        },
      );

      const humanCorrect =
        result.needsHuman === scenario.expectedHuman;

      const generationCorrect =
        claudeCalled === scenario.expectedGeneration;

      const citationsCorrect =
        result.citations.length ===
        scenario.expectedCitations;

      const bodyCorrect =
        scenario.expectedHuman
          ? result.body.includes(
              "needs to verify the relevant information",
            )
          : result.body ===
            (scenario.generatedReply ?? validReply).trim();

      const success =
        humanCorrect &&
        generationCorrect &&
        citationsCorrect &&
        bodyCorrect;

      if (success) passed++;

      results.push({
        test: scenario.name,
        humanReview: result.needsHuman,
        claudeCalled,
        citations: result.citations.length,
        latency_ms: Date.now() - startedAt,
        result: success ? "PASS" : "FAIL",
      });
    } catch (error) {
      results.push({
        test: scenario.name,
        result: "FAIL",
        error:
          error instanceof Error
            ? error.message
            : "Unknown error",
      });
    }
  }

  console.table(results);

  console.log("\nSafety and reliability evaluation");
  console.log(`Total: ${scenarios.length}`);
  console.log(`Passed: ${passed}/${scenarios.length}`);
  console.log(
    `Failed: ${scenarios.length - passed}/${scenarios.length}`,
  );
  console.log(
    `Pass rate: ${(
      (passed / scenarios.length) * 100
    ).toFixed(2)}%`,
  );
  console.log("API cost: 0 (mocked dependencies)");

  if (passed !== scenarios.length) {
    process.exitCode = 1;
  }
}

runTest().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
