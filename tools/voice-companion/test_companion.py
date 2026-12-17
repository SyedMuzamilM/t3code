"""CLI boundary tests; all prompts and contexts are synthetic."""
from contextlib import redirect_stdout, redirect_stderr
import io
import os
from pathlib import Path
import plistlib
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import wave

import companion


class CompanionTests(unittest.TestCase):
    def invoke(self, args, stdin=""):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), patch("sys.stdin", io.StringIO(stdin)):
            code = companion.main(args)
        return code, out.getvalue(), err.getvalue()

    def test_cli_real_stdin(self):
        process = subprocess.run(
            [sys.executable, "-B", str(companion.ROOT / "companion.py"), "--text",
             "What are my tasks?", "--context-stdin"],
            input="TODO: Test the build\n- [x] Old\nFIXME: Save the report",
            text=True, capture_output=True, timeout=10, check=True,
        )
        self.assertIn("2 open items", process.stdout)
        self.assertIn("Test the build", process.stdout)
        self.assertNotIn("Old", process.stdout)

    def test_preview_never_sends(self):
        with patch("companion.stream_reply") as agent:
            for skill in companion.SKILLS:
                code, out, _ = self.invoke([
                    "--text", "What's wrong?", "--skill", skill, "--context", "Build failed",
                    "--provider", "local", "--model", "model", "--preview",
                ])
                self.assertEqual(code, 0)
                self.assertIn("Build failed", out)
                self.assertIn("127.0.0.1:8080", out)
                self.assertNotIn("description:", out)
            agent.assert_not_called()

    def test_mic_requires_confirmation_for_local_server(self):
        with patch("companion.listen", return_value="Show tasks"), \
             patch("companion.stream_reply") as agent, patch("companion.speech") as speech:
            args = ["--mic", "--provider", "local", "--model", "local"]
            code, out, _ = self.invoke(args, "no\n")
            self.assertEqual(code, 0)
            self.assertIn("Show tasks", out)
            agent.assert_not_called()
            speech.assert_not_called()
            agent.return_value = (chunk for chunk in ("One ", "item"))
            code, _, _ = self.invoke(args, "y\n")
            self.assertEqual(code, 0)
            agent.assert_called_once()
            speech.assert_called_once_with("One item", True, None)

    def test_invalid_target_rejected_before_recording(self):
        with patch("companion.listen") as mic, patch("companion.stream_reply") as agent:
            for flags in (["--provider", "local", "--model", "qwen:cloud", "--preview"],
                          ["--speech-file", "not-a-wave.txt"]):
                self.assertEqual(self.invoke(["--mic", *flags])[0], 1)
            mic.assert_not_called()
            agent.assert_not_called()

    def test_unavailable_mic_cannot_fall_back_to_network(self):
        with patch("sys.platform", "linux"), patch("companion.stream_reply") as agent:
            code, _, err = self.invoke(["--mic", "--model", "model", "--provider", "local"])
            self.assertEqual(code, 1)
            self.assertIn("macOS", err)
            agent.assert_not_called()

    def test_stop_cannot_speak_partial_reply(self):
        def interrupted():
            yield "Partial"
            raise KeyboardInterrupt

        with patch("companion.stream_reply", return_value=interrupted()), \
             patch("companion.speech") as speech:
            self.assertEqual(self.invoke(["--text", "Answer", "--speak"])[0], 130)
            speech.assert_not_called()

    def test_limited_inputs(self):
        with patch("companion.stream_reply") as agent:
            self.assertEqual(self.invoke(["--stdin"], "a" * 4097)[0], 1)
            self.assertEqual(self.invoke(["--text", "hello", "--context-stdin"], "b" * 8193)[0], 1)
            self.assertEqual(self.invoke(["--text", "\x1b\x00"])[0], 1)
            agent.assert_not_called()

    def test_data_not_commands(self):
        with patch("sys.platform", "darwin"), patch("companion.run_audio") as run:
            companion.speech("--flag [[rate 500]] $(not-a-command)", True, None)
            self.assertEqual(run.call_args.args[0], ["/usr/bin/say"])
            self.assertNotIn(b"[", run.call_args.kwargs["input"])

    def test_existing_file_preserved(self):
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "sample.wav"
            target.write_text("existing", encoding="utf-8")
            self.assertEqual(self.invoke(["--text", "status", "--speech-file", str(target)])[0], 1)
            self.assertEqual(target.read_text(encoding="utf-8"), "existing")

    @unittest.skipUnless(os.environ.get("VOICE_TEST_WAV") == "1", "Set VOICE_TEST_WAV=1 for local TTS")
    def test_real_wav(self):
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "reply.wav"
            code, _, err = self.invoke(["--text", "status", "--speech-file", str(target)])
            self.assertEqual(code, 0, err)
            self.assertEqual(target.stat().st_mode & 0o077, 0)
            with wave.open(str(target), "rb") as sound:
                self.assertGreater(sound.getnframes(), sound.getframerate())
                self.assertTrue(any(sound.readframes(sound.getnframes())))

    def test_mac_usage_descriptions(self):
        config = plistlib.loads((companion.ROOT / "native" / "Info.plist").read_bytes())
        self.assertTrue(config["NSMicrophoneUsageDescription"])
        self.assertTrue(config["NSSpeechRecognitionUsageDescription"])


if __name__ == "__main__":
    unittest.main()
