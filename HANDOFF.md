# Handoff

The current state of this repository, for the next person or agent. [AGENTS.md](AGENTS.md) explains when to read and update it.

**Updated:** 2026-12-27

## State

The five usage clusters are served by the API in `service/`.

**The API is not on `master` yet.** It is on `claude/quirky-cerf-mo3bus`. Start from that branch until it is merged.

## In progress

| Task | Branch | Who | Where it stands |
| --- | --- | --- | --- |
| Serve the model as an API | `claude/quirky-cerf-mo3bus` | Claude Code | The first version is pushed. That session was still working on 2026-12-27, so check the branch for newer commits. No pull request is open. |
| Audit the clusters and the API, add an optional API key | `claude/sharp-maxwell-ig09au` | Claude Code | Started on 2026-12-27, built on the branch above. |

## Next

1. Finish and review `claude/quirky-cerf-mo3bus`, then merge it into `master` if the owner agrees.
2. Decide where the API will run, and add authentication before it is public.

## Good to know

- `TotalUsage` adds bed nights to visit counts, so emergency shelter nights dominate the clusters.
- There is no public source of person-level data, so the clusters cannot be refreshed without a new extract.
- The API has no authentication.

## Log

**2026-12-27, Claude Code, `claude/youthful-allen-b9fidb`.** Added AGENTS.md, this file and a setting that makes Gemini CLI read AGENTS.md, so that different AI tools can share the work. No application code changed. 7 tests passed. Retraining, the live data routes and the Docker image were not tried.
