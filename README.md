# NextStep Desk
**Less noise. One clear next step.**

A personal backlog agent built for Fly.io Hack-mas on December 26, 2026. It reads a selected GitHub issue backlog through a Fly Sprites connector, validates the snapshot, separates work awaiting review, and suggests one next actionable task. It never writes to GitHub or follows issue-body instructions. Ranking is deterministic and explainable, not a claim of model inference.

## Try the example locally
Python 3.10+; no third-party dependencies.

```sh
python -m unittest -v
python desk.py --demo
```
Open `out/index.html`. A local `out/receipt.json` records the input provenance. Fixture mode is explicitly labelled synthetic.

## Contest integration
Inside an authorized Fly Sprite with a GitHub connector, use:

```sh
python desk.py --repo polybacktest-demo/nextstep-desk-demo
```

The only live repository this demonstration reads is the isolated synthetic backlog above. The connector's gateway retains the credential outside the Sprite, and the agent uses only GET for open issues. It refuses unexpected repositories, redirects, pagination, stale or future snapshots, and inconsistent issue identities. It escapes issue titles for display, never interprets issue bodies as commands, and reports the snapshot timestamp and input hash.

Verified December 26, 2026: 17/17 tests passed; a live Sprite connector read the two synthetic issues, ranked the checkout validation bug first, and made zero remote writes. The demo is a read-only recommendation workflow, not a production task executor.

This repository contains only the contest demonstration. No core project, private keys, account credentials, or private user data are included. No open-source license is asserted for the original demonstration code.
