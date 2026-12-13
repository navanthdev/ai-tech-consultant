
import { classify } from "./agents/classifier.js";
import { draftReply } from "./agents/reply-agent.js";
import {
  saveEmail,
  sendAutonomousEmail
} from "./services/email-service.js";

export async function handleEmail(message: {
  id: string;
  from: string;
  subject: string;
  body: string;
}) {
  const classification = await classify(message);

  const reply = await draftReply(message, classification);

  await saveEmail(message, classification, reply);

  const automaticResult = await sendAutonomousEmail(message.id);

  return {
    classification,
    reply,
    status: automaticResult.status,
    automaticResult
  };
}
