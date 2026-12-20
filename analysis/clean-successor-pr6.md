# Clean successor manifest

Exposure review: operational identifiers (email/host-path/IPv4 patterns), the screenshot/image, config and key-scratch files are excluded; remaining legacy code/docs only. Jake public-visibility approval noted on #6; this successor minimizes exposure regardless.

Source PR: #6 head e346c4c2b0d8a0b2dc823d27d745ed862bc34b09
Kept: 33 files byte-identical (same blob SHAs).
Excluded: 11 files (categories only):
- `analysis/legacy/README.md` — policy-excluded
- `analysis/legacy/ta-grader-app/master/AGENTS.md` — ipv4
- `analysis/legacy/ta-grader-app/master/TA_Grader.py` — ipv4
- `analysis/legacy/ta-grader-app/master/config.json` — ipv4, policy-excluded
- `analysis/legacy/ta-grader/backup__v2.11-local-history/AGENTS.md` — email, hostpath
- `analysis/legacy/ta-grader/backup__v2.11-local-history/MMR_REVIEW.md` — hostpath
- `analysis/legacy/ta-grader/backup__v2.11-local-history/TA_Grader.original.py` — hostpath
- `analysis/legacy/ta-grader/feature__verified-working-models-unpushed/scratch_test_keys.py` — policy-excluded
- `analysis/legacy/ta-grader/feature__verified-working-models-unpushed/test_question.png` — image/screenshot-clearance
- `analysis/legacy/ta-grader/main/AGENTS.md` — ipv4
- `analysis/legacy/ta-grader/wip__closeout-20261013-Projects__ta-grader/AGENTS.md` — ipv4

Old PR remains open/blocked; no deletions, closes, merges, or archives by this PR. Cloud audit -> Jake yes/no.
