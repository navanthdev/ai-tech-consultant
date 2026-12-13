
import "dotenv/config";
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import type { RowDataPacket } from "mysql2";

import { db } from "../src/database/connection.js";

import {
  saveEmail,
  queueReply,
  sendApprovedEmail,
  sendAutonomousEmail,
} from "../src/services/email-service.js";

import {
  recordFeedback,
} from "../src/services/feedback-service.js";

const id = `TEST-${randomUUID()}`;

const message = {
  id,
  from: "test@example.invalid",
  subject: "Database lifecycle test",
  body: "This is a temporary test email.",
};

const classification = {
  intent: "how_to",
  confidence: 0.95,
  needsHuman: false,
};

const reply = {
  body: "Original AI draft.",
  citations: ["https://example.com/test"],
  needsHuman: false,
};

interface EmailRow extends RowDataPacket {
  status: string;
  ai_draft: string;
  final_reply: string | null;
  subject: string;
}

interface CountRow extends RowDataPacket {
  total: number;
}

let passed = 0;
let failed = 0;

async function getEmail(): Promise<EmailRow> {
  const [rows] = await db.execute<EmailRow[]>(
    `SELECT status, ai_draft, final_reply, subject
     FROM emails WHERE id = ?`,
    [id]
  );

  assert.equal(rows.length, 1);

  return rows[0];
}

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
  const originalAutonomy =
    process.env.AUTONOMOUS_SENDING_ENABLED;

  // Disable autonomous delivery for all tests.
  process.env.AUTONOMOUS_SENDING_ENABLED = "false";

  try {
    await test("01 - Save new email", async () => {
      await saveEmail(message, classification, reply);

      const email = await getEmail();

      assert.equal(email.status, "pending_approval");
      assert.equal(email.ai_draft, reply.body);
    });

    await test(
      "02 - Duplicate ingestion preserves record",
      async () => {
        await saveEmail(
          { ...message, subject: "Overwritten subject" },
          classification,
          { ...reply, body: "Overwritten draft" }
        );

        const email = await getEmail();

        assert.equal(email.subject, message.subject);
        assert.equal(email.ai_draft, reply.body);
      }
    );

    await test(
      "03 - Edit pending email",
      async () => {
        await queueReply(id, "Human-edited reply.");

        const email = await getEmail();

        assert.equal(
          email.final_reply,
          "Human-edited reply."
        );

        assert.equal(email.status, "pending_approval");
      }
    );

    await test(
      "04 - Send unapproved email blocked",
      async () => {
        const email = await getEmail();

        // Do not invoke sending if setup is invalid.
        assert.equal(email.status, "pending_approval");

        await assert.rejects(
          () => sendApprovedEmail(id),
          /Only approved emails/
        );
      }
    );

    await test(
      "05 - Autonomous sending disabled",
      async () => {
        const result = await sendAutonomousEmail(id);

        assert.equal(result.status, "pending_approval");

        const email = await getEmail();

        assert.equal(email.status, "pending_approval");
      }
    );

    await test(
      "06 - Approve pending email",
      async () => {
        const result = await recordFeedback(
          id,
          "Human-approved reply."
        );

        assert.equal(result.unchanged, false);

        const email = await getEmail();

        assert.equal(email.status, "approved");

        assert.equal(
          email.final_reply,
          "Human-approved reply."
        );
      }
    );

    await test(
      "07 - Duplicate approval blocked",
      async () => {
        await assert.rejects(
          () => recordFeedback(id, "Second approval."),
          /Cannot approve email/
        );

        const [rows] = await db.execute<CountRow[]>(
          `SELECT COUNT(*) AS total
           FROM feedback WHERE email_id = ?`,
          [id]
        );

        assert.equal(Number(rows[0].total), 1);
      }
    );

    await test(
      "08 - Edit approved email blocked",
      async () => {
        await assert.rejects(
          () => queueReply(id, "Unauthorized edit."),
          /Cannot edit email/
        );

        const email = await getEmail();

        assert.equal(email.status, "approved");

        assert.equal(
          email.final_reply,
          "Human-approved reply."
        );
      }
    );

    // Simulate completed delivery in the database.
    // No SMTP request is made.
    await db.execute(
      `UPDATE emails
       SET status = 'sent',
           sent_at = CURRENT_TIMESTAMP
       WHERE id = ?`,
      [id]
    );

    await test(
      "09 - Edit sent email blocked",
      async () => {
        await assert.rejects(
          () => queueReply(id, "Edit after sending."),
          /Cannot edit email/
        );

        assert.equal((await getEmail()).status, "sent");
      }
    );

    await test(
      "10 - Reapprove sent email blocked",
      async () => {
        await assert.rejects(
          () => recordFeedback(id, "Reapproved reply."),
          /Cannot approve email/
        );

        assert.equal((await getEmail()).status, "sent");
      }
    );

    await test(
      "11 - Resend sent email blocked",
      async () => {
        assert.equal((await getEmail()).status, "sent");

        await assert.rejects(
          () => sendApprovedEmail(id),
          /Only approved emails/
        );

        assert.equal((await getEmail()).status, "sent");
      }
    );

    await test(
      "12 - Reprocess sent email preserves status",
      async () => {
        await saveEmail(
          message,
          classification,
          { ...reply, body: "New AI draft." }
        );

        const email = await getEmail();

        assert.equal(email.status, "sent");
        assert.equal(email.ai_draft, reply.body);

        assert.equal(
          email.final_reply,
          "Human-approved reply."
        );
      }
    );

    console.log("\nDatabase lifecycle evaluation");
    console.log(`Total: ${passed + failed}`);
    console.log(`Passed: ${passed}/12`);
    console.log(`Failed: ${failed}/12`);
    console.log("AI API calls: 0");
    console.log("Real email delivery: not tested");

    if (failed > 0) {
      process.exitCode = 1;
    }
  } finally {
    try {
      // Delete child records before parent records.
      await db.execute(
        "DELETE FROM feedback WHERE email_id = ?",
        [id]
      );

      await db.execute(
        "DELETE FROM emails WHERE id = ?",
        [id]
      );

      console.log("Temporary test records cleaned up.");
    } finally {
      if (originalAutonomy === undefined) {
        delete process.env.AUTONOMOUS_SENDING_ENABLED;
      } else {
        process.env.AUTONOMOUS_SENDING_ENABLED =
          originalAutonomy;
      }

      await db.end();
    }
  }
}

run().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
