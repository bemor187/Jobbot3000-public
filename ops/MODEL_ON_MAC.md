# Running the model on the M3 Mac

The model runs on the owner's Apple M3 Mac (2026-12-13). The Mac already has LM Studio, and Jobbot3000 can use it as it is. Ollama is not needed. Use one or the other, not both.

Jobbot3000 itself can run on the Mac too, or stay on another machine and call the Mac over the tailnet.

## LM Studio (already set up)

LM Studio's server speaks the OpenAI-style API at `http://localhost:1234` by default. See https://lmstudio.ai/docs/developer/rest/quickstart.

1. In LM Studio, download and load a model. A 7B or 8B instruct model is a reasonable start. How large a model fits depends on the Mac's memory; this has not been tried on the owner's M3 yet.
2. Start the server: the Developer tab, "Start server". Or in Terminal: `lms server start`.

### Jobbot3000 on the same Mac

Jobbot3000 needs Python 3.11 or newer.

```text
cd engine
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
export JOBBOT_MODEL_API=openai
export JOBBOT_OLLAMA_URL=http://127.0.0.1:1234
export JOBBOT_OLLAMA_MODEL=llama-3.1-8b-instruct
.venv/bin/python -m jobbot model-check
.venv/bin/python -m jobbot serve
```

`JOBBOT_OLLAMA_MODEL` picks the model by its id. The owner's M3 runs `llama-3.1-8b-instruct` on port 1234 (2026-12-13). Without it, the first model LM Studio lists is used, which may not be the one you loaded. The setting keeps its Ollama name but works for LM Studio.

### Keep it running on the Mac

To start Jobbot3000 at login and again after a crash, without a terminal open, install the launchd agent once the virtual environment above exists:

```text
sh ops/mac/install-service.sh
```

Run it from the repository, as yourself, not with sudo. It:

- copies `ops/mac/jobbot.env.example` to `~/.jobbot3000/jobbot.env` the first time (only you can read it),
- writes `~/Library/LaunchAgents/com.jobbot3000.serve.plist` with this repository's path,
- loads it, so the server starts now and at every login.

Put every setting in `~/.jobbot3000/jobbot.env`, one `NAME=value` per line, including `JOBBOT_MODEL_API_KEY`, `JOBBOT_OPERATOR_TOKEN` and the email settings. Wrap a value in single quotes if it has spaces or symbols. Never put them in the plist or the repository. `JOBBOT_HOST` and `JOBBOT_PORT` in that file choose where it listens (default `127.0.0.1:8765`). After editing it, run the install script again to reload.

Logs go to `~/Library/Logs/jobbot3000/serve.log`.

```text
launchctl print gui/$(id -u)/com.jobbot3000.serve | grep state
launchctl kickstart -k gui/$(id -u)/com.jobbot3000.serve
launchctl bootout gui/$(id -u)/com.jobbot3000.serve
```

The first shows whether it is running, the second restarts it, and the third stops it until the next install. To remove it for good, stop it and delete `~/Library/LaunchAgents/com.jobbot3000.serve.plist`.

A setting error stops the server at start. launchd tries again every 10 seconds, so read the log if the page doesn't come up.

### Jobbot3000 on another machine, model on the Mac

1. In LM Studio, turn on "Serve on Local Network" (or `lms server start --bind 0.0.0.0`). See https://lmstudio.ai/docs/developer/core/server/serve-on-network.
2. LM Studio recommends turning on authentication when it serves on the network. If you do, create its API token and put that token in `JOBBOT_MODEL_API_KEY` on the Jobbot3000 machine, in an env file outside the repository. Keep it out of chat and issues.
3. Only reach the Mac over the tailnet, never the open internet.

On the machine that runs Jobbot3000, with the Mac's tailnet address:

```text
JOBBOT_MODEL_API=openai
JOBBOT_OLLAMA_URL=http://MAC_TAILNET_IP:1234
JOBBOT_ALLOW_REMOTE_OLLAMA=1
JOBBOT_MODEL_API_KEY=   (only if LM Studio authentication is on)
```

## Ollama instead (only if you drop LM Studio)

Ollama runs on Apple M-series chips with GPU support and needs macOS Sonoma (14) or newer. See https://docs.ollama.com/macos.

1. Download Ollama for macOS from https://ollama.com, open `ollama.dmg`, drag Ollama into Applications, and start it once.
2. `ollama pull qwen2.5:7b`
3. On the same Mac nothing else is needed: Ollama is the default at `127.0.0.1:11434`.
4. From another machine: on the Mac run `launchctl setenv OLLAMA_HOST "0.0.0.0:11434"` and reopen Ollama (https://docs.ollama.com/faq). Then on the Jobbot3000 machine set `JOBBOT_OLLAMA_URL=http://MAC_TAILNET_IP:11434` and `JOBBOT_ALLOW_REMOTE_OLLAMA=1`. Ollama has no login, so keep it on the tailnet.

## Check it

```text
.venv/bin/python -m jobbot model-check
JOBBOT_LIVE_OLLAMA=1 .venv/bin/python -m pytest -k live_ollama -s
```

`model-check` exits 0 only when a test rewrite passed the honesty check. When it fails it prints why. `model-check --show-reply` also prints the model's raw reply to the sample job, which holds only the sample profile, so it is safe to paste into an issue. The live test prints the same when the draft can't be read. If rewrites time out, raise `JOBBOT_MODEL_TIMEOUT_SECONDS` or load a smaller model. The live test also checks that a planted invented employer is caught. Issue #4 closes once both pass on the Mac.
