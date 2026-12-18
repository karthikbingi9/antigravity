# Scheduling

AGKit's scheduler is a short-lived command. An operating-system scheduler calls `automation tick --apply` every minute. No permanent background process is required. Schedule definitions are stored in each project's `.agkit/state.sqlite3`.

`examples/daily.json` runs local diagnostics at **02:00, 05:00 and 07:00 Asia/Kolkata** with a 30-minute catch-up window. This is an example and is not activated merely by cloning/installing. Register it explicitly:

```bash
agkit --project /absolute/project automation create examples/daily.json --apply
agkit --project /absolute/project automation list
agkit --project /absolute/project automation tick
```

`times` contains HH:MM strings. `kind` is `daily`, `weekly` (with `weekdays` 0=Monday through 6), `monthly` (with `days` 1..31), or `once` (with an offset-aware ISO `at` timestamp). Invalid month days do not run. `grace_minutes` ranges from 0 to 10080. Slots predating schedule registration are not run. Outside the grace window, missed jobs are skipped. DST gaps are skipped; ambiguous times use the first occurrence only. Slots have UTC identities.

Persistent slot/task identity prevents successful steps from rerunning on subsequent ticks. Multiple runners contend for a project lock. Failed runs do not retry forever on every tick; step-level retries are bounded. Inspect status and deliberately recover eligible idempotent tasks. This provides durable deduplication, not exactly-once external effects.

## Linux cron

Use absolute paths and activate the virtual environment in the command so example `python` commands select the right interpreter. Edit paths before adding this line with `crontab -e`:

```cron
* * * * * cd /absolute/project && /absolute/toolkit/.venv/bin/agkit --project /absolute/project automation tick --apply >> /absolute/project/agkit-scheduler.log 2>&1
```

For workflows containing `python`, prefer its absolute `.venv/bin/python` path in the JSON. The schedule timezone comes from JSON, not cron's timezone. Configure log rotation externally. Avoid installing cron and systemd triggers for the same project unless you intentionally want lock contention.

## Linux systemd user units

Create `~/.config/systemd/user/agkit.service` after substituting absolute paths:

```ini
[Unit]
Description=AGKit scheduler tick
[Service]
Type=oneshot
WorkingDirectory=/absolute/project
ExecStart=/absolute/toolkit/.venv/bin/agkit --project /absolute/project automation tick --apply
```

Create the sibling `agkit.timer`:

```ini
[Unit]
Description=Check AGKit schedules each minute
[Timer]
OnCalendar=*-*-* *:*:00
Persistent=true
[Install]
WantedBy=timers.target
```

Then run `systemctl --user daemon-reload` and `systemctl --user enable --now agkit.timer`. User sessions/linger determine whether user timers run when logged out. Inspect `journalctl --user -u agkit.service`; stop with `systemctl --user disable --now agkit.timer`. These are setup recipes, not operations executed during development.

## Windows Task Scheduler

Create a task under your own least-privilege account. Set a daily trigger repeating every minute indefinitely, and choose “Do not start a new instance” when already running.

- Program: absolute path to `antigravity\.venv\Scripts\agkit.exe`.
- Arguments: `--project "D:\KARTHIK" automation tick --apply`.
- Start in: `D:\KARTHIK`.

Choose the desired logged-in/logged-out behavior in Task Scheduler and provide credentials only in Windows' own UI when required. Keep `tzdata` installed in the virtual environment. The JSON timezone controls the job slots. Use absolute interpreter paths in copied workflow commands. Disable/delete this Task Scheduler task to stop ticking.

## GitHub Actions and events

For stateless scheduled checks, use GitHub Actions `schedule` with UTC cron and normal test commands. The included CI already supports `workflow_dispatch` and push/PR triggers. GitHub-hosted runners are ephemeral; do **not** claim persistent AGKit deduplication across runners unless you provision durable state and concurrency. Workflow timing is best-effort, so it is not a guaranteed exact-time scheduler.

For event-driven execution, a trusted CI job, webhook handler or file watcher can invoke `agkit workflow run <file> --key <unique-event-id> --apply`. An identical event ID deduplicates locally. This release does not ship a resident filesystem watcher or webhook receiver. Notifications are JSON/exit-code based; wire your chosen notifier externally. No email/Slack messages are sent automatically.
