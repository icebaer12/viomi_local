"""Map from trails, background image (app screenshot) and calibration.

No Home Assistant dependency (testable). Drawing with Pillow (part of HA Core).

Coordinates
- Robot: metres, x to the right, y up, origin near the dock (get_curpos).
- Background: pixels of the uploaded original image (x to the right, y down).
- Output: pixels of the rendered image (= cropped background or trail map).

get_curpos (measured on the device, FW 3.5.3_0017)
- Points only while really cleaning (after the self-check), while paused afterwards and when
  returning; empty during remote control and when idle.
- One point per ~10 cm of travel or ~30 degrees of turning; the buffer is cleared about every 10 s
  and repeated in full with every poll until then -> poll every 2 s, drop duplicate points.
"""

from __future__ import annotations

import base64
import io
import math
import struct
import threading
import zlib
from collections import deque
from dataclasses import dataclass, field

GRID_RES = 0.05  # m per grid cell of the learned floor area
ROBOT_DIAMETER = 0.35  # m
GAP_BREAK_M = 1.0  # larger jump between two points -> break the trail (missed points)
GAP_DASH_M = 3.0  # connect shorter gaps with a dashed line (display only, not learned as floor)
MIN_STEP_M = 0.03  # turning on the spot creates no new trail points
MAX_COORD = 60.0  # m, drop implausible values
MAX_TRAIL_POINTS = 30000
ORIGIN_ARTIFACT_MM = 60  # point at the origin at startup (see Trail.drop_origin_artifact)
SPIN_POINTS = 3  # this many new points ...
SPIN_RADIUS_M = 0.15  # ... close together = turn on the spot
MAX_CAL_POINTS = 8
TRAIL_SCALE = 40.0  # px/m of the trail map without background image
MAX_IMAGE_SIDE = 2400
MAX_UPLOAD_SIDE = 8000


# -- Trail ---------------------------------------------------------------------------------
@dataclass
class Trail:
    """Trail in millimetres; breaks = indices where a new line starts."""

    pts: list[tuple[int, int]] = field(default_factory=list)
    breaks: list[int] = field(default_factory=list)

    def clear(self) -> None:
        self.pts.clear()
        self.breaks.clear()

    def copy(self) -> Trail:
        return Trail(list(self.pts), list(self.breaks))

    def __len__(self) -> int:
        return len(self.pts)

    @property
    def last(self) -> tuple[float, float] | None:
        return (self.pts[-1][0] / 1000, self.pts[-1][1] / 1000) if self.pts else None

    def append(self, x: float, y: float, new_line: bool) -> None:
        if new_line and self.pts:
            self.breaks.append(len(self.pts))
        self.pts.append((round(x * 1000), round(y * 1000)))
        if len(self.pts) > MAX_TRAIL_POINTS:  # very long run: drop the oldest points
            drop = len(self.pts) - MAX_TRAIL_POINTS
            del self.pts[:drop]
            self.breaks = [b - drop for b in self.breaks if b - drop > 0]

    def lines(self) -> list[list[tuple[float, float]]]:
        """Polylines in metres."""
        out: list[list[tuple[float, float]]] = []
        bounds = [0, *self.breaks, len(self.pts)]
        for a, b in zip(bounds, bounds[1:]):
            if b > a:
                out.append([(x / 1000, y / 1000) for x, y in self.pts[a:b]])
        return out

    def drop_origin_artifact(self) -> bool:
        """Remove the last point if it stands alone and lies at the origin.

        Observed on the device: after a start away from the dock the robot first reports about (0, 0)
        once and then jumps to its real position.
        """
        if not self.pts:
            return False
        alone = len(self.pts) == 1 or (self.breaks and self.breaks[-1] == len(self.pts) - 1)
        x, y = self.pts[-1]
        if not alone or abs(x) > ORIGIN_ARTIFACT_MM or abs(y) > ORIGIN_ARTIFACT_MM:
            return False
        self.pts.pop()
        if self.breaks and self.breaks[-1] >= len(self.pts):
            self.breaks.pop()
        return True

    def gaps(self) -> list[tuple[tuple[float, float], tuple[float, float]]]:
        """Short gaps (missed points) that are shown dashed."""
        out = []
        for b in self.breaks:
            a, c = self.pts[b - 1], self.pts[b]
            if math.dist(a, c) <= GAP_DASH_M * 1000:
                out.append(((a[0] / 1000, a[1] / 1000), (c[0] / 1000, c[1] / 1000)))
        return out

    def to_dict(self) -> dict:
        raw = struct.pack(f"<{2 * len(self.pts)}i", *(v for p in self.pts for v in p))
        return {"pts": base64.b64encode(zlib.compress(raw, 6)).decode(), "breaks": list(self.breaks)}

    @classmethod
    def from_dict(cls, data: dict | None) -> Trail:
        t = cls()
        if not data:
            return t
        try:
            raw = zlib.decompress(base64.b64decode(data.get("pts", "")))
            vals = struct.unpack(f"<{len(raw) // 4}i", raw)
            t.pts = list(zip(vals[0::2], vals[1::2]))
            t.breaks = [int(b) for b in data.get("breaks", []) if 0 < int(b) < len(t.pts)]
        except (ValueError, TypeError, zlib.error, struct.error):
            return cls()
        return t


