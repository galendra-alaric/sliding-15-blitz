"""Tests for the exact 15-puzzle solver in main.py.

Run from the repository root:  python3 -m pytest tests/  (or plain
python3 tests/test_solver.py).  Small cases are verified against a BFS
from the solved board, so the expected values are independent of the
solver's own heuristic.
"""

import os
import random
import sys
from collections import deque

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import main

SOLVED = list(range(1, 16)) + [0]
NEIGHBOURS = main.NEIGHBOURS


def bfs_distances(max_depth):
    dist = {bytes(SOLVED): 0}
    queue = deque([(SOLVED, 15, 0)])
    while queue:
        board, blank, d = queue.popleft()
        if d == max_depth:
            continue
        for nb in NEIGHBOURS[blank]:
            child = list(board)
            child[blank], child[nb] = child[nb], child[blank]
            key = bytes(child)
            if key not in dist:
                dist[key] = d + 1
                queue.append((child, nb, d + 1))
    return dist


def test_solved_is_zero():
    assert main.solve(SOLVED) == 0


def test_one_move():
    board = list(SOLVED)
    board[14], board[15] = board[15], board[14]
    assert main.solve(board) == 1


def test_brief_sample():
    board = [2, 3, 7, 4, 1, 5, 0, 8, 9, 6, 10, 12, 13, 14, 11, 15]
    assert main.solve(board) == 9


def test_near_boards_from_examples():
    # First boards of the public ex2-near example file, with answers.
    cases = [
        (SOLVED, 0),
        ([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 0, 13, 14, 15, 12], 1),
        ([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 0, 13, 14, 11, 15], 3),
        ([1, 2, 3, 4, 6, 0, 7, 8, 5, 10, 11, 12, 9, 13, 14, 15], 6),
    ]
    for board, expected in cases:
        assert main.solve(board) == expected


def test_against_bfs_on_scrambles():
    dist = bfs_distances(12)
    rng = random.Random(1234)
    for _ in range(40):
        board = list(SOLVED)
        blank, prev = 15, -1
        for _ in range(rng.randint(1, 12)):
            nb = rng.choice([x for x in NEIGHBOURS[blank] if x != prev])
            board[blank], board[nb] = board[nb], board[blank]
            prev, blank = blank, nb
        assert main.solve(board) == dist[bytes(board)]


def test_unsolvable_is_minus_one():
    board = list(SOLVED)
    board[13], board[14] = board[14], board[13]  # swap 14 and 15
    assert main.solve(board) == -1


if __name__ == "__main__":
    test_solved_is_zero()
    test_one_move()
    test_brief_sample()
    test_near_boards_from_examples()
    test_against_bfs_on_scrambles()
    test_unsolvable_is_minus_one()
    print("all tests passed")
