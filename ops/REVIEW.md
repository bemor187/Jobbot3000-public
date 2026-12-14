# Pi review

Internal review of the phone UI. This is not the public site.

- Host: the Pi named `web`, user `<pi-user>`, over Tailscale.
- URL checked on 2026-12-12: http://<pi-tailnet-ip>:8765
- App directory: `~/review/Jobbot3000`
- Unit: `jobbot-review.service` (enabled, `Restart=always`)
- Bind: `0.0.0.0:8765`

Do not run `update.sh` and do not reload nginx for this app. Port 80 is the existing hub.

## Operator token

The unit listens on `0.0.0.0`, so set `JOBBOT_OPERATOR_TOKEN` for it. Without the token, anyone who can reach port 8765 can use the operator routes, and `jobbot serve` prints a warning at startup. Keep the token out of git. On the Pi:

```text
sudo systemctl edit jobbot-review.service
```

Add, with a long random value of your own:

```text
[Service]
Environment=JOBBOT_OPERATOR_TOKEN=<your token>
```

Then `sudo systemctl restart jobbot-review.service`. Paste the same token into the operator page when it asks.

## Check

From this PC:

```text
Invoke-WebRequest http://<pi-tailnet-ip>:8765/api/v1/health -UseBasicParsing
```

On the Pi:

```text
systemctl is-active jobbot-review.service
curl -fsS http://127.0.0.1:8765/api/v1/health
journalctl -u jobbot-review.service -n 40 --no-pager
```

A healthy body includes `"ok": true` and `"contract_version": "1.0.0"`. `"ollama": false` means packets use the verified template.

## Restarts

The unit is enabled, so a reboot of web starts it. `Restart=always` starts it again after a crash. On 2026-12-12 a `kill -9` of the main pid came back as a new pid and health returned ok.

Logs are in the journal. The old `nohup` pid file is not the service.

## Watchdog

A watchdog on the owner's network restarts the unit when it is `inactive` or `failed`, up to three times an hour. Its setup is kept outside the repository.

Profiles saved on the Pi stay in `~/review/Jobbot3000/data/`. That directory is not in git. Deleting the review tree without copying `data/` deletes those profiles.
