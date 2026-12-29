"""Pet mode: a small pixel animal that follows the mouse pointer.

Pure sprites and motion, no Qt, so all of it can be checked anywhere. overlay_qt.Pet draws the result.
Sprites face right and are written without an outline; `cells` adds one, so a pet reads on light and
dark windows alike.
"""
from __future__ import annotations

import math

# id, label shown in Settings
KINDS = [("cat", "Cat"), ("dog", "Dog"), ("bunny", "Bunny"), ("penguin", "Penguin")]
IDS = [k for k, _ in KINDS]
DEFAULT = "cat"

W, H = 18, 14                    # sprite cells, including the outline
OUTLINE = "#1b1b1f"

# a: fur · b: second colour · w: light · n: nose, beak, feet · e: eye (second colour while it's shut)
PALETTES = {
    "cat": {"a": "#f0a04b", "b": "#d17f2c", "w": "#fff4e2", "n": "#e8707a", "e": OUTLINE},
    "dog": {"a": "#c98f5a", "b": "#7d5233", "w": "#fbeedd", "n": "#2a2326", "e": OUTLINE},
    "bunny": {"a": "#e9e6ea", "b": "#f3b6c1", "w": "#ffffff", "n": "#e8707a", "e": OUTLINE},
    "penguin": {"a": "#46536b", "b": "#35405a", "w": "#ffffff", "n": "#f5a623", "e": OUTLINE},
}

# Each body sits on two rows of legs; asleep, the body lies on the ground without them.
_BODY = {
    "cat": [
        "...........a..a.",
        "a..........aaaa.",
        "aa........aaaaaa",
        ".a........aaeaea",
        ".aabaabaaaaaanaa",
        "..abaabaaaaawww.",
        "..aaaaaaaaaaaa..",
        "..aaaaaaaaaaa...",
    ],
    "dog": [
        "................",
        "..........aaaa..",
        "a........bbaaaa.",
        "aa.......bbaeae.",
        ".aaaaaaaabbaaawn",
        "..aaaabbabaawwww",
        "..aaabbbaaaaa...",
        "..aaaaaaaaaaa...",
    ],
    "bunny": [
        ".........aa.aa..",
        ".........ab.ab..",
        ".........ab.ab..",
        ".........aaaaa..",
        "...aaaaa.aaeaea.",
        "..aaaaaaaaaaana.",
        "wwaaaaaaaaaaaa..",
        "wwaaaaaaaaaaa...",
    ],
    "penguin": [
        "......aaaa......",
        ".....aaaaaa.....",
        ".....aawewe.....",
        ".....aawwwnnn...",
        "....aaawwwa.....",
        "....abaawwww....",
        "....abbawwww....",
        "....aabawwww....",
    ],
}
_LEGS = {
    "cat": {"stand": ["..aa.aa..aa.aa..", "..ww.ww..ww.ww.."],
            "walk0": [".aa...aa.aa..aa.", ".ww...ww.ww..ww."],
            "walk1": ["...aaaa...aaaa..", "...wwww...wwww.."]},
    "bunny": {"stand": ["..aaaa....aa....", "..wwww....www..."],
              "walk0": [".aaa.......aaa..", "ww...........ww."],
              "walk1": ["...aaaa..aa.....", "....wwwwwww....."]},
    "penguin": {"stand": ["....aaawwww.....", ".....nnn.nnn...."],
                "walk0": ["....aaawwww.....", "....nnn...nnn..."],
                "walk1": ["....aaawwww.....", "......nnnn......"]},
}
_LEGS["dog"] = _LEGS["cat"]
POSES = ("stand", "walk0", "walk1", "sleep")


def kind_id(value) -> str:
    return value if value in IDS else DEFAULT


def cells(kind: str, pose: str = "stand", blink: bool = False, left: bool = False) -> dict[tuple[int, int], str]:
    """{(x, y): colour} for one frame, W x H cells, outline included."""
    kind = kind_id(kind)
    pal = PALETTES[kind]
    rows = _BODY[kind]
    rows = ["." * (W - 2)] * 2 + rows if pose == "sleep" else rows + _LEGS[kind][pose]
    shut = blink or pose == "sleep"
    top = H - 1 - len(rows)
    body = {}
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch != ".":
                if ch == "e" and shut:
                    ch = "b"
                body[(x + 1, y + top)] = pal[ch]
    out = {(x + dx, y + dy): OUTLINE for x, y in body for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))}
    out.update(body)
    return {(W - 1 - x, y): c for (x, y), c in out.items()} if left else out


class Walker:
    """Where the pet is and what it's doing. It walks to a spot beside the pointer, never under it, sits
    down there, and falls asleep when the pointer hasn't moved for a while."""

    BESIDE, BELOW = 46, 22       # its spot, from the pointer to the pet's centre (px)
    START, STOP = 40, 6          # it sets off when its spot is this far away, and arrives this close
    MIN_V, MAX_V = 90, 1100      # px/s: strolls after a nudge, runs across the screen
    STRIDE = 14                  # px per step
    SLEEP_S = 20.0
    REST_S = 0.6                 # reduce motion: move only once the pointer has rested this long

    def __init__(self, x: float, y: float, calm: bool = False):
        self.x, self.y, self.calm = float(x), float(y), calm
        self.left = False
        self.walking = False
        self.still = 0.0         # seconds since the pointer last moved
        self.gone = 0.0          # distance walked, for the legs
        self._pointer = None

    @property
    def asleep(self) -> bool:
        return not self.walking and self.still >= self.SLEEP_S

    @property
    def pose(self) -> str:
        if self.walking:
            return f"walk{int(self.gone / self.STRIDE) % 2}"
        return "sleep" if self.asleep else "stand"

    def spot(self, px, py, bounds, half) -> tuple[float, float]:
        """Beside the pointer, on the side the pet is already on, inside bounds (left, top, right, bottom)."""
        (l, t, r, b), (hw, hh) = bounds, half
        side = -1 if self.x < px else 1
        if not l + hw <= px + side * self.BESIDE <= r - hw:
            side = -side                                     # no room at the screen's edge: the other side
        return (min(max(px + side * self.BESIDE, l + hw), r - hw),
                min(max(py + self.BELOW, t + hh), b - hh))

    def step(self, px: float, py: float, dt: float, bounds, half=(27, 21)):
        self.still = self.still + dt if self._pointer == (px, py) else 0.0
        self._pointer = (px, py)
        tx, ty = self.spot(px, py, bounds, half)
        dx, dy = tx - self.x, ty - self.y
        dist = math.hypot(dx, dy)
        if self.calm:                                        # no walking: turn up beside a resting pointer
            self.walking = False
            if dist > self.START and self.still >= self.REST_S:
                self.x, self.y, self.left = tx, ty, tx > px
            return
        if not self.walking and dist > self.START:
            self.walking = True
        if self.walking:
            move = min(dist, min(self.MAX_V, max(self.MIN_V, dist * 4)) * dt)
            if dist:
                self.x += dx / dist * move
                self.y += dy / dist * move
            self.gone += move
            if abs(dx) > 4:
                self.left = dx < 0
            if dist - move <= self.STOP:
                self.walking, self.left = False, self.x > px  # there: sit down and face the pointer
