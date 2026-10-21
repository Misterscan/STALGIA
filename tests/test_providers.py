import json
from typing import Any

import httpx2
import pytest

from app import create_app
from app.services import generation_service, model_service
from app.services.model_service import ModelSettings


@pytest.fixture(autouse=True)
def clean_provider_environment(monkeypatch):
    # Never depend on a developer's active provider or credentials in unit tests.
    for name in (
        'LLM_PROVIDER', 'LLM_MODEL', 'LLM_BRIEF_MODEL', 'LLM_CODE_MODEL', 'LLM_REPAIR_MODEL',
        'LLM_API_KEY', 'LLM_BASE_URL', 'LLM_TIMEOUT_SECONDS', 'LLM_MAX_OUTPUT_TOKENS',
        'OPENAI_API_KEY', 'OPENAI_MODEL', 'OPENAI_BASE_URL', 'OPENAI_BRIEF_MODEL', 'OPENAI_CODE_MODEL',
        'ANTHROPIC_API_KEY', 'ANTHROPIC_MODEL', 'ANTHROPIC_BASE_URL', 'ANTHROPIC_BRIEF_MODEL', 'ANTHROPIC_CODE_MODEL',
    ):
        monkeypatch.delenv(name, raising=False)


@pytest.mark.parametrize('provider', ['openai', 'anthropic', 'cloud', 'local'])
def test_provider_settings(monkeypatch, provider):
    monkeypatch.setenv('LLM_PROVIDER', provider)
    monkeypatch.setenv('LLM_CODE_MODEL', 'code-model')
    monkeypatch.setenv('LLM_BRIEF_MODEL', 'brief-model')
    prefix = {'openai': 'OPENAI', 'anthropic': 'ANTHROPIC'}.get(provider, 'LLM')
    if provider != 'local':
        monkeypatch.setenv(f'{prefix}_API_KEY', 'test-key')
    if provider == 'cloud':
        monkeypatch.setenv('LLM_BASE_URL', 'https://models.example/v1')
    settings = model_service.load_settings()
    assert settings.provider == provider
    assert settings.code_model == 'code-model'
    assert settings.brief_model == 'brief-model'
    if provider == 'local':
        assert settings.api_key == 'local'
        assert settings.base_url == 'http://localhost:11434/v1'


@pytest.mark.parametrize('provider', ['openai', 'anthropic', 'cloud', 'local'])
@pytest.mark.parametrize('configured', ['LLM_MODEL', 'LLM_BRIEF_MODEL', 'LLM_CODE_MODEL'])
def test_both_model_roles_are_required(monkeypatch, provider, configured):
    monkeypatch.setenv('LLM_PROVIDER', provider)
    monkeypatch.setenv(configured, 'only-one-model')
    with pytest.raises(ValueError, match='LLM_BRIEF_MODEL and LLM_CODE_MODEL are required'):
        model_service.load_settings()


@pytest.mark.parametrize('provider', ['openai', 'anthropic'])
def test_provider_specific_model_settings_and_overrides(monkeypatch, provider):
    prefix = provider.upper()
    monkeypatch.setenv('LLM_PROVIDER', provider)
    monkeypatch.setenv(f'{prefix}_API_KEY', 'test-key')
    monkeypatch.setenv(f'{prefix}_BRIEF_MODEL', 'provider-brief')
    monkeypatch.setenv(f'{prefix}_CODE_MODEL', 'provider-code')
    settings = model_service.load_settings()
    assert (settings.brief_model, settings.code_model) == ('provider-brief', 'provider-code')
    monkeypatch.setenv('LLM_BRIEF_MODEL', 'override-brief')
    monkeypatch.setenv('LLM_CODE_MODEL', 'override-code')
    settings = model_service.load_settings()
    assert (settings.brief_model, settings.code_model) == ('override-brief', 'override-code')


@pytest.mark.parametrize(('env', 'error'), [
    ({'LLM_PROVIDER': 'unknown'}, 'Unsupported LLM_PROVIDER'),
    ({'LLM_PROVIDER': 'openai'}, 'LLM_BRIEF_MODEL and LLM_CODE_MODEL are required'),
    ({'LLM_PROVIDER': 'anthropic', 'LLM_BRIEF_MODEL': 'brief', 'LLM_CODE_MODEL': 'code'}, 'ANTHROPIC_API_KEY'),
    ({'LLM_PROVIDER': 'cloud', 'LLM_BRIEF_MODEL': 'brief', 'LLM_CODE_MODEL': 'code', 'LLM_API_KEY': 'key'}, 'LLM_BASE_URL'),
    ({'LLM_PROVIDER': 'local', 'LLM_BRIEF_MODEL': 'brief', 'LLM_CODE_MODEL': 'code', 'LLM_TIMEOUT_SECONDS': '0'}, 'must be positive'),
])
def test_configuration_errors_return_json(monkeypatch, env, error):
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    response = create_app().test_client().post('/generate', json={'prompt': 'test composition'})
    assert response.status_code == 500
    assert error in response.get_json()['error']


