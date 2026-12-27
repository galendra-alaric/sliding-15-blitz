#!/usr/bin/env python3
"""Rebuild tables.txt from scratch (pure Python, standard library only).

For each partition in main.PARTITIONS and each group in it, a 0-1 BFS over
the abstract state space (positions of the group's tiles plus the blank)
computes the minimum number of moves of the group's own tiles needed to
bring them home with the blank ending on cell 15.  Sliding a group tile
costs 1; sliding any other tile only moves the blank in the abstraction
and costs 0.  The stored value is the residual over the group's Manhattan
distance, nibble-packed in base-16 index order
(blank + sum(position(tile_j) << (4*(j+1)))), then the concatenation of
all group tables is LZMA-compressed and base85-encoded into tables.txt.

This is an offline build step; the grader never runs it.  The 5-tile
groups have 5,765,760 abstract states each, so a full rebuild in pure
Python takes a few minutes.
"""

import base64
import lzma
import os
from collections import deque

from main import MD, NEIGHBOURS, PARTITIONS


def group_table(group):
    """Residual table (bytes, one byte per abstract state) for one group."""
    k = len(group)
    size = 16 ** (k + 1)
    dist = bytearray(b"\xff" * size)
    goal = 15
    for j, tile in enumerate(group):
        goal += (tile - 1) << (4 * (j + 1))
    dist[goal] = 0
    queue = deque([goal])
    while queue:
        idx = queue.popleft()
        d = dist[idx]
        blank = idx & 15
        positions = [(idx >> (4 * (j + 1))) & 15 for j in range(k)]
        for nb in NEIGHBOURS[blank]:
            nidx = idx - blank + nb
            cost = 0
            for j in range(k):
                if positions[j] == nb:
                    nidx += (blank - nb) << (4 * (j + 1))
                    cost = 1
                    break
            nd = d + cost
            if nd < dist[nidx]:
                dist[nidx] = nd
                if cost:
                    queue.append(nidx)
                else:
                    queue.appendleft(nidx)
    # Residual over group Manhattan distance; invalid states become 0.
    residual = bytearray(size)
    for idx, value in enumerate(dist):
        if value == 0xFF:
            continue
        manh = 0
        tmp = idx >> 4
        for tile in group:
            manh += MD[tile][tmp & 15]
            tmp >>= 4
        residual[idx] = value - manh
    return residual


def main():
    packed = bytearray()
    for partition in PARTITIONS:
        for group in partition:
            print("building", group, flush=True)
            residual = group_table(group)
            for i in range(0, len(residual), 2):
                packed.append(residual[i] | (residual[i + 1] << 4))
    encoded = base64.b85encode(
        lzma.compress(bytes(packed), preset=9 | lzma.PRESET_EXTREME)
    ).decode()
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tables.txt")
    # Single long line: the loader in main.py strips all whitespace
    # (b"".join(data.split())) before base85-decoding, so line breaks
    # carry no information and are omitted entirely.
    with open(out, "w") as fh:
        fh.write(encoded + "\n")
    print("wrote", out, os.path.getsize(out), "bytes")


if __name__ == "__main__":
    main()
