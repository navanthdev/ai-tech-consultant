
import "dotenv/config";
import fs from "node:fs";
import path from "node:path";
import { classify } from "./agents/classifier.js";

interface CustomerEmail {
  id: string;
  from: string;
  subject: string;
  body: string;
  expected_intent: string;
}

async function main() {
  const filePath = path.resolve("datasets/customer-emails.json");
  const emails: CustomerEmail[] = JSON.parse(
    fs.readFileSync(filePath, "utf-8")
  );

  let correct = 0;
  const results = [];

  for (const email of emails) {
    try {
      const start = Date.now();

      const prediction = await classify({
        subject: email.subject,
        body: email.body,
      });

      const latency = Date.now() - start;
      const isCorrect = prediction.intent === email.expected_intent;

      if (isCorrect) correct++;

      results.push({
        id: email.id,
        expected: email.expected_intent,
        predicted: prediction.intent,
        correct: isCorrect,
        latency_ms: latency,
      });

      console.log(
        `${email.id}: expected=${email.expected_intent}, predicted=${prediction.intent}, correct=${isCorrect}`
      );
    } catch (error) {
      console.error(`Failed ${email.id}:`, error);
    }
  }

  const accuracy = (correct / emails.length) * 100;

  fs.writeFileSync(
    "datasets/evaluation-results.json",
    JSON.stringify(results, null, 2)
  );

  console.log("\nEvaluation completed");
  console.log(`Total: ${emails.length}`);
  console.log(`Correct: ${correct}`);
  console.log(`Accuracy: ${accuracy.toFixed(2)}%`);
}

main().catch(console.error);
