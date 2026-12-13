
import "dotenv/config";
import nodemailer from "nodemailer";

const transporter = nodemailer.createTransport({
  host: process.env.SMTP_HOST,
  port: Number(process.env.SMTP_PORT ?? 587),
  secure: false,
  auth: {
    user: process.env.SMTP_USER,
    pass: process.env.SMTP_PASS,
  },
});

export async function sendCustomerReply(
  recipient: string,
  subject: string,
  body: string
) {
  if (!process.env.SMTP_USER || !process.env.SMTP_PASS) {
    throw new Error("SMTP credentials are not configured");
  }

  const result = await transporter.sendMail({
    from: process.env.SMTP_USER,
    to: recipient,
    subject: subject.startsWith("Re:")
      ? subject
      : `Re: ${subject}`,
    text: body,
  });

  return {
    messageId: result.messageId,
    accepted: result.accepted,
  };
}

export async function verifySmtpConnection() {
    await transporter.verify();
    return { connected: true };
  }