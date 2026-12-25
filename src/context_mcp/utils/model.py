from openai import AsyncOpenAI

llm_client = AsyncOpenAI(
    base_url="http://localhost:8000/v1",  # Replace with your Colab ngrok URL or localhost
    api_key="not-needed",
)

model_name = "enter your model name"