# Design

No architectural decisions. All changes are text replacements in documentation and
a small regex addition to `dependency_check.py`. The dnf parser mirrors the existing
apt-get regex at line 97, matching `dnf install` with the same whitespace tolerance.