@pytest.mark.parametrize('provider', ['openai', 'anthropic', 'cloud', 'local'])
@pytest.mark.parametrize('response_kind', ['text', 'empty', 'truncated', 'server_error'])
def test_adapters_send_and_parse_real_sdk_requests(monkeypatch, provider, response_kind):
    base_url = 'https://models.example' if provider == 'anthropic' else 'https://models.example/v1'
    settings = ModelSettings(provider, 'model', 'brief', 'test-key',
                             base_url, 10, 1024)
    requests = []

    def respond(request):
        requests.append(request)
        if response_kind == 'server_error':
            return httpx2.Response(500, json={'error': {'message': 'Server unavailable', 'type': 'api_error'}})
        data: dict[str, Any]
        if provider == 'openai':
            data = {
                'id': 'resp_test', 'object': 'response', 'created_at': 0,
                'model': 'model', 'status': 'completed',
                'output': [{'id': 'msg_test', 'type': 'message', 'role': 'assistant',
                            'status': 'completed', 'content': [
                                {'type': 'output_text', 'text': 'generated text', 'annotations': []},
                            ]}],
            }
        elif provider == 'anthropic':
            data = {
                'id': 'msg_test', 'type': 'message', 'role': 'assistant', 'model': 'model',
                'content': [{'type': 'text', 'text': 'generated text'}],
                'stop_reason': 'end_turn', 'stop_sequence': None,
                'usage': {'input_tokens': 1, 'output_tokens': 2},
            }
        else:
            data = {
                'id': 'chat_test', 'object': 'chat.completion', 'created': 0, 'model': 'model',
                'choices': [{'index': 0, 'finish_reason': 'stop',
                             'message': {'role': 'assistant', 'content': 'generated text'}}],
            }
        if response_kind == 'empty':
            if provider == 'openai':
                data['output'] = []
            elif provider == 'anthropic':
                data['content'] = []
            else:
                data['choices'][0]['message']['content'] = None
        elif response_kind == 'truncated':
            if provider == 'openai':
                data['status'] = 'incomplete'
            elif provider == 'anthropic':
                data['stop_reason'] = 'max_tokens'
            else:
                data['choices'][0]['finish_reason'] = 'length'
        return httpx2.Response(200, json=data)

    transport = httpx2.MockTransport(respond)
    if provider == 'anthropic':
        import anthropic
        original_anthropic = anthropic.Anthropic
        monkeypatch.setattr(anthropic, 'Anthropic', lambda **kwargs: original_anthropic(
            **kwargs, http_client=httpx2.Client(transport=transport),
        ))
    else:
        import openai
        original_openai = openai.OpenAI
        monkeypatch.setattr(openai, 'OpenAI', lambda **kwargs: original_openai(
            **kwargs, http_client=httpx2.Client(transport=transport),
        ))

    if response_kind == 'text':
        assert model_service.request_text(settings, 'user prompt', 'system prompt', 'model') == 'generated text'
    elif response_kind == 'server_error':
        import anthropic
        import openai
        with pytest.raises((anthropic.InternalServerError, openai.InternalServerError)):
            model_service.request_text(settings, 'user prompt', 'system prompt', 'model')
    else:
        with pytest.raises(ValueError, match='empty|incomplete|truncated'):
            model_service.request_text(settings, 'user prompt', 'system prompt', 'model')
    assert len(requests) == 1
    body = json.loads(requests[0].content)
    assert body['model'] == 'model'
    if provider == 'openai':
        assert requests[0].url.path == '/v1/responses'
        assert body['input'] == 'user prompt'
        assert body['instructions'] == 'system prompt'
        assert body['store'] is False
    elif provider == 'anthropic':
        assert requests[0].url.path == '/v1/messages'
        assert body['system'] == 'system prompt'
        assert body['messages'] == [{'role': 'user', 'content': 'user prompt'}]
    else:
        assert requests[0].url.path == '/v1/chat/completions'
        assert body['messages'][0] == {'role': 'system', 'content': 'system prompt'}


