"""OpenAI Responses API adapter."""

from .model_service import ModelSettings


def request_text(settings: ModelSettings, prompt: str, system_instruction: str, model: str) -> str:
    from openai import OpenAI

    with OpenAI(api_key=settings.api_key, base_url=settings.base_url,
                timeout=settings.timeout, max_retries=0) as client:
        response = client.responses.create(
            model=model,
            instructions=system_instruction,
            input=prompt,
            max_output_tokens=settings.max_output_tokens,
            store=False,
        )
    if response.status == 'incomplete':
        raise ValueError('OpenAI response was incomplete; increase LLM_MAX_OUTPUT_TOKENS')
    return response.output_text
