# Local Voice Companion

A standalone, read-only voice and text experiment under the repository’s [MIT license](../../LICENSE). This is not an installed T3 feature. It does not share T3 sessions or require the main workspace dependencies.

## Try it without a model

From this directory with Python 3.10 or newer:

```sh
python3 companion.py --text status
printf 'TODO: Review the diff\n- [ ] Retest voice input\n' | python3 companion.py --text 'What are my tasks?' --context-stdin
python3 companion.py --text status --speech-file reply.wav
```

The default demo uses rules to report status or identify up to three open tasks from **only the text you supply**. It makes no API calls, requires no token or model, and does not pretend to be an LLM. On Mac the built-in `say` voice reads replies. On Linux, WAV export requires an FFmpeg build with Flite; playback also needs ffplay. Text works without either. Output files must be new; no overwriting. Audio consumes CPU and local resources, not paid inference.

## Push to talk on a Mac

Install Apple Command Line Tools and use an interactive terminal. Build only the local helper:

```sh
make
python3 companion.py --speech-check
python3 companion.py --mic
```

Press Enter to begin, grant Microphone and Speech Recognition permissions if prompted, wait for **Listening**, say “status”, and press Enter to finish. The helper stops capture after 15 seconds even without a second press. It asks Apple Speech to [require on-device recognition](https://developer.apple.com/documentation/speech/sfspeechrecognitionrequest/requiresondevicerecognition) and rejects unsupported locales or devices. If access is denied or local recognition is unavailable, use `--text` or `--stdin`; there is no fallback to uploading your audio.

If voice input fails, run `python3 companion.py --speech-check` again in **the same terminal app**. The check reports the current and requested locale, Apple Speech availability and on-device support, and both permission statuses. It does not record, transcribe, ask for permission, change settings, or call a model. “Not requested” means the check cannot tell whether a later permission request will be granted. The terminal app hosting the command matters; checks in a different app may report different permissions.

If the current locale is unsupported, check a language you speak, for example `python3 companion.py --speech-check --locale en-US`. If your check reports both on-device support and service availability, try `python3 companion.py --mic --locale en-US`. This changes only the recognizer used by that invocation, not your Mac settings. If permission is denied, check **System Settings → Privacy & Security → Speech Recognition / Microphone** for that terminal. If offline speech still isn't ready, use `python3 companion.py --text status --speak` to try the spoken reply with typed input.

The terminal shows the transcript. With a local model, microphone turns wait for an explicit **y** before sending text. Replies stream to the terminal; audio starts after the full reply. Press **Ctrl+C** to stop. Use `--mute` for text responses, `--speak` to read typed replies aloud. One invocation is one turn. No background listener.

## Choose a model or compatible agent

Bring a trusted server with **already installed local weights**, serving chat completions on IPv4 loopback. The example previews exactly which question and reference text will be sent. Remove `--preview` only after checking the server, model and selection. Text mode with `--provider local` and no preview sends the request immediately.

```sh
python3 companion.py --provider local --model my-model --port 8080 \
  --skill summarize-build --context 'Checks: 12 passed. Error: missing fixture.' \
  --text 'What should I inspect?' --preview

python3 companion.py --mic --provider local --model my-model --port 8080
```

- The adapter POSTs to `127.0.0.1:<port>/v1/chat/completions`. It accepts plain text from SSE or JSON, not tool calls. It does not use proxies, redirects, credentials or automatic model downloads. Interoperability is limited to that contract, not arbitrary agents, ACP or other protocols.
- A local endpoint can still forward traffic or keep logs. For example, if you already use [Ollama’s compatible API](https://docs.ollama.com/api/openai-compatibility) on port 11434, [disable its cloud capability](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features) at **server startup** and restart it. Select a locally installed model, not a cloud alias. A loopback check cannot enforce another process’s privacy or billing policy.
- Limits: 4,096 question characters including any skill prompt, 8,192 reference characters, 160 requested reply tokens and 1,600 displayed reply characters. A chosen server may apply its own settings. No comparison to a commercial assistant is claimed.
- Two opt-in, text-only prompt templates: `explain-selection` and `summarize-build`. No script discovery or execution. The assistant cannot see your screen, open your clipboard, run a terminal command, or change your documents. Review outputs rather than treating them as instructions.
- Text passed on the command line may appear in process listings and shell history; use `--stdin` for the question or `--context-stdin` for reference text. Avoid sensitive data. The utility does not keep a transcript store; terminal history, local server logs and explicitly exported WAVs are outside that guarantee.

## Verification and next milestones

```sh
make test
VOICE_TEST_WAV=1 make test
```

The first suite exercises the CLI and a simulated loopback provider without a real model; the second also produces and inspects temporary speech audio. Neither proves actual microphone behavior.

1. **P0, Mac acceptance needed:** compile the helper, exercise a real mic and local voice; verify denial, unsupported locales, silent input, explicit review and Ctrl+C during listening, a slow reply and playback. Time end of speech to transcript and first audible response, time to stop, and peak resident memory. Check the offline app makes zero outbound calls and uses no paid API. Measure local model runs separately.
2. **P1, not implemented:** one user-selected window snapshot with a visible indicator and no background capture.
3. **P2, not implemented:** preview a single named, reversible action and require confirmation. No autonomous desktop actions.
