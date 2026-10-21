"""Anthropic Messages API adapter."""

from .model_service import ModelSettings


def request_text(settings: ModelSettings, prompt: str, system_instruction: str, model: str) -> str:
    from anthropic import Anthropic

    with Anthropic(api_key=settings.api_key, base_url=settings.base_url,
                   timeout=settings.timeout, max_retries=0) as client:
        response = client.messages.create(
            model=model,
            system=system_instruction,
            messages=[{'role': 'user', 'content': prompt}],
            max_tokens=settings.max_output_tokens,
        )
    if response.stop_reason == 'max_tokens':
        raise ValueError('Anthropic response was truncated; increase LLM_MAX_OUTPUT_TOKENS')
    return '\n'.join(block.text for block in response.content if block.type == 'text')