# -- Learned floor area ----------------------------------------------------------------------
class FloorGrid:
    """Area driven over as a greyscale image (255 = floor), north up, 5 cm per pixel."""

    def __init__(self) -> None:
        self.img = None  # PIL.Image "L"
        self.x0 = 0.0  # left edge (m)
        self.y1 = 0.0  # top edge (m)

    @property
    def empty(self) -> bool:
        return self.img is None

    def _ensure(self, xmin: float, ymin: float, xmax: float, ymax: float) -> None:
        from PIL import Image

        margin = 1.0
        if self.img is None:
            self.x0, self.y1 = xmin - margin, ymax + margin
            w = int(math.ceil((xmax - xmin + 2 * margin) / GRID_RES)) + 1
            h = int(math.ceil((ymax - ymin + 2 * margin) / GRID_RES)) + 1
            self.img = Image.new("L", (w, h), 0)
            return
        w, h = self.img.size
        cur_x1, cur_y0 = self.x0 + w * GRID_RES, self.y1 - h * GRID_RES
        if xmin >= self.x0 and xmax <= cur_x1 and ymin >= cur_y0 and ymax <= self.y1:
            return
        nx0 = min(self.x0, xmin - margin)
        ny1 = max(self.y1, ymax + margin)
        nx1 = max(cur_x1, xmax + margin)
        ny0 = min(cur_y0, ymin - margin)
        nw = int(math.ceil((nx1 - nx0) / GRID_RES)) + 1
        nh = int(math.ceil((ny1 - ny0) / GRID_RES)) + 1
        new = Image.new("L", (nw, nh), 0)
        new.paste(self.img, (round((self.x0 - nx0) / GRID_RES), round((ny1 - self.y1) / GRID_RES)))
        self.img, self.x0, self.y1 = new, nx0, ny1

    def cell(self, x: float, y: float) -> tuple[float, float]:
        return (x - self.x0) / GRID_RES, (self.y1 - y) / GRID_RES

    def add(self, segments: list[tuple[tuple[float, float], tuple[float, float]]],
            points: list[tuple[float, float]] = ()) -> None:
        if not segments and not points:
            return
        from PIL import ImageDraw

        coords = [c for s in segments for c in s] + list(points)
        self._ensure(min(c[0] for c in coords), min(c[1] for c in coords),
                     max(c[0] for c in coords), max(c[1] for c in coords))
        draw = ImageDraw.Draw(self.img)
        width = max(1, round(ROBOT_DIAMETER / GRID_RES))
        r = width / 2
        for a, b in segments:
            pa, pb = self.cell(*a), self.cell(*b)
            draw.line([pa, pb], fill=255, width=width)
            draw.ellipse([pb[0] - r, pb[1] - r, pb[0] + r, pb[1] + r], fill=255)
        for p in points:
            c = self.cell(*p)
            draw.ellipse([c[0] - r, c[1] - r, c[0] + r, c[1] + r], fill=255)

    def bbox_m(self) -> tuple[float, float, float, float] | None:
        """(xmin, ymin, xmax, ymax) of the area driven over."""
        if self.img is None:
            return None
        box = self.img.getbbox()
        if not box:
            return None
        l, t, r, b = box
        return self.x0 + l * GRID_RES, self.y1 - b * GRID_RES, self.x0 + r * GRID_RES, self.y1 - t * GRID_RES

    def to_dict(self) -> dict | None:
        if self.img is None:
            return None
        buf = io.BytesIO()
        self.img.convert("1").save(buf, "PNG", optimize=True)
        return {"png": base64.b64encode(buf.getvalue()).decode(), "x0": self.x0, "y1": self.y1, "res": GRID_RES}

    @classmethod
    def from_dict(cls, data: dict | None) -> FloorGrid:
        g = cls()
        if not data or abs(float(data.get("res", 0)) - GRID_RES) > 1e-9:
            return g
        try:
            from PIL import Image

            g.img = Image.open(io.BytesIO(base64.b64decode(data["png"]))).convert("L")
            g.x0, g.y1 = float(data["x0"]), float(data["y1"])
        except Exception:  # noqa: BLE001 - corrupted data: learn again
            return cls()
        return g


# -- Calibration ------------------------------------------------------------------------------
@dataclass(frozen=True)
class Transform:
    """Similarity transform metres -> pixels (scale, rotation, translation, optionally mirrored)."""

    a: float
    b: float
    tx: float
    ty: float
    flip: bool = True  # map apps show y up, images count down

    def to_px(self, x: float, y: float) -> tuple[float, float]:
        yy = -y if self.flip else y
        return self.a * x - self.b * yy + self.tx, self.b * x + self.a * yy + self.ty

    def to_m(self, px: float, py: float) -> tuple[float, float]:
        det = self.a * self.a + self.b * self.b
        dx, dy = px - self.tx, py - self.ty
        x = (self.a * dx + self.b * dy) / det
        yy = (-self.b * dx + self.a * dy) / det
        return x, (-yy if self.flip else yy)

    @property
    def scale(self) -> float:
        return math.hypot(self.a, self.b)

    @property
    def rotation(self) -> float:
        return math.degrees(math.atan2(self.b, self.a))

    def shifted(self, dx: float, dy: float) -> Transform:
        return Transform(self.a, self.b, self.tx + dx, self.ty + dy, self.flip)


@dataclass
class CalPoint:
    x: float  # m
    y: float  # m
    px: float  # pixels in the original image
    py: float


@dataclass
class Fit:
    transform: Transform
    rms_px: float
    residuals_px: list[float]

    @property
    def rms_m(self) -> float:
        return self.rms_px / self.transform.scale


def _solve(points: list[CalPoint], flip: bool) -> Fit | None:
    """Least squares for px = a*x - b*y' + tx, py = b*x + a*y' + ty (y' = +-y)."""
    n = len(points)
    if n < 2:
        return None
    ys = [(-p.y if flip else p.y) for p in points]
    mx = sum(p.x for p in points) / n
    my = sum(ys) / n
    mpx = sum(p.px for p in points) / n
    mpy = sum(p.py for p in points) / n
    sxx = sab = sba = 0.0
    for p, yy in zip(points, ys):
        x, y = p.x - mx, yy - my
        u, v = p.px - mpx, p.py - mpy
        sxx += x * x + y * y
        sab += x * u + y * v
        sba += x * v - y * u
    if sxx < 1e-9:
        return None
    a, b = sab / sxx, sba / sxx
    t = Transform(a, b, mpx - (a * mx - b * my), mpy - (b * mx + a * my), flip)
    res = [math.dist(t.to_px(p.x, p.y), (p.px, p.py)) for p in points]
    return Fit(t, math.sqrt(sum(r * r for r in res) / n), res)


def fit_calibration(points: list[CalPoint]) -> Fit | None:
    """Always mirrored (y up) like in the Xiaomi Home/Mi Home app.

    Switching automatically did not work well: a single wrong point could make the mirrored
    solution look "better" and rotate the whole map.
    """
    if len(points) < 2:
        return None
    best = _solve(points, True)
    if best is None or not 2 <= best.transform.scale <= 2000:
        return None
    return best


def spin_spot(points: list[tuple[float, float]]) -> tuple[float, float] | None:
    """Centre of the turn on the spot: the last SPIN_POINTS points lie close together."""
    if len(points) < SPIN_POINTS:
        return None
    last = points[-SPIN_POINTS:]
    if max(math.dist(a, b) for a in last for b in last) > SPIN_RADIUS_M:
        return None
    return (sum(p[0] for p in last) / len(last), sum(p[1] for p in last) / len(last))


