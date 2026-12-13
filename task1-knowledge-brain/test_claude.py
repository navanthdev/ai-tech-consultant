
import anthropic

from app.config import settings

client = anthropic.Anthropic(
    api_key=settings.anthropic_api_key,
    base_url=settings.anthropic_base_url,
)

response = client.messages.create(
    model=settings.anthropic_model,
    max_tokens=64,
    messages=[
        {
            "role": "user",
            "content": "Explain RAG in two simple sentences."
        }
    ],
)

print(response.content[0].text)
print("Claude API connection successful!")
