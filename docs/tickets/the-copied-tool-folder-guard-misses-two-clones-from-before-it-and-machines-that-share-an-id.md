# The copied-tool-folder guard cannot detect two cases: computers cloned before the guard existed, and clones that share one machine id

Status: OPEN · Priority: LOW · Type: known limits of a guard, reasoned from the code · Cost: none

> Noticed on 2026-11-29 during the fixes that followed the independent review of
> the setup feature, reported by an implementer and checked against the code here.
> Reasoned from the code, not reproduced: nothing was run. Not fixed in 0.3.0.
> Lines are as of commit `b58ba24`. The guard is decision row 29 in
> `docs/DECISIONS.md` ("A computer id is tied to the machine it was made on by a hashed
> machine fingerprint kept in the tool folder ..."). The row names one accepted cost (an
> operating system reinstall asks for setup once more); the two cases below are not in it.
> Related, same guard: `folder-scan-marks-another-computers-subfolder-as-this-computer-on-a-copied-tool-folder.md`
> and `the-windows-machine-guid-read-has-never-run-on-windows.md`.

## Symptom

The guard compares a hash of this machine's identifier with the one kept in the tool
folder. It cannot tell a copy from the original in two cases.

(a) Both computers ran a build from before the guard, and one was cloned from the other. Neither
tool folder holds a fingerprint yet. The implementer's report says that whichever computer runs
first after the upgrade stores its fingerprint and keeps the history, and the other is refused,
which may be the original. See "Where the code differs" below: as the code reads, that holds only
when the two computers share one fingerprint file. With two separate copies of the tool folder,
each computer stores its own fingerprint on its first save and neither is refused, so both keep
writing into the same subfolder, which is the case decision row 29 exists to prevent.

(b) Cloned virtual machines or containers that share one machine id. Both read the same
identifier, so their fingerprints are equal and the check passes on every copy.

## Evidence

Reasoned from the code, not reproduced.

With no fingerprint kept, the check stores this machine's and lets the save go on
(`claude_cfg/machine_binding.py:80-82`, in `check_before_save`):

```
if kept is None:
    self._fingerprints.save(current)
    return False
```

The file is in each computer's own tool folder (`claude_cfg/paths.py:121-124`,
`config_dir() / "machine-fingerprint"`), so two separate copies each take this branch on their
own. The test of this branch removes the fingerprint on computer A only and checks that A saves
(`tests/test_copied_tool_folder.py:110-116`); no test removes it on both. The module's own list says the
same: "No fingerprint kept yet (an install from before this check, or a new one): this machine's
is kept. Nothing else changes." (`claude_cfg/machine_binding.py:11-12`).

The comparison itself is `current != kept` (`claude_cfg/machine_binding.py:55-61`, `copied_here`),
so equal identifiers pass. On Linux the identifier is `/etc/machine-id`
(`claude_cfg/machine_identity.py:11`, `:80-92`), the same file a cloned virtual machine image carries
unless the image was prepared to regenerate it. A container often has the host's value or none.
The fingerprint is a hash of the identifier and a fixed label
(`claude_cfg/machine_fingerprint.py:23-26`), so it adds nothing that differs between clones.

### Where the code differs from the report

The report says that in (a) the other computer "is refused". That needs the fingerprint file to
be shared between the two computers (a synced tool folder, for example), so that the second one
finds the first one's hash. For two ordinary copies the code gives no refusal at all. The ticket
records the code's behaviour; the report's version is a narrower case of it.

## Why it matters

Both cases end where row 29 says the damage is silent: two computers saving into one
subfolder with interleaved version numbers, and retention pruning across both, which deletes
versions. Case (a) needs two computers that were cloned and both ran a build from before the guard,
which at this point means a development build, since neither feature is released. Case (b) needs cloned virtual machines or containers, not
an ordinary laptop or desktop. The guard is a mitigation for the Mac-to-Mac move, and this ticket
marks where it stops.

## Scope to decide

For (a):

- Treat "a chosen folder in the config, an id file, and no fingerprint" as unknown, and ask for setup once instead of storing a fingerprint.
- OR write the fingerprint at `folder use` time only, and refuse the first save when none exists and the config names a chosen folder.
- OR accept it. The chosen-folder feature (row 23) and the guard (row 29) are both part of the unreleased 0.3.0 (row 25; the last tag is `v0.2.0`), so only a development build can be in this state.

For (b):

- Say in the README that cloned virtual machines and containers need `folder use` run on each clone.
- OR add a second signal that differs between clones (for example the tool folder's own creation identity), at the cost of more false positives.
- OR accept it.

No code change made by this ticket. It is an observation on the record.
