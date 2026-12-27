#!/usr/bin/env python3
"""Exact fastest solver for the 4x4 sliding 15-puzzle (make.fun bounty).

Method: A* search guided by the maximum of three additive (disjoint)
pattern-database heuristics.  Two tile partitions are stored precomputed
in tables.txt: a 5-5-5 partition, used both as-is and under the
board-transpose symmetry, and a 4-4-4-3 partition of 2x2 blocks.

Each partition splits the 15 tiles into disjoint groups.
For every group a pattern database holds, for every placement of the
group's tiles plus the blank, the minimum number of moves of that group's
tiles needed to bring them home with the blank ending on its home cell.
Summed over the disjoint groups this is an admissible (and consistent)
lower bound, because every slide moves exactly one tile and is therefore
charged to exactly one group.  The maximum of admissible consistent
heuristics is admissible and consistent, so the first time A* removes the
goal board from the priority queue its distance is proven minimal.

Storage trick: a group value is never below the Manhattan distance of the
group's tiles, so tables.txt stores only the small residual
(value - group Manhattan), nibble-packed, LZMA-compressed and base85
encoded.  At run time the heuristic of a component is
(total Manhattan distance) + (sum of group residuals), and both parts are
maintained incrementally: a slide changes the Manhattan total by +-1 and
touches exactly one group per component.

Input/output (per the bounty rules): a test file holds 10-14 boards back
to back, four lines of four integers each, with no count or separator;
the answer file holds one minimum-move count per board, in order.  The
grader places the input as the only file in /input and expects the answer
in /output under the same id; when /input is absent the program falls
back to stdin/stdout so the public sample can be checked locally.
"""

import base64
import heapq
import lzma
import os
import sys

# --------------------------------------------------------------------------
# Static data: partitions, neighbours, Manhattan distances.
# --------------------------------------------------------------------------

# Two disjoint partitions of the tiles.  The 5-5-5 partition's tables are
# large but give a much stronger bound; the 2x2-block partition is small
# and complements it.  Together they fit the repository size limit.
PARTITIONS = (
    ((1, 2, 3, 4, 5), (6, 7, 8, 9, 10), (11, 12, 13, 14, 15)),        # 5-5-5
    ((1, 2, 5, 6), (3, 4, 7, 8), (9, 10, 13, 14), (11, 12, 15)),      # 2x2 blocks
)
# Component list: 5-5-5, 5-5-5 transposed, 2x2 blocks.  Transposing the
# board maps the puzzle to itself (the blank's home cell is on the main
# diagonal), so the same stored tables yield a second admissible bound.
COMPONENTS = ((0, False), (0, True), (1, False))

NEIGHBOURS = []
for _cell in range(16):
    _r, _c = divmod(_cell, 4)
    NEIGHBOURS.append(tuple(
        (_r + dr) * 4 + (_c + dc)
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))
        if 0 <= _r + dr < 4 and 0 <= _c + dc < 4))
NEIGHBOURS = tuple(NEIGHBOURS)

# MD[tile][cell] = Manhattan distance from cell to the tile's home cell.
MD = [[0] * 16 for _ in range(16)]
for _t in range(1, 16):
    for _p in range(16):
        MD[_t][_p] = abs((_t - 1) // 4 - _p // 4) + abs((_t - 1) % 4 - _p % 4)

IDENTITY = tuple(range(16))
TRANSPOSE = tuple((i % 4) * 4 + i // 4 for i in range(16))


def _psi(tile):
    """Tile whose home cell is the transpose of this tile's home cell."""
    r, c = divmod(tile - 1, 4)
    return c * 4 + r + 1


# --------------------------------------------------------------------------
# Table loading.  tables.txt holds, for each partition in order and each
# group in order, the nibble-packed residual table (8388608 bytes for a
# 5-tile group, 524288 for a 4-tile group, 32768 for a 3-tile group),
# LZMA-compressed, base85 text on a single long line.  The loader strips
# all whitespace before decoding, so the exact line layout is irrelevant.
# A group table is indexed by blank + sum(position(tile_j) << (4*(j+1))).
# --------------------------------------------------------------------------

def _load_tables():
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "tables.txt"), "rb") as fh:
        raw = lzma.decompress(base64.b85decode(b"".join(fh.read().split())))
    tables = []
    offset = 0
    for partition in PARTITIONS:
        group_tables = []
        for group in partition:
            size = (16 ** (len(group) + 1)) // 2
            group_tables.append(raw[offset:offset + size])
            offset += size
        tables.append(group_tables)
    return tables


TABLES = _load_tables()

# Per component: for each tile, which state-group slot it belongs to and at
# which nibble shift its (possibly transposed) position is stored; the
# digit transform applied to positions; and the residual table per slot.
COMP_GI = []
COMP_SHIFT = []
COMP_DIG = []
SLOT_TABLE = []
for _part_idx, _transposed in COMPONENTS:
    _partition = PARTITIONS[_part_idx]
    _base = len(SLOT_TABLE)
    _gi = [0] * 16
    _shift = [0] * 16
    for _gj, _group in enumerate(_partition):
        SLOT_TABLE.append(TABLES[_part_idx][_gj])
        for _j, _tile in enumerate(_group):
            _x = _psi(_tile) if _transposed else _tile
            _gi[_x] = _base + _gj
            _shift[_x] = 4 * (_j + 1)
    COMP_GI.append(_gi)
    COMP_SHIFT.append(_shift)
    COMP_DIG.append(TRANSPOSE if _transposed else IDENTITY)
