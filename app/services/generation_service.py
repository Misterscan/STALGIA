"""Music generation entry points for Gemini and other text model providers."""

import traceback

from . import gemini_service, model_service
from app.prompts.prompts import STAGE1_PROMPT, STAGE2_PROMPT, build_generation_prompt
from app.examples.prepackaged import PREPACKAGED_EXAMPLES

render_music_code = gemini_service.render_music_code


def _generate_code(settings, initial_prompt, initial_model=None):
    code = ''
    last_error = ''
    for attempt in range(3):
        model = (initial_model or settings.code_model) if attempt == 0 else settings.brief_model
        print(f'[{settings.provider}] Code generation attempt {attempt + 1}/3 using {model}', flush=True)
        prompt = initial_prompt if attempt == 0 else (
            f'{initial_prompt}\n\nRepair the following musicpy code. '
            f'Return full replacement code only.\nError: {last_error}\n\nCode:\n{code}'
        )
        try:
            text = model_service.request_text(
                settings, prompt, STAGE2_PROMPT,
                model,
            )
            code = gemini_service._clean_generated_code(text)
            print(f'[{settings.provider}] Attempt {attempt + 1} Generated Code:\n{code}', flush=True)
            gemini_service._execute_music_code(code)
            print(f'[{settings.provider}] MIDI generated: output.mid', flush=True)
            return {'code': code, 'midi_url': '/download/midi'}
        except Exception as exc:
            last_error = str(exc)
            traceback.print_exc()
    return {
        'error': f'{settings.provider} code generation failed after 3 attempts. Last error: {last_error}',
        'code': code,
    }


def generate_music(user_prompt, generation_config, variation_request=''):
    try:
        if model_service.selected_provider() == 'gemini':
            print(f'Provider selected: gemini', flush=True)
            return gemini_service.generate_music(user_prompt, generation_config, variation_request)
        # Verified examples do not need provider credentials or network access.
        if not variation_request and user_prompt.strip() in PREPACKAGED_EXAMPLES:
            example = PREPACKAGED_EXAMPLES[user_prompt.strip()]
            result = render_music_code(example['code'])
            if 'error' not in result:
                result['brief'] = example['brief']
            return result
        settings = model_service.load_settings()
        prompt = build_generation_prompt(user_prompt, generation_config)
        if variation_request:
            prompt += f'\n\nGenerate a fresh variation, not a small patch:\n{variation_request}'
        brief = ''
        last_error = ''
        for attempt in range(3):
            try:
                print(
                    f'[{settings.provider}] Prompt expansion attempt {attempt + 1}/3 using {settings.brief_model}',
                    flush=True,
                )
                brief = model_service.request_text(settings, prompt, STAGE1_PROMPT, settings.brief_model)
                print(f'[{settings.provider}] Expanded Brief: {brief}', flush=True)
                break
            except Exception as exc:
                last_error = str(exc)
                traceback.print_exc()
        else:
            return {'error': f'{settings.provider} prompt expansion failed after 3 attempts. Last error: {last_error}'}
        result = _generate_code(settings, brief)
        if 'error' not in result:
            result['brief'] = brief
        return result
    except Exception as exc:
        traceback.print_exc()
        return {'error': str(exc)}


def revise_music(user_prompt, generation_config, current_code, current_brief, request_text='', mode='change'):
    try:
        if model_service.selected_provider() == 'gemini':
            return gemini_service.revise_music(
                user_prompt, generation_config, current_code, current_brief, request_text, mode,
            )
        if (mode or 'change').strip().lower() == 'regenerate':
            return generate_music(
                user_prompt, generation_config,
                variation_request=request_text or (
                    'Create a noticeably different melody while preserving instruments, tempo, key, and structure.'
                ),
            )
        code = gemini_service._clean_generated_code(current_code)
        if not code:
            return {'error': 'No existing code provided'}
        settings = model_service.load_settings()
        prompt = (
            'Revise this musicpy composition. Return full replacement code defining result. '
            'Preserve the instruments and song identity unless the request requires changes.\n\n'
            f'Original prompt:\n{user_prompt}\n\nConfiguration:\n{generation_config}\n\n'
            f'Current brief:\n{current_brief}\n\n'
            f'User change request:\n{request_text or "Improve the composition while preserving its identity."}\n\n'
            f'Current code:\n{code}'
        )
        # Gemini uses its lighter model for targeted revisions and repairs.
        result = _generate_code(settings, prompt, initial_model=settings.brief_model)
        if 'error' not in result:
            result['brief'] = current_brief
        return result
    except Exception as exc:
        traceback.print_exc()
        return {'error': str(exc)}
