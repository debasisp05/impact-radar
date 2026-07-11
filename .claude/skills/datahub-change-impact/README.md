# contrib/datahub-change-impact

This is a staging copy of a skill intended for contribution back to
[`datahub-project/datahub-skills`](https://github.com/datahub-project/datahub-skills)
— it is **not** part of Impact Radar's own runtime and the app does not
depend on it. It lives here only so it can be developed and tested alongside
the rest of this repo before being contributed upstream.

## What it is
A generic, reusable skill that composes `datahub-search`, `datahub-lineage`,
optionally `datahub-quality`, and `datahub-enrich` into a change-impact-
analysis workflow — the same judgment Impact Radar's `impact-engine`
implements as application code (see `docs/specs/02` through `06`), distilled
into agent instructions anyone can use standalone, with no dependency on this
app or its branding.

## Status
Bonus-scope only. Do not start this until `docs/specs/01-07` (the MVP) and,
ideally, `08` (the quality-signal stretch) are working end-to-end. This
should never compete with core-demo readiness.

## To test locally, before opening a PR
```bash
mkdir -p your-test-project/.claude/skills
cp -r contrib/datahub-change-impact your-test-project/.claude/skills/
```
Run it from a fresh Claude Code session against your seeded DataHub instance
with a bare prompt like "what breaks if I rename customer_id in orders" — it
should work standalone, with no awareness of Impact Radar.

## To contribute upstream
```bash
git clone https://github.com/datahub-project/datahub-skills.git
cp -r contrib/datahub-change-impact datahub-skills/skills/datahub-change-impact
cd datahub-skills
git checkout -b add-datahub-change-impact-skill
git add skills/datahub-change-impact
git commit -m "Add datahub-change-impact skill"
git push
# open a PR from your fork against datahub-project/datahub-skills main
```
Reference this repo (Impact Radar) in the PR description as the motivating
use case, but keep the skill itself product-agnostic — see the naming/scope
notes in `docs/specs/00-datahub-tool-mapping.md` if you need the reasoning
again later.
