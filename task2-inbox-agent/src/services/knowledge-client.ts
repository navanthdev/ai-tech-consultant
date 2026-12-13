const baseUrl = process.env.KNOWLEDGE_BASE_URL ?? "http://localhost:8001";

export async function queryKnowledge(question: string) {
  const response = await fetch(`${baseUrl}/query`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
  if (!response.ok) {
    throw new Error(`Knowledge query failed: ${response.status}`);
  }
  return response.json();
}
