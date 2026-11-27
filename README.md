# RACECAR Neo 2027 — proposed fixes

Tested fixes for the RACECAR Neo toolchain used in the BWSIX *Autonomous RACECAR* course (Mathisi 2027 run), proposed for review by the RACECAR team. This is not an official MIT/BWSI repository.

Each branch below is one upstream repository with the fixes on top of the exact commit students install today. Every fix is a single commit named after its ticket (`RC27-xx: …`) and comes with a test that fails before the fix and passes after it.

## Branches

| Branch | Upstream repository | Based on | Commits | What it fixes |
| --- | --- | --- | --- | --- |
| `library` | [racecar-neo-library](https://github.com/MITRacecarNeo/racecar-neo-library) | `822f59f` | 6 | WSL2 detection, LIDAR scans when sim and library versions differ, `rc_utils.detect_colors`, running without a display, programs closing right after connecting |
| `prereq-labs` | [racecar-neo-prereq-labs](https://github.com/MITRacecarNeo/racecar-neo-prereq-labs) | `09d39a4` | 8 | Lab C–I templates that crash or misbehave before students write any code; templates find the library from any folder |
| `outreach-labs` | [racecar-neo-outreach-labs](https://github.com/MITRacecarNeo/racecar-neo-outreach-labs) | `40a5809` | 9 | The same template fixes for the outreach curriculum, plus a missing import in Lab G |
| `installer` | [racecar-neo-installer](https://github.com/MITRacecarNeo/racecar-neo-installer) | `49c75ec` | 13 | One safe `update.sh all`, the WSL camera relay, macOS without Homebrew's Python 3.9, preflight checks, Ubuntu 24.04, paths with spaces |
| `simulator` | [RacecarNeo-Simulator](https://github.com/MITRacecarNeo/RacecarNeo-Simulator) | `7607fd2` (v2.9.5) | 3 | Correct 360° LIDAR for older libraries, one reply per connect request, where the Course ID comes from |

To review a branch against upstream:

```bash
git clone https://github.com/George0Papasotiriou/RacecarNeo-2027.git && cd RacecarNeo-2027
git log --oneline 822f59f..origin/library      # replace with the branch and base above
git diff 822f59f origin/library
```

## Compatibility

Measured with the real RacecarSim player and the real Python library inside WSL2, in the Lab I scene with the car standing still (true distance at 270° ≈ 65 cm):

| Simulator | Library 72c80f5 (old) | Library 822f59f (current) | `library` branch |
| --- | --- | --- | --- |
| v2.9.5 (official) | closes on connect; when connected, 270° reads 336.5 cm | closes on connect | works, 65 cm |
| `simulator` branch | works, 65 cm | works, 65 cm | works, 65 cm |

Every library version works with the fixed simulator, and the fixed library works with today's simulator, so the pieces can be updated in any order.

## Tests

| Component | How to run | Result |
| --- | --- | --- |
| Library | `pytest tests` (Python 3.9) | 32 passed, 3 skipped (need a physical car) |
| Installer | `bash tests/run.sh`; `shellcheck -S warning racecar-student/scripts/*.sh` | 57/57; no warnings |
| Installer, end to end | fresh Ubuntu 22.04 and 24.04; upgrades from `621cb0a`, `9961c37`, `49c75ec` | all checks pass; lab work untouched |
| Simulator | Unity 6000.4.5f1 EditMode and PlayMode `AutograderRunTests` | all pass |
| Lab templates | each template run for 900 frames against a protocol-faithful simulator, three launch styles | 82/84 (the 2 are the unfilled Lab B template, by design) |

macOS has a CI workflow (`installer` branch, `.github/workflows/installer-ci.yml`) that has not been run yet.

## Proposal 2 (optional): current Python and one-command setup

Two further branches build on top of `library` and `installer`. They are a separate proposal: the fixes above stand on their own, and these can be adopted with them or later.

| Branch | Builds on | Commits | What it adds |
| --- | --- | --- | --- |
| `modern-python/library` | `library` | 4 | Runs on CPython 3.9–3.15 with numpy 2 and OpenCV 5 (marker detection fixed for OpenCV 5); installable with `pip install -e`; CI on Linux and macOS |
| `modern-python/installer` | `installer` | 10 | Python provided by `uv` on every platform (no sudo, Homebrew or deadsnakes); dependencies locked per Python, newest by default (3.15); non-interactive and repeatable `setup.sh --yes`; `install.ps1` for Windows; `racecar doctor --fix`; explicit move of existing 3.9 installs to the new Python |

Students on Python 3.9 keep today's package versions; nothing moves without `update.sh python`. The lab templates need no changes.

| Check | Result |
| --- | --- |
| Library tests, Python 3.9 to 3.15 with the newest packages | 40 passed on every version (5 failed on 3.10–3.15 before) |
| Lab templates on Python 3.15 | 82/84, the same as on 3.9 (the 2 are the unfilled Lab B template) |
| Installer tests; ShellCheck | 93/93; no warnings |
| Fresh Ubuntu 22.04 and 24.04, `setup.sh --yes` | Python 3.15.2, numpy 2.5, OpenCV 5.1, pandas 3.1; all checks pass; a second run changes nothing |
| Existing 3.9 install moved with `update.sh python` | all checks pass; lab files byte-identical |
| Real RacecarSim, Python 3.15 | LIDAR correct (270° = 65 cm); 600/600 camera frames |

New installs with this proposal:

```bash
# Windows (PowerShell)
powershell -ExecutionPolicy Bypass -File install.ps1 -Curriculum prereq
# macOS / Linux
git clone https://github.com/MITRacecarNeo/racecar-neo-installer.git
bash racecar-neo-installer/racecar-student/scripts/setup.sh --yes --curriculum prereq
```

Not yet run: macOS hardware, `install.ps1` on a clean Windows PC, and the new CI workflows.

## Upgrading a student install (after the fixes are merged upstream)

With RacecarSim closed, in the Ubuntu (WSL) or Terminal window:

```bash
cd ~/racecar-neo-installer && git fetch origin main && git checkout origin/main -- racecar-student/scripts && cd ~
bash ~/racecar-neo-installer/racecar-student/scripts/update.sh all
```

This updates the scripts, simulator and library together, checks that their versions match, and never touches lab work.

## Licence

Each branch keeps the licence of its upstream repository (GPL-3.0 for all five).

Maintained by George Papasotiriou.
