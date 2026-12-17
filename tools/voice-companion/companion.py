"""One turn of read-only, local-first voice or text assistance."""

import argparse
from contextlib import closing
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unicodedata
import wave

from providers import MAX_CONTEXT, MAX_PROMPT, ProviderError, stream_reply, validate_local

ROOT = Path(__file__).resolve().parent
SKILLS = ("explain-selection", "summarize-build")


class VoiceError(Exception):
    pass


def printable(text):
    return "".join(
        char for char in text if char in "\t\n" or unicodedata.category(char)[0] != "C"
    )


def read_input(value, limit, name):
    text = printable(value).strip()
    if not text or len(value) > limit:
        raise VoiceError(f"{name} must contain 1–{limit} characters.")
    return text


def speech_helper():
    if sys.platform != "darwin":
        raise VoiceError("On-device speech uses the macOS Speech framework. Try --text or --stdin.")
    # Never call the old helper: it ignored arguments and would record in diagnostic mode.
    helper = ROOT / "build" / "voice-listen-v2"
    if not helper.is_file():
        raise VoiceError("Build the updated speech helper with make in this directory.")
    return helper


def speech_command(helper, locale, check=False):
    command = [str(helper)]
    if check:
        command.append("--speech-check")
    if locale is not None:
        command.extend(("--locale", locale))
    return command


def run_speech_helper(command, *, capture, timeout):
    # The helper's precise errors, permission prompts and recording notices stay visible.
    result = subprocess.run(
        command, stdout=subprocess.PIPE if capture else None,
        text=True, timeout=timeout, check=False,
    )
    if result.returncode == 70:
        raise VoiceError("See the speech detail above. Try --speech-check or use --text.")
    if result.returncode:
        raise VoiceError(
            f"The speech helper exited with status {result.returncode}. "
            "Try make and --speech-check, or use --text."
        )
    return result.stdout


def speech_check(locale):
    run_speech_helper(speech_command(speech_helper(), locale, check=True), capture=False, timeout=15)


def listen(locale=None):
    helper = speech_helper()
    if not sys.stdin.isatty():
        raise VoiceError("Microphone input requires an interactive terminal.")
    input("Press Enter to start a voice turn, or Ctrl+C to cancel. ")
    return run_speech_helper(
        speech_command(helper, locale), capture=True, timeout=120
    ).strip()


def run_audio(action, **kwargs):
    subprocess.run(
        action, check=True, timeout=180, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, **kwargs
    )


def validate_output(target):
    if target is not None:
        if target.suffix.lower() != ".wav":
            raise VoiceError("The speech output must be a new .wav file.")
        if os.path.lexists(target):
            raise VoiceError("Use a new output filename; existing files are not overwritten.")


