# Design

No architectural decisions. All items are localized:
- Error message text replacements in `agent_backends.py`
- SHA pins are obtained from GitHub API or the Actions marketplace and substituted in-place
- The dashboard-delete guard is a `.pop(key, None)` or try/except on the registry call
- The pyflakes fixes are annotation and variable-binding cleanup
- Dead Radar exports: delete the `export` keyword; TypeScript will error if anything imports them (it won't — they're dead)
- Archive scrub: `sed -i` replacement across the archive directory
