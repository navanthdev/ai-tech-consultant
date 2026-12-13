
import { db } from "../database/connection.js";
import type { RowDataPacket } from "mysql2";

interface AutonomyRow extends RowDataPacket {
  consecutive_unchanged: number;
  autonomous_enabled: number;
  quality_failures: number;
}

interface EmailCategoryRow extends RowDataPacket {
  intent: string;
}

const AUTONOMY_THRESHOLD = 20;
const MAX_RETRIES = 5;

function isRetryable(error: unknown): boolean {
  const dbError = error as {
    code?: string;
    errno?: number;
  };

  return (
    dbError?.code === "ER_LOCK_DEADLOCK" ||
    dbError?.code === "ER_LOCK_WAIT_TIMEOUT" ||
    dbError?.errno === 1213 ||
    dbError?.errno === 1205
  );
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) =>
    setTimeout(resolve, ms)
  );
}

export async function updateAutonomy(
  category: string,
  unchanged: boolean
) {
  if (!category?.trim() || category.length > 50) {
    throw new Error("Invalid autonomy category");
  }

  for (
    let attempt = 0;
    attempt <= MAX_RETRIES;
    attempt++
  ) {
    const connection = await db.getConnection();

    try {
      await connection.beginTransaction();

      // Atomic upsert obtains an exclusive row lock
      // and avoids shared-to-exclusive lock upgrades.
      await connection.execute(
        `INSERT INTO autonomy_rules (
           category,
           consecutive_unchanged,
           autonomous_enabled,
           quality_failures
         )
         VALUES (?, ?, FALSE, 0)
         ON DUPLICATE KEY UPDATE
           consecutive_unchanged =
             CASE
               WHEN ? = TRUE
               THEN consecutive_unchanged + 1
               ELSE 0
             END`,
        [
          category,
          unchanged ? 1 : 0,
          unchanged,
        ]
      );

      // Calculate eligibility using the updated streak.
      await connection.execute(
        `UPDATE autonomy_rules
         SET autonomous_enabled =
           CASE
             WHEN consecutive_unchanged >= ?
             THEN TRUE
             ELSE FALSE
           END
         WHERE category = ?`,
        [AUTONOMY_THRESHOLD, category]
      );

      const [rows] =
        await connection.execute<AutonomyRow[]>(
          `SELECT consecutive_unchanged,
                  autonomous_enabled,
                  quality_failures
           FROM autonomy_rules
           WHERE category = ?`,
          [category]
        );

      if (rows.length !== 1) {
        throw new Error(
          "Autonomy rule could not be retrieved"
        );
      }

      const result = {
        category,
        consecutiveUnchanged:
          Number(rows[0].consecutive_unchanged),
        autonomousEnabled:
          Boolean(rows[0].autonomous_enabled),
      };

      await connection.commit();

      return result;
    } catch (error) {
      await connection.rollback();

      if (
        !isRetryable(error) ||
        attempt === MAX_RETRIES
      ) {
        throw error;
      }

      console.warn(
        JSON.stringify({
          event: "autonomy_transaction_retry",
          category,
          attempt: attempt + 1,
        })
      );
    } finally {
      connection.release();
    }

    // Exponential backoff with random jitter.
    await sleep(
      50 * Math.pow(2, attempt) +
      Math.floor(Math.random() * 50)
    );
  }

  throw new Error("Autonomy update failed");
}

export async function revokeAutonomy(
  category: string
) {
  await db.execute(
    `INSERT INTO autonomy_rules (
       category,
       consecutive_unchanged,
       autonomous_enabled,
       quality_failures
     )
     VALUES (?, 0, FALSE, 1)
     ON DUPLICATE KEY UPDATE
       autonomous_enabled = FALSE,
       consecutive_unchanged = 0,
       quality_failures = quality_failures + 1`,
    [category]
  );

  return {
    category,
    autonomousEnabled: false,
  };
}

export async function reportQualityFailure(
  messageId: string
) {
  const [rows] =
    await db.execute<EmailCategoryRow[]>(
      `SELECT intent
       FROM emails
       WHERE id = ?`,
      [messageId]
    );

  if (rows.length === 0) {
    throw new Error("Email not found");
  }

  const category = rows[0].intent;

  await revokeAutonomy(category);

  return {
    messageId,
    category,
    autonomousEnabled: false,
    message:
      "Autonomy revoked. Human approval is required.",
  };
}

export async function isAutonomyEnabled(
  category: string
) {
  const [rows] =
    await db.execute<AutonomyRow[]>(
      `SELECT consecutive_unchanged,
              autonomous_enabled,
              quality_failures
       FROM autonomy_rules
       WHERE category = ?`,
      [category]
    );

  if (rows.length === 0) {
    return false;
  }

  return (
    Boolean(rows[0].autonomous_enabled) &&
    Number(rows[0].consecutive_unchanged) >=
      AUTONOMY_THRESHOLD
  );
}
