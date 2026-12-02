# The marketplace name `razamit` is already used by the cartoon-shorts marketplace, so the README's install command meets a marketplace of the same name

Status: CLOSED (2026-11-29) · Priority: HIGH · Type: publishing blocker, unverified collision · Cost: none

> Closed 2026-11-29 by decision row 21: the owner chose Option B, and this
> repository's marketplace is now named `config-history`. See the progress
> entry of 2026-11-29 (marketplace renamed).

> Update 2026-11-29, later the same day: the collision was tried in a scratch
> `CLAUDE_CONFIG_DIR` (Claude Code 2.1.332, both marketplaces added as
> folders, deleted afterwards, the owner's real config untouched). The second
> `marketplace add` is not refused. It replaces the first: `Marketplace
> 'razamit' was already added from dir:.../cartoon-marketplace and now points
> at dir:/Users/amitraz/Projects/Utilities/claude-cfg. Plugins already
> installed from it now update from the new source.` After that
> `claude plugin list` shows `cartoon-shorts@razamit ... Status: ✘ failed to
> load, Error: Plugin cartoon-shorts not found in marketplace razamit`, and a
> fresh `claude plugin install cartoon-shorts@razamit` fails with `Plugin
> "cartoon-shorts" not found in marketplace "razamit"`. `config-history`
> installs and loads. So the "unverified" in the Type line is settled: a user
> can have one of the two plugins at a time. The first bullet under Scope to
> decide is done. Of the owner's four published plugins only these two share
> a name: `cast2skill` and `audio-transcriber` each use a marketplace named
> after the plugin.

> Found 2026-11-29 while checking whether the plugin is installed on the
> owner's machine (it is not). Touches decision row 16, which kept the
> marketplace name `razamit` without this collision in view. Differs from
> `install-command-names-a-repo-that-does-not-exist-yet.md`, which is about
> the manifest being absent on `main`; this one is about what happens after
> that is solved. Blocks publishing with confidence (decision row 12).

## Symptom

Two repositories by the same owner each publish a marketplace named
`razamit`: this one (`razamit/config-history`, plugin `config-history`) and
`razamit/PromotionVideoEngine` (plugin `cartoon-shorts`). The owner's machine
already has the second one registered under that name, with
`cartoon-shorts@razamit` installed and enabled. The README tells users to run
`claude plugin marketplace add razamit/config-history` and then
`claude plugin install config-history@razamit`. On a machine that already has
the other marketplace, the name is taken.

What Claude Code 2.1.332 does in that case was not tried: refuse the add,
replace the registered marketplace (which would orphan `cartoon-shorts`), or
something else. It was not tried because the only way to try it changes the
owner's real plugin config.

## Evidence

```
$ cat .claude-plugin/marketplace.json   # this repo, feat/hardening-and-coverage
{ "name": "razamit", ... "plugins": [ { "name": "config-history", "source": "./", ...

$ python3 -c "...known_marketplaces.json..."
razamit {'source': 'github', 'repo': 'razamit/PromotionVideoEngine'} /Users/amitraz/.claude/plugins/marketplaces/razamit

$ python3 -c "...~/.claude/plugins/marketplaces/razamit/.claude-plugin/marketplace.json..."
razamit ['cartoon-shorts']

$ claude plugin list
  ❯ cartoon-shorts@razamit
    Version: 1.4.1
    Scope: user
    Status: ✔ enabled
(no config-history entry)

$ claude --version
2.1.332 (Claude Code)

$ grep -rn -i "PromotionVideoEngine" docs README.md
(no output: the other marketplace is not mentioned anywhere in this repo)
```

## Why it matters

The first people likely to install `config-history` are the ones who already
have another plugin by the same author. For them the two documented install
lines either fail or put their existing plugin at risk, and the owner is the
first such user. It is not a problem for someone who has neither plugin.
The plugin itself is not affected: its hooks and its tool ran correctly in a
scratch sandbox on 2026-11-29 (see the progress entry of that date).

## Scope to decide

- Try the add in a scratch `CLAUDE_CONFIG_DIR` that has the cartoon-shorts
  marketplace registered, to learn what Claude Code really does, before
  choosing any of the below.
- Option A: one shared marketplace repository named `razamit` that lists both
  plugins (and later ones), each pointing at its own repository. One name,
  one `marketplace add`, no collision.
- OR Option B: rename this repository's marketplace (for example
  `config-history`), so the install line becomes
  `config-history@config-history`. This supersedes part of decision row 16.
- OR Option C: list `config-history` in the existing
  `razamit/PromotionVideoEngine` marketplace and drop the manifest here.

No code change made by this ticket. It is an observation on the record.
