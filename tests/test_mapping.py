"""Map, calibration and room detection (mapping.py) with an invented flat; no Home Assistant needed."""

from __future__ import annotations

import io
import math

import pytest
from PIL import Image, ImageDraw

from custom_components.viomi_local import mapping as mp

# -- invented flat, drawn like an app screenshot (robot metres -> screenshot pixels) --------------
S, OX, OY = 80.0, 176.0, 760.0
ROOMS = {
    11: ((88, 155, 245), [(-0.6, -1.0, 5.0, 4.5)], (2.0, 1.6)),
    12: ((245, 135, 85), [(5.0, 1.5, 8.5, 4.5)], (6.9, 3.0)),
    13: ((180, 130, 235), [(-0.6, -5.0, 3.5, -1.0)], (1.7, -2.6)),
    14: ((245, 195, 70), [(3.5, -5.0, 6.2, -1.0), (5.0, -1.0, 6.2, 1.5)], (4.6, -3.6)),
    15: ((70, 200, 200), [(6.2, -2.0, 8.5, 1.5)], (7.35, -0.6)),
    16: ((115, 200, 115), [(6.2, -5.0, 8.5, -2.0)], (7.35, -3.5)),
}


def px(x: float, y: float) -> tuple[float, float]:
    return OX + S * (x + 0.6), OY + S * (4.5 - y)


def screenshot() -> Image.Image:
    img = Image.new("RGB", (1080, 2400), (242, 243, 245))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 1080, 250), fill=(255, 255, 255))
    d.rectangle((0, 2020, 1080, 2400), fill=(255, 255, 255))
    for (a, b, c, e), (dx, dy) in [((1.0, 4.5, 3.5, 4.5), (0, -1)), ((0.5, -5.0, 2.5, -5.0), (0, 1))]:
        p0, p1 = px(a, b), px(c, e)
        d.polygon([p0, p1, (p1[0] + dx * 270, p1[1] + dy * 270), (p0[0] + dx * 270, p0[1] + dy * 270)],
                  fill=(205, 205, 207))  # grey laser area through windows (outside)
    for col, rects, _c in ROOMS.values():
        for a, b, c, e in rects:
            d.rectangle((*px(a, e), *px(c, b)), fill=col)
    d.rectangle((*px(0.6, 4.1), *px(3.2, 3.3)), fill=(160, 160, 162))  # sofa (grey, inside)
    d.rectangle((*px(7.4, 6.4), *px(8.3, 5.3)), fill=(60, 60, 60))  # icon next to the flat (separate, inside the box)
    d.rectangle((20, 200, 40, 330), fill=(60, 60, 60))  # bar reaching into the header
    d.point((1000, 1500), fill=(0, 0, 0))  # single pixel: ignored
    for _col, rects, _c in ROOMS.values():
        for a, b, c, e in rects:
            d.rectangle((*px(a, e), *px(c, b)), outline=(102, 102, 102), width=7)
    for _rid, (_col, _r, (cx, cy)) in ROOMS.items():
        x, y = px(cx, cy)
        d.rectangle((x - 40, y - 10, x + 40, y + 10), fill=(51, 51, 51))  # room name (dark text)
    return img


@pytest.fixture(scope="module")
def view():
    img = screenshot()
    out, crop, mask = mp.prepare_view(img, hide_grey=True)
    regions = mp.segment_rooms(out)
    return img, out, crop, mask, regions


def calibrated(view) -> mp.MapData:
    _img, out, crop, _mask, regions = view
    m = mp.MapData()
    m.set_background(out, {"crop": list(crop), "hide_grey": True}, regions=regions)
    ox, oy = m.crop_offset
    for x, y in [(0.0, 3.5), (4.0, -4.2), (7.5, 3.8), (7.5, -4.5)]:
        sx, sy = px(x, y)
        m.add_cal_point(x, y, sx - ox, sy - oy)
    return m


