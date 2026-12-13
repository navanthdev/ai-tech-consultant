
import "dotenv/config";
import mysql from "mysql2/promise";

export const db = mysql.createPool({
  host: process.env.DB_HOST ?? "localhost",
  user: process.env.DB_USER ?? "root",
  password: process.env.DB_PASSWORD ?? "",
  database: process.env.DB_NAME ?? "inbox_agent",
  waitForConnections: true,
  connectionLimit: 5,
});

// Verify database connectivity
export async function testDatabaseConnection() {
  const connection = await db.getConnection();

  try {
    await connection.ping();
    console.log("MySQL connected successfully!");
  } finally {
    connection.release();
  }
}
