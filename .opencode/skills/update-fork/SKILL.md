---
name: Update Fork from Upstream
description: Update the Schymon/opencraft-pack fork to the newest version of Bigxxxhead/opencraft-pack while keeping the fork's deleted mods removed. Use when the user asks to update, sync, rebase or bring this repo up to date with upstream.
---

# Update Fork from Upstream

Bring this fork (`Schymon/opencraft-pack`, a packwiz modpack) up to the newest
commit of the original repo (`Bigxxxhead/opencraft-pack`) while preserving the
fork's custom deletions. The fork removes mods from `pack/`; those deletions
must survive the update.

## When to use

The user asks to "update", "sync", "pull newest", "bring to newest version", or
similar, for this repo.

## The fork's deletions (must stay removed)

Documented in `deletedmods.md`. These files must NOT come back after the merge:

| Mod | File removed from `pack/` |
|---|---|
| Punchy! Moves | `mods/punchymoves.pw.toml` |
| Fluid & Foolish (resourcepack) | `resourcepacks/fluid-foolish.pw.toml` |
| Do a Barrel Roll | `mods/do-a-barrel-roll.pw.toml` |
| Nvidium | `mods/nvidium.pw.toml` |
| Presence Footsteps | `mods/presence-footsteps.pw.toml` |
| Shadow Drop | `mods/shadow-drop.pw.toml` |
| Fancy World Animations [FWA] | `mods/fwa.pw.toml` |
| OpenCraft Wegpunkte (Diorama-Addon) | `mods/opencraft-wegpunkte-1.0.0.jar` (also `mods-src/diorama-wegpunkte/`) |

Also removed: `config/do_a_barrel_roll-client.json`,
`config/do_a_barrel_roll-server.json`, `config/nvidium-config.json`,
`config/modpack_defaults/config/nvidium-config.json`.

## Remotes

- `origin` = `git@github.com:Schymon/opencraft-pack.git` (the fork)
- `upstream` = `https://github.com/Bigxxxhead/opencraft-pack.git` (original)

Add `upstream` if missing: `git remote add upstream https://github.com/Bigxxxhead/opencraft-pack.git`

## Workflow

1. Fetch and compare:

   ```bash
   git fetch upstream
   git log --oneline upstream/main..main      # fork-only commits (deletions)
   git log --oneline main..upstream/main      # new upstream commits
   ```

2. Merge (do NOT rebase — a merge keeps the fork's deletion history intact):

   ```bash
   git branch backup-before-update            # safety net
   git merge upstream/main
   ```

3. Resolve conflicts. Expected conflict files and how to handle each:

   - **`lite-ohne.txt`** — both sides edit it (fork removes deleted-mods'
     lines, upstream adds/removes its own lite lines). Merge by hand: keep the
     fork's deleted lines out AND apply upstream's lite changes (e.g. Bobby
     stays in Lite, new shader-setting filenames, `config/rustling_leaves-client.toml`).
   - **`pack/pack.toml`** — only the `hash = "..."` line conflicts. Take
     either side; `packwiz refresh` recomputes it.
   - **`pack/index.toml`** — auto-generated. NEVER hand-edit. Regenerate with
     `packwiz refresh` after the merge.
   - **`pack-lite/**`** — generated from `pack/`. Never hand-edit; rebuild with
     `./lite-bauen.sh`.

4. Regenerate generated files:

   ```bash
   (cd pack && "$PACKWIZ" refresh)   # rewrites index.toml + pack.toml hash
   PACKWIZ="$PACKWIZ" ./lite-bauen.sh   # rebuilds pack-lite/ from pack/
   ```

5. Verify the deletions survived:

   ```bash
   for f in mods/punchymoves.pw.toml resourcepacks/fluid-foolish.pw.toml \
            mods/do-a-barrel-roll.pw.toml mods/nvidium.pw.toml \
            mods/presence-footsteps.pw.toml mods/shadow-drop.pw.toml \
            mods/fwa.pw.toml mods/opencraft-wegpunkte-1.0.0.jar; do
     [ -e "pack/$f" ] && echo "RE-ADDED: $f"
   done
   ```

   Also check `grep -iE 'punchy|nvidium|fwa|presence|shadow|barrel|foolish|wegpunkte' pack/index.toml`
   returns nothing.

6. Commit the merge, then report to the user: which conflicts occurred, how
   they were resolved, and any suggestions.

## packwiz binary

`packwiz` is required for `packwiz refresh` and `lite-bauen.sh`, and it is not
committed to the repo. `lite-bauen.sh` resolves it via `$PACKWIZ`, then `$PATH`,
then `$HOME/audit/2026-12-10-opencraft-2/packwiz/bin/packwiz`.

If missing, download the latest Linux build from GitHub Actions (public repo,
no login needed via nightly.link):

```bash
curl -sL "https://nightly.link/packwiz/packwiz/workflows/go/main/Linux%2064-bit%20x86.zip" -o /tmp/packwiz.zip
unzip -o /tmp/packwiz.zip -d /tmp/packwiz-bin
export PACKWIZ=/tmp/packwiz-bin/packwiz
```

`jq` is also required by `lite-bauen.sh`.

## Important notes

- **`pack-lite/` is generated**, never edited by hand. After every change to
  `pack/`, run `./lite-bauen.sh` and commit the result. If a deleted mod is
  missing from `pack-lite/` only, running this fixes it.
- **`README.md`** tracks upstream and still lists the deleted mods (its mod
  count "161" is stale for the fork). Deletions are the fork's convention and
  are documented in `deletedmods.md`, not in the README. Do not hand-rewrite
  the README mod table during an update; if the user wants it, offer to add a
  note or fix the list separately.
- **Better Combat was removed then reverted** in the fork's history — it must
  stay present (`pack/mods/better-combat.pw.toml` and
  `pack/mods/player-animation-library.pw.toml`).
- **OpenCraft Wegpunkte** (upstream commit 4216249) is a fork deletion too:
  `mods-src/diorama-wegpunkte/` (source) and `pack/mods/opencraft-wegpunkte-1.0.0.jar`
  (jar) are removed, so a future merge must not re-add them.
