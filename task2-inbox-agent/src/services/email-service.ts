
import { db } from "../database/connection.js";
import type {
  ResultSetHeader,
  RowDataPacket,
} from "mysql2";

import { sendCustomerReply } from "./mail-service.js";
import { updateAutonomy } from "./autonomy-service.js";

interface EmailRow extends RowDataPacket {
  sender: string;
  subject: string;
  final_reply: string | null;
  ai_draft: string;
  status: string;
  intent: string;
  needs_human: number;
}

interface AutonomyRow extends RowDataPacket {
  consecutive_unchanged: number;
  autonomous_enabled: number;
}

export async function saveEmail(
  message: {
    id: string;
    from: string;
    subject: string;
    body: string;
  },
  classification: {
    intent: string;
    confidence: number;
    needsHuman: boolean;
  },
  reply: {
    body: string;
    citations: string[];
    needsHuman: boolean;
  }
) {
  if (!message.id?.trim() || !message.from?.trim()) {
    throw new Error("Invalid email information");
  }

  // Duplicate email IDs must not overwrite existing records.
  const sql = `
    INSERT INTO emails (
      id,
      sender,
      subject,
      original_body,
      intent,
      classification_confidence,
      ai_draft,
      citations,
      needs_human,
      status
    )
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending_approval')
    ON DUPLICATE KEY UPDATE id = id
  `;

  const [result] = await db.execute<ResultSetHeader>(
    sql,
    [
      message.id,
      message.from,
      message.subject,
      message.body,
      classification.intent,
      classification.confidence,
      reply.body,
      JSON.stringify(reply.citations),
      classification.needsHuman || reply.needsHuman,
    ]
  );

  return result;
}

export async function queueReply(
  messageId: string,
  body: string
) {
  if (
    typeof body !== "string" ||
    !body.trim()
  ) {
    throw new Error("Reply cannot be empty");
  }

  if (body.length > 50000) {
    throw new Error("Reply exceeds maximum length");
  }

  const connection = await db.getConnection();

  try {
    await connection.beginTransaction();

    const [rows] =
      await connection.execute<EmailRow[]>(
        `SELECT status
         FROM emails
         WHERE id = ?
         FOR UPDATE`,
        [messageId]
      );

    if (rows.length === 0) {
      throw new Error("Email not found");
    }

    if (rows[0].status !== "pending_approval") {
      throw new Error(
        `Cannot edit email with status: ${rows[0].status}`
      );
    }

    await connection.execute(
      `UPDATE emails
       SET final_reply = ?
       WHERE id = ?
         AND status = 'pending_approval'`,
      [body.trim(), messageId]
    );

    await connection.commit();
  } catch (error) {
    await connection.rollback();
    throw error;
  } finally {
    connection.release();
  }
}

// Claim and read the email in one transaction.
async function claimEmail(
  messageId: string,
  autonomous: boolean
): Promise<EmailRow | null> {
  const connection = await db.getConnection();

  try {
    await connection.beginTransaction();

    const [rows] =
      await connection.execute<EmailRow[]>(
        `SELECT sender, subject, final_reply,
                ai_draft, status, intent, needs_human
         FROM emails
         WHERE id = ?
         FOR UPDATE`,
        [messageId]
      );

    if (rows.length === 0) {
      throw new Error("Email not found");
    }

    const email = rows[0];

    if (autonomous) {
      if (
        email.status !== "pending_approval" ||
        Boolean(email.needs_human) ||
        !email.ai_draft?.trim()
      ) {
        await connection.rollback();
        return null;
      }

      // Never automatically send a human-edited draft.
      if (
        email.final_reply !== null &&
        email.final_reply.trim() !== email.ai_draft.trim()
      ) {
        await connection.rollback();
        return null;
      }

      const [rules] =
        await connection.execute<AutonomyRow[]>(
          `SELECT consecutive_unchanged,
                  autonomous_enabled
           FROM autonomy_rules
           WHERE category = ?
           FOR UPDATE`,
          [email.intent]
        );

      if (
        rules.length === 0 ||
        !rules[0].autonomous_enabled ||
        rules[0].consecutive_unchanged < 20
      ) {
        await connection.rollback();
        return null;
      }
    } else {
      if (email.status !== "approved") {
        throw new Error(
          "Only approved emails can be sent"
        );
      }

      if (!email.final_reply?.trim()) {
        throw new Error("Approved reply is empty");
      }
    }

    const replyBody = autonomous
      ? email.ai_draft.trim()
      : email.final_reply!.trim();

    const [claim] =
      await connection.execute<ResultSetHeader>(
        `UPDATE emails
         SET status = 'sending',
             final_reply = ?
         WHERE id = ?
           AND status = ?`,
        [
          replyBody,
          messageId,
          email.status,
        ]
      );

    if (claim.affectedRows !== 1) {
      throw new Error("Unable to claim email");
    }

    await connection.commit();

    return {
      ...email,
      final_reply: replyBody,
      status: "sending",
    };
  } catch (error) {
    await connection.rollback();
    throw error;
  } finally {
    connection.release();
  }
}

async function deliverClaimedEmail(
  messageId: string,
  email: EmailRow,
  autonomous: boolean
) {
  const replyBody = email.final_reply!;

  const unchanged =
    email.ai_draft.trim() === replyBody.trim();

  let delivery;

  try {
    delivery = await sendCustomerReply(
      email.sender,
      email.subject,
      replyBody
    );

    const [result] =
      await db.execute<ResultSetHeader>(
        `UPDATE emails
         SET status = 'sent',
             sent_at = CURRENT_TIMESTAMP
         WHERE id = ?
           AND status = 'sending'`,
        [messageId]
      );

    if (result.affectedRows !== 1) {
      throw new Error(
        "Delivery status could not be persisted"
      );
    }
  } catch (error) {
    // SMTP delivery may have occurred.
    // Never automatically reset or retry.
    console.error(
      JSON.stringify({
        event: "email_delivery_uncertain",
        messageId,
        autonomous,
        timestamp: new Date().toISOString(),
      })
    );

    throw error;
  }

  let autonomy = null;
  let learningUpdated = false;

  // Only genuine human-approved sends affect the streak.
  if (!autonomous) {
    try {
      autonomy = await updateAutonomy(
        email.intent,
        unchanged && !Boolean(email.needs_human)
      );

      learningUpdated = true;
    } catch (error) {
      // The email was already sent.
      // A learning failure must not trigger another send.
      console.error(
        JSON.stringify({
          event: "autonomy_update_failed",
          messageId,
        })
      );
    }
  }

  console.info(
    JSON.stringify({
      event: "email_sent",
      messageId,
      autonomous,
      unchanged,
      learningUpdated,
      timestamp: new Date().toISOString(),
    })
  );

  return {
    messageId,
    status: "sent",
    unchanged,
    autonomous,
    autonomy,
    learningUpdated,
    delivery,
  };
}

export async function sendApprovedEmail(
  messageId: string
) {
  const email = await claimEmail(
    messageId,
    false
  );

  if (!email) {
    return { status: "already_processing" };
  }

  return deliverClaimedEmail(
    messageId,
    email,
    false
  );
}

export async function sendAutonomousEmail(
  messageId: string
) {
  if (
    process.env.AUTONOMOUS_SENDING_ENABLED !== "true"
  ) {
    return { status: "pending_approval" };
  }

  const email = await claimEmail(
    messageId,
    true
  );

  if (!email) {
    return { status: "pending_approval" };
  }

  return deliverClaimedEmail(
    messageId,
    email,
    true
  );
}