# -- Trail ------------------------------------------------------------------------------------
def test_trail_basics(monkeypatch: pytest.MonkeyPatch) -> None:
    t = mp.Trail()
    assert t.last is None and t.lines() == [] and not t.drop_origin_artifact()
    t.append(0.0, 0.0, False)
    t.append(0.5, 0.0, False)
    t.append(2.0, 0.0, True)  # gap: dashed
    t.append(9.0, 0.0, True)  # far gap: not dashed
    assert len(t) == 4 and t.last == (9.0, 0.0)
    assert t.lines() == [[(0.0, 0.0), (0.5, 0.0)], [(2.0, 0.0)], [(9.0, 0.0)]]
    assert t.gaps() == [((0.5, 0.0), (2.0, 0.0))]
    c = t.copy()
    t.clear()
    assert len(t) == 0 and len(c) == 4
    assert mp.Trail.from_dict(c.to_dict()) == c
    assert mp.Trail.from_dict(None) == mp.Trail()
    assert mp.Trail.from_dict({"pts": "!!!"}) == mp.Trail()
    monkeypatch.setattr(mp, "MAX_TRAIL_POINTS", 3)
    c.append(10.0, 0.0, True)
    assert len(c) == 3 and c.breaks == [1, 2]


def test_trail_origin_artifact() -> None:
    t = mp.Trail()
    t.append(0.01, -0.02, False)
    assert t.drop_origin_artifact() and len(t) == 0
    t.append(3.0, 3.0, False)
    t.append(0.0, 0.0, True)  # alone at the origin after a jump
    assert t.drop_origin_artifact() and t.breaks == [] and len(t) == 1
    t.append(3.1, 3.0, False)
    assert not t.drop_origin_artifact()  # not alone


# -- Floor grid ----------------------------------------------------------------------------------
def test_floor_grid() -> None:
    g = mp.FloorGrid()
    assert g.empty and g.bbox_m() is None and g.to_dict() is None
    g.add([], [])
    g.add([((0.0, 0.0), (1.0, 0.0))], [(0.0, 0.0)])
    assert not g.empty
    g.add([], [(5.0, 4.0)])  # grows the grid
    g.add([((1.0, 0.0), (1.2, 0.0))])  # inside: no growth
    x0, y0, x1, y1 = g.bbox_m()
    assert x0 < 0 < 5 < x1 and y0 < 0 < 4 < y1
    h = mp.FloorGrid.from_dict(g.to_dict())
    assert h.img.size == g.img.size
    assert mp.FloorGrid.from_dict({"res": 0.1}).empty
    assert mp.FloorGrid.from_dict({"res": mp.GRID_RES, "png": "x"}).empty
    blank = mp.FloorGrid()
    blank._ensure(0, 0, 1, 1)
    assert blank.bbox_m() is None  # nothing drawn yet


# -- Calibration ------------------------------------------------------------------------------------
def test_transform() -> None:
    t = mp.Transform(10.0, 0.0, 100.0, 200.0)
    assert t.to_px(1.0, 1.0) == (110.0, 190.0)
    assert t.to_m(110.0, 190.0) == pytest.approx((1.0, 1.0))
    u = mp.Transform(0.0, 10.0, 0.0, 0.0, flip=False)
    assert u.to_m(*u.to_px(2.0, 3.0)) == pytest.approx((2.0, 3.0))
    assert u.scale == 10.0 and u.rotation == 90.0
    assert t.shifted(-100, -200).to_px(0, 0) == (0.0, 0.0)


def test_fit_calibration() -> None:
    pts = [mp.CalPoint(x, y, *px(x, y)) for x, y in [(0, 0), (4, 0), (0, 3)]]
    assert mp.fit_calibration(pts[:1]) is None
    assert mp.fit_calibration([pts[0], pts[0]]) is None  # identical points
    fit = mp.fit_calibration(pts)
    assert fit.transform.scale == pytest.approx(S) and fit.rms_m < 1e-6
    tiny = [mp.CalPoint(0, 0, 0, 0), mp.CalPoint(10, 0, 1, 0)]
    assert mp.fit_calibration(tiny) is None  # implausible scale
    assert mp._solve(pts[:1], True) is None


