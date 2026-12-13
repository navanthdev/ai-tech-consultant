
import { db } from "../database/connection.js";
import type {
  ResultSetHeader,
  RowDataPacket,
} from "mysql2";

interface EmailRow extends RowDataPacket {
  intent: string;
  ai_draft: string;
  status: string;
}

export async function recordFeedback(
  messageId: string,
  correctedBody: string
) {
  if (
    typeof messageId !== "string" ||
    !messageId.trim()
  ) {
    throw new Error("Invalid email ID");
  }

  if (
    typeof correctedBody !== "string" ||
    !correctedBody.trim()
  ) {
    throw new Error("Reply cannot be empty");
  }

  if (correctedBody.length > 50000) {
    throw new Error("Reply exceeds maximum length");
  }

  const connection = await db.getConnection();

  try {
    await connection.beginTransaction();

    // Lock the email during approval.
    const [rows] = await connection.execute<EmailRow[]>(
      `SELECT intent, ai_draft, status
       FROM emails
       WHERE id = ?
       FOR UPDATE`,
      [messageId]
    );

    if (rows.length === 0) {
      throw new Error("Email not found");
    }

    const email = rows[0];

    // Prevent duplicate approval and reapproval
    // of emails that are sending or already sent.
    if (email.status !== "pending_approval") {
      throw new Error(
        `Cannot approve email with status: ${email.status}`
      );
    }

    const finalReply = correctedBody.trim();

    const unchanged =
      email.ai_draft.trim() === finalReply;

    // Store the human approval and feedback.
    await connection.execute<ResultSetHeader>(
      `INSERT INTO feedback
       (
         email_id,
         category,
         original_draft,
         final_reply,
         unchanged
       )
       VALUES (?, ?, ?, ?, ?)`,
      [
        messageId,
        email.intent,
        email.ai_draft,
        finalReply,
        unchanged,
      ]
    );

    // Approve only emails awaiting human review.
    const [result] =
      await connection.execute<ResultSetHeader>(
        `UPDATE emails
         SET final_reply = ?,
             status = 'approved'
         WHERE id = ?
           AND status = 'pending_approval'`,
        [finalReply, messageId]
      );

    if (result.affectedRows !== 1) {
      throw new Error("Email approval failed");
    }

    await connection.commit();

    console.info(
      JSON.stringify({
        event: "email_approved",
        messageId,
        category: email.intent,
        unchanged,
        timestamp: new Date().toISOString(),
      })
    );

    return {
      messageId,
      unchanged,
      category: email.intent,
    };
  } catch (error) {
    await connection.rollback();
    throw error;
  } finally {
    connection.release();
  }
}
