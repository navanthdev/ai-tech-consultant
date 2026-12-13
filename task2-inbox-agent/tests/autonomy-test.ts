
import "dotenv/config";
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";

import { db } from "../src/database/connection.js";

import {
  updateAutonomy,
  revokeAutonomy,
  isAutonomyEnabled,
} from "../src/services/autonomy-service.js";

const categoryA = `test_a_${randomUUID()}`;
const categoryB = `test_b_${randomUUID()}`;

let passed = 0;
let failed = 0;

async function test(
  name: string,
  action: () => Promise<void>
) {
  try {
    await action();
    passed++;
    console.log(`PASS: ${name}`);
  } catch (error) {
    failed++;
    console.error(`FAIL: ${name}`, error);
  }
}

async function run() {
  try {
    await test(
      "01 - New category autonomy disabled",
      async () => {
        assert.equal(
          await isAutonomyEnabled(categoryA),
          false
        );
      }
    );

    await test(
      "02 - 19 unchanged approvals remain disabled",
      async () => {
        for (let i = 0; i < 19; i++) {
          const result = await updateAutonomy(
            categoryA,
            true
          );

          assert.equal(
            result.consecutiveUnchanged,
            i + 1
          );

          assert.equal(
            result.autonomousEnabled,
            false
          );
        }
      }
    );

    await test(
      "03 - 20th unchanged approval enables autonomy",
      async () => {
        const result = await updateAutonomy(
          categoryA,
          true
        );

        assert.equal(result.consecutiveUnchanged, 20);
        assert.equal(result.autonomousEnabled, true);

        assert.equal(
          await isAutonomyEnabled(categoryA),
          true
        );
      }
    );

    await test(
      "04 - Independent category learning",
      async () => {
        assert.equal(
          await isAutonomyEnabled(categoryB),
          false
        );

        const result = await updateAutonomy(
          categoryB,
          true
        );

        assert.equal(result.consecutiveUnchanged, 1);
        assert.equal(result.autonomousEnabled, false);

        assert.equal(
          await isAutonomyEnabled(categoryA),
          true
        );
      }
    );

    await test(
      "05 - Human correction resets autonomy",
      async () => {
        const result = await updateAutonomy(
          categoryA,
          false
        );

        assert.equal(result.consecutiveUnchanged, 0);
        assert.equal(result.autonomousEnabled, false);

        assert.equal(
          await isAutonomyEnabled(categoryA),
          false
        );
      }
    );

    await test(
      "06 - Recovery requires 20 unchanged approvals",
      async () => {
        for (let i = 0; i < 20; i++) {
          const result = await updateAutonomy(
            categoryA,
            true
          );

          assert.equal(
            result.consecutiveUnchanged,
            i + 1
          );

          assert.equal(
            result.autonomousEnabled,
            i === 19
          );
        }
      }
    );

    await test(
      "07 - Quality failure revokes autonomy",
      async () => {
        await revokeAutonomy(categoryA);

        assert.equal(
          await isAutonomyEnabled(categoryA),
          false
        );

        const [rows] = await db.execute<any[]>(
          `SELECT consecutive_unchanged,
                  autonomous_enabled,
                  quality_failures
           FROM autonomy_rules
           WHERE category = ?`,
          [categoryA]
        );

        assert.equal(rows[0].consecutive_unchanged, 0);
        assert.equal(rows[0].autonomous_enabled, 0);
        assert.equal(rows[0].quality_failures, 1);
      }
    );

    await test(
      "08 - Concurrent updates preserve streak",
      async () => {
        // Category B already has one unchanged approval.
        await Promise.all(
          Array.from(
            { length: 19 },
            () => updateAutonomy(categoryB, true)
          )
        );

        const [rows] = await db.execute<any[]>(
          `SELECT consecutive_unchanged
           FROM autonomy_rules
           WHERE category = ?`,
          [categoryB]
        );

        assert.equal(rows[0].consecutive_unchanged, 20);

        assert.equal(
          await isAutonomyEnabled(categoryB),
          true
        );

        assert.equal(
          await isAutonomyEnabled(categoryA),
          false
        );
      }
    );

    console.log("\nAutonomy learning evaluation");
    console.log(`Total: ${passed + failed}`);
    console.log(`Passed: ${passed}/8`);
    console.log(`Failed: ${failed}/8`);
    console.log("AI API calls: 0");
    console.log("Emails sent: 0");

    if (failed > 0) {
      process.exitCode = 1;
    }
  } finally {
    try {
      await db.execute(
        `DELETE FROM autonomy_rules
         WHERE category IN (?, ?)`,
        [categoryA, categoryB]
      );

      console.log("Temporary autonomy records cleaned up.");
    } finally {
      await db.end();
    }
  }
}

run().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