@pytest.mark.parametrize('provider', ['openai', 'anthropic', 'cloud', 'local'])
def test_generate_route_uses_selected_provider_and_repairs_code(monkeypatch, provider):
    monkeypatch.setenv('LLM_PROVIDER', provider)
    monkeypatch.setenv('LLM_CODE_MODEL', 'code-model')
    monkeypatch.setenv('LLM_BRIEF_MODEL', 'brief-model')
    prefix = {'openai': 'OPENAI', 'anthropic': 'ANTHROPIC'}.get(provider, 'LLM')
    monkeypatch.setenv(f'{prefix}_API_KEY', 'test-key')
    if provider == 'cloud':
        monkeypatch.setenv('LLM_BASE_URL', 'https://models.example/v1')
    calls = []
    outputs = iter(['A musical brief', '```python\nbad code\n```', "result = chord('C4')"])

    def fake_request(settings, prompt, system_instruction, model):
        calls.append((model, prompt))
        return next(outputs)

    executed = []

    def execute(code):
        executed.append(code)
        if code == 'bad code':
            raise ValueError('invalid code')

    monkeypatch.setattr(model_service, 'request_text', fake_request)
    monkeypatch.setattr(generation_service.gemini_service, '_execute_music_code', execute)
    response = create_app().test_client().post('/generate', json={'prompt': 'Test composition'})
    assert response.status_code == 200
    assert response.get_json()['brief'] == 'A musical brief'
    assert response.get_json()['midi_url'] == '/download/midi'
    assert [call[0] for call in calls] == ['brief-model', 'code-model', 'brief-model']
    assert 'invalid code' in calls[2][1]
    assert executed == ['bad code', "result = chord('C4')"]


@pytest.mark.parametrize('mode', ['change', 'regenerate'])
@pytest.mark.parametrize('provider', ['openai', 'anthropic', 'cloud', 'local'])
def test_revision_and_regeneration_use_two_model_workflow(monkeypatch, mode, provider):
    monkeypatch.setenv('LLM_PROVIDER', provider)
    monkeypatch.setenv('LLM_BRIEF_MODEL', 'brief-model')
    monkeypatch.setenv('LLM_CODE_MODEL', 'code-model')
    prefix = {'openai': 'OPENAI', 'anthropic': 'ANTHROPIC'}.get(provider, 'LLM')
    monkeypatch.setenv(f'{prefix}_API_KEY', 'test-key')
    if provider == 'cloud':
        monkeypatch.setenv('LLM_BASE_URL', 'https://models.example/v1')
    calls = []

    def request(settings, prompt, system_instruction, model):
        calls.append((model, prompt))
        return "result = chord('D4')"

    monkeypatch.setattr(model_service, 'request_text', request)
    monkeypatch.setattr(generation_service.gemini_service, '_execute_music_code', lambda code: None)
    response = create_app().test_client().post('/revise', json={
        'prompt': 'A piano theme', 'code': "result = chord('C4')", 'brief': 'Current brief',
        'request': 'Change the melody', 'mode': mode,
    })
    assert response.status_code == 200
    assert 'Change the melody' in calls[0][1]
    assert [call[0] for call in calls] == (
        ['brief-model', 'code-model'] if mode == 'regenerate' else ['brief-model']
    )


def test_expansion_errors_are_bounded(monkeypatch):
    monkeypatch.setenv('LLM_PROVIDER', 'local')
    monkeypatch.setenv('LLM_BRIEF_MODEL', 'brief-model')
    monkeypatch.setenv('LLM_CODE_MODEL', 'code-model')
    calls = []

    def fail(*args):
        calls.append(args)
        raise RuntimeError('server unavailable')

    monkeypatch.setattr(model_service, 'request_text', fail)
    result = generation_service.generate_music('Test composition', {})
    assert len(calls) == 3
    assert 'local prompt expansion failed after 3 attempts' in result['error']


def test_empty_response_is_rejected(monkeypatch):
    from app.services import compatible_service
    settings = ModelSettings('local', 'model', 'model', 'local',
                             'http://localhost:11434/v1', 10, 1024)
    monkeypatch.setattr(compatible_service, 'request_text', lambda *args: '  ')
    with pytest.raises(ValueError, match='empty response'):
        model_service.request_text(settings, 'prompt', 'system', 'model')
