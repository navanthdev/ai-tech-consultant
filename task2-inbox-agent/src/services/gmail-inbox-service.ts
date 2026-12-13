
import "dotenv/config";
import { ImapFlow } from "imapflow";
import { simpleParser } from "mailparser";
import type { RowDataPacket } from "mysql2";

import { handleEmail } from "../index.js";
import { db } from "../database/connection.js";

export const GMAIL_SYNC_VERSION = "2.0.0";

let syncInProgress = false;

function getBatchSize(): number {
  const value = Number(
    process.env.GMAIL_SYNC_BATCH_SIZE ?? "10"
  );

  if (!Number.isInteger(value) || value < 1 || value > 50) {
    throw new Error(
      "GMAIL_SYNC_BATCH_SIZE must be between 1 and 50"
    );
  }

  return value;
}

export async function fetchUnreadEmails() {

  if (syncInProgress) {
    return {
      processed: 0,
      skipped: 0,
      failed: 0,
      matched: 0,
      remaining: 0,
      status: "already_running",
    };
  }

  const user =
    process.env.IMAP_USER ??
    process.env.SMTP_USER;

  const pass =
    process.env.IMAP_PASS ??
    process.env.SMTP_PASS;

  if (!user || !pass) {
    throw new Error("Gmail credentials are missing");
  }

  const batchSize = getBatchSize();

  const subjectFilter =
    process.env.GMAIL_SYNC_SUBJECT_FILTER?.trim();
    console.log("Gmail runtime configuration:", {
      subjectFilter: subjectFilter || "(none)",
      batchSize,
      autonomousSending:
        process.env.AUTONOMOUS_SENDING_ENABLED,
    });
    
    const syncMode =
  process.env.GMAIL_SYNC_MODE ?? "test";

  if (!["test", "production"].includes(syncMode)) {
    throw new Error("Invalid Gmail synchronization mode");
  }

  if (syncMode === "test") {
    if (
      !subjectFilter ||
      process.env.AUTONOMOUS_SENDING_ENABLED !== "false"
    ) {
      throw new Error("Unsafe Gmail test configuration");
    }
  }

  if (syncMode === "production" && subjectFilter) {
    throw new Error(
      "Remove subject filter for production synchronization"
    );
}

  const client = new ImapFlow({
    host: process.env.IMAP_HOST ?? "imap.gmail.com",
    port: Number(process.env.IMAP_PORT ?? 993),
    secure: true,
    auth: { user, pass },
    logger: false,
  });

  let processed = 0;
  let skipped = 0;
  let failed = 0;
  let matched = 0;
  let remaining = 0;

  syncInProgress = true;

  try {

    console.log("Connecting to Gmail IMAP...");

    await client.connect();

    console.log("Gmail IMAP connected");

    const lock = await client.getMailboxLock("INBOX");

    try {

      const mailbox = client.mailbox;

      if (!mailbox || !mailbox.uidValidity) {
        throw new Error(
          "Unable to determine mailbox UID validity"
        );
      }

      const uidValidity =
        mailbox.uidValidity.toString();

      const searchCriteria = subjectFilter
        ? {
            seen: false,
            subject: subjectFilter,
          }
        : {
            seen: false,
          };

      console.log(
        "Gmail sync mode:",
        subjectFilter ? "filtered" : "all_unread"
      );

      const searchResult = await client.search(
        searchCriteria,
        { uid: true }
      );

      const uids = Array.isArray(searchResult)
        ? searchResult
        : [];

      matched = uids.length;

      if (matched === 0) {
        return {
          processed,
          skipped,
          failed,
          matched,
          remaining,
          status: "completed",
        };
      }

      const selectedUids = [...uids]
        .sort((a, b) => a - b)
        .slice(0, batchSize);

      remaining = matched - selectedUids.length;

      console.log("Unread emails matched:", matched);
      console.log("Selected batch:", selectedUids.length);

      // Complete the IMAP fetch operation before
      // issuing any additional IMAP commands.
      const messages = await client.fetchAll(
        selectedUids,
        {
          uid: true,
          source: true,
        },
        { uid: true }
      );

      const fetchedUids = new Set(
        messages.map((message) => message.uid)
      );

      for (const uid of selectedUids) {
        if (!fetchedUids.has(uid)) {
          failed++;

          console.warn(
            "Email unavailable during fetch:",
            uid
          );
        }
      }

      for (const message of messages) {

        try {

          const emailId =
            `gmail-${uidValidity}-${message.uid}`;

          // Check for duplicate processing before
          // parsing or making Claude API calls.
          const [existing] =
            await db.execute<RowDataPacket[]>(
              "SELECT id FROM emails WHERE id = ?",
              [emailId]
            );

          if (existing.length > 0) {

            await client.messageFlagsAdd(
              message.uid,
              ["\\Seen"],
              { uid: true }
            );

            skipped++;

            console.log(
              "Previously processed email skipped:",
              message.uid
            );

            continue;
          }

          if (!message.source) {
            throw new Error(
              "Email source is unavailable"
            );
          }

          const parsed = await simpleParser(
            message.source
          );

          const sender =
            parsed.from?.value?.[0]?.address?.trim();

          const subject =
            parsed.subject?.trim() ||
            "(No subject)";

          const body = parsed.text?.trim();

          if (!sender || !body) {

            skipped++;

            console.warn(
              "Email requires manual inspection:",
              message.uid
            );

            // Keep unread for manual inspection.
            continue;
          }

          if (sender.length > 255) {
            throw new Error(
              "Sender exceeds database field length"
            );
          }

          if (body.length > 50000) {
            throw new Error(
              "Email body exceeds supported length"
            );
          }

          console.log(
            "Processing email UID:",
            message.uid
          );

          await handleEmail({
            id: emailId,
            from: sender,
            subject: subject.slice(0, 500),
            body,
          });

          // Verify persistence before marking as read.
          const [saved] =
            await db.execute<RowDataPacket[]>(
              "SELECT id FROM emails WHERE id = ?",
              [emailId]
            );

          if (saved.length === 0) {
            throw new Error(
              "Processed email was not persisted"
            );
          }

          await client.messageFlagsAdd(
            message.uid,
            ["\\Seen"],
            { uid: true }
          );

          processed++;

          console.log(
            "Email processed successfully:",
            message.uid
          );

        } catch (error) {

          failed++;

          console.error(
            "Email processing failed:",
            {
              uid: message.uid,
              errorType:
                error instanceof Error
                  ? error.name
                  : "UnknownError",
            }
          );

          // Continue processing the remaining emails.
          // Failed emails are not deliberately marked read.
        }
      }

    } finally {
      lock.release();
    }

    const result = {
      processed,
      skipped,
      failed,
      matched,
      remaining,
      status:
        failed > 0
          ? "completed_with_errors"
          : "completed",
    };

    console.log("Gmail sync completed:", result);

    return result;

  } finally {

    try {
      if (client.usable) {
        await client.logout();
      }
    } catch {
      console.warn(
        "IMAP logout failed"
      );
    } finally {
      syncInProgress = false;
    }
  }
}
