# turbovec — Agent instructions

## Thunder Compute SSH — MUST use tnr-sh wrapper

When interacting with any Thunder Compute GPU instance, **do NOT use raw
`ssh tnr-prod <command>`**. Always use the `tnr-sh` wrapper:

```
tnr-sh tnr-prod run <session> <command>   # start a command in screen
tnr-sh tnr-prod tail [session]            # check output
tnr-sh tnr-prod attach [session]          # attach interactively
tnr-sh tnr-prod ls                        # list sessions
tnr-sh tnr-prod kill [session]            # kill a session
```

**Why**: Thunder Compute instances have an intermittent filesystem quirk
where SSH commands that succeed can appear to fail (exit code 255, timeout).
This causes background processes to accumulate as orphan PIDs. Screen
provides persistent sessions with proper lifecycle management.

See `scripts/tnr-sh` and `gotchas.md` for details.
