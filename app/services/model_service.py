"""Server-side provider selection and settings for text generation."""

import os
from dataclasses import dataclass
from urllib.parse import urlparse


@dataclass(frozen=True)
class ModelSettings:
    provider: str
    code_model: str
    brief_model: str
    api_key: str
    base_url: str
    timeout: float
    max_output_tokens: int


def selected_provider() -> str:
    provider = os.getenv('LLM_PROVIDER', 'gemini').strip().lower()
    aliases = {'ollama': 'local', 'openai-compatible': 'cloud'}
    provider = aliases.get(provider, provider)
    if provider not in {'gemini', 'openai', 'anthropic', 'cloud', 'local'}:
        raise ValueError(f'Unsupported LLM_PROVIDER: {provider}')
    return provider


def load_settings() -> ModelSettings:
    provider = selected_provider()
    if provider == 'gemini':
        raise ValueError('Gemini uses the existing gemini_service configuration')
    prefix = {'openai': 'OPENAI', 'anthropic': 'ANTHROPIC'}.get(provider, 'LLM')
    brief_model = (os.getenv('LLM_BRIEF_MODEL') or os.getenv(f'{prefix}_BRIEF_MODEL', '')).strip()
    code_model = (os.getenv('LLM_CODE_MODEL') or os.getenv(f'{prefix}_CODE_MODEL', '')).strip()
    if not brief_model or not code_model:
        raise ValueError(
            f'LLM_BRIEF_MODEL and LLM_CODE_MODEL are required for provider {provider}. '
            'Configure the lighter model for briefs, revisions, and repairs, '
            'and the code model for initial composition generation.'
        )
    api_key = os.getenv(f'{prefix}_API_KEY', '').strip()
    if provider == 'local':
        api_key = api_key or 'local'
    elif not api_key:
        raise ValueError(f'{prefix}_API_KEY is not configured')

    defaults = {
        'openai': 'https://api.openai.com/v1',
        'anthropic': 'https://api.anthropic.com',
        'local': 'http://localhost:11434/v1',
        'cloud': '',
    }
    base_url = os.getenv(f'{prefix}_BASE_URL', defaults[provider]).strip()
    parsed = urlparse(base_url)
    if parsed.scheme not in {'http', 'https'} or not parsed.hostname:
        raise ValueError(f'{prefix}_BASE_URL must be an HTTP or HTTPS URL')
    timeout = float(os.getenv('LLM_TIMEOUT_SECONDS', '120'))
    max_output_tokens = int(os.getenv('LLM_MAX_OUTPUT_TOKENS', '8192'))
    if not 0 < timeout < float('inf') or max_output_tokens <= 0:
        raise ValueError('LLM timeout and output token limit must be positive')
    return ModelSettings(
        provider=provider,
        code_model=code_model,
        brief_model=brief_model,
        api_key=api_key,
        base_url=base_url,
        timeout=timeout,
        max_output_tokens=max_output_tokens,
    )


def request_text(settings: ModelSettings, prompt: str, system_instruction: str, model: str) -> str:
    if settings.provider == 'openai':
        from .openai_service import request_text as request
    elif settings.provider == 'anthropic':
        from .anthropic_service import request_text as request
    else:
        from .compatible_service import request_text as request
    text = request(settings, prompt, system_instruction, model)
    if not text or not text.strip():
        raise ValueError(f'{settings.provider} returned an empty response for model {model}')
    return text