def test_spin_spot() -> None:
    assert mp.spin_spot([(0, 0), (0, 0)]) is None
    assert mp.spin_spot([(0, 0), (1, 0), (2, 0)]) is None
    assert mp.spin_spot([(0, 0), (0.05, 0), (0.1, 0.02)]) == pytest.approx((0.05, 0.00667), abs=1e-3)


# -- Background image ----------------------------------------------------------------------------
def test_find_map_box_and_prepare(view) -> None:
    img, out, crop, mask, regions = view
    l, t, r, b = crop
    assert px(-0.6, 4.5)[0] - 30 < l < px(-0.6, 4.5)[0] + 5 and r > px(8.5, 0)[0]
    assert t > 250 and b < 2020  # header and buttons cut off
    assert mask is not None and out.size == mask.size
    assert len(regions.regions) == len(ROOMS) + 1  # the hallway is drawn as two rectangles with a wall
    sub, box, none = mp.prepare_view(img, hide_grey=False)
    assert none is None and sub.size == (box[2] - box[0], box[3] - box[1])


def test_prepare_view_without_room_colours() -> None:
    img = Image.new("RGB", (400, 800), (240, 240, 240))
    ImageDraw.Draw(img).rectangle((100, 300, 300, 500), fill=(120, 120, 120))  # grey only
    sub, _box, mask = mp.prepare_view(img)
    assert mask is None and sub.size[0] <= 400


def test_find_map_box_rejects_empty_and_whole_screen() -> None:
    with pytest.raises(ValueError, match="no_map_area"):
        mp.find_map_box(Image.new("RGB", (300, 600), (250, 250, 250)))
    # no background band (dark everywhere except a few rows): the whole height is searched
    img = Image.new("RGB", (100, 100), (0, 0, 0))
    ImageDraw.Draw(img).rectangle((0, 0, 99, 9), fill=(250, 250, 250))
    ImageDraw.Draw(img).rectangle((40, 40, 60, 60), fill=(250, 250, 250))
    l, t, r, b = mp.find_map_box(img)
    assert 0 <= l < r <= 100 and 0 <= t < b <= 100


def test_load_background(monkeypatch: pytest.MonkeyPatch) -> None:
    buf = io.BytesIO()
    Image.new("RGB", (100, 120), (1, 2, 3)).save(buf, "PNG")
    img = mp.load_background(buf.getvalue())
    assert img.size == (100, 120) and img.info == {}
    with pytest.raises(ValueError, match="invalid_image"):
        mp.load_background(b"not an image")
    small = io.BytesIO()
    Image.new("RGB", (20, 20)).save(small, "PNG")
    with pytest.raises(ValueError, match="invalid_image"):
        mp.load_background(small.getvalue())
    monkeypatch.setattr(mp, "MAX_UPLOAD_SIDE", 50)
    with pytest.raises(ValueError, match="too_large"):
        mp.load_background(buf.getvalue())


# -- Map state: positions, sessions, dock ----------------------------------------------------------
def test_positions_and_sessions() -> None:
    m = mp.MapData()
    raw = [(0.0, 0.0, 0.0, 1), (0.1, 0.0, 0.0, 1), (0.11, 0.0, 0.0, 1), (99.0, 0.0, 0.0, 1)]
    assert m.add_positions(raw)
    assert len(m.trail) == 2 and m.position == (0.11, 0.0, 0.0)  # tiny step and far value ignored
    assert not m.add_positions(raw)  # duplicates
    assert m.add_positions([(3.0, 2.0, 1.0, 1)])  # gap -> new line
    assert m.trail.breaks == [2]
    m.start_session()
    assert len(m.trail) == 0
    assert m.add_positions([(0.0, 0.01, 0, 1)])  # (0, 0) artifact ...
    assert m.add_positions([(2.0, 2.0, 0, 1), (2.1, 2.0, 0, 1)])  # ... dropped by the jump
    assert m.trail.pts[0] == (2000, 2000)
    m.finish_session(real=False)
    assert len(m.last) == 0
    m.finish_session(real=True, meta={"area": 1})
    assert len(m.last) == 2 and m.last_meta == {"area": 1}
    m.learn_dock(None)
    m.learn_dock((0.0, 0.0))
    m.learn_dock((1.0, 0.0))
    assert m.dock_hint == (0.5, 0.0) and m.dock_hint_n == 2


