import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from qd_harness.config import load_config
from qd_harness.providers import make_client, modal, openai_compat, resolve_provider

CFG = load_config()


def resolve_endpoint(provider):
    name = resolve_provider(CFG, provider)
    module = modal if name == "modal" else openai_compat
    return (name, *module.endpoint(CFG))

ENV = ("MODAL_MODEL_API_URL", "MODAL_BASE_URL", "MODAL_MODEL_KEY", "MODAL_PROXY_TOKEN_ID",
       "MODAL_PROXY_TOKEN_SECRET", "QD_BASE_URL", "QD_API_KEY", "OPENAI_BASE_URL", "OPENAI_API_KEY")


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for k in ENV:
        monkeypatch.delenv(k, raising=False)


def test_auto_prefers_modal_and_appends_v1(monkeypatch):
    monkeypatch.setenv("QD_BASE_URL", "http://other/v1")
    monkeypatch.setenv("MODAL_MODEL_API_URL", "https://ws--kimi.modal.direct/")
    monkeypatch.setenv("MODAL_MODEL_KEY", "wk-a.ws-b")
    assert resolve_endpoint("auto") == ("modal", "https://ws--kimi.modal.direct/v1", "wk-a.ws-b")
    assert resolve_endpoint("openai")[:2] == ("openai", "http://other/v1")


def test_modal_proxy_token_pair_and_missing_key(monkeypatch):
    monkeypatch.setenv("MODAL_MODEL_API_URL", "https://x.modal.direct/v1")
    with pytest.raises(ValueError, match="MODAL_MODEL_KEY"):
        resolve_endpoint("modal")
    monkeypatch.setenv("MODAL_PROXY_TOKEN_ID", "wk-a")
    monkeypatch.setenv("MODAL_PROXY_TOKEN_SECRET", "ws-b")
    assert resolve_endpoint("modal") == ("modal", "https://x.modal.direct/v1", "wk-a.ws-b")


def test_auto_falls_back_to_openai_compatible(monkeypatch):
    monkeypatch.setenv("OPENAI_BASE_URL", "http://fallback/v1")
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    assert resolve_endpoint("auto") == ("openai", "http://fallback/v1", "k")


def test_modal_request_path_auth_affinity_and_usage(monkeypatch):
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append((self.path, self.headers["Authorization"],
                         self.headers.get("Modal-Routing-Affinity-Key"), body["model"]))
            resp = {"id": "x", "object": "chat.completion", "created": 0, "model": body["model"],
                    "choices": [{"index": 0, "finish_reason": "stop",
                                 "message": {"role": "assistant", "content": "hi"}}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 7, "total_tokens": 107,
                              "prompt_tokens_details": {"cached_tokens": 40}}}
            data = json.dumps(resp).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        monkeypatch.setenv("MODAL_MODEL_API_URL", f"http://127.0.0.1:{server.server_port}")
        monkeypatch.setenv("MODAL_MODEL_KEY", "wk-a.ws-b")
        client = make_client("moonshotai/Kimi-K3", CFG)
        resp = asyncio.run(client.complete("sub:a", [{"role": "user", "content": "x"}], None))
    finally:
        server.shutdown()
    path, auth, affinity, model = seen[0]
    assert path == "/v1/chat/completions" and auth == "Bearer wk-a.ws-b" and model == "moonshotai/Kimi-K3"
    assert affinity.startswith("qd-") and affinity.endswith("-sub:a")
    assert (resp.usage.prompt_tokens, resp.usage.completion_tokens, resp.usage.cached_tokens) == (100, 7, 40)


def test_affinity_header_is_a_single_safe_line(monkeypatch):
    monkeypatch.setenv("MODAL_MODEL_API_URL", "https://x.modal.direct")
    monkeypatch.setenv("MODAL_MODEL_KEY", "wk-a.ws-b")
    value = make_client("moonshotai/Kimi-K3", CFG).headers("sub:a\nX-Evil: 1")["Modal-Routing-Affinity-Key"]
    assert "\n" not in value and " " not in value
