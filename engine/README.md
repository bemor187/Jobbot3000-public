# Engine

Local API and generator. The contract is in `../contracts/CONTRACT.md`.

The test suite runs from either the repo root or `engine/` with `python -m pytest -q`.

```text
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest -q
.venv/bin/python -m jobbot serve
```

On Windows, use `.venv\Scripts\python` instead.

The server listens on `127.0.0.1:8765` unless you pass `--host` and `--port` or set `JOBBOT_HOST` and `JOBBOT_PORT`. Profiles are encrypted under `../data/`. The full guide is `../docs/GUIDE.md`, and notes on every module are in `../docs/PROJECT_NOTES.md`.

## Checking the model on a new machine

Once a model server is running, one command checks the setup and runs one test rewrite of the sample profile:

```text
.venv/bin/python -m jobbot model-check
```

It prints the protocol, the server, whether it answers, the models it lists, the model it will use, and whether the test rewrite came back in time and passed the honesty check. It exits 0 only when the rewrite passed, so packets would use the model.

On the owner's M3 Mac, follow `../ops/MODEL_ON_MAC.md`.

## Checking a live Ollama model

The normal test run uses a stand-in Ollama server on 127.0.0.1 and does not need a model. To check a real one on a host where Ollama is running:

```text
ollama pull qwen2.5:7b
JOBBOT_LIVE_OLLAMA=1 .venv/bin/python -m pytest -k live_ollama -s
```

Set `JOBBOT_OLLAMA_MODEL` to pick a model. Without it the first model Ollama lists is used. The test prints the model and any checker violations in its draft, checks that a planted invented employer is caught, and checks that the packet falls back to the template when the draft fails.

## Other local model servers

Ollama is the default. Servers that speak the OpenAI-style API (llama.cpp's `llama-server`, LM Studio, vLLM, and Ollama's own `/v1`) also work:

```text
JOBBOT_MODEL_API=openai
JOBBOT_OLLAMA_URL=http://127.0.0.1:8080
```

- `JOBBOT_MODEL_API` is `ollama` (default) or `openai`. Any other value turns the model off, and `jobbot serve` stops with a setting error.
- With `openai`, the default URL is `http://127.0.0.1:8080`. A URL that ends in `/v1` is fine.
- `JOBBOT_OLLAMA_URL` and `JOBBOT_OLLAMA_MODEL` keep their names and serve both kinds. Without a model setting, the first model in `/v1/models` is used.
- The same limits hold: the server must be on this machine unless `JOBBOT_ALLOW_REMOTE_OLLAMA=1`, and known paid hosts are refused either way.
- `JOBBOT_MODEL_API_KEY`, when set, is sent as `Authorization: Bearer ...` to the model server, for LM Studio with authentication turned on or another server that asks for a token. It is never printed.
- A reply wrapped in a ```json code block is read. Every draft still goes through the honesty check.
- `JOBBOT_MODEL_TIMEOUT_SECONDS` (default 120) is how long one rewrite may take. A larger model on a slower machine may need more. Past it, the packet uses the template. It must be a whole number, 1 or more, or `jobbot serve` stops with a setting error.

## New profiles per address

One client address can make `JOBBOT_MAX_NEW_PROFILES_PER_DAY` new profiles a day (default 5, at least 1). Past it, `POST /api/v1/profiles` answers 429. A request with the operator token skips the limit. The address is kept only as a keyed hash for a few days.

Behind a reverse proxy such as nginx, every request comes from the proxy's address. Set `JOBBOT_TRUST_PROXY=1` there so the first `X-Forwarded-For` entry is used instead. Leave it off when clients reach the server directly, because they can write that header themselves.
