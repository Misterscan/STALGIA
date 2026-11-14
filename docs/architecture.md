<div align="center">

# Architecture Overview

<img src="../static/logo.png" alt="STALGIA Logo">

STALGIA relies on a strictly linear, request-driven data flow. When a user requests a new track, the system processes it through a series of deterministic steps, isolating prompt expansion, code interpretation, and audio rendering into dedicated modules.

</div>

## Request Lifecycle & Workflow

The following sequence diagram outlines the end-to-end process from the moment a user clicks "Generate" to receiving the final audio payload.

```mermaid
sequenceDiagram
    participant Client as Frontend (UI) or cli.py
    participant API as Routes API
    participant Gen as Translation Pipeline
    participant Exec as Python Runtime
    participant Audio as Audio Engine

    Client->>API: POST /generate (Prompt + Config)
    API->>Gen: generate_music()

    alt User Selects a Prepackaged Example
        Gen->>Gen: Short-circuit LLM calls (Retrieve predefined brief & code)
    else New Generation via LLM
        rect rgb(30, 40, 60)
            Note right of Gen: Pipeline Stage 1
            Gen->>Gen: Expand Prompt into rigid Musical Brief
        end

        rect rgb(40, 50, 70)
            Note right of Gen: Pipeline Stage 2
            Gen->>Gen: Translate Brief into pure musicpy Code
        end
    end

    Gen->>Exec: execute code via exec()
    alt Syntax / Runtime Error
        Exec-->>Gen: Throw Exception
        Gen->>Gen: Self-Correction Retry (Feed traceback)
        Gen->>Exec: execute corrected code

        alt Second Error
            Exec-->>Gen: Throw Exception
            Gen->>Gen: Second Self-Correction Retry
            Gen->>Exec: execute corrected code
        end
    end
    Exec-->>Gen: Return generated 'result' object

    Gen->>Gen: Validate & Write object to output.mid
    Gen-->>API: Return JSON (Brief, Code, /download/midi URL)
    API-->>Client: Display Code & trigger audio render

    Client-->>API: GET /download/audio?format=mp3 (Background)
    API->>Audio: render_midi_to_audio()
    Audio->>Audio: Process via musicpy.daw + Soundfont (.sf2)
    Audio-->>API: Return BytesIO Stream
    API-->>Client: Stream MP3/WAV file for audio player
```

### Step-by-Step Execution Breakdown

> The command-line interface (`cli.py`) bypasses the Flask routes and calls `generation_service` (and `audio_service`) directly, so the same pipeline below applies; it copies the resulting `output.mid` to the path given with `-o`.

