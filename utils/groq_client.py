"""
utils/groq_client.py — Thin wrapper around Groq Cloud chat completions.
"""

from groq import Groq
import config

_client = Groq(api_key=config.GROQ_API_KEY)


def chat(system_prompt: str, user_prompt: str, temperature: float = 0.7, max_tokens: int = 4096) -> str:
    """
    Call Groq chat completion and return the text response.

    Args:
        system_prompt: Sets the model's behaviour/role.
        user_prompt:   The actual task / instructions.
        temperature:   Creativity (0 = deterministic, 1 = creative).
        max_tokens:    Upper bound on response length.

    Returns:
        The assistant's reply as a plain string.

    Raises:
        RuntimeError: If the API call fails.
    """
    try:
        response = _client.chat.completions.create(
            model=config.GROQ_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user",   "content": user_prompt},
            ],
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return response.choices[0].message.content.strip()
    except Exception as exc:
        raise RuntimeError(f"Groq API error: {exc}") from exc