# -- Background image -----------------------------------------------------------------------
def find_map_box(img) -> tuple[int, int, int, int]:
    """Find the map area of an app screenshot (without status bar, header and buttons).

    Background colour = most frequent colour; map band = longest range of rows with enough
    background; within it the largest connected content (+ whatever overlaps it).
    """
    from PIL import Image

    rgb = img.convert("RGB")
    w, h = rgb.size
    f = max(1, round(max(w, h) / 700))
    small = rgb.reduce(f) if f > 1 else rgb
    sw, sh = small.size
    q = small.quantize(colors=32, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()
    counts = sorted(q.getcolors(), reverse=True)
    bg_idx = counts[0][1]
    bg = tuple(pal[3 * bg_idx:3 * bg_idx + 3])
    px = list(getattr(small, "get_flattened_data", small.getdata)())
    near = [abs(p[0] - bg[0]) + abs(p[1] - bg[1]) + abs(p[2] - bg[2]) for p in px]
    is_bg = [d <= 24 for d in near]
    content = [d > 40 for d in near]

    # map band: rows with at least 15 % background, bridge small gaps
    rows = [sum(is_bg[y * sw:(y + 1) * sw]) / sw >= 0.15 for y in range(sh)]
    best, start, gap = (0, 0, 0), None, 0
    for y in range(sh + 1):
        ok = y < sh and rows[y]
        if ok:
            if start is None:
                start = y
            gap = 0
        elif start is not None:
            gap += 1
            if gap > 3 or y == sh:
                end = y - gap + 1
                if end - start > best[0]:
                    best = (end - start, start, end)
                start, gap = None, 0
    band0, band1 = (best[1], best[2]) if best[0] > sh * 0.2 else (0, sh)

    # connected content areas in the band (8-neighbourhood)
    label = [0] * (sw * sh)
    comps: list[tuple[int, tuple[int, int, int, int]]] = []
    for y in range(band0, band1):
        for x in range(sw):
            i = y * sw + x
            if not content[i] or label[i]:
                continue
            n = len(comps) + 1
            label[i] = n
            dq = deque([i])
            cnt, x0, y0, x1, y1 = 0, x, y, x, y
            while dq:
                j = dq.popleft()
                cnt += 1
                jy, jx = divmod(j, sw)
                x0, x1, y0, y1 = min(x0, jx), max(x1, jx), min(y0, jy), max(y1, jy)
                for dy in (-1, 0, 1):
                    ny = jy + dy
                    if ny < band0 or ny >= band1:
                        continue
                    for dx in (-1, 0, 1):
                        nx = jx + dx
                        if 0 <= nx < sw:
                            k = ny * sw + nx
                            if content[k] and not label[k]:
                                label[k] = n
                                dq.append(k)
            comps.append((cnt, (x0, y0, x1, y1)))
    if not comps:
        # no map content: reject instead of showing the whole screenshot (status bar, notifications)
        raise ValueError("no_map_area")
    comps.sort(reverse=True)
    main_cnt, (x0, y0, x1, y1) = comps[0]
    for cnt, (a0, b0, a1, b1) in comps[1:]:
        if cnt < max(4, main_cnt * 0.002):
            continue
        if a1 >= x0 and a0 <= x1 and b1 >= y0 and b0 <= y1:  # lies inside the map area (e.g. room names)
            x0, y0, x1, y1 = min(x0, a0), min(y0, b0), max(x1, a1), max(y1, b1)
    m = 4  # margin in reduced pixels
    return (max(0, (x0 - m) * f), max(0, (y0 - m) * f), min(w, (x1 + 1 + m) * f), min(h, (y1 + 1 + m) * f))


def background_colour(img) -> tuple[int, int, int]:
    """Most frequent colour (map background of the app)."""
    from PIL import Image

    small = img.convert("RGB").reduce(max(1, round(max(img.size) / 400)))
    q = small.quantize(colors=32, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()
    idx = sorted(q.getcolors(), reverse=True)[0][1]
    return tuple(pal[3 * idx:3 * idx + 3])


ROOM_SAT = 60  # saturation (0-255) from which a pixel counts as room colour
ROOM_VAL = 90
TEXT_VAL = 85  # text of the room names (~51), darker than walls (~102)
WALL_VAL = 102


def room_pixels(img):
    """Mask (L, 255) of the strongly coloured room areas; grey, walls, text and background are 0."""
    from PIL import ImageChops

    h, s, v = img.convert("RGB").convert("HSV").split()
    sat = s.point(lambda x: 255 if x >= ROOM_SAT else 0)
    val = v.point(lambda x: 255 if x >= ROOM_VAL else 0)
    return ImageChops.multiply(sat, val)


def keep_mask(img):
    """What stays with "hide grey areas" (L, 255 = keep).

    Room areas, grown by a few pixels (walls, obstacles and room names at the edge), plus everything
    enclosed by rooms (e.g. furniture, small grey areas inside the home).
    Whatever is connected to the edge only through grey areas (laser rays through windows and doors)
    is dropped. Computed at half resolution.
    """
    from PIL import Image, ImageChops, ImageDraw, ImageFilter

    w, h = img.size
    f = 2
    small = img.convert("RGB").resize((max(1, w // f), max(1, h // f)), Image.BILINEAR)
    rooms = room_pixels(small)
    rooms = rooms.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(3))  # remove single pixels (edges)
    r = max(1, round(max(w, h) / 500))  # ~3 px at half resolution = 6 px in the image
    grown = rooms.filter(ImageFilter.MaxFilter(2 * r + 1))
    # room names often extend beyond the room: keep dark text (not lighter than walls) near a room
    _h, _s, v = small.convert("HSV").split()
    text = v.point(lambda x: 255 if x < 75 else 0)
    near = rooms
    for _ in range(max(1, round(max(w, h) / 160))):  # ~ height of a room name
        near = near.filter(ImageFilter.MaxFilter(5))
    text = ImageChops.multiply(text, near).filter(ImageFilter.MaxFilter(3))
    grown = ImageChops.lighter(grown, text)
    # fill holes: remainder reachable from outside = drop, keep everything else
    sw, sh = grown.size
    padded = Image.new("L", (sw + 2, sh + 2), 0)
    padded.paste(grown, (1, 1))
    ImageDraw.floodfill(padded, (0, 0), 128)
    keep = padded.crop((1, 1, sw + 1, sh + 1)).point(lambda x: 0 if x == 128 else 255)
    return keep.resize((w, h), Image.NEAREST)


def prepare_view(img, hide_grey: bool = True):
    """Crop for display -> (image, crop in the original (l, t, r, b), room mask|None)."""
    from PIL import Image

    box = find_map_box(img)
    sub = img.crop(box)
    if not hide_grey:
        return sub, box, None
    keep = keep_mask(sub)
    bb = keep.getbbox()
    if not bb or (bb[2] - bb[0]) * (bb[3] - bb[1]) < 0.02 * sub.size[0] * sub.size[1]:
        return sub, box, None  # no room colours detected (other app?) -> as before
    m = 12
    tight = (max(0, bb[0] - m), max(0, bb[1] - m), min(sub.size[0], bb[2] + m), min(sub.size[1], bb[3] + m))
    # background of the whole screenshot: in the crop a compact flat can outweigh the background
    out = Image.new("RGB", sub.size, background_colour(img))
    out.paste(sub, (0, 0), keep)
    final = (box[0] + tight[0], box[1] + tight[1], box[0] + tight[2], box[1] + tight[3])
    return out.crop(tight), final, keep.crop(tight)


def load_background(data: bytes):
    """Validate the image and load it as RGB. Raises ValueError for unusable files."""
    from PIL import Image, UnidentifiedImageError

    try:
        img = Image.open(io.BytesIO(data))
        if max(img.size) > MAX_UPLOAD_SIDE:
            raise ValueError("too_large")
        img.load()
    except (UnidentifiedImageError, OSError) as err:
        raise ValueError("invalid_image") from err
    if min(img.size) < 50:
        raise ValueError("invalid_image")
    rgb = img.convert("RGB")
    rgb.info = {}  # drop all metadata (EXIF/GPS, text, colour profile) before the original is stored
    return rgb


# -- Overall state -------------------------------------------------------------------------
class MapData:
    """Trails, floor area, background and calibration; thread-safe (executor and event loop)."""

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.trail = Trail()  # current or last driven route
        self.last = Trail()  # last real cleaning
        self.last_meta: dict | None = None
        self.grid = FloorGrid()
        self.cal_points: list[CalPoint] = []
        self.dock_px: tuple[float, float] | None = None  # in the original image, tapped by the user
        self.dock_hint: tuple[float, float] | None = None  # learned (m), approximate
        self.dock_hint_n = 0
        self.background_meta: dict | None = None  # {"sha", "size", "crop"}
        self.background = None  # cropped RGB image (not stored)
        self.position: tuple[float, float, float] | None = None  # x, y, phi
        self.version = 0  # increases with every visible change
        self._recent: deque = deque(maxlen=400)
        self._recent_set: set = set()
        self._fit: Fit | None = None
        self.redo_points: list[CalPoint] = []  # undone points (not stored)
        self.last_new: list[tuple[float, float]] = []  # new points of the last add_positions answer
        self.regions: RegionMap | None = None  # room regions of the displayed image (computed, not stored)
        # room ID -> points in the original image; the region under a point belongs to this room
        self.room_points: dict[int, list[tuple[float, float]]] = {}
        self.room_learned: set[int] = set()  # learned from room cleanings (instead of tapped)
        self._room_cache: tuple[int, dict[int, int]] | None = None
        self._render_cache: tuple[int, bytes, dict] | None = None

    # -- Trail ------------------------------------------------------------------------------
    def add_positions(self, raw: list[tuple[float, float, float, int]]) -> bool:
        """Apply a get_curpos answer. Returns True if something changed."""
        with self.lock:
            segs: list[tuple[tuple[float, float], tuple[float, float]]] = []
            first_pts: list[tuple[float, float]] = []
            changed = False
            self.last_new = []
            for p in raw:
                if p in self._recent_set:
                    continue
                if len(self._recent) == self._recent.maxlen:
                    self._recent_set.discard(self._recent[0])
                self._recent.append(p)
                self._recent_set.add(p)
                x, y, phi, _flag = p
                if not (abs(x) <= MAX_COORD and abs(y) <= MAX_COORD):
                    continue
                self.position = (x, y, phi)
                self.last_new.append((x, y))
                changed = True
                last = self.trail.last
                if last is None:
                    self.trail.append(x, y, False)
                    first_pts.append((x, y))
                    continue
                d = math.dist(last, (x, y))
                if d < MIN_STEP_M:
                    continue
                if d > GAP_BREAK_M:
                    if self.trail.drop_origin_artifact():  # (0, 0) at startup before the real position
                        first_pts = [p for p in first_pts if math.dist(p, last) > 1e-6]
                    self.trail.append(x, y, True)
                    first_pts.append((x, y))
                else:
                    self.trail.append(x, y, False)
                    segs.append((last, (x, y)))
            if segs or first_pts:
                self.grid.add(segs, first_pts)
            if changed:
                self.version += 1
            return changed

    def start_session(self) -> None:
        with self.lock:
            self.trail.clear()
            self.version += 1

    def finish_session(self, real: bool, meta: dict | None = None) -> None:
        with self.lock:
            if real and len(self.trail):
                self.last = self.trail.copy()
                self.last_meta = meta
                self.version += 1

    def learn_dock(self, point: tuple[float, float] | None) -> None:
        """Point shortly after undocking or before docking (approximate dock position)."""
        if point is None:
            return
        with self.lock:
            if self.dock_hint is None:
                self.dock_hint, self.dock_hint_n = point, 1
            else:
                n = min(self.dock_hint_n, 9)
                self.dock_hint = ((self.dock_hint[0] * n + point[0]) / (n + 1),
                                  (self.dock_hint[1] * n + point[1]) / (n + 1))
                self.dock_hint_n += 1
            self.version += 1

    # -- Background and calibration ---------------------------------------------------------
    def set_background(self, img, meta: dict | None, keep_calibration: bool = True,
                       regions: RegionMap | None = None) -> None:
        with self.lock:
            self.background = img
            self.background_meta = meta
            self.regions = regions if img is not None else None
            if img is None or not keep_calibration:
                self.room_points.clear()
                self.room_learned.clear()
            if not keep_calibration or img is None:
                self.cal_points.clear()
                self.redo_points.clear()
                self.dock_px = None
            self._refit()

    @property
    def crop_offset(self) -> tuple[int, int]:
        crop = (self.background_meta or {}).get("crop")
        return (int(crop[0]), int(crop[1])) if crop else (0, 0)

    @property
    def fit(self) -> Fit | None:
        return self._fit

    def _refit(self) -> None:
        self._fit = fit_calibration(self.cal_points) if self.background is not None else None
        self.version += 1

    def add_cal_point(self, x: float, y: float, img_x: float, img_y: float) -> None:
        """The robot stands at (x, y) m and was tapped at (img_x, img_y) in the output image."""
        with self.lock:
            if len(self.cal_points) >= MAX_CAL_POINTS:
                raise ValueError("too_many_points")
            ox, oy = self.crop_offset
            for p in self.cal_points:
                if math.dist((p.x, p.y), (x, y)) < 0.5:
                    raise ValueError("too_close")
            self.cal_points.append(CalPoint(x, y, img_x + ox, img_y + oy))
            self.redo_points.clear()
            self._refit()

    def undo_cal_point(self) -> None:
        with self.lock:
            if self.cal_points:
                self.redo_points.append(self.cal_points.pop())
            self._refit()

    def remove_cal_point(self, i: int) -> CalPoint:
        """Remove any point (redo appends it again at the end)."""
        with self.lock:
            p = self.cal_points.pop(i)
            self.redo_points.append(p)
            self._refit()
            return p

    def redo_cal_point(self) -> CalPoint | None:
        """Restore the last undone point (or one removed by "clear all")."""
        with self.lock:
            if not self.redo_points or len(self.cal_points) >= MAX_CAL_POINTS:
                return None
            p = self.redo_points.pop()
            self.cal_points.append(p)
            self._refit()
            return p

    def reset_calibration(self) -> None:
        with self.lock:
            # "redo" then restores the points in their original order
            self.redo_points.extend(reversed(self.cal_points))
            self.cal_points.clear()
            self._refit()

    def set_dock_px(self, img_x: float | None, img_y: float | None) -> None:
        with self.lock:
            if img_x is None or img_y is None:
                self.dock_px = None
            else:
                ox, oy = self.crop_offset
                self.dock_px = (img_x + ox, img_y + oy)
            self.version += 1

    # -- Rooms -------------------------------------------------------------------------------
    def region_rooms(self) -> dict[int, int]:
        """Region index -> room ID (via the stored points)."""
        with self.lock:
            if self._room_cache and self._room_cache[0] == self.version:
                return self._room_cache[1]
            out: dict[int, int] = {}
            if self.regions:
                ox, oy = self.crop_offset
                for rid, pts in self.room_points.items():
                    for px, py in pts:
                        reg = self.regions.at(px - ox, py - oy)
                        if reg and reg.index not in out:
                            out[reg.index] = rid
            self._room_cache = (self.version, out)
            return out

    def assign_room(self, x: float, y: float, room_id: int | None, learned: bool = False) -> Region:
        """Assign the region at (x, y) in the output image to a room (None = remove the assignment)."""
        with self.lock:
            if not self.regions:
                raise ValueError("no_regions")
            reg = self.regions.near(x, y)
            if reg is None:
                raise ValueError("no_region_here")
            ox, oy = self.crop_offset
            for rid in list(self.room_points):  # release the region from previous assignments
                self.room_points[rid] = [p for p in self.room_points[rid]
                                         if self.regions.at(p[0] - ox, p[1] - oy) is not reg]
                if not self.room_points[rid]:
                    del self.room_points[rid]
                    self.room_learned.discard(rid)
            if room_id is not None:
                self.room_points.setdefault(room_id, []).append((reg.point[0] + ox, reg.point[1] + oy))
                if learned:
                    self.room_learned.add(room_id)
                else:
                    self.room_learned.discard(room_id)
            self.version += 1
            return reg

    def learn_room(self, room_id: int, min_share: float = 0.2) -> list[int]:
        """After cleaning exactly one room: assign the regions the trail ran over to this room.

        Only regions not assigned yet; manual assignments stay untouched.
        """
        with self.lock:
            if not self.regions or not self._fit:
                return []
            t, _size, _mode = self._view()
            counts: dict[int, int] = {}
            for x, y in self.trail.pts:
                reg = self.regions.at(*t.to_px(x / 1000, y / 1000))
                if reg:
                    counts[reg.index] = counts.get(reg.index, 0) + 1
            total = sum(counts.values())
            if total < 20:
                return []
            taken = self.region_rooms()
            new = [i for i, n in counts.items() if n >= total * min_share and i not in taken]
            for i in new:
                reg = self.regions.regions[i - 1]
                self.assign_room(reg.point[0], reg.point[1], room_id, learned=True)
            return new

    def touches_rooms(self, x1: float, y1: float, x2: float, y2: float) -> bool | None:
        """Does the rectangle (m) overlap a room region of the map image? None: unknown (no image or calibration)."""
        with self.lock:
            if not self.regions or not self._fit:
                return None
            t, _size, _mode = self._view()
            steps = 12
            for i in range(steps + 1):
                for j in range(steps + 1):
                    x = x1 + (x2 - x1) * i / steps
                    y = y1 + (y2 - y1) * j / steps
                    if self.regions.at(*t.to_px(x, y)):
                        return True
            return False

    def room_at(self, x: float, y: float) -> int | None:
        """Room ID at the robot's position (m) or None."""
        with self.lock:
            if not self.regions or not self._fit:
                return None
            t, _size, _mode = self._view()
            reg = self.regions.near(*t.to_px(x, y), radius=2)
            return self.region_rooms().get(reg.index) if reg else None

    def rooms_info(self, names: dict[int, str]) -> tuple[list[dict], dict[str, dict]]:
        """(Regions for the Viomi Map card in image pixels, rooms for the Xiaomi Vacuum Map Card in mm)."""
        with self.lock:
            if not self.regions:
                return [], {}
            mapping = self.region_rooms()
            regions = []
            for reg in self.regions.regions:
                rid = mapping.get(reg.index)
                regions.append({
                    "index": reg.index, "room_id": rid, "name": names.get(rid) if rid is not None else None,
                    "learned": rid in self.room_learned if rid is not None else False,
                    "point": list(reg.point), "outline": [list(p) for p in reg.outline]})
            card: dict[str, dict] = {}
            if self._fit:
                t, _size, _mode = self._view()
                by_room: dict[int, list[Region]] = {}
                for reg in self.regions.regions:
                    rid = mapping.get(reg.index)
                    if rid is not None:
                        by_room.setdefault(rid, []).append(reg)
                for rid, regs in sorted(by_room.items()):
                    main = max(regs, key=lambda r: r.area)

                    def mm(p, _t=t):
                        x, y = _t.to_m(*p)
                        return [round(x * 1000), round(y * 1000)]

                    corners = [mm((r.bbox[i], r.bbox[j])) for r in regs for i in (0, 2) for j in (1, 3)]
                    cx, cy = mm(main.point)
                    card[str(rid)] = {
                        "room_id": rid, "name": names.get(rid, str(rid)),
                        "x0": min(c[0] for c in corners), "y0": min(c[1] for c in corners),
                        "x1": max(c[0] for c in corners), "y1": max(c[1] for c in corners),
                        "outline": [mm(p) for p in main.outline], "x": cx, "y": cy}
            return regions, card

    # -- Output -------------------------------------------------------------------------------
    def _view(self):
        """(Transform metres -> output pixels, image size, mode) for the current state."""
        if self.background is not None:
            size = self.background.size
            if self._fit:
                ox, oy = self.crop_offset
                return self._fit.transform.shifted(-ox, -oy), size, "screenshot"
            return None, size, "screenshot_uncalibrated"
        box = self.grid.bbox_m()
        pts = [p for p in (self.position, self.dock_hint) if p]
        if box is None and not pts:
            return None, (320, 200), "empty"
        xs = [c for c in ((box[0], box[2]) if box else ())] + [p[0] for p in pts]
        ys = [c for c in ((box[1], box[3]) if box else ())] + [p[1] for p in pts]
        margin = 0.6
        x0, x1, y0, y1 = min(xs) - margin, max(xs) + margin, min(ys) - margin, max(ys) + margin
        s = min(TRAIL_SCALE, MAX_IMAGE_SIDE / max(x1 - x0, y1 - y0, 1.0))
        size = (max(1, round((x1 - x0) * s)), max(1, round((y1 - y0) * s)))
        return Transform(s, 0.0, -x0 * s, y1 * s, True), size, "trail"

    def px_to_m(self, x: float, y: float) -> tuple[float, float]:
        """Pixel of the map image -> metres in the robot's coordinate system."""
        with self.lock:
            t, _size, _mode = self._view()
        if t is None:
            raise ValueError("map_not_calibrated")
        return t.to_m(float(x), float(y))

    def m_to_px(self, points: list[tuple[float, float]]) -> list[tuple[float, float]] | None:
        """Metres -> pixels of the current map image (None: no calibrated map)."""
        with self.lock:
            t, _size, _mode = self._view()
        if t is None:
            return None
        return [t.to_px(x, y) for x, y in points]

    def info(self, docked: bool) -> dict:
        """Data for attributes and the map (without drawing)."""
        with self.lock:
            t, size, mode = self._view()
            out: dict = {"mode": mode, "width": size[0], "height": size[1]}
            if t:
                pts = [(0.0, 0.0), (5.0, 0.0), (0.0, 5.0)]
                out["calibration_points"] = [
                    {"vacuum": {"x": round(x * 1000), "y": round(y * 1000)},
                     "map": {"x": round(t.to_px(x, y)[0], 1), "y": round(t.to_px(x, y)[1], 1)}}
                    for x, y in pts]
            ox, oy = self.crop_offset
            cal: dict = {"points": [[round(p.px - ox, 1), round(p.py - oy, 1)] for p in self.cal_points],
                         "redo": len(self.redo_points)}
            if self._fit:
                scale = self._fit.transform.scale
                cal.update(residuals_cm=[round(r / scale * 100) for r in self._fit.residuals_px])
                cal.update(error_px=round(self._fit.rms_px, 1), error_cm=round(self._fit.rms_m * 100, 1),
                           scale_px_per_m=round(self._fit.transform.scale, 2),
                           rotation=round(self._fit.transform.rotation, 1), mirrored=self._fit.transform.flip,
                           residuals_px=[round(r, 1) for r in self._fit.residuals_px])
            out["calibration"] = cal
            if self.dock_px:
                out["dock_px"] = [round(self.dock_px[0] - ox, 1), round(self.dock_px[1] - oy, 1)]
            shown = self._shown_trail(docked)
            out["trail_points"] = len(shown)
            if self.position and t:
                px, py = t.to_px(self.position[0], self.position[1])
                out["robot_px"] = [round(px, 1), round(py, 1)]
            return out

    def _shown_trail(self, docked: bool) -> Trail:
        return self.last if docked and len(self.last) else self.trail

    def render(self, docked: bool, show_robot: bool = True) -> bytes:
        """PNG of the map. Cached as long as nothing changes.

        Only a snapshot is copied under the lock; drawing happens outside so that the
        event loop (attributes) and the position polling do not have to wait.
        """
        with self.lock:
            key = (self.version, docked, show_robot)
            if self._render_cache and self._render_cache[0] == key:
                return self._render_cache[1]
            snap = self._snapshot(docked)
        png = _render(snap, docked, show_robot)
        with self.lock:
            self._render_cache = (key, png, {})
        return png

    def _snapshot(self, docked: bool) -> _Snap:
        t, size, mode = self._view()
        trail = self._shown_trail(docked)
        ox, oy = self.crop_offset
        dock = None
        if self.dock_px and self.background is not None:
            dock = (self.dock_px[0] - ox, self.dock_px[1] - oy)
        elif self.dock_hint and self.background is None and t:
            dock = t.to_px(*self.dock_hint)
        return _Snap(
            t=t, size=size, background=self.background,  # the image is never modified, only replaced
            grid=self.grid.img.copy() if self.grid.img is not None and self.background is None else None,
            grid_origin=(self.grid.x0, self.grid.y1), lines=trail.lines(), gaps=trail.gaps(),
            dock=dock, position=self.position)

    # -- Saving -------------------------------------------------------------------------------
    def to_dict(self) -> dict:
        with self.lock:  # copy only; compress outside the lock
            trail, last = self.trail.copy(), self.last.copy()
            grid = FloorGrid()
            if self.grid.img is not None:
                grid.img, grid.x0, grid.y1 = self.grid.img.copy(), self.grid.x0, self.grid.y1
            rest = {
                "last_meta": self.last_meta,
                "calibration": [[p.x, p.y, p.px, p.py] for p in self.cal_points],
                "dock_px": list(self.dock_px) if self.dock_px else None,
                "dock_hint": list(self.dock_hint) if self.dock_hint else None,
                "dock_hint_n": self.dock_hint_n,
                "background": self.background_meta,
                "rooms": {str(rid): {"points": [list(p) for p in pts], "learned": rid in self.room_learned}
                          for rid, pts in self.room_points.items()},
            }
        return {"trail": trail.to_dict(), "last": last.to_dict(), "grid": grid.to_dict(), **rest}

    @classmethod
    def from_dict(cls, data: dict | None) -> MapData:
        m = cls()
        if not data:
            return m
        m.trail = Trail.from_dict(data.get("trail"))
        m.last = Trail.from_dict(data.get("last"))
        m.last_meta = data.get("last_meta")
        m.grid = FloorGrid.from_dict(data.get("grid"))
        try:
            m.cal_points = [CalPoint(*map(float, p)) for p in data.get("calibration") or []]
        except (TypeError, ValueError):
            m.cal_points = []
        dock = data.get("dock_px")
        m.dock_px = (float(dock[0]), float(dock[1])) if dock else None
        hint = data.get("dock_hint")
        m.dock_hint = (float(hint[0]), float(hint[1])) if hint else None
        m.dock_hint_n = int(data.get("dock_hint_n") or 0)
        m.background_meta = data.get("background")
        for rid, entry in (data.get("rooms") or {}).items():
            try:
                m.room_points[int(rid)] = [(float(p[0]), float(p[1])) for p in entry.get("points", [])]
                if entry.get("learned"):
                    m.room_learned.add(int(rid))
            except (TypeError, ValueError):
                continue
        return m


# -- Drawing ----------------------------------------------------------------------------------
FLOOR = (124, 158, 201, 205)
FLOOR_EDGE = (70, 98, 138, 255)
PATH = (255, 255, 255, 235)
PATH_HALO = (0, 0, 0, 105)
ROBOT = (61, 61, 61, 255)
DOCK = (63, 191, 95, 255)


@dataclass
class _Snap:
    t: Transform | None
    size: tuple[int, int]
    background: object
    grid: object
    grid_origin: tuple[float, float]
    lines: list
    gaps: list
    dock: tuple[float, float] | None
    position: tuple[float, float, float] | None


def _render(m: _Snap, docked: bool, show_robot: bool) -> bytes:
    from PIL import Image, ImageChops, ImageDraw, ImageFilter

    t, size = m.t, m.size
    if m.background is not None:
        canvas = m.background.convert("RGBA")
    else:
        canvas = Image.new("RGBA", size, (0, 0, 0, 0))
        if t and m.grid is not None:
            s = t.scale
            # grid -> output pixels: corner (x0, y1) of the grid ends up at t.to_px(x0, y1)
            gx, gy = t.to_px(*m.grid_origin)
            factor = s * GRID_RES
            gw, gh = m.grid.size
            scaled = m.grid.resize((max(1, round(gw * factor)), max(1, round(gh * factor))), Image.BILINEAR)
            mask = Image.new("L", size, 0)
            mask.paste(scaled, (round(gx), round(gy)))
            mask = mask.point(lambda v: 255 if v >= 128 else 0)
            edge = ImageChops.subtract(mask.filter(ImageFilter.MaxFilter(3)), mask)
            canvas.paste(Image.new("RGBA", size, FLOOR), (0, 0), mask)
            canvas.paste(Image.new("RGBA", size, FLOOR_EDGE), (0, 0), edge)

    if t is None:
        return _png(canvas)
    s = t.scale
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    # ~4.5 cm wide: well visible on a phone, lanes (~25 cm apart) stay separate
    width = max(2, round(s * 0.045))
    lines = [[t.to_px(x, y) for x, y in line] for line in m.lines]
    for pts in lines:
        if len(pts) >= 2:
            draw.line(pts, fill=PATH_HALO, width=width + 3, joint="curve")
    for pts in lines:
        if len(pts) >= 2:
            draw.line(pts, fill=PATH, width=width, joint="curve")
    for a, b in m.gaps:
        _dashed(draw, t.to_px(*a), t.to_px(*b), PATH, max(1, width - 1), dash=max(4.0, s * 0.06))
    canvas = Image.alpha_composite(canvas, overlay)

    dock = m.dock
    robot_r = max(7.0, s * ROBOT_DIAMETER / 2)
    if dock:
        _sprite(canvas, dock, max(7.0, s * 0.13), None, DOCK, bolt=True)
    if show_robot and docked and dock:
        # like in the app: the robot sits on the dock (slightly offset so the dock icon stays visible)
        _sprite(canvas, (dock[0] + robot_r * 0.9, dock[1]), robot_r, None, ROBOT)
    elif show_robot and m.position and not docked:
        x, y, phi = m.position
        c = t.to_px(x, y)
        ahead = t.to_px(x + math.cos(phi), y + math.sin(phi))
        _sprite(canvas, c, robot_r, math.atan2(ahead[1] - c[1], ahead[0] - c[0]), ROBOT)
    return _png(canvas)


def _dashed(draw, a: tuple[float, float], b: tuple[float, float], fill, width: int, dash: float) -> None:
    length = math.dist(a, b)
    if length < 1:
        return
    n = int(length // (dash * 1.8)) + 1
    for i in range(n):
        s0, s1 = i * dash * 1.8 / length, min(1.0, (i * dash * 1.8 + dash) / length)
        draw.line([(a[0] + (b[0] - a[0]) * s0, a[1] + (b[1] - a[1]) * s0),
                   (a[0] + (b[0] - a[0]) * s1, a[1] + (b[1] - a[1]) * s1)], fill=fill, width=width)


def _sprite(canvas, center: tuple[float, float], r: float, heading: float | None, color, bolt: bool = False) -> None:
    """Circle with white border (and heading or lightning bolt), smoothed by supersampling."""
    from PIL import Image, ImageDraw

    k = 4
    size = int(math.ceil(r * 2 + 6))
    big = Image.new("RGBA", (size * k, size * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    c = size * k / 2
    R = r * k
    d.ellipse([c - R - 2 * k, c - R - 2 * k, c + R + 2 * k, c + R + 2 * k], fill=(255, 255, 255, 255))
    d.ellipse([c - R, c - R, c + R, c + R], fill=color)
    if heading is not None:
        hx, hy = c + math.cos(heading) * R * 0.58, c + math.sin(heading) * R * 0.58
        dr = R * 0.22
        d.ellipse([hx - dr, hy - dr, hx + dr, hy + dr], fill=(255, 255, 255, 255))
    if bolt:
        u = R / 10
        d.polygon([(c + 1 * u, c - 7 * u), (c - 4 * u, c + 1 * u), (c - 0.5 * u, c + 1 * u),
                   (c - 1.5 * u, c + 7 * u), (c + 4 * u, c - 1.5 * u), (c + 0.5 * u, c - 1.5 * u)],
                  fill=(255, 255, 255, 255))
    small = big.resize((size, size), Image.LANCZOS)
    # at the image edge insert only the visible part (alpha_composite does not allow negative targets)
    x, y = round(center[0] - size / 2), round(center[1] - size / 2)
    sx, sy = max(0, -x), max(0, -y)
    ex, ey = min(size, canvas.width - x), min(size, canvas.height - y)
    if ex > sx and ey > sy:
        canvas.alpha_composite(small, (x + sx, y + sy), (sx, sy, ex, ey))


def _png(img) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG", compress_level=1)
    return buf.getvalue()


# -- Rooms from the colour areas of the screenshot (stage 3c) ------------------------------------
@dataclass
class Region:
    """Connected room colour area in the displayed image (pixels of the crop)."""

    index: int
    area: int  # pixels (full resolution, approximate)
    bbox: tuple[int, int, int, int]
    point: tuple[int, int]  # point safely inside the region (for label and assignment)
    outline: list[tuple[int, int]]


class RegionMap:
    """Room regions + lookup table pixel -> region (reduced resolution)."""

    def __init__(self, regions: list[Region], labels: bytearray | list[int], size: tuple[int, int], f: int) -> None:
        self.regions = regions
        self._labels = labels
        self._w, self._h = size
        self._f = f

    def at(self, x: float, y: float) -> Region | None:
        """Region at image point (x, y) or None (wall, background)."""
        if not self.regions:
            return None  # no room colours in the image (the lookup table is empty)
        cx, cy = int(x // self._f), int(y // self._f)
        if not (0 <= cx < self._w and 0 <= cy < self._h):
            return None
        i = self._labels[cy * self._w + cx]
        return self.regions[i - 1] if i else None

    def near(self, x: float, y: float, radius: int = 3) -> Region | None:
        """Like at(), but tolerates a tap just next to the region (wall, text)."""
        hit = self.at(x, y)
        if hit:
            return hit
        f = self._f
        for r in range(1, radius + 1):
            for dx in range(-r, r + 1):
                for dy in (-r, r):
                    for xx, yy in ((x + dx * f, y + dy * f), (x + dy * f, y + dx * f)):
                        hit = self.at(xx, yy)
                        if hit:
                            return hit
        return None


def segment_rooms(img, min_share: float = 0.004) -> RegionMap:
    """Colour areas of the app (each room in one colour, neighbours differ) as room regions.

    Same colour class + connected = one region. Text and obstacles are holes and separate
    nothing; very small areas (edge pixels between two colours) are dropped.
    """
    from PIL import Image

    w, h = img.size
    f = max(1, round(max(w, h) / 600))
    small = img.convert("RGB").resize((max(1, w // f), max(1, h // f)), Image.NEAREST)
    sw, sh = small.size
    hsv = list(getattr(small.convert("HSV"), "get_flattened_data", small.convert("HSV").getdata)())
    from PIL import ImageFilter

    # text of the room names including the light border around it: belongs to the room it is in
    text = small.convert("HSV").split()[2].point(lambda v: 255 if v < TEXT_VAL else 0)
    near_text = list(getattr(text.filter(ImageFilter.MaxFilter(5)), "get_flattened_data",
                             text.filter(ImageFilter.MaxFilter(5)).getdata)())
    cls = [0] * (sw * sh)
    fill = bytearray(sw * sh)
    for i, (hh, ss, vv) in enumerate(hsv):
        if ss >= ROOM_SAT and vv >= ROOM_VAL:
            cls[i] = 1 + (hh * 24) // 256  # 24 hue classes
        elif near_text[i] and not (ss < 12 and abs(vv - WALL_VAL) <= 14):  # never fill walls
            fill[i] = 1
    # room names are always in the middle of a room, never on a border: fill text pixels with the colour
    # of the surrounding region so that a name does not split a narrow spot into two regions.
    # walls (medium grey) and background stay untouched.
    for _ in range(10):
        changed = []
        for i in range(sw * sh):
            if not fill[i] or cls[i]:
                continue
            y, x = divmod(i, sw)
            votes: dict[int, int] = {}
            for k in (i - 1 if x > 0 else -1, i + 1 if x < sw - 1 else -1, i - sw if y > 0 else -1,
                      i + sw if y < sh - 1 else -1):
                if k >= 0 and cls[k]:
                    votes[cls[k]] = votes.get(cls[k], 0) + 1
            if votes:
                changed.append((i, max(votes, key=votes.get)))
        if not changed:
            break
        for i, c in changed:
            cls[i] = c
    total = sum(1 for c in cls if c)
    labels = bytearray(sw * sh) if total else bytearray(1)
    regions: list[Region] = []
    if not total:
        return RegionMap([], labels, (sw, sh), f)
    seen = bytearray(sw * sh)
    comps = []
    for start in range(sw * sh):
        c = cls[start]
        if not c or seen[start]:
            continue
        seen[start] = 1
        pix = [start]
        dq = deque([start])
        while dq:
            j = dq.popleft()
            y, x = divmod(j, sw)
            for k in (j - 1 if x > 0 else -1, j + 1 if x < sw - 1 else -1, j - sw if y > 0 else -1,
                      j + sw if y < sh - 1 else -1):
                if k >= 0 and not seen[k] and cls[k] == c:
                    seen[k] = 1
                    pix.append(k)
                    dq.append(k)
        comps.append(pix)
    comps = [p for p in comps if len(p) >= max(4, total * min_share)]
    comps.sort(key=lambda p: (min(p) // sw, min(p) % sw))  # top left first: stable order
    if len(comps) > 250:
        comps = sorted(comps, key=len, reverse=True)[:250]
    for idx, pix in enumerate(comps, 1):
        for j in pix:
            labels[j] = idx
        xs = [j % sw for j in pix]
        ys = [j // sw for j in pix]
        px, py = _deep_point(labels, sw, sh, idx, (min(xs), min(ys), max(xs) + 1, max(ys) + 1))
        outline = _trace(labels, sw, sh, idx, pix)
        regions.append(Region(
            index=idx, area=len(pix) * f * f,
            bbox=(min(xs) * f, min(ys) * f, (max(xs) + 1) * f, (max(ys) + 1) * f),
            point=(px * f + f // 2, py * f + f // 2),
            outline=[(x * f, y * f) for x, y in outline]))
    return RegionMap(regions, labels, (sw, sh), f)


def _trace(labels, sw: int, sh: int, idx: int, pix: list[int]) -> list[tuple[int, int]]:
    """Outer contour of a region as a polygon along the pixel corners (simplified).

    Collect boundary edges between inside and outside (region on the right, clockwise), chain them
    into closed loops and take the one with the largest area (the outer contour; holes from text
    or furniture are smaller loops).
    """
    def inside(x: int, y: int) -> bool:
        return 0 <= x < sw and 0 <= y < sh and labels[y * sw + x] == idx

    nxt: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for j in pix:
        y, x = divmod(j, sw)
        if not inside(x, y - 1):
            nxt.setdefault((x, y), []).append((x + 1, y))
        if not inside(x + 1, y):
            nxt.setdefault((x + 1, y), []).append((x + 1, y + 1))
        if not inside(x, y + 1):
            nxt.setdefault((x + 1, y + 1), []).append((x, y + 1))
        if not inside(x - 1, y):
            nxt.setdefault((x, y + 1), []).append((x, y))
    best: list[tuple[int, int]] = []
    best_area = 0.0
    while nxt:
        start = next(iter(nxt))
        loop = [start]
        cur, prev_dir = start, None
        for _ in range(4 * len(pix) + 8):
            outs = nxt.get(cur)
            if not outs:
                break
            if len(outs) > 1 and prev_dir is not None:
                # narrow spot: prefer turning right so loops do not cross
                def turn(o, pd=prev_dir, c=cur):
                    d = (o[0] - c[0], o[1] - c[1])
                    return {(-pd[1], pd[0]): 0, pd: 1, (pd[1], -pd[0]): 2}.get(d, 3)
                outs.sort(key=turn)
            nb = outs.pop(0)
            if not outs:
                del nxt[cur]
            prev_dir = (nb[0] - cur[0], nb[1] - cur[1])
            cur = nb
            if cur == start:
                break
            loop.append(cur)
        if len(loop) > 2:
            area = abs(sum(loop[k][0] * loop[k - 1][1] - loop[k - 1][0] * loop[k][1] for k in range(len(loop)))) / 2
            if area > best_area:
                best, best_area = loop, area
    # merge straight segments
    pts: list[tuple[int, int]] = []
    n = len(best)
    for k in range(n):
        a, b, c = best[k - 1], best[k], best[(k + 1) % n]
        if (b[0] - a[0]) * (c[1] - b[1]) != (b[1] - a[1]) * (c[0] - b[0]):
            pts.append(b)
    return _simplify(pts, 1.2)


def _deep_point(labels, sw: int, sh: int, idx: int, bbox: tuple[int, int, int, int]) -> tuple[int, int]:
    """Point with the largest distance to the edge (repeated erosion of the edge)."""
    from PIL import Image, ImageFilter

    x0, y0, x1, y1 = bbox
    w, h = x1 - x0 + 2, y1 - y0 + 2
    m = Image.new("L", (w, h), 0)
    m.putdata([255 if 0 <= x < sw and 0 <= y < sh and labels[y * sw + x] == idx else 0
               for y in range(y0 - 1, y1 + 1) for x in range(x0 - 1, x1 + 1)])
    last = m
    for _ in range(200):
        nxt = last.filter(ImageFilter.MinFilter(3))
        if not nxt.getbbox():
            break
        last = nxt
    bb = last.getbbox()
    cx, cy = (bb[0] + bb[2] - 1) // 2, (bb[1] + bb[3] - 1) // 2
    if last.getpixel((cx, cy)) == 0:  # remaining area not convex: any remaining pixel
        cx, cy = next((x, y) for y in range(bb[1], bb[3]) for x in range(bb[0], bb[2]) if last.getpixel((x, y)))
    return cx + x0 - 1, cy + y0 - 1


def _simplify(pts: list[tuple[int, int]], eps: float) -> list[tuple[int, int]]:
    """Douglas-Peucker for closed polygons."""
    if len(pts) < 4:
        return pts

    def rdp(seg: list[tuple[int, int]]) -> list[tuple[int, int]]:
        a, b = seg[0], seg[-1]
        ax, ay = a
        bx, by = b
        L = math.hypot(bx - ax, by - ay) or 1e-9
        dmax, imax = 0.0, 0
        for i in range(1, len(seg) - 1):
            px, py = seg[i]
            d = abs((bx - ax) * (ay - py) - (ax - px) * (by - ay)) / L
            if d > dmax:
                dmax, imax = d, i
        if dmax > eps:
            return rdp(seg[:imax + 1])[:-1] + rdp(seg[imax:])
        return [a, b]

    far = max(range(len(pts)), key=lambda i: (pts[i][0] - pts[0][0]) ** 2 + (pts[i][1] - pts[0][1]) ** 2)
    first = rdp(pts[:far + 1])
    second = rdp(pts[far:] + [pts[0]])
    return first[:-1] + second[:-1]