1. **Input Collection:** The frontend (`static/script.js`) collates the user's text prompt, parsing multi-select arrays using `Ctrl/Cmd+Click` (tags like genre, tempo, instruments, key, and mood), into a JSON payload and makes a request to the `/generate` endpoint. It leverages a custom `extractBriefDescription` parser to cleanly strip out markdown code blocks for pure UI presentation.
2. **Translation & Expansion:** `generation_service.py` receives the payload and dispatches on the `LLM_PROVIDER` environment variable (`gemini` by default; `openai`, `anthropic`, `cloud`, or `local` via `model_service.py` and the provider modules). Gemini requests are handled by `gemini_service.py`. A structured system prompt forms a "Musical Brief"—a detailed blueprint specifying measure counts, motifs, harmony, and instrument behaviors. The `/tags` endpoint loads the genre, key, mood, scale, and structure lists from `tags/*.json`, while instruments come dynamically from `pretty_midi.constants.INSTRUMENT_MAP` and `DRUM_MAP`, so requested instruments map to real GM programs. See [LLM_config.md](LLM_config.md) for provider setup.
3. **Code Generation / Retrieval:** If the user has selected a Prepackaged Example from the UI, the system short-circuits the LLM (for non-Gemini providers the check is in `generation_service.py`) and retrieves the predefined brief and code from `prepackaged.py`. For custom prompts, the brief is translated into explicit `musicpy` Python code. With Gemini this uses `gemini-4-hydrogen`; other providers use `LLM_CODE_MODEL`. The code generator receives the massive `cheat-sheet.html` injected directly into its system prompt as a primary reference, effectively eliminating syntax hallucination.
4. **Dynamic Execution:** Using an isolated `exec()` environment, the generated Python string is run on the server. This explicitly constructs chords, scales, patterns, and tracks, mapping them to standard GM instrument integers. The backend forces standard Python modulo math to map arpeggiators and strictly forbids the usage of native `.arp()` or unstable `drum()` arrays.
5. **Retry Mechanism:** Because code generation can occasionally produce syntax errors or unsupported concatenations (like multiplying a `rest()` explicitly by another `rest()`), the execution block intercepts exceptions. If a `ValueError` or `SyntaxError` throws from the Python execution, the traceback is passed back to the translation layer for self-correction. The system attempts 1 initial generation (Gemini: `gemini-4-hydrogen`; others: `LLM_CODE_MODEL`), and affords up to 2 subsequent fix retries using the lighter model (Gemini: `gemini-3.8-flash`; others: `LLM_BRIEF_MODEL`) to repair the Python code efficiently. The same retry budget applies to `/revise`.
6. **MIDI Writing:** Once execution succeeds, the generated `result` object is validated and saved as `output.mid`. The frontend receives the brief, the code, and a URL to fetch the MIDI.
7. **DAW Audio Rendering:** Upon receiving the successful generation payload, the frontend background-fetches the `/download/audio` endpoint which invokes `audio_service.py`. The `musicpy.daw` module reads the generated MIDI file and renders it against a defined SoundFont (`.sf2` dynamically located via `pretty_midi.__file__`), exporting a high-quality buffer stream directly back to the client for immediate playback via an HTML5 `<audio>` Player.

## Codebase Structure

```text
STALGIA/
├── app.py                      # Minimal entry point initializing the Flask app.
├── cli.py                      # Command-line interface (generate/render/revise/audio/serve).
├── app/                        # Application package logic
│   ├── __init__.py             # App factory and Blueprint registration.
│   ├── config.py               # Environmental variables, models, and SF2 pathing.
│   ├── examples/               # Prepackaged verified generated examples.
│   │   ├── __init__.py
│   │   ├── cheat-sheet.html    # Raw HTML documentation of musicpy for prompt injection.
│   │   └── prepackaged.py      # Hardcoded examples and their matching outputs.
│   ├── prompts/                # Core System Prompts indicating rules and syntax.
│   ├── routes/api.py           # Flask Blueprint exposing endpoints.
│   ├── services/
│   │   ├── generation_service.py # Provider-agnostic generate/revise entry points and retry loop.
│   │   ├── model_service.py    # Provider selection and settings from environment variables.
│   │   ├── gemini_service.py   # Gemini pipeline, code cleaning, and musicpy execution.
│   │   ├── openai_service.py   # OpenAI Responses API client.
│   │   ├── anthropic_service.py # Anthropic Messages API client.
│   │   ├── compatible_service.py # OpenAI-compatible Chat Completions (cloud/local).
│   │   └── audio_service.py    # Processes MIDI into MP3/WAV using `daw.export`.
├── docs/                       # Project documentation.
│   ├── api_reference.md        # Available REST endpoints and request/response shapes.
│   ├── architecture.md         # Two-stage generation pipeline and codebase layout.
│   ├── building_with_musicpy.md # How Musicpy syntax works and prompt injection strategies.
│   ├── getting_started.md      # Installation, execution, and CLI usage.
│   └── LLM_config.md           # Model provider configuration.
├── README.md                   # Project landing page.
├── static/                     # Frontend web elements (HTML, CSS, JS).
├── tags/                       # JSON lists populating UI selection options.
├── tests/                      # Testing suite for API and generation features.
└── requirements.txt            # Python dependencies.
```

## Audio Processing Engine

- `musicpy.daw`: Employs a multi-channel synthesis engine powered by local SoundFonts (such as `TimGM6mb.sf2`).
- Rendering formats scale reliably using `BytesIO`, seamlessly tunneling the compiled song data to the frontend on request.
