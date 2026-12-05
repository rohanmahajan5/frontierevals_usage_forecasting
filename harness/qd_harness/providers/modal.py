"""Modal Model API: OpenAI-compatible at <service URL>/v1, Proxy Token ("wk-....ws-...") as bearer key."""
import os
import re
import uuid

from .openai_compat import OpenAICompatClient, first_env

NAME = "modal"


def _conf(cfg):
    return cfg["harness"]["providers"][NAME]


def service_url(cfg):
    return first_env(_conf(cfg)["url_env"])


def endpoint(cfg):
    """(base_url, api_key) from the env vars listed in config providers.modal."""
    conf = _conf(cfg)
    url = service_url(cfg)
    if not url:
        raise ValueError(f"provider modal needs {conf['url_env'][0]} (the Model API service URL)")
    url = url.rstrip("/")
    if not url.endswith(conf["api_path"]):
        url += conf["api_path"]
    key = first_env(conf["key_env"])
    pair = [os.environ.get(n) for n in conf["token_pair_env"]]
    if not key and all(pair):
        key = ".".join(pair)
    if not key:
        raise ValueError(f"provider modal needs {conf['key_env'][0]} (or {' + '.join(conf['token_pair_env'])})")
    return url, key


class ModalClient(OpenAICompatClient):
    """Each agent sends its own routing-affinity key so its prompt prefix stays cached."""
    provider = NAME

    def __init__(self, cfg, model):
        super().__init__(cfg, model, *endpoint(cfg))
        self.affinity_header = _conf(cfg)["affinity_header"]
        self.session = uuid.uuid4().hex[:12]

    def headers(self, agent):
        safe_agent = re.sub(r"[^A-Za-z0-9_.:#\-]", "_", agent)
        return {self.affinity_header: f"qd-{self.session}-{safe_agent}"}
