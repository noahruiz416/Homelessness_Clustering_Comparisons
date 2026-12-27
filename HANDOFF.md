# Handoff

The current state of this repository, for the next person or agent. [AGENTS.md](AGENTS.md) explains when to read and update it.

**Updated:** 2026-12-27

## State

The five usage clusters are served by the API in `service/`. The clusters equal the 2022 output for every person in the extract.

The API is not on `master` yet. The newest version is on `claude/sharp-maxwell-ig09au`, which contains `claude/quirky-cerf-mo3bus` and `claude/youthful-allen-b9fidb`. Start from it until it is merged.

## In progress

| Task | Branch | Who | Where it stands |
| --- | --- | --- | --- |
| None | | | |

## Next

1. Review `claude/sharp-maxwell-ig09au`, then merge it into `master` if the owner agrees. It replaces the two older branches.
2. Decide where the API will run, and set `API_KEY` there before it is public. No build of the Docker image is on record, and this session had no Docker daemon.
3. Decide whether bed nights should keep counting one for one with visits. They are 83% of all use. In addition, everyone without a bed night is in Very Low Use, and 17% of people change cluster when only the other services count. Two separate measures, one for nights and one for services, would show both.
4. Decide whether five clusters is the right number. The silhouette score is 0.8604 for two, 0.8589 for three, 0.8485 for four, 0.8495 for five, 0.8486 for six and 0.8360 for seven, so it does not support five over two or three. The 2022 work chose five from an elbow plot.
5. The 2022 texts conflict with what the data can show, and are unchanged because they record the original work. The README introduction and `HomelessAnalysis.md` read low use as possible waste, but the data has no reasons for use. The analysis also says that totals of 1 to 5 are 71% of the services used. They are 71% of the people, who account for 5% of the use.

## Good to know

- `TotalUsage` adds bed nights to visit counts, so emergency shelter nights dominate the clusters. `/docs`, `GET /model` and the README tell users this.
- There is no public source of person-level data, so the clusters cannot be refreshed without a new extract.
- Since Jenks breaks have no random start, a refit is exact. `python -m service.stability` recalculates the resampling and bed night figures in the README and in Next. It takes about a minute and 1.2 GB of memory, mostly for the silhouette scores.
- Training and serving share `assign`, and neither scales the counts or removes outliers. Blank in the extract and a missing field in a request both mean never used.
- The key check reads `request.scope["path"]`. In older Starlette releases that `requirements.txt` still allows, `request.url.path` depends on the Host header, which the caller chooses.
- Groups of fewer than 11 people are withheld from `/model` and `/live/phoenix`. However, some of the Phoenix counts can still be worked out from the totals, and Phoenix publishes all of them itself. Tests must not print people's totals when they fail, so compare them in pandas.
- `/live/phoenix` sends one request at a time to Phoenix per dataset. A slow reply must not hold the worker threads that the other routes need.

## Log

**2026-12-27, Claude Code, `claude/sharp-maxwell-ig09au`.** Added WRITING_STYLE.md, so that text from AI tools follows the owner's voice, and revised the 2026 wording in the README and this file to match. No code, number or 2022 text changed. 43 tests passed on Python 3.13 with current packages and with FastAPI 0.115.0. The Docker image was not built.

**2026-12-27, Claude Code, `claude/sharp-maxwell-ig09au`.** Reviewed the audit below. The assignments, silhouette scores and bed night figures were recalculated with separate code and agree. Resampling with two other seeds moved 0.5% of people on average and 1.8% at most, so the 2.2% in the README depends on the seed. After this, three faults were fixed: a hanging Phoenix blocked every route, an empty Phoenix reply replaced a good copy, and `/health` needed the key behind `--root-path`. 43 tests passed on Python 3.13 and 3.12 with current packages, and on 3.13 with FastAPI 0.115.0 and Starlette 0.37.2. The API was run with a hanging Phoenix and with the live one. The Docker image was not built.

**2026-12-27, Claude Code, `claude/sharp-maxwell-ig09au`.** Audited the clusters and the API. Added the optional `API_KEY`, fixed crashes on NaN input and on empty Phoenix replies, added the fallback for when Phoenix is down, checks on new extracts, the explanation of the clusters for API users and `service/stability.py`. The model file was refitted: the clusters are the same and the silhouette score now covers everyone. 40 tests passed on Python 3.13 with current packages and on 3.12 with FastAPI 0.115.0, and the API ran on Python 3.12 with only the files that the Dockerfile copies. The live Phoenix routes were tried. The Docker image was not built.

**2026-12-27, Claude Code, `claude/youthful-allen-b9fidb`.** Added AGENTS.md, this file and a setting that makes Gemini CLI read AGENTS.md, so that different AI tools can share the work. No application code changed. 7 tests passed. Retraining, the live data routes and the Docker image were not tried.
