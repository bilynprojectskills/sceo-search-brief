"""Call the OpenAI model and handle failed calls with clear messages."""

import os

import ssl_fix  # noqa: F401  (must come before openai: fixes a broken SSL_CERT_FILE setting)
import openai
from dotenv import load_dotenv

# Read OPENAI_API_KEY and OPENAI_MODEL from the .env file
load_dotenv()

DEFAULT_MODEL = "gpt-4.1"
TIMEOUT_SECONDS = 60


class LLMError(Exception):
    """The AI call failed. The message explains what to do."""


def get_model_name():
    return os.getenv("OPENAI_MODEL", DEFAULT_MODEL)


def call_llm(messages):
    """Send the messages to OpenAI and return (reply_text, usage_info).

    JSON mode makes the model reply with JSON text that Python can read.
    temperature=0 makes the answers as repeatable as possible between runs.
    """
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise LLMError("OPENAI_API_KEY is missing. Copy .env.example to .env and add your key.")

    model = get_model_name()
    client = openai.OpenAI(api_key=api_key, timeout=TIMEOUT_SECONDS)

    try:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            response_format={"type": "json_object"},
            temperature=0,
        )
    except openai.AuthenticationError:
        raise LLMError("OpenAI rejected the API key. Check OPENAI_API_KEY in your .env file.")
    except openai.RateLimitError:
        raise LLMError("OpenAI rate limit or quota reached. Wait a minute, or check your OpenAI billing.")
    except openai.APITimeoutError:
        raise LLMError(f"OpenAI did not answer within {TIMEOUT_SECONDS} seconds. Try again.")
    except openai.APIConnectionError:
        raise LLMError("Could not connect to OpenAI. Check your internet connection.")
    except openai.APIStatusError as error:
        raise LLMError(f"OpenAI returned an error (status {error.status_code}). Check the model name '{model}'.")

    choice = response.choices[0]
    reply_text = choice.message.content

    # "length" means the reply was cut off before the end, so the JSON is incomplete
    if choice.finish_reason == "length":
        raise LLMError("The AI reply was cut off before the end. Try fewer questions.")
    if not reply_text:
        raise LLMError("The AI returned an empty reply. Try again.")

    usage = {
        "model": model,
        "input_tokens": response.usage.prompt_tokens,
        "output_tokens": response.usage.completion_tokens,
    }
    return reply_text, usage


# Run this file on its own for a tiny test call:  python llm_client.py
if __name__ == "__main__":
    test_messages = [
        {"role": "system", "content": "Reply with JSON only."},
        {"role": "user", "content": 'Reply with {"status": "ok"}'},
    ]
    try:
        text, usage = call_llm(test_messages)
        print("Reply:", text)
        print("Usage:", usage)
    except LLMError as error:
        print(f"Error: {error}")
