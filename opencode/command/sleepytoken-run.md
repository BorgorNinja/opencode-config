---
description: Start a sleepytoken night (headless opencode builds picked ideas until wake time)
---
Start tonight's sleepytoken run in the background (detached, it must outlive this session) with this bash command, passing my arguments through:

`nohup node ~/.config/opencode/sleepytoken/night.mjs run $ARGUMENTS >> ~/.sleepytoken/run.log 2>&1 & echo started $!`

$ARGUMENTS may be: an optional explicit idea/prompt, `--until 07:30`, `--for 6h`, `--max-tasks N`, `--run-minutes N`, `--model provider/model`, `--dry-run` (plan only, run it in the foreground instead and show output).

After starting, tell me: the pid, where the live log is (~/.sleepytoken/run.log), and that the morning report will be at ~/sleepytoken/<date>/REPORT.md (viewable anytime with /sleepytoken-report). Do not wait for the night to finish.