def speech(reply, speak, target):
    """Use only fixed speech programs. Never interpolate replies into commands."""
    if not (speak or target):
        return
    # Treat Apple's embedded speech commands as ordinary words, not instructions.
    words = reply.replace("[", " ").replace("]", " ")
    with TemporaryDirectory(prefix="voice-") as temp:
        output = Path(temp) / "reply.wav"
        if sys.platform == "darwin":
            if target:
                run_audio(
                    ["/usr/bin/say", "-o", str(output), "--file-format=WAVE",
                     "--data-format=LEI16@22050"],
                    input=words.encode(),
                )
            if speak and not target:
                run_audio(["/usr/bin/say"], input=words.encode())
                return
        else:
            ffmpeg = shutil.which("ffmpeg")
            if not ffmpeg:
                raise VoiceError("Install FFmpeg with Flite locally, or use text output.")
            # The fixed filter expression contains no user- or model-provided text.
            (Path(temp) / "words.txt").write_text(words, encoding="utf-8")
            run_audio(
                [ffmpeg, "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                 "flite=textfile=words.txt:voice=slt", "-ar", "16000", "-ac", "1", "reply.wav"],
                cwd=temp,
            )
        with wave.open(str(output), "rb") as sound:
            if sound.getnframes() == 0:
                raise VoiceError("Speech synthesis returned no audio.")
        if target:
            with output.open("rb") as source, open(target, "xb", opener=private_open) as dest:
                shutil.copyfileobj(source, dest)
        if speak:
            if sys.platform == "darwin":
                run_audio(["/usr/bin/afplay", str(output)])
            else:
                player = shutil.which("ffplay")
                if not player:
                    raise VoiceError("Use --speech-file instead; ffplay is unavailable.")
                run_audio([player, "-autoexit", "-nodisp", str(output)])


def private_open(path, flags):
    return os.open(path, flags, 0o600)


def parse(argv):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--text", metavar="QUESTION")
    source.add_argument("--stdin", action="store_true", help="Read question from standard input")
    source.add_argument("--mic", action="store_true", help="Push-to-talk on macOS; reads reply aloud")
    source.add_argument(
        "--speech-check", "--diagnose-mic", action="store_true",
        help="Show macOS speech readiness without recording or asking for permissions",
    )
    parser.add_argument("--locale", metavar="LANGUAGE-TAG", help="Speech locale override, e.g. en-US")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--context", help="Optional explicitly pasted text")
    selection.add_argument("--context-stdin", action="store_true", help="Read pasted text on stdin")
    parser.add_argument("--skill", choices=SKILLS, help="User-selected prompt for local inference")
    parser.add_argument("--provider", choices=("demo", "local"), default="demo",
                        help="Offline demo (default), or explicitly selected loopback service")
    parser.add_argument("--model", default="", help="Existing local model identifier")
    parser.add_argument("--port", type=int, help="Local chat-completions port (default 8080)")
    audio = parser.add_mutually_exclusive_group()
    audio.add_argument("--speak", action="store_true", help="Play speech after reply")
    audio.add_argument("--mute", action="store_true", help="Do not play speech")
    parser.add_argument("--speech-file", type=Path, metavar="NEW.wav", help="Save spoken reply")
    parser.add_argument("--preview", action="store_true", help="Review the request without calling a provider")
    args = parser.parse_args(argv)
    if args.locale is not None:
        if not (args.mic or args.speech_check):
            parser.error("--locale needs --mic or --speech-check")
        if len(args.locale) > 48 or not re.fullmatch(
            r"[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*", args.locale
        ):
            parser.error("Use a language tag such as en-US or hi-IN for --locale")
    if args.speech_check and (
        args.context is not None or args.context_stdin or args.skill or args.preview or args.speak
        or args.mute or args.speech_file or args.provider != "demo" or args.model or args.port is not None
    ):
        parser.error("--speech-check accepts only an optional --locale")
    if args.context_stdin and args.text is None:
        parser.error("--context-stdin needs --text; the question and context cannot share stdin")
    if args.provider == "local" and not args.model.strip():
        parser.error("--provider local requires --model")
    if args.provider == "demo" and (args.model or args.port is not None):
        parser.error("Provider settings require --provider local")
    if args.port is not None and not 1 <= args.port <= 65535:
        parser.error("Port must be between 1 and 65535")
    if args.skill and (args.provider != "local" or not (args.context or args.context_stdin)):
        parser.error("Skills need --provider local and explicitly supplied context")
    if args.preview and (args.speech_file or args.speak):
        parser.error("Preview does not generate speech")
    return args


def main(argv=None):
    args = parse(argv)
    try:
        if args.speech_check:
            speech_check(args.locale)
            return 0
        port = args.port if args.port is not None else 8080
        if args.provider == "local":
            validate_local(args.model, port)
        validate_output(args.speech_file)
        context = ""
        if args.context is not None or args.context_stdin:
            context = read_input(
                sys.stdin.read(MAX_CONTEXT + 1) if args.context_stdin else args.context, MAX_CONTEXT, "Context"
            )
        if args.mic:
            raw = listen(args.locale)
        elif args.stdin:
            raw = sys.stdin.read(MAX_PROMPT + 1)
        else:
            raw = args.text
        prompt = read_input(raw, MAX_PROMPT, "Question")
        if args.skill:
            # Only two packaged, explicitly selected Markdown prompts. No plug-in scripts.
            template = ROOT / "skills" / args.skill / "SKILL.md"
            body = template.read_text(encoding="utf-8").split("---", 2)[-1].strip()
            prompt = read_input(f"{body}\n\nQuestion: {prompt}", MAX_PROMPT, "Combined prompt")
        description = "Offline demo" if args.provider == "demo" else (
            f"127.0.0.1:{port} · {printable(args.model)}"
        )
        if args.preview or args.mic:
            print(f"Destination: {description}\nQuestion: {prompt}")
            if context:
                print(f"Selected context:\n{context}")
            if args.preview:
                return 0
            if args.provider == "local":
                if input("Send this text to your chosen local server? [y/N] ").strip().lower() != "y":
                    return 0
        parts = []
        with closing(stream_reply(
            prompt, context=context, provider=args.provider, model=args.model, port=port
        )) as stream:
            for chunk in stream:
                safe = printable(chunk)
                parts.append(safe)
                print(safe, end="", flush=True)
        print(flush=True)
        result = "".join(parts).strip()
        if not result:
            raise VoiceError("No reply to speak.")
        speech(result, args.speak or (args.mic and not args.mute), args.speech_file)
        return 0
    except (EOFError, KeyboardInterrupt):
        print("\nStopped.", file=sys.stderr)
        return 130
    except (ProviderError, VoiceError) as exc:
        print(f"\n{exc}", file=sys.stderr)
    except (OSError, UnicodeError, subprocess.SubprocessError, wave.Error):
        print("\nAudio or input unavailable. Try --text without audio options.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
