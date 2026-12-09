"""Run: python3 test_match.py"""
from kongying_export import match

# HoYoLAB points: two chests close together, one waypoint between them.
hoyo = {
    101: ("teyvat", 100.0, 100.0, 17),
    102: ("teyvat", 104.0, 100.0, 17),
    103: ("teyvat", 102.0, 100.0, 3),
    104: ("teyvat", 500.0, 500.0, 17),
    105: ("teyvat", 504.0, 500.0, 3),
    106: ("teyvat", 900.0, 900.0, 17),
}
# Kong Ying markers, all 3 units off in x (the per-area shift); item 1 = chest, 2 = waypoint.
off = 3.0
placed = {
    1: ("teyvat", 100.0 + off, 100.0, [1], "A"),
    2: ("teyvat", 104.0 + off, 100.0, [1], "A"),
    3: ("teyvat", 102.0 + off, 100.0, [2], "A"),
    4: ("teyvat", 500.0 + off, 500.0, [1], "A"),
    5: ("teyvat", 504.0 + off, 500.0, [2], "A"),
    6: ("teyvat", 300.0, 300.0, [1], "A"),  # nothing near it on HoYoLAB
}
got = match(placed, hoyo)
assert got == {1: 101, 2: 102, 3: 103, 4: 104, 5: 105}, got
print("ok")
