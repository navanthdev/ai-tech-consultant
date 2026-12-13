
import { db } from "../database/connection.js";
import type { RowDataPacket } from "mysql2";

interface FeedbackRow extends RowDataPacket {
  final_reply: string;
  unchanged: number;
}

export interface LearningExample {
  approvedReply: string;
  humanEdited: boolean;
}

export const LEARNING_VERSION = "2.0.0";

export function extractStyleProfile(
  text: string
): string {
  const normalized = text.trim();

  if (!normalized) {
    return "";
  }

  const lines = normalized.split(/\r?\n/);

  const wordCount = normalized
    .split(/\s+/)
    .filter(Boolean).length;

  const styles: string[] = [];

  // Learn response length without exposing content.
  if (wordCount <= 80) {
    styles.push("Prefer a concise response.");
  } else if (wordCount <= 180) {
    styles.push("Prefer a moderately detailed response.");
  } else {
    styles.push("Prefer a detailed but focused response.");
  }

  // Learn greeting style.
  if (/^\s*dear\b/im.test(normalized)) {
    styles.push("Use a formal greeting.");
  } else if (/^\s*(hi|hello)\b/im.test(normalized)) {
    styles.push("Use a friendly professional greeting.");
  }

  // Learn response structure.
  if (
    lines.some((line) =>
      /^\s*\d+[.)]\s+/.test(line)
    )
  ) {
    styles.push(
      "Use numbered steps when explaining procedures."
    );
  }

  if (
    lines.some((line) =>
      /^\s*[-*•]\s+/.test(line)
    )
  ) {
    styles.push(
      "Use bullet points when listing information."
    );
  }

  // Learn acknowledgement style.
  if (
    /\b(thank you|thanks for)\b/i.test(normalized)
  ) {
    styles.push(
      "Include a polite acknowledgement."
    );
  }

  // Learn empathetic tone.
  if (
    /\b(sorry|apologize|apologise|understand your concern)\b/i
      .test(normalized)
  ) {
    styles.push(
      "Use an empathetic tone when appropriate."
    );
  }

  // Learn closing style.
  if (
    /\b(kind regards|best regards|sincerely)\b/i
      .test(normalized)
  ) {
    styles.push(
      "Include a professional closing."
    );
  }

  if (
    /\b(let us know|feel free|further assistance)\b/i
      .test(normalized)
  ) {
    styles.push(
      "Offer further assistance when appropriate."
    );
  }

  // Return only predefined style descriptions.
  // Never return any original customer content.
  return styles.join(" ");
}

export async function getLearningExamples(
  category: string,
  limit = 3
): Promise<LearningExample[]> {

  if (
    process.env.FEEDBACK_LEARNING_ENABLED !== "true"
  ) {
    return [];
  }

  if (!category?.trim()) {
    return [];
  }

  const safeLimit = Number.isFinite(limit)
    ? Math.max(1, Math.min(Math.floor(limit), 3))
    : 3;

  try {
    const [rows] = await db.execute<FeedbackRow[]>(
      `SELECT
         f.final_reply,
         f.unchanged
       FROM feedback f
       INNER JOIN emails e
         ON e.id = f.email_id
       WHERE f.category = ?
         AND e.status = 'sent'
         AND e.sent_at IS NOT NULL
         AND BINARY f.final_reply = BINARY e.final_reply
         AND f.final_reply IS NOT NULL
         AND CHAR_LENGTH(TRIM(f.final_reply)) > 0
       ORDER BY f.unchanged ASC, f.id DESC
       LIMIT ${safeLimit}`,
      [category]
    );

    const examples = rows
      .map((row) => ({
        approvedReply: extractStyleProfile(
          row.final_reply
        ),
        humanEdited: !Boolean(row.unchanged),
      }))
      .filter(
        (example) =>
          example.approvedReply.length > 0
      );

    console.info(
      JSON.stringify({
        event: "feedback_learning_retrieval",
        version: LEARNING_VERSION,
        category,
        examplesRetrieved: examples.length,
        learningMode: "style_only",
      })
    );

    return examples;

  } catch {
    console.error(
      JSON.stringify({
        event: "feedback_learning_failed",
        version: LEARNING_VERSION,
      })
    );

    return [];
  }
}
