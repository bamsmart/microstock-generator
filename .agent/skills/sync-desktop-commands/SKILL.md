---
name: sync-desktop-commands
description: >-
  Synchronizes the 3 canonical step `.command` launchers from the project root
  to `~/Desktop/microstock_generator/` and removes all other `.command`/`.bat`/`.sh`
  launchers on Desktop so Desktop stays strictly clean with only the 3 step launchers.
  Use whenever sanitizing code, cleaning up or refactoring launchers, or modifying
  `Step1_Research_Prompts.command`, `Step2_Process_And_Metadata.command`,
  `Step3_Upload_SFTP.command`, or `ensure_desktop_launchers` in `main.py`.
---

# Sync Desktop Run Commands (3-Step Clean Policy)

Every time code sanitization, cleanup, or launcher maintenance is performed in `microstock_generator`, `~/Desktop/microstock_generator/` **must** stay strictly synchronized with the project root and contain **only** the 3 canonical step launchers—no other `.command`, `.bat`, or `.sh` launchers.

## Canonical 3-Step Whitelist

Only these 3 launcher files are allowed inside `~/Desktop/microstock_generator/`:

1. `Step1_Research_Prompts.command`
2. `Step2_Process_And_Metadata.command`
3. `Step3_Upload_SFTP.command`

All other launchers (e.g. `run.command`, `Reset_Generated_Files.command`, legacy `Run_*.command`, `Step1b_*.command`, `Step4_*.command`, `Step5_*.command`, `.bat`, `.sh`) **must NOT** exist on Desktop. Utility launchers like `run.command` and `Reset_Generated_Files.command` stay in the project root only.

## Procedure

### 1. Audit `ensure_desktop_launchers()` in `main.py`

Before or during code sanitization, verify that `ensure_desktop_launchers()` in `main.py` only writes the 3 canonical step launchers and removes any other `*.command`, `*.bat`, or `*.sh` files in `base_dir` so running the pipeline never re-creates extraneous launchers on Desktop.

### 2. Run the Sync & Cleanup Script

Execute the helper script [sync_desktop_commands.sh](./scripts/sync_desktop_commands.sh):

```bash
bash .agent/skills/sync-desktop-commands/scripts/sync_desktop_commands.sh
```

> Note: Accessing `~/Desktop/microstock_generator` may require running the command outside the sandbox if Desktop is not whitelisted.

What the script does:
- Verifies all 3 canonical `.command` files exist in the project root and ensures `chmod 755` on them (and `run.sh`).
- Removes every `*.command`, `*.bat`, and `*.sh` file in `~/Desktop/microstock_generator/` that is not in the 3-step whitelist.
- Writes/updates each of the 3 Desktop wrappers as:
  ```bash
  #!/usr/bin/env bash
  cd "<PROJECT_ROOT>" && ./<Step>.command "$@"
  ```
  and sets `chmod 755`.
- Verifies that the final launcher count in `~/Desktop/microstock_generator/` is **exact (3)** and fails non-zero otherwise.

### 3. Verify Clean State

Confirm the output reports `OK: Desktop launchers clean & synced` and lists strictly:
- `Step1_Research_Prompts.command`
- `Step2_Process_And_Metadata.command`
- `Step3_Upload_SFTP.command`

Optionally inspect `ls -la ~/Desktop/microstock_generator/*.command` to double-check permissions (`-rwxr-xr-x`) and confirm no extra launchers remain.
