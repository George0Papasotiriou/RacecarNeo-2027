# RACECAR Neo 2027: qualification harness

This branch holds only the GitHub Actions harness for Round 2 release qualification of the
RACECAR Neo 2027 release candidates. It is not part of the course software and can be deleted
after sign-off.

Every job checks out the frozen release-candidate tags of this repository (`rc3/installer`,
`rc1/library`, `rc1/prereq-labs`, `rc1/outreach-labs`, `rc3/modern-python/installer`,
`rc1/modern-python/library`). Nothing is built from a branch tip.

| Proposal | Installer | Library | Labs | Python |
|---|---|---|---|---|
| P1 | `rc3/installer` | `rc1/library` | `rc1/prereq-labs`, `rc1/outreach-labs` | 3.9 |
| P2 | `rc3/modern-python/installer` | `rc1/modern-python/library` | same | 3.15 |

## What runs (`.github/workflows/qualification.yml`)

- **Journey 1, fresh install** on ubuntu-22.04, 24.04, 26.04, 24.04-arm, macos-15 (Apple
  silicon), macos-15-intel and macos-26, for P1 and P2. The student's commands run as the
  installer README prints them: `git clone .../racecar-neo-installer.git`, then `setup.sh` with
  its two menus (P1) or `setup.sh --yes --curriculum prereq` (P2). Then:
  - a new shell has the `racecar` tool, and `python3` is `racecar-venv` on the expected Python with
    exactly the pinned numpy and opencv-python (P1: `requirements.txt`; P2:
    `constraints/py3.15.txt`), and `racecar_core` imports;
  - running `setup.sh` a second time changes nothing (P1 stops with "A previous installation
    was detected", as its README says; P2 passes all checks again);
  - the library's own test suite (`pytest tests`) runs in `racecar-venv`;
  - every prereq and outreach lab template imports, starts without a simulator (waits for
    RacecarSim), and runs 900 frames against a simulator double; an unfilled template may stop
    only at one of its own `_____` blanks (`qual/lab_expectations.psv`);
  - `racecar jupyter` starts JupyterLab headless and runs a kernel; the course notebooks run as
    far as they can without a car;
  - on Linux, `cv.imshow` and `rc.display` open visible windows under xvfb.
- **Journey 2, upgrades** on ubuntu-24.04 and macos-15: from installer 621cb0a, 9961c37 and
  49c75ec to P1, and from P1 to P2, following the README. The student's labs (with added work)
  must be byte-identical afterwards (sha256 of every file), and the library and installer scripts
  must be the target tags.
- **Repetition**: the fresh install 30 times per proposal on ubuntu-24.04.
- **Ubuntu 20.04**: in an `ubuntu:20.04` container, `setup.sh` must stop before changing
  anything (and P1 must warn instead when `python3.9` is already installed).
- **macOS player**: the rc1 macOS RacecarSim (from a private draft release of this repository, checked by
  SHA-256) runs headless on macos-15 and macos-15-intel after a fresh P1 or P2 install. A sensor probe
  (not a lab solution) connects with `-s`, reads camera, depth, LIDAR and IMU, and drives; `-batchmode`
  must show a camera image, `-batchmode -nographics` is expected to be black (qual/mac_player.py).
- **Summary**: a table of every job, OS and proposal in the run's summary page.

Each job uploads its logs (`log-*`) and its step results (`steps-*`) as artifacts.

## How the rc1 tags reach the installer

The installers clone `https://github.com/MITRacecarNeo/<repo>`. The harness publishes each rc1
checkout to a local bare repository and adds a git `url.<local>.insteadOf` rewrite for that URL
(`qual/common.sh`), so the installer and the student's commands run unchanged but receive the
rc1 commits. The simulator is downloaded from MIT as students get it (Linux; macOS jobs skip the
download).

For an upgrade, the old install is recreated with the old installer's own `setup.sh`, taken from
the history of `rc3/installer`, with the library and labs as they were on MIT's main at that
installer's date. Only what no longer works today or would change the runner itself is replaced
while the old `setup.sh` runs: the old simulator download (a small placeholder folder), `sudo apt
upgrade` (skipped), and on macOS a Python 3.9 put on `PATH` first, because Homebrew disabled
`python@3.9` on 2026-10-15.

## Files

- `qual/journey1.sh`, `qual/journey2.sh`, `qual/focal.sh`: the journeys
- `qual/labs_check.py`, `qual/lab_expectations.psv`: lab template checks
- `qual/simdouble.py`, `qual/run_lab.py`: a protocol-faithful stand-in for RacecarSim, and the
  runner that drives a lab script against it
- `qual/jupyter_check.sh`, `qual/nb_exec.py`, `qual/display_check.sh`, `qual/display_probe.py`
- `qual/check_env.py`, `qual/in_new_shell.sh`, `qual/hash_tree.py`, `qual/common.sh`
- `qual/record_steps.py`, `qual/summary.py`: results table
