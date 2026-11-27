# Model providers

The API routes call `generation_service.py`. Choose the backend with the
server environment variable `LLM_PROVIDER`: `gemini` (default), `openai`,
`anthropic`, `cloud`, or `local`. `ollama` aliases `local` and
`openai-compatible` aliases `cloud`.

All providers support `/generate` and `/revise`, including regeneration and
up to three attempts to generate and repair executable musicpy code.
The JSON response still contains `brief`, `code`, and `midi_url`.
`/render-code` runs edited code without calling a model.

## Configuration

Set these variables in a `.env` file in the project root or in your shell before
starting the web app or CLI. Existing environment variables take precedence over
the file. Restart STALGIA after editing `.env`. Model identifiers must be
available in your account or local server; no model is downloaded automatically.

The workflow follows Gemini's two-model setup. Configure both
`LLM_BRIEF_MODEL` (the lighter model) and `LLM_CODE_MODEL` (the composition model)
for every new provider:

| Operation | Model |
| --- | --- |
| Stage 1: expand the user prompt into a musical brief | `LLM_BRIEF_MODEL` |
| Stage 2: generate the initial musicpy composition | `LLM_CODE_MODEL` |
| Repair a failed generation | `LLM_BRIEF_MODEL` |
| Revise an existing composition | `LLM_BRIEF_MODEL` |
| Regenerate a fresh variation | Brief model, then code model; repairs use brief model |

Both model settings are required. There is no implicit single-model fallback.

| Provider | Required settings | Optional endpoint |
| --- | --- | --- |
| Gemini | `GEMINI_API_KEY` | Existing Gemini settings apply |
| OpenAI | `OPENAI_API_KEY`, both model settings above | `OPENAI_BASE_URL`, default `https://api.openai.com/v1` |
| Anthropic | `ANTHROPIC_API_KEY`, both model settings above | `ANTHROPIC_BASE_URL`, default `https://api.anthropic.com` |
| Cloud | `LLM_API_KEY`, `LLM_BASE_URL`, both model settings above | Required URL includes the API prefix, usually `/v1` |
| Local | Both model settings above | `LLM_BASE_URL`, default `http://localhost:11434/v1` |

For example, connect to a running Ollama server with an already installed model:

```sh
export LLM_PROVIDER=local
export LLM_BASE_URL=http://localhost:11434/v1
export LLM_BRIEF_MODEL=your-installed-lighter-model
export LLM_CODE_MODEL=your-installed-code-model
```

For an OpenAI-compatible hosted endpoint:

```sh
export LLM_PROVIDER=cloud
export LLM_BASE_URL=https://your-provider.example/v1
export LLM_API_KEY=your-provider-key
export LLM_BRIEF_MODEL=your-provider-lighter-model
export LLM_CODE_MODEL=your-provider-code-model
```

For OpenAI, set `LLM_PROVIDER=openai`, `OPENAI_API_KEY`, and both model settings.
For Anthropic, set `LLM_PROVIDER=anthropic`, `ANTHROPIC_API_KEY`, and both model settings.

Provider-specific names `OPENAI_BRIEF_MODEL` / `OPENAI_CODE_MODEL` and
`ANTHROPIC_BRIEF_MODEL` / `ANTHROPIC_CODE_MODEL` can also be used. The corresponding
`LLM_BRIEF_MODEL` and `LLM_CODE_MODEL` take precedence when set.
`LLM_TIMEOUT_SECONDS` defaults to `120` per request and
`LLM_MAX_OUTPUT_TOKENS` defaults to `8192`. SDK retries are disabled because the
generation workflow owns the retry budget. Local endpoints can optionally use
`LLM_API_KEY`; otherwise they receive a placeholder key, never `OPENAI_API_KEY`.
These settings do not alter the existing Gemini model and thinking configuration.

## API protocols

- OpenAI uses the [Responses API](https://developers.openai.com/api/reference/python)
  with system instructions and response storage disabled.
- Anthropic uses the [Messages API](https://platform.claude.com/docs/en/api/python/messages/create)
  and extracts text blocks from the response.
- Cloud and local backends use OpenAI-compatible Chat Completions with system
  and user messages. This supports endpoints such as
  [Ollama's compatibility API](https://github.com/ollama/ollama/blob/main/docs/api/openai-compatibility.mdx),
  LM Studio, and vLLM when their server supports that protocol.

Settings and credentials are read on the server, not accepted in request JSON.
Clients are created only when the selected provider is called and closed after
each request. Empty and truncated responses produce errors instead of being
executed as code. Verified prepackaged examples remain available without a model
request, except when a fresh variation is explicitly requested.