NCOMP = len(COMPONENTS)
NGROUPS = len(SLOT_TABLE)
RANGES = []
_s = 0
for _part_idx, _transposed in COMPONENTS:
    RANGES.append((_s, _s + len(PARTITIONS[_part_idx])))
    _s += len(PARTITIONS[_part_idx])


def _residual(table, index):
    byte = table[index >> 1]
    return (byte >> ((index & 1) << 2)) & 15


def solve(board):
    """Minimum number of slides to solve one board (list of 16 ints)."""
    # Parity check: every test board is solvable, but never search forever
    # on an unsolvable one.
    inversions = 0
    tiles = [t for t in board if t]
    for i in range(15):
        ti = tiles[i]
        for j in range(i + 1, 15):
            if tiles[j] < ti:
                inversions += 1
    if (inversions + board.index(0) // 4) % 2 == 0:
        return -1

    packed = 0
    manh = 0
    pos = [0] * 16
    for i, t in enumerate(board):
        packed |= t << (4 * i)
        pos[t] = i
        if t:
            manh += MD[t][i]
    blank = pos[0]

    # State tuple: [group index parts (NGROUPS)] + [group residuals
    # (NGROUPS)] + [component residual sums (NCOMP)].
    state = [0] * (2 * NGROUPS + NCOMP)
    for pi in range(NCOMP):
        gi = COMP_GI[pi]
        shift = COMP_SHIFT[pi]
        dig = COMP_DIG[pi]
        for t in range(1, 16):
            state[gi[t]] += dig[pos[t]] << shift[t]
    rsums = []
    for pi, (s, e) in enumerate(RANGES):
        dig = COMP_DIG[pi]
        total = 0
        for gj in range(s, e):
            r = _residual(SLOT_TABLE[gj], state[gj] + dig[blank])
            state[NGROUPS + gj] = r
            total += r
        state[2 * NGROUPS + pi] = total
        rsums.append(total)

    heap = [(manh + max(rsums), 0, packed, blank, manh, tuple(state))]
    best = {packed: 0}
    heappop = heapq.heappop
    heappush = heapq.heappush
    best_get = best.get
    # Local bindings for the hot loop; the three components are unrolled.
    tab = SLOT_TABLE
    gi0, gi1, gi2 = COMP_GI
    sh0, sh1, sh2 = COMP_SHIFT
    transp = TRANSPOSE
    neighbours = NEIGHBOURS
    md = MD
    ngroups = NGROUPS
    rbase = 2 * NGROUPS

    while heap:
        _f, neg_g, packed, blank, manh, state = heappop(heap)
        g = -neg_g
        if best_get(packed, 999) < g:
            continue
        if manh == 0:
            return g
        ng = g + 1
        bshift = 4 * blank
        tblank = transp[blank]
        for nb in neighbours[blank]:
            tile = (packed >> (4 * nb)) & 15
            child = packed ^ (tile << bshift) ^ (tile << (4 * nb))
            if best_get(child, 999) <= ng:
                continue
            nmanh = manh + md[tile][blank] - md[tile][nb]
            # Digit deltas: identity components use delta/nb directly,
            # transposed components use tdelta/tnb.
            delta = blank - nb
            tnb = transp[nb]
            tdelta = tblank - tnb
            st = list(state)
            # Component 0: 5-5-5.  A slide touches one group per component;
            # update its index part, residual, and the component sum.
            gj = gi0[tile]
            ntp = state[gj] + (delta << sh0[tile])
            st[gj] = ntp
            idx = ntp + nb
            r = (tab[gj][idx >> 1] >> ((idx & 1) << 2)) & 15
            st[ngroups + gj] = r
            r0 = state[rbase] - state[ngroups + gj] + r
            st[rbase] = r0
            # Component 1: 5-5-5 transposed.
            gj = gi1[tile]
            ntp = state[gj] + (tdelta << sh1[tile])
            st[gj] = ntp
            idx = ntp + tnb
            r = (tab[gj][idx >> 1] >> ((idx & 1) << 2)) & 15
            st[ngroups + gj] = r
            r1 = state[rbase + 1] - state[ngroups + gj] + r
            st[rbase + 1] = r1
            # Component 2: 2x2 blocks.
            gj = gi2[tile]
            ntp = state[gj] + (delta << sh2[tile])
            st[gj] = ntp
            idx = ntp + nb
            r = (tab[gj][idx >> 1] >> ((idx & 1) << 2)) & 15
            st[ngroups + gj] = r
            r2 = state[rbase + 2] - state[ngroups + gj] + r
            st[rbase + 2] = r2
            best[child] = ng
            heappush(heap, (ng + nmanh + max(r0, r1, r2),
                            -ng, child, nb, nmanh, tuple(st)))
    return -1  # unreachable for solvable boards


def main():
    if os.path.isdir("/input") and os.listdir("/input"):
        name = sorted(os.listdir("/input"))[0]
        with open(os.path.join("/input", name), "rb") as fh:
            data = fh.read()
        out_path = os.path.join("/output", os.path.splitext(name)[0] + ".out")
    else:
        data = sys.stdin.buffer.read()
        out_path = None
    numbers = list(map(int, data.split()))
    answers = []
    cache = {}
    for i in range(0, len(numbers) - 15, 16):
        board = numbers[i:i + 16]
        key = bytes(board)
        if key not in cache:
            cache[key] = solve(board)
        answers.append(str(cache[key]))
    text = "\n".join(answers) + ("\n" if answers else "")
    if out_path is not None:
        os.makedirs("/output", exist_ok=True)
        with open(out_path, "w") as fh:
            fh.write(text)
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
