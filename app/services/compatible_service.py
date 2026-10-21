"""OpenAI-compatible cloud and local Chat Completions adapter."""

from .model_service import ModelSettings


def request_text(settings: ModelSettings, prompt: str, system_instruction: str, model: str) -> str:
    from openai import OpenAI

    with OpenAI(api_key=settings.api_key, base_url=settings.base_url,
                timeout=settings.timeout, max_retries=0) as client:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {'role': 'system', 'content': system_instruction},
                {'role': 'user', 'content': prompt},
            ],
            max_tokens=settings.max_output_tokens,
        )
    if not response.choices:
        raise ValueError('Model returned no completion choices')
    choice = response.choices[0]
    if choice.finish_reason == 'length':
        raise ValueError('Model response was truncated; increase LLM_MAX_OUTPUT_TOKENS')
    return choice.message.content or ''
