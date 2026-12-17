"""Run with python3 -B -m unittest test_providers from this directory."""

import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from threading import Event, Thread
import unittest
from unittest.mock import patch

from providers import ProviderError, stream_reply


class ProviderTests(unittest.TestCase):
    def test_demo_is_offline_and_reads_only_explicit_tasks(self):
        with patch("http.client.HTTPConnection") as connect:
            context = "intro\nTODO: read diff\n- [ ] Run tests\n- [x] finished\nFIXME: API"
            text = "".join(stream_reply("What are my tasks?", context=context))
            self.assertIn("3 open items", text)
            self.assertIn("read diff", text)
            self.assertIn("Run tests", text)
            self.assertNotIn("finished", text)
            self.assertNotIn("read diff", "".join(stream_reply("Status", context=context)))
            self.assertIn("Offline demo", "".join(stream_reply("hello")))
            connect.assert_not_called()

    def test_no_connection_for_invalid_inputs(self):
        cases = [
            {"provider": "other"}, {"port": 0}, {"port": True}, {"port": 65536},
            {"model": ""}, {"model": "qwen:cloud"}, {"model": "demo-cloud"},
            {"model": "http://example.test"}, {"prompt": " "}, {"prompt": "x" * 4097},
            {"context": "y" * 8193},
        ]
        with patch("http.client.HTTPConnection") as connect:
            for case in cases:
                args = {"provider": "local", "prompt": "hello", "model": "local-model", **case}
                with self.subTest(case=list(case)), self.assertRaises(ProviderError):
                    list(stream_reply(**args))
            connect.assert_not_called()

    def test_sanitized_timeout_and_connection_failure(self):
        for error in [TimeoutError("SECRET"), OSError("SECRET"), http.client.BadStatusLine("SECRET")]:
            with patch("http.client.HTTPConnection") as connect:
                connect.return_value.getresponse.side_effect = error
                with self.assertRaises(ProviderError) as result:
                    list(stream_reply("hello", provider="local", model="demo"))
                self.assertNotIn("SECRET", str(result.exception))
                self.assertEqual(connect.call_count, 1)
                connect.return_value.close.assert_called_once()


class LoopbackTests(unittest.TestCase):
    def setUp(self):
        self.status = 200
        self.media = "text/event-stream"
        self.response = b""
        self.requests = []
        self.finish = Event()
        self.deferred = b""
        fixture = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass  # Keep transcripts out of test logs.

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                fixture.requests.append((self.path, self.headers, json.loads(body)))
                self.send_response(fixture.status)
                self.send_header("Content-Type", fixture.media + "; charset=utf-8")
                if fixture.status == 307:
                    self.send_header("Location", "/redirect")
                self.end_headers()
                self.wfile.write(fixture.response)
                if fixture.deferred:
                    fixture.finish.wait(2)
                    self.wfile.write(fixture.deferred)

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.worker = Thread(target=self.server.serve_forever, args=(0.01,), daemon=True)
        self.worker.start()

    def tearDown(self):
        self.finish.set()
        self.server.shutdown()
        self.server.server_close()
        self.worker.join(2)

    def reply(self):
        return stream_reply(
            "What's open?", context="TODO: tests", provider="local",
            model="local/model:latest", port=self.server.server_port,
        )

    def test_stream_emits_before_done_and_sends_only_text(self):
        self.response = (
            b': ping\r\n\r\ndata: {"choices":[{"delta":{"role":"assistant"}}]}\r\n\r\n'
            b'data: {"choices":[{"delta":{"content":"One "}}]}\n\n'
        )
        self.deferred = (
            b'data: {"choices":[{"delta":{"content":"\\u2611"}}]}\n\n'
            b'data: {"choices":[],"usage":{}}\n\ndata: [DONE]\n\n'
        )
        with patch.dict("os.environ", {"HTTP_PROXY": "http://127.0.0.1:1", "NO_PROXY": ""}):
            reply = self.reply()
            self.assertEqual(next(reply), "One ")
            self.finish.set()
            self.assertEqual(list(reply), ["☑"])
        [(path, headers, body)] = self.requests
        self.assertEqual(path, "/v1/chat/completions")
        self.assertEqual(headers["Host"], f"127.0.0.1:{self.server.server_port}")
        self.assertNotIn("Authorization", headers)
        self.assertEqual(set(body), {"model", "stream", "max_tokens", "messages"})
        self.assertTrue(body["stream"])
        self.assertEqual(body["max_tokens"], 160)
        self.assertEqual(body["model"], "local/model:latest")
        self.assertIn("TODO: tests", body["messages"][-1]["content"])
        self.assertIn("What's open?", body["messages"][-1]["content"])

    def test_nonstreaming_json_and_control_filter(self):
        self.media = "application/json"
        self.response = b'{"choices":[{"message":{"content":"\\u001bHello!"}}]}'
        self.assertEqual(list(self.reply()), ["Hello!"])

    def test_redirect_not_followed_and_error_body_private(self):
        self.status = 307
        self.response = b"SECRET"
        with self.assertRaisesRegex(ProviderError, "HTTP 307") as result:
            list(self.reply())
        self.assertNotIn("SECRET", str(result.exception))
        self.assertEqual(len(self.requests), 1)

    def test_malformed_empty_oversized_tool_or_incomplete_response(self):
        for data in [
            b'data: {"error":"SECRET"}\n\n',
            b'data: []\n\n',
            b'data: {"choices":[{"delta":{},"finish_reason":{}}]}\n\n',
            b'data: not-json\n\n',
            b'data: [DONE]\n\n',
            b'data: {"choices":[{"delta":{"content":"first"}}]}\n\n',
            b'data: {"choices":[{"delta":{"tool_calls":[{}]}}]}\n\n',
            b'data: {"choices":[{"delta":{"content":true}}]}\n\n',
            b'data: {"choices":[{"delta":{"content":"' + b"x" * 1601 + b'"}}]}\n\n',
            b'data: ' + b"x" * 32768 + b"\n\n",
        ]:
            self.response = data
            with self.subTest(data=data[:40]), self.assertRaises(ProviderError) as result:
                list(self.reply())
            self.assertNotIn("SECRET", str(result.exception))
        self.media = "text/html"
        with self.assertRaisesRegex(ProviderError, "JSON"):
            list(self.reply())


if __name__ == "__main__":
    unittest.main()