def test_recent_points_window() -> None:
    m = mp.MapData()
    m.add_positions([(i * 0.1, 0.0, 0.0, 1) for i in range(410)])
    assert len(m._recent) == 400 and len(m._recent_set) == 400


# -- Calibration management ---------------------------------------------------------------------------
def test_calibration_points(view) -> None:
    m = calibrated(view)
    assert m.fit is not None and m.fit.rms_m < 0.05
    with pytest.raises(ValueError, match="too_close"):
        m.add_cal_point(0.1, 3.5, 0, 0)
    m.undo_cal_point()
    assert len(m.cal_points) == 3 and len(m.redo_points) == 1
    assert m.redo_cal_point() is not None and m.redo_cal_point() is None
    p = m.remove_cal_point(0)
    assert p.x == 0.0 and len(m.cal_points) == 3
    m.reset_calibration()
    assert m.cal_points == [] and m.fit is None and len(m.redo_points) == 4
    while m.redo_cal_point():
        pass
    assert len(m.cal_points) == 4
    for i in range(mp.MAX_CAL_POINTS - 4):
        m.add_cal_point(-0.3 + i * 0.6, -4.7, *px(-0.3 + i * 0.6, -4.7))
    with pytest.raises(ValueError, match="too_many_points"):
        m.add_cal_point(8.0, 0.0, 0, 0)
    m.undo_cal_point()
    m.redo_points.append(mp.CalPoint(1, 1, 1, 1))
    m.add_cal_point(8.0, 0.5, *px(8.0, 0.5))
    assert m.redo_cal_point() is None  # full again
    m.set_dock_px(10, 20)
    assert m.dock_px == (10 + m.crop_offset[0], 20 + m.crop_offset[1])
    m.set_dock_px(None, None)
    assert m.dock_px is None


def test_background_reset_clears(view) -> None:
    m = calibrated(view)
    m.room_points[11] = [(0.0, 0.0)]
    m.set_background(view[1], {"crop": list(view[2])}, keep_calibration=False, regions=view[4])
    assert m.cal_points == [] and m.room_points == {}
    m.set_background(None, None)
    assert m.fit is None and m.regions is None and m.crop_offset == (0, 0)


# -- Rooms -------------------------------------------------------------------------------------------
def out_px(m: mp.MapData, x: float, y: float) -> tuple[float, float]:
    ox, oy = m.crop_offset
    sx, sy = px(x, y)
    return sx - ox, sy - oy


def test_rooms(view) -> None:
    m = calibrated(view)
    for rid, (_col, _r, (cx, cy)) in ROOMS.items():
        reg = m.assign_room(*out_px(m, cx, cy + 0.6), rid)
        assert reg.index >= 1
    assert sorted(m.region_rooms().values()) == sorted(ROOMS)
    assert m.region_rooms() is m.region_rooms()  # cached
    assert m.room_at(2.0, 2.5) == 11 and m.room_at(7.4, -3.0) == 16
    assert m.room_at(50.0, 50.0) is None
    # move the kitchen region to another room and remove it again
    m.assign_room(*out_px(m, 6.9, 3.8), 99)
    assert 12 not in m.region_rooms().values() and 99 in m.region_rooms().values()
    m.assign_room(*out_px(m, 6.9, 3.8), None)
    assert 99 not in m.region_rooms().values()
    with pytest.raises(ValueError, match="no_region_here"):
        m.assign_room(1, 1, 11)
    regions, card = m.rooms_info({11: "Living room", 13: "Bedroom"})
    assert len(regions) == len(ROOMS) + 1
    named = {r["room_id"]: r["name"] for r in regions if r["room_id"]}
    assert named[11] == "Living room" and named[14] is None
    assert card["11"]["name"] == "Living room" and card["14"]["name"] == "14"
    assert card["11"]["x0"] < card["11"]["x1"] and card["11"]["outline"]
    empty = mp.MapData()
    assert empty.rooms_info({}) == ([], {})
    with pytest.raises(ValueError, match="no_regions"):
        empty.assign_room(1, 1, 11)
    assert empty.room_at(0, 0) is None and empty.learn_room(11) == []


