# `HISTORY-FOLDER.md` and `SECURITY.md` are not in the source package, and the README's relative links to them do not resolve on the PyPI page

Status: OPEN · Priority: LOW · Type: packaging gap, reasoned from the build config and not built · Cost: none

> Noticed on 2026-11-30 during the second fix round and its checks (reviewers:
> Fable 5.2, read-only; implementers: Opus 5.5), not fixed in 0.3.0. Lines are
> as of commit `8d676c0`. Related:
> `readme-is-580-lines-over-the-500-line-file-limit.md`, which lists "how links
> work on PyPI" as one of its open decisions and whose split of the README into
> linked documents makes this gap larger; this ticket is about the links and the
> package, not about the README's length.

## Symptom

`pyproject.toml` sets `readme = "README.md"`, so the README is also the project page
on PyPI. The README links to other files in the repository by relative path, and on
the PyPI page such a link goes nowhere. `HISTORY-FOLDER.md` (new in `c2e53a5`) and
`SECURITY.md` are the two the setup and safety text depends on; the same is true of
`PORTABILITY.md`, `CONTRIBUTING.md` and `CODE_OF_CONDUCT.md`, which the README
already linked before. There is no `MANIFEST.in`, so none of these files is in the
source package built for PyPI either, and a reader of the package cannot follow the
links offline.

## Evidence

Reasoned from the configuration, not built (no build was run for this ticket).

```
$ ls MANIFEST.in
ls: MANIFEST.in: No such file or directory
```

The build, `pyproject.toml:1-3` and `:57-59`: `setuptools` with
`[tool.setuptools.packages.find] where = ["."], include = ["claude_cfg*"]`, and no
`package-data`, `include` or `sdist` setting. Setuptools' default source package
holds the packages, `pyproject.toml` and the README (plus license files by its default
patterns), not other Markdown files in the repository root. The wheel holds only
`claude_cfg*`.

The relative links in `README.md` (`grep -no "](\(HISTORY-FOLDER\|SECURITY\|PORTABILITY\|CONTRIBUTING\|CODE_OF_CONDUCT\)[^)]*)" README.md`):

```
40:](PORTABILITY.md)
100:](HISTORY-FOLDER.md)
106:](HISTORY-FOLDER.md#set-up-a-new-computer)
131:](SECURITY.md)
143:](SECURITY.md)
181:](SECURITY.md#restore-safety)
399:](PORTABILITY.md)
540:](CONTRIBUTING.md)
548:](CONTRIBUTING.md)
548:](CODE_OF_CONDUCT.md)
```

The project URLs in `pyproject.toml:51-55` are absolute
(`https://github.com/razamit/config-history`), so those work; only the links inside the
README text do not. `wc -l` at 8d676c0: `HISTORY-FOLDER.md` 103 lines, `SECURITY.md` 101.

## Why it matters

Low. The README works on GitHub, and the plugin is installed from the repository, not
from PyPI. On the PyPI page, a reader who follows "See HISTORY-FOLDER.md" or "See
SECURITY.md" for what is encrypted, what a restore never touches or how the key file
works gets a missing page, and the safety text is the part a cautious reader would
look for. Nothing breaks and nothing is lost.

## Scope to decide

- Make the README's links to repository files absolute (`https://github.com/razamit/config-history/blob/main/SECURITY.md`), which fixes the PyPI page and keeps the files out of the package.
- OR include the files in the source package (a `MANIFEST.in` with `include HISTORY-FOLDER.md SECURITY.md ...`), which helps a reader of the package but does not fix the PyPI page, because the page still resolves links against its own address.
- OR leave, while the plugin, not PyPI, is the way people install this.
- Note that the in-page links (`](#...)`) are fine either way, and that `tests/test_plugin_setup_skill.py` reads the README, so a link rewrite should be checked against it.

No code change made by this ticket. It is an observation on the record.
