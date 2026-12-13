import "dotenv/config";
import express from "express";
import cors from "cors";

import { handleEmail } from "./index.js";
import {
  db,
  testDatabaseConnection
} from "./database/connection.js";

import { recordFeedback } from "./services/feedback-service.js";
import {
  queueReply,
  sendApprovedEmail
} from "./services/email-service.js";

import { reportQualityFailure } from "./services/autonomy-service.js";
import { verifySmtpConnection } from "./services/mail-service.js";
import { fetchUnreadEmails } from "./services/gmail-inbox-service.js";

const app = express();
const PORT = Number(process.env.PORT ?? 3000);

app.use(cors());
app.use(express.json());


// Health check
app.get("/health", (_req, res) => {
  res.json({
    status: "ok",
    service: "Inbox Agent"
  });
});


// List emails and drafts
app.get("/emails", async (_req, res) => {
  try {
    const [rows] = await db.query(`
      SELECT
        id,
        sender,
        subject,
        original_body,
        intent,
        classification_confidence,
        ai_draft,
        final_reply,
        citations,
        needs_human,
        status,
        sent_at
      FROM emails
      ORDER BY id DESC
      LIMIT 100
    `);

    return res.json(rows);

  } catch (error) {
    console.error("Inbox retrieval failed:", error);

    return res.status(500).json({
      error: "Failed to retrieve inbox"
    });
  }
});


// Process incoming email
app.post("/emails/process", async (req, res) => {
  try {
    const { id, from, subject, body } = req.body;

    if (!id || !from || !subject || !body) {
      return res.status(400).json({
        error: "id, from, subject and body are required"
      });
    }

    const result = await handleEmail({
      id,
      from,
      subject,
      body
    });

    return res.json({
      emailId: id,
      ...result
    });

  } catch (error) {
    console.error("Email processing failed:", error);

    return res.status(500).json({
      error: "Failed to process email"
    });
  }
});


// Approve or edit an AI-generated reply
app.post("/emails/:id/approve", async (req, res) => {
  try {
    const { finalReply } = req.body;

    if (
      typeof finalReply !== "string" ||
      !finalReply.trim()
    ) {
      return res.status(400).json({
        error: "finalReply is required"
      });
    }

    const result = await recordFeedback(
      req.params.id,
      finalReply
    );

    return res.json({
      message: "Reply approved and feedback recorded",
      ...result
    });

  } catch (error) {
    console.error("Approval failed:", error);

    return res.status(500).json({
      error: "Failed to approve reply"
    });
  }
});


// Save an edited draft without approving
app.post("/emails/:id/edit", async (req, res) => {
  try {
    const { body } = req.body;

    if (
      typeof body !== "string" ||
      !body.trim()
    ) {
      return res.status(400).json({
        error: "body is required"
      });
    }

    await queueReply(req.params.id, body);

    return res.json({
      message: "Draft updated successfully",
      emailId: req.params.id
    });

  } catch (error) {
    console.error("Draft update failed:", error);

    return res.status(500).json({
      error: "Failed to update draft"
    });
  }
});


// Send an approved email
app.post("/emails/:id/send", async (req, res) => {
  try {
    const result = await sendApprovedEmail(
      req.params.id
    );

    return res.json({
      message:
        result.status === "sent"
          ? "Approved reply sent successfully"
          : "Email was not sent",
      ...result
    });

  } catch (error) {
    return res.status(400).json({
      error:
        error instanceof Error
          ? error.message
          : "Email sending failed"
    });
  }
});


// Report quality failure and revoke autonomy
app.post(
  "/emails/:id/quality-failure",
  async (req, res) => {
    try {
      const result = await reportQualityFailure(
        req.params.id
      );

      return res.json(result);

    } catch (error) {
      console.error(
        "Quality failure reporting failed:",
        error
      );

      return res.status(500).json({
        error: "Failed to revoke autonomy"
      });
    }
  }
);


// Verify Gmail SMTP connection
app.get("/smtp/verify", async (_req, res) => {
  try {
    const result = await verifySmtpConnection();

    return res.json({
      message: "Gmail SMTP connected successfully",
      ...result
    });

  } catch (error) {
    return res.status(500).json({
      error:
        error instanceof Error
          ? error.message
          : "SMTP verification failed"
    });
  }
});


// Synchronize unread Gmail messages
app.post("/gmail/sync", async (_req, res) => {
  try {
    const result = await fetchUnreadEmails();

    return res.json({
      message: "Gmail inbox sync completed",
      ...result
    });

  } catch (error) {
    console.error("Gmail sync failed:", error);

    return res.status(500).json({
      error: "Gmail sync failed"
    });
  }
});


// Start server
app.listen(PORT, "127.0.0.1", async () => {
  console.log(
    `Inbox Agent running at http://127.0.0.1:${PORT}`
  );

  try {
    await testDatabaseConnection();

  } catch (error) {
    console.error(
      "MySQL connection failed:",
      error
    );
  }
});