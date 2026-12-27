# Sliding 15-Puzzle Blitz: Fastest Solver

![make.fun bounty](https://make.fun/badge/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012.svg)
![rank](https://make.fun/badge/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012/galendra-alaric/sliding-15-blitz/rank.svg)
![reward](https://make.fun/badge/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012/galendra-alaric/sliding-15-blitz/reward.svg)

Entry for the [make.fun](https://make.fun/bounty/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012)
bounty "Sliding 15-Puzzle Blitz: Fastest Solver": given a file of 4x4
sliding 15-puzzle boards (10-14 boards back to back, four lines each, no
count or separator), output the minimum number of single-tile slides for
each board, one per line, as fast as possible. Every answer is proven
optimal by the search itself; nothing is guessed.

## Approach

A* search guided by the maximum of three **additive (disjoint) pattern
database** heuristics:

- a 5-5-5 tile partition `{{1..5}, {6..10}, {11..15}}`,
- the same partition under the board-transpose symmetry (the blank's home
  cell lies on the main diagonal, so transposing maps the puzzle to
  itself and the same stored tables give a second admissible bound),
- a 4-4-4-3 partition of 2x2 blocks.

For each group, a pattern database holds — for every placement of the
group's tiles plus the blank — the minimum number of moves of that
group's tiles needed to bring them home with the blank ending on its
home cell. Summed over the disjoint groups of a partition this is an
admissible and consistent lower bound, because every slide moves exactly
one tile and is charged to exactly one group. The maximum of admissible
consistent heuristics is admissible and consistent, so when A* removes
the goal board from the priority queue, its distance is proven minimal.

Manhattan distance with linear conflicts is far too weak for these
boards (optimal solutions run to 60 moves); the pattern databases close
most of the gap, cutting A* expansions to roughly 200k per 12-board file.

### Table storage

A group value is never below the Manhattan distance of the group's
tiles, so `tables.txt` stores only the small residual
(value − group Manhattan), nibble-packed, LZMA-compressed and
base85-encoded (about 884 KB of text for 26.8 MB of tables). At run time
a component's heuristic is *total Manhattan + sum of group residuals*,
and both parts are maintained incrementally: a slide changes the
Manhattan total by ±1 and touches exactly one group per component, so
each child costs three table lookups. `build_tables.py` rebuilds
`tables.txt` from scratch with a 0-1 BFS per group (offline only; the
grader never runs it).

### I/O

Per the bounty rules the program reads the only file in `/input` and
writes `/output/<same-id>.out`. With no `/input` it falls back to
stdin/stdout, so the public sample can be checked locally:

```sh
printf '2 3 7 4\n1 5 0 8\n9 6 10 12\n13 14 11 15\n' | python3 main.py
# 9
```

## Benchmarks

Local machine (Xeon Platinum 8321HC @ 1.40 GHz, Python 3.12, wall time
including interpreter start and table decompression, best of 3 runs).
All outputs match the public reference answers exactly.

| file | boards | time |
| --- | ---: | ---: |
| ex1-brief | 1 | 0.33 s |
| ex2-near | 12 | 0.31 s |
| p1-practice | 12 | 0.63 s |
| p2-practice | 12 | 0.64 s |
| p3-practice | 12 | 0.68 s |
| p4-practice | 12 | 0.70 s |
| p5-longest | 12 | 0.66 s |

Random-walk scrambles from the solved board, 12 boards per file:
20-step scrambles 0.33 s, 30-step 0.33 s, 40-step 0.40 s.

## Tests

```sh
python3 tests/test_solver.py
```

Covers the solved board, one-move and brief-sample boards, public
example boards, scrambles verified against an independent BFS, and the
unsolvable-parity case.

## License

MIT — see [LICENSE](LICENSE).