def test_learn_room(view) -> None:
    m = calibrated(view)
    m.start_session()
    m.add_positions([(0.3 + (i % 40) * 0.1, 0.0 + (i // 40) * 0.3, 0.0, 1) for i in range(400)])
    assert m.learn_room(11) == [m.regions.near(*out_px(m, 2.0, 1.0)).index]
    assert 11 in m.room_learned
    regions, _card = m.rooms_info({11: "Living room"})
    assert any(r["learned"] for r in regions)
    m.start_session()
    m.add_positions([(2.0, 1.0, 0, 1)])
    assert m.learn_room(13) == []  # too few points
    m.assign_room(*out_px(m, 2.0, 1.0), 11)  # tapped: no longer learned
    assert 11 not in m.room_learned


# -- Output and storage ----------------------------------------------------------------------------------
def test_views_and_render(view) -> None:
    m = mp.MapData()
    info = m.info(docked=True)
    assert info["mode"] == "empty" and "calibration_points" not in info
    png = m.render(docked=True)
    assert Image.open(io.BytesIO(png)).size == (320, 200)
    m.learn_dock((0.0, 0.0))
    m.add_positions([(0.5, 0.5, 0.3, 1), (1.0, 0.5, 0.3, 1), (3.0, 0.5, 0.0, 1), (3.2, 0.5, 0.0, 1)])
    info = m.info(docked=False)
    assert info["mode"] == "trail" and "robot_px" in info and info["trail_points"] == 4
    assert m.render(docked=False) is m.render(docked=False)  # cached
    m.finish_session(real=True)
    assert m.render(docked=True)

    c = calibrated(view)
    c.set_dock_px(*out_px(c, -0.5, 0.0))
    c.add_positions([(1.0, 1.0, 0.0, 1), (1.5, 1.0, 0.0, 1)])
    info = c.info(docked=False)
    assert info["mode"] == "screenshot" and info["calibration"]["error_cm"] < 5 and "dock_px" in info
    assert c.render(docked=False) and c.render(docked=True)
    u = mp.MapData()
    u.set_background(view[1], {"crop": list(view[2])}, regions=view[4])
    assert u.info(docked=True)["mode"] == "screenshot_uncalibrated"
    assert u.render(docked=True)


def test_storage_roundtrip(view) -> None:
    m = calibrated(view)
    m.assign_room(*out_px(m, 2.0, 2.2), 11, learned=True)
    m.set_dock_px(5, 5)
    m.learn_dock((0.1, 0.1))
    m.add_positions([(1.0, 1.0, 0.0, 1), (1.5, 1.0, 0.0, 1)])
    m.finish_session(real=True, meta={"area": 2})
    data = m.to_dict()
    n = mp.MapData.from_dict(data)
    assert len(n.cal_points) == 4 and n.dock_px == m.dock_px and n.dock_hint == m.dock_hint
    assert n.room_points.keys() == m.room_points.keys() and 11 in n.room_learned
    assert len(n.last) == 2 and n.background_meta == data["background"]
    assert mp.MapData.from_dict(None).cal_points == []
    broken = mp.MapData.from_dict({"calibration": [["x"]], "rooms": {"x": {"points": [[1, 2]]}}})
    assert broken.cal_points == [] and broken.room_points == {}


# -- Drawing helpers and room segmentation details --------------------------------------------------------
def test_drawing_helpers() -> None:
    canvas = Image.new("RGBA", (40, 40))
    d = ImageDraw.Draw(canvas)
    mp._dashed(d, (0, 0), (0.5, 0), (255, 255, 255, 255), 1, 4)  # too short: nothing
    mp._dashed(d, (0, 0), (30, 0), (255, 255, 255, 255), 1, 4)
    assert canvas.getpixel((1, 0))[3] > 0
    mp._sprite(canvas, (-200, -200), 5, None, (0, 0, 0, 255))  # completely outside: nothing
    mp._sprite(canvas, (0, 39), 5, 0.5, (0, 0, 0, 255), bolt=True)  # partly outside
    assert canvas.getpixel((1, 38))[3] > 0


def test_segment_rooms_edge_cases(monkeypatch: pytest.MonkeyPatch) -> None:
    grey = mp.segment_rooms(Image.new("RGB", (60, 60), (200, 200, 200)))
    assert grey.regions == [] and grey.at(5, 5) is None
    # many tiny areas: only the 250 largest are kept
    img = Image.new("RGB", (340, 340), (240, 240, 240))
    d = ImageDraw.Draw(img)
    k = 0
    for y in range(17):
        for x in range(17):
            d.rectangle((x * 20, y * 20, x * 20 + 3 + (k % 3), y * 20 + 3), fill=(230, 60 + (k % 5) * 30, 60))
            k += 1
    rm = mp.segment_rooms(img, min_share=0.0)
    assert len(rm.regions) == 250
    assert rm.at(-5, 5) is None and rm.near(1000, 1000) is None
    first = rm.regions[0]
    assert rm.near(first.bbox[2] + 1, first.bbox[1] + 1, radius=2) is not None


def test_trace_deep_point_and_simplify() -> None:
    # U-shaped region: the eroded remainder is not convex
    sw = sh = 12
    labels = bytearray(sw * sh)
    for y in range(1, 11):
        for x in range(1, 11):
            if not (4 <= x <= 7 and y <= 7):
                labels[y * sw + x] = 1
    pix = [i for i, v in enumerate(labels) if v]
    cx, cy = mp._deep_point(labels, sw, sh, 1, (1, 1, 11, 11))
    assert labels[cy * sw + cx] == 1
    outline = mp._trace(labels, sw, sh, 1, pix)
    assert len(outline) >= 8
    # two squares touching only at a corner and joined by a frame: narrow spot in the contour
    labels2 = bytearray(sw * sh)
    for y in range(sh):
        for x in range(sw):
            if (2 <= x <= 4 and 2 <= y <= 4) or (5 <= x <= 7 and 5 <= y <= 7) or (x == 2 and 4 <= y <= 9) \
                    or (y == 9 and 2 <= x <= 7) or (x == 7 and 7 <= y <= 9):
                labels2[y * sw + x] = 1
    pix2 = [i for i, v in enumerate(labels2) if v]
    assert len(mp._trace(labels2, sw, sh, 1, pix2)) >= 4
    assert mp._simplify([(0, 0), (1, 0), (1, 1)], 1.0) == [(0, 0), (1, 0), (1, 1)]
    assert math.isclose(len(mp._simplify([(0, 0), (5, 0), (10, 0), (10, 10), (0, 10)], 1.0)), 4)


def test_room_mask_helpers(view) -> None:
    img, out, _crop, _mask, _regions = view
    mask = mp.room_pixels(out)
    assert mask.getbbox() is not None
    assert mp.background_colour(img) == pytest.approx((242, 243, 245), abs=8)


def test_prepare_view_compact_flat_keeps_background() -> None:
    """A flat that fills most of the map area must not turn the background into a room colour."""
    from PIL import Image, ImageDraw

    bg = (230, 234, 238)
    img = Image.new("RGB", (600, 1200), bg)
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 600, 120), fill=(255, 255, 255))
    d.rectangle((0, 1080, 600, 1200), fill=(255, 255, 255))
    d.rectangle((60, 300, 540, 760), fill=(131, 178, 255), outline=(102, 102, 102), width=6)
    d.rectangle((60, 760, 300, 900), fill=(255, 156, 101), outline=(102, 102, 102), width=6)
    out, _crop, _mask = mp.prepare_view(img)
    assert out.getpixel((2, 2)) == pytest.approx(bg, abs=8)
    assert out.getpixel((out.size[0] - 3, out.size[1] - 3)) == pytest.approx(bg, abs=8)
