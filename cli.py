#!/usr/bin/env python3
"""Command-line interface for STALGIA (no web UI required).

Examples:
    python cli.py generate "an upbeat lo-fi piano loop" -o song.mid
    python cli.py generate "calm ambient pad" --config '{"genre": "ambient"}' --code-out song.py
    python cli.py render song.py -o song.mid
    python cli.py revise "calm ambient pad" song.py "make it slower" -o song2.mid
    python cli.py audio song.mid -o song.mp3
    python cli.py serve --port 8080
"""

import argparse
import json
import os
import shutil
import sys

if sys.platform == 'darwin' and os.path.isdir('/opt/homebrew/lib'):
    os.environ['DYLD_FALLBACK_LIBRARY_PATH'] = '/opt/homebrew/lib' + (
        ':' + os.environ['DYLD_FALLBACK_LIBRARY_PATH'] if 'DYLD_FALLBACK_LIBRARY_PATH' in os.environ else ''
    )

from app.config import BASE_DIR

MIDI_NAME = 'output.mid'


def _abs(path):
    return os.path.abspath(os.path.expanduser(path))


def _read_text(path):
    if path == '-':
        return sys.stdin.read()
    with open(_abs(path), encoding='utf-8') as fh:
        return fh.read()


def _load_config(raw):
    if not raw:
        return {}
    text = _read_text(raw[1:]) if raw.startswith('@') else raw
    try:
        value = json.loads(text)
    except json.JSONDecodeError as exc:
        raise SystemExit(f'Invalid --config JSON: {exc}')
    if not isinstance(value, dict):
        raise SystemExit('--config must be a JSON object')
    return value


def _finish(result, args):
    """Report a generation result and copy artifacts to the requested paths."""
    if 'error' in result:
        print(f"Error: {result['error']}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        if result.get('brief'):
            print(f"--- Brief ---\n{result['brief']}\n")
        if result.get('code') and not args.code_out:
            print(f"--- Code ---\n{result['code']}\n")
    if args.code_out and result.get('code'):
        with open(args.code_out, 'w', encoding='utf-8') as fh:
            fh.write(result['code'])
        print(f'Code written to {args.code_out}', file=sys.stderr)
    shutil.copyfile(os.path.join(BASE_DIR, MIDI_NAME), args.output)
    print(f'MIDI written to {args.output}', file=sys.stderr)
    return 0


def cmd_generate(args):
    from app.services.generation_service import generate_music
    prompt = _read_text(args.prompt[1:]) if args.prompt.startswith('@') else args.prompt
    return _finish(generate_music(prompt, _load_config(args.config), variation_request=args.variation or ''), args)


def cmd_render(args):
    from app.services.generation_service import render_music_code
    return _finish(render_music_code(_read_text(args.code_file)), args)


def cmd_revise(args):
    from app.services.generation_service import revise_music
    prompt = _read_text(args.prompt[1:]) if args.prompt.startswith('@') else args.prompt
    result = revise_music(
        prompt, _load_config(args.config), _read_text(args.code_file),
        args.brief or '', args.request, args.mode,
    )
    return _finish(result, args)


def cmd_audio(args):
    from app.services.audio_service import render_midi_to_audio
    src = _abs(args.midi)
    if not os.path.isfile(src):
        print(f'Error: {src} not found', file=sys.stderr)
        return 1
    # The audio service resolves paths relative to BASE_DIR; absolute paths pass through os.path.join.
    try:
        stream = render_midi_to_audio(src, args.format)
    except Exception as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 1
    with open(args.output, 'wb') as fh:
        fh.write(stream.read())
    print(f'Audio written to {args.output}', file=sys.stderr)
    return 0


def cmd_serve(args):
    from app import create_app
    create_app().run(host=args.host, port=args.port, debug=args.debug)
    return 0


def _add_output_args(p, default_out='output.mid'):
    p.add_argument('-o', '--output', default=_abs(default_out), type=_abs, help=f'MIDI output path (default: ./{default_out})')
    p.add_argument('--code-out', type=_abs, help='Write generated musicpy code to this file instead of printing it')
    p.add_argument('--json', action='store_true', help='Print the full result as JSON')


def build_parser():
    parser = argparse.ArgumentParser(prog='stalgia', description='STALGIA music generation CLI')
    sub = parser.add_subparsers(dest='command', required=True)

    p = sub.add_parser('generate', help='Generate music from a text prompt')
    p.add_argument('prompt', help='Prompt text, or @file to read it from a file')
    p.add_argument('--config', help='Generation config as JSON, or @file.json')
    p.add_argument('--variation', help='Ask for a fresh variation with this guidance')
    _add_output_args(p)
    p.set_defaults(func=cmd_generate)

    p = sub.add_parser('render', help='Render a musicpy code file (or - for stdin) to MIDI')
    p.add_argument('code_file')
    _add_output_args(p)
    p.set_defaults(func=cmd_render)

    p = sub.add_parser('revise', help='Revise existing musicpy code')
    p.add_argument('prompt', help='Original prompt text, or @file')
    p.add_argument('code_file', help='File with current musicpy code (or -)')
    p.add_argument('request', nargs='?', default='', help='Change request text')
    p.add_argument('--brief', help='Current brief text')
    p.add_argument('--mode', choices=['change', 'regenerate'], default='change')
    p.add_argument('--config', help='Generation config as JSON, or @file.json')
    _add_output_args(p)
    p.set_defaults(func=cmd_revise)

    p = sub.add_parser('audio', help='Convert a MIDI file to mp3/wav (needs FluidSynth)')
    p.add_argument('midi')
    p.add_argument('-o', '--output', required=True, type=_abs)
    p.add_argument('--format', default=None, choices=['mp3', 'wav', 'ogg', 'flac'])
    p.set_defaults(func=cmd_audio)

    p = sub.add_parser('serve', help='Run the web UI/API server')
    p.add_argument('--host', default='127.0.0.1')
    p.add_argument('--port', type=int, default=8080)
    p.add_argument('--debug', action='store_true')
    p.set_defaults(func=cmd_serve)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.command == 'audio' and not args.format:
        ext = os.path.splitext(args.output)[1].lstrip('.').lower()
        args.format = ext if ext in ('mp3', 'wav', 'ogg', 'flac') else 'mp3'
    return args.func(args)


if __name__ == '__main__':
    sys.exit(main())
