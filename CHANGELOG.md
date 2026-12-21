# Changelog

Each change lands as one self-contained commit that adds exactly one file to
[`changelog/`](changelog/), numbered in order (`0001-...md`, `0002-...md`).

One file per change, rather than one shared list, means any commit can be
cherry-picked or reverted on its own without changelog conflicts. To roll a
change back, revert its commit; its changelog file goes with it.

Every entry says what changed, how to check it, and anything to watch when
reverting it.
