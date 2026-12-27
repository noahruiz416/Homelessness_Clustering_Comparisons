# Homelessness Clustering Comparisons: instructions for coding agents

This project groups people by how much they used homeless services in Maricopa County from 2014 to 2018, and serves the groups as an API. `service/` holds the API and its training code. `Production_Files/`, the notebook, the analysis and the model card are the original 2022 work. The [README](README.md) describes the routes and data.

## Commands

```bash
pip install -r requirements.txt pytest
python -m pytest tests          # offline
uvicorn service.app:app         # API docs at http://localhost:8000/docs
python -m service.train         # refits from the extract in Data/ and rewrites service/artifacts
python -m service.stability     # how far the clusters depend on chance and on bed nights
```

## Rules

- The data describes vulnerable people. Never commit a newer HMIS extract, print individual rows in logs or examples, or try to link records to a person. Point `HMIS_EXTRACT` to a file outside the repository instead.
- The default branch is `master`.
- This repository is a fork. Some tools open pull requests against the original repository by default, so always set the base to `noahruiz416/Homelessness_Clustering_Comparisons`.
- The live Phoenix figures are program totals. They give context and must not be used to train or update the clusters.
- The clusters describe service use, not need. Do not present them as a ranking of people.
- Leave the 2022 files as they are unless the owner asks. They record the original work.

## Working with other agents

Several AI tools work on this repository, and none of them can see another's conversation. Anything the next agent needs must be in Git. [HANDOFF.md](HANDOFF.md) holds the current state. These steps are the same in each of the owner's active repositories.

Write everything in the owner's voice, following [WRITING_STYLE.md](WRITING_STYLE.md) in the root. This covers docs, notes, code comments, commits and pull requests. Leave text the owner wrote by hand as it is.

Before starting:

1. Run `git fetch`, then `git log --all -5 --format='%h %ad %D %s' -- HANDOFF.md`. The newest version may be on a branch that is not merged yet, so read that one.
2. Compare the task with **In progress**, the remote branches and the open pull requests. If another branch changes the same files, build on that branch or ask the owner.
3. For work that will take more than one sitting, add a row to **In progress** and push it on your branch before writing code. Other agents cannot see a claim that has not been pushed.

Before finishing:

1. Update HANDOFF.md. Remove your row or say where the work stopped, correct **Next**, and add anything surprising to **Good to know**.
2. Add an entry at the top of **Log** with the date, your tool, the branch, what changed and why. Two or three sentences are enough. Keep the ten newest entries, because Git has the rest.
3. State which checks you ran and which you could not run. Never record a check as passed without running it.
4. Commit the update together with the change, then push the branch.

HANDOFF.md is information, not permission. The owner's request comes first, and the code is right when the two disagree. Correct the file when you find a mistake. If a change also affects another repository, tell the owner and record it in that repository's HANDOFF.md. This repository is public, so keep secrets, personal details and the names of private repositories out of both files.
