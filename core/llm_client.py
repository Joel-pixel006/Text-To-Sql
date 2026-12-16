import os
import time
from typing import Dict, List, Type, TypeVar

from dotenv import load_dotenv
from groq import BadRequestError, Groq, RateLimitError
from pydantic import BaseModel

load_dotenv()

T = TypeVar("T", bound=BaseModel)
MODELS = [
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "meta-llama/llama-4-scout-17b-16e-instruct",
]
client = Groq(api_key=os.getenv("GROQ_API_KEY"))


def ask_structured_llm(
    system_prompt: str,
    messages: List[Dict[str, str]],
    response_model: Type[T],
) -> T:
    """Sends a prompt to Groq with TPM backoff, RPD fallback, and JSON error recovery."""
    full_messages = [{"role": "system", "content": system_prompt}] + messages
    last_error = None

    for model_name in MODELS:
        for attempt in range(4):
            try:
                completion = client.chat.completions.create(
                    model=model_name,
                    messages=full_messages,
                    temperature=0.0,
                    seed=42,
                    max_completion_tokens=4096,
                    response_format={
                        "type": "json_schema",
                        "json_schema": {
                            "name": response_model.__name__.lower(),
                            "strict": True,
                            "schema": response_model.model_json_schema(),
                        },
                    },
                )
                return response_model.model_validate_json(
                    completion.choices[0].message.content
                )
            except RateLimitError as e:
                last_error = e
                if "requests per day" in str(e).lower() or "rpd" in str(e).lower():
                    print(f"Daily limit reached for {model_name}. Falling back to next model...")
                    break
                wait_seconds = 5 * (attempt + 1)
                print(f"TPM rate limit on {model_name}. Waiting {wait_seconds}s...")
                time.sleep(wait_seconds)
            except BadRequestError as e:
                last_error = e
                print(f"JSON generation failed on {model_name}. Falling back to next model...")
                break

    raise last_error
