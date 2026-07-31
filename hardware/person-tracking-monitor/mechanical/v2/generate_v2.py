"""Generate the V2 face-tracking terminal enclosure.

Source of truth: dimensions.json
Geometry engine: manifold3d (watertight CSG)
Outputs: printable STL, OBJ reference, renders, dimensions and validation JSON.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import struct
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np

try:
    from manifold3d import Manifold
except ImportError:
    extra = os.environ.get("V2_CAD_PYTHONPATH")
    if extra:
        sys.path.insert(0, extra)
        from manifold3d import Manifold
    else:
        raise SystemExit(
            "manifold3d is required. Run: python -m pip install -r requirements.txt"
        )


ROOT = Path(__file__).resolve().parent
EXPORTS = ROOT / "exports"
RENDERS = EXPORTS / "renders"
P = json.loads((ROOT / "dimensions.json").read_text(encoding="utf-8"))
E = P["enclosure"]
H = P["hardware"]
C = P["mechanical_constraints"]


@dataclass
class Component:
    name: str
    solid: Manifold
    color: str
    alpha: float = 1.0


def union_all(solids: list[Manifold]) -> Manifold:
    result = Manifold()
    for solid in solids:
        result = result + solid
    return result


def rounded_box(w: float, d: float, h: float, r: float) -> Manifold:
    """Rounded XY rectangle extruded from Z=0."""
    r = max(0.01, min(r, w / 2, d / 2))
    pieces = [
        Manifold.cube((w - 2 * r, d, h), True).translate((0, 0, h / 2)),
        Manifold.cube((w, d - 2 * r, h), True).translate((0, 0, h / 2)),
    ]
    for x in (-w / 2 + r, w / 2 - r):
        for y in (-d / 2 + r, d / 2 - r):
            pieces.append(
                Manifold.cylinder(h, r, circular_segments=48).translate((x, y, 0))
            )
    return union_all(pieces)


def box(w: float, d: float, h: float, x=0.0, y=0.0, z=0.0) -> Manifold:
    return Manifold.cube((w, d, h), True).translate((x, y, z + h / 2))


def cylinder_z(diameter: float, height: float, x=0.0, y=0.0, z=0.0) -> Manifold:
    return Manifold.cylinder(
        height, diameter / 2, circular_segments=48
    ).translate((x, y, z))


def ring_z(outer: float, inner: float, height: float, x=0.0, y=0.0, z=0.0) -> Manifold:
    return cylinder_z(outer, height, x, y, z) - cylinder_z(inner, height + 2, x, y, z - 1)


def capsule_xy(length: float, width: float, height: float, x=0.0, y=0.0, z=0.0) -> Manifold:
    radius = width / 2
    straight = max(0.01, length - width)
    shape = box(straight, width, height, x, y, z)
    for dx in (-straight / 2, straight / 2):
        shape = shape + cylinder_z(width, height, x + dx, y, z)
    return shape


def flat_rounded_panel(w: float, h: float, t: float, r: float) -> Manifold:
    return rounded_box(w, h, t, r)


def to_front(panel: Manifold, y: float, z_center: float) -> Manifold:
    return panel.rotate((90, 0, 0)).translate((0, y, z_center))


def to_rear(panel: Manifold, y: float, z_center: float) -> Manifold:
    return panel.rotate((-90, 0, 0)).translate((0, y, z_center))


def vertical_cut(w: float, h: float, depth: float, r: float, y: float, z_center: float) -> Manifold:
    return to_front(flat_rounded_panel(w, h, depth, r), y, z_center)


def build_lower_chassis() -> Manifold:
    w, d, h = E["width_mm"], E["depth_mm"], E["body_height_mm"]
    wall, floor, radius = E["wall_mm"], E["floor_mm"], E["outer_radius_mm"]
    outer = rounded_box(w, d, h, radius)
    inner = rounded_box(
        w - 2 * wall,
        d - 2 * wall,
        h - floor + 2,
        radius - wall,
    ).translate((0, 0, floor))
    shell = outer - inner

    front_open = vertical_cut(w - 14, h - 10, wall + 5, 6, -d / 2 + 1, h / 2)
    rear_open = vertical_cut(w - 12, h - 14, wall + 5, 6, d / 2 + wall + 1, h / 2)
    shell = shell - front_open - rear_open

    # Internal slide rails for the electronics tray.
    rails = (
        box(7, d - 24, 3, -w / 2 + wall + 3.5, 0, 5)
        + box(7, d - 24, 3, w / 2 - wall - 3.5, 0, 5)
    )
    # Top cover ledges are continuous only on the long sides.
    ledges = (
        box(8, d - 20, 3, -w / 2 + wall + 4, 0, h - 4)
        + box(8, d - 20, 3, w / 2 - wall - 4, 0, h - 4)
    )
    # Rear top M3 bosses; screws remain on the back/top transition, not the front.
    bosses = ring_z(10, C["m3_heatset_hole_mm"], 12, -76, 48, h - 12)
    bosses += ring_z(10, C["m3_heatset_hole_mm"], 12, 76, 48, h - 12)
    bosses += box(11, 8, 12, -81, 48, h - 12)
    bosses += box(11, 8, 12, 81, 48, h - 12)

    # Side ventilation is high enough to avoid desk dust intake.
    vents = Manifold()
    for side in (-1, 1):
        x = side * (w / 2)
        for y in (-34, -17, 0, 17, 34):
            vents += box(wall + 6, 11, 3.2, x, y, 48)
    return shell + rails + ledges + bosses - vents


def build_top_deck() -> Manifold:
    w, d = E["width_mm"], E["depth_mm"]
    t, r = E["top_deck_mm"], E["outer_radius_mm"]
    deck = rounded_box(w - 2, d - 2, t, r - 1)
    # Two rear service screws, hidden from normal front view.
    for x in (-76, 76):
        deck -= cylinder_z(C["m3_clearance_mm"], t + 2, x, 48, -1)
        deck -= Manifold.cylinder(
            1.4, 3.2, 1.8, circular_segments=48
        ).translate((x, 48, t - 1.4))
    # Rear-top exhaust slots; front surface remains uninterrupted.
    for x in (-54, -36, -18, 18, 36, 54):
        deck -= capsule_xy(12, 3.2, t + 2, x, 42, -1)
    # Cable pass-through behind the PTZ, sized for USB plug + grommet.
    deck -= capsule_xy(22, 11, t + 2, 0, 28, -1)
    return deck


def build_ptz_plinth() -> Manifold:
    w = E["ptz_plinth_width_mm"]
    d = E["ptz_plinth_depth_mm"]
    h = E["ptz_plinth_height_mm"]
    plinth = rounded_box(w, d, h, 7)
    # Adjustable slots avoid inventing the Yahboom hole pattern.
    for x in (-23, 23):
        for y in (-19, 19):
            plinth -= capsule_xy(12, 4.2, h + 2, x, y, -1)
    plinth -= capsule_xy(22, 11, h + 2, 0, 25, -1)
    return plinth


def build_front_bezel() -> Manifold:
    w, h = E["width_mm"] - 4, E["body_height_mm"] - 4
    t = E["front_bezel_thickness_mm"]
    bezel = flat_rounded_panel(w, h, t, 8)
    visible_w, visible_h = H["st7920"]["visible_window_mm"]
    screen = rounded_box(
        visible_w + 2 * C["screen_edge_clearance_mm"],
        visible_h + 2 * C["screen_edge_clearance_mm"],
        t + 2,
        3,
    ).translate((0, 0, -1))
    bezel -= screen

    # Shallow rear pocket receives the display PCB without widening the front border.
    module_w, module_h, _ = H["st7920"]["module_mm"]
    pocket = rounded_box(module_w + 1, module_h + 1, 2.0, 3).translate((0, 0, t - 1.2))
    bezel -= pocket

    # Four nominal display bosses. Hole pattern remains flagged for caliper verification.
    hp_w, hp_h = H["st7920"]["mount_pattern_mm"]
    bosses = Manifold()
    for x in (-hp_w / 2, hp_w / 2):
        for y in (-hp_h / 2, hp_h / 2):
            bosses += ring_z(8, 2.8, 8, x, y, t - 0.5)
    return bezel + bosses


def build_front_bezel_visual() -> Manifold:
    """Cosmetic exterior only, avoiding hidden boss z-fighting in renders."""
    w, h = E["width_mm"] - 4, E["body_height_mm"] - 4
    t = E["front_bezel_thickness_mm"]
    bezel = flat_rounded_panel(w, h, t, 8)
    visible_w, visible_h = H["st7920"]["visible_window_mm"]
    return bezel - rounded_box(
        visible_w + 2 * C["screen_edge_clearance_mm"],
        visible_h + 2 * C["screen_edge_clearance_mm"],
        t + 2,
        3,
    ).translate((0, 0, -1))


def build_rear_panel() -> Manifold:
    w, h = E["width_mm"] - 12, E["body_height_mm"] - 14
    t = E["rear_panel_thickness_mm"]
    panel = flat_rounded_panel(w, h, t, 6)

    def rect_cut(x, y, rw, rh, rr=1.5):
        nonlocal panel
        panel -= rounded_box(rw, rh, t + 2, rr).translate((x, y, -1))

    # UNO USB-B, ESP32 USB, camera USB/grommet, 5V barrel, servo harness.
    rect_cut(-58, 8, 16, 14, 2)
    rect_cut(-27, 8, 14, 9, 2)
    rect_cut(3, 8, 17, 11, 2)
    panel -= cylinder_z(12.5, t + 2, 38, 8, -1)
    rect_cut(68, 8, 13, 9, 2)

    # Intake slots remain below the connectors and cannot be covered by plugs.
    for x in (-60, -40, -20, 0, 20, 40, 60):
        panel -= capsule_xy(14, 3.2, t + 2, x, -19, -1)

    # Four rear-only M3 service screws.
    for x in (-76, 76):
        for y in (-27, 27):
            panel -= cylinder_z(C["m3_clearance_mm"], t + 2, x, y, -1)
            panel -= Manifold.cylinder(
                1.2, 3.2, 1.8, circular_segments=48
            ).translate((x, y, t - 1.2))
    return panel


def build_internal_tray() -> Manifold:
    w, d, t = 166.0, 106.0, 3.0
    tray = rounded_box(w, d, t, 5)

    # Adjustable mounting slots, grouped around the three board zones.
    slot_groups = [
        (-45, 8, 64, 48),   # UNO
        (40, -22, 52, 24),  # ESP32
        (40, 24, 60, 22),   # PCA9685
    ]
    for cx, cy, bw, bd in slot_groups:
        for sx in (-bw / 2 + 6, bw / 2 - 6):
            for sy in (-bd / 2 + 5, bd / 2 - 5):
                tray -= capsule_xy(12, 3.6, t + 2, cx + sx, cy + sy, -1)

    # Cable tie slots along the rear wiring corridor.
    for x in (-60, -30, 0, 30, 60):
        tray -= capsule_xy(12, 3.6, t + 2, x, 45, -1)

    # Insulating rails provide 6 mm board clearance without assuming clone hole patterns.
    rails = Manifold()
    for cx, cy, bw, bd in slot_groups:
        rails += box(bw - 8, 3, 6, cx, cy - bd / 2 + 4, t)
        rails += box(bw - 8, 3, 6, cx, cy + bd / 2 - 4, t)
    return tray + rails


def build_cable_arch() -> Manifold:
    # Flat print orientation; assembly rotates it upright.
    outer = flat_rounded_panel(52, 58, 7, 20)
    inner = rounded_box(36, 42, 9, 16).translate((0, -1, -1))
    arch = outer - inner
    # Open the bottom of the inner loop and provide two M3 mounting feet.
    arch -= box(36, 15, 9, 0, -24, -1)
    for x in (-20, 20):
        arch -= cylinder_z(C["m3_clearance_mm"], 9, x, -24, -1)
    return arch


def build_print_parts() -> dict[str, Manifold]:
    return {
        "v2_lower_chassis": build_lower_chassis(),
        "v2_top_deck": build_top_deck(),
        "v2_ptz_plinth": build_ptz_plinth(),
        "v2_front_bezel": build_front_bezel(),
        "v2_rear_io_panel": build_rear_panel(),
        "v2_internal_tray": build_internal_tray(),
        "v2_usb_cable_arch": build_cable_arch(),
    }


def board_reference(w, d, h, x, y, z) -> Manifold:
    return rounded_box(w, d, h, 1.5).translate((x, y, z))


def build_assembled_components(exploded: bool = False) -> list[Component]:
    w, d, body_h = E["width_mm"], E["depth_mm"], E["body_height_mm"]
    parts = build_print_parts()
    front_shift = -35 if exploded else 0
    rear_shift = 35 if exploded else 0
    top_shift = 42 if exploded else 0
    tray_shift = (-18 if exploded else 0)

    front_part = parts["v2_front_bezel"] if exploded else build_front_bezel_visual()
    front = to_front(
        front_part,
        -d / 2 + front_shift,
        body_h / 2,
    )
    rear = to_rear(
        parts["v2_rear_io_panel"],
        d / 2 + rear_shift,
        body_h / 2,
    )
    deck = parts["v2_top_deck"].translate((0, 0, body_h + top_shift))
    plinth = parts["v2_ptz_plinth"].translate(
        (0, 0, body_h + E["top_deck_mm"] + top_shift)
    )
    tray_z = 6 + (16 if exploded else 0)
    tray = parts["v2_internal_tray"].translate((0, tray_shift, tray_z))
    arch = to_front(
        parts["v2_usb_cable_arch"],
        27,
        body_h + E["top_deck_mm"] + 34 + top_shift,
    )

    shell_alpha = 0.22 if exploded else 1.0
    components = [
        Component("lower chassis", parts["v2_lower_chassis"], "#303844", shell_alpha),
        Component("top deck", deck, "#3a4450"),
        Component("PTZ plinth", plinth, "#424d5b"),
        Component("front bezel", front, "#202833"),
        Component("rear I/O", rear, "#343e4a"),
        Component("electronics tray", tray, "#475569"),
        Component("USB cable arch", arch, "#343b45"),
    ]

    # Reference hardware on the tray. Heights include the 6 mm insulating rails.
    board_z = tray_z + 9
    uno = board_reference(68.6, 53.4, 2.0, -45, 8 + tray_shift, board_z)
    esp = board_reference(54.4, 28, 2.0, 40, -22 + tray_shift, board_z)
    pca = board_reference(62.5, 25.5, 2.0, 40, 24 + tray_shift, board_z)
    components += [
        Component("Arduino UNO", uno, "#2563eb"),
        Component("ESP32-S3", esp, "#7c3aed"),
        Component("PCA9685", pca, "#0d9488"),
    ]

    # Connector keep-out blocks are translucent and extend toward the rear panel.
    components += [
        Component("UNO USB keepout", box(18, 22, 18, -72, 38 + tray_shift, board_z), "#60a5fa", 0.28),
        Component("ESP USB keepout", box(14, 20, 12, 40, -43 + tray_shift, board_z), "#a78bfa", 0.28),
        Component("PCA terminal keepout", box(58, 18, 16, 40, 44 + tray_shift, board_z), "#2dd4bf", 0.25),
    ]

    # ST7920 reference module immediately behind the bezel.
    screen_module = to_front(
        flat_rounded_panel(93, 70, 2, 2),
        -d / 2 + 5 + front_shift,
        body_h / 2,
    )
    screen_glass = to_front(
        flat_rounded_panel(72, 40, 1.2, 2),
        -d / 2 - 4 + front_shift,
        body_h / 2,
    )
    components += [
        Component("ST7920 PCB", screen_module, "#166534"),
        Component("display glass", screen_glass, "#0f766e"),
    ]

    # Yahboom two-axis PTZ reference. Exact purchased-hole geometry remains pending.
    ptz_z = body_h + E["top_deck_mm"] + E["ptz_plinth_height_mm"] + top_shift
    pan_servo = rounded_box(23, 13, 29, 2).translate((0, 0, ptz_z))
    rotating_plate = rounded_box(54, 42, 3, 4).translate((0, 0, ptz_z + 29))
    u_left = box(3, 38, 40, -30, 0, ptz_z + 30)
    u_right = box(3, 38, 40, 30, 0, ptz_z + 30)
    tilt_servo = rounded_box(29, 13, 23, 2).rotate((0, 90, 0)).translate((30, 0, ptz_z + 43))
    camera = rounded_box(70, 25, 24, 4).translate((0, -1, ptz_z + 62))
    lens = cylinder_z(13, 8).rotate((90, 0, 0)).translate((0, -17, ptz_z + 74))
    components += [
        Component("pan servo", pan_servo, "#1d4ed8"),
        Component("rotating plate", rotating_plate, "#525a65"),
        Component("left bracket", u_left, "#626b76"),
        Component("right bracket", u_right, "#626b76"),
        Component("tilt servo", tilt_servo, "#6d28d9"),
        Component("camera", camera, "#263241"),
        Component("lens", lens, "#050b14"),
    ]
    return components


def motion_envelope_component() -> Component:
    body_h = E["body_height_mm"]
    start = body_h + E["top_deck_mm"] + E["ptz_plinth_height_mm"]
    envelope = Manifold.cylinder(86, 70, circular_segments=72).translate((0, 0, start))
    # The reference envelope is hollowed so the actual camera remains visible.
    envelope -= Manifold.cylinder(84, 67.5, circular_segments=72).translate((0, 0, start + 1))
    return Component("PTZ motion envelope", envelope, "#f59e0b", 0.10)


def fov_component() -> Component:
    body_h = E["body_height_mm"]
    lens_z = body_h + E["top_deck_mm"] + E["ptz_plinth_height_mm"] + 74
    pts = np.array(
        [
            [0, -18, lens_z],
            [-70, -170, lens_z - 48],
            [70, -170, lens_z - 48],
            [-70, -170, lens_z + 48],
            [70, -170, lens_z + 48],
        ],
        dtype=float,
    )
    return Component("camera field of view", Manifold.hull_points(pts), "#38bdf8", 0.055)


def mesh_arrays(solid: Manifold) -> tuple[np.ndarray, np.ndarray]:
    mesh = solid.to_mesh()
    return np.asarray(mesh.vert_properties[:, :3], dtype=float), np.asarray(mesh.tri_verts, dtype=np.int32)


def binary_stl_bytes(name: str, solid: Manifold) -> bytes:
    vertices, faces = mesh_arrays(solid)
    header = (f"Person Tracking Terminal V2 | {name}").encode("ascii")[:80].ljust(80, b" ")
    data = bytearray(header + struct.pack("<I", len(faces)))
    for face in faces:
        tri = vertices[face]
        normal = np.cross(tri[1] - tri[0], tri[2] - tri[0])
        length = float(np.linalg.norm(normal))
        if length:
            normal /= length
        values = [*normal.tolist(), *tri[0].tolist(), *tri[1].tolist(), *tri[2].tolist()]
        data.extend(struct.pack("<12fH", *values, 0))
    return bytes(data)


def write_obj(path: Path, components: list[Component]) -> None:
    lines = ["# Person Tracking Terminal V2 assembly reference"]
    vertex_offset = 1
    for component in components:
        vertices, faces = mesh_arrays(component.solid)
        lines.append(f"o {component.name.replace(' ', '_')}")
        for x, y, z in vertices:
            lines.append(f"v {x:.6f} {y:.6f} {z:.6f}")
        for a, b, c in faces:
            lines.append(f"f {a + vertex_offset} {b + vertex_offset} {c + vertex_offset}")
        vertex_offset += len(vertices)
    path.write_text("\n".join(lines) + "\n", encoding="ascii")


def hex_rgb(value: str) -> np.ndarray:
    value = value.lstrip("#")
    return np.array([int(value[i : i + 2], 16) / 255 for i in (0, 2, 4)])


def render_components(
    components: list[Component],
    path: Path,
    title: str,
    elev: float,
    azim: float,
    note: str,
    include_constraints: bool = False,
) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.font_manager as fm
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    base_draw = list(components)
    base_ids = {id(component) for component in base_draw}
    draw = list(base_draw)
    if include_constraints:
        draw += [motion_envelope_component(), fov_component()]

    fig = plt.figure(figsize=(12, 8), dpi=150, facecolor="#0b0f14")
    ax = fig.add_subplot(111, projection="3d", facecolor="#0b0f14")
    all_points = []
    framing_points = []
    render_triangles = []
    render_colors = []
    light = np.array([-0.25, -0.45, 0.86])
    light /= np.linalg.norm(light)

    for component in draw:
        if component.solid.is_empty():
            continue
        vertices, faces = mesh_arrays(component.solid)
        triangles = vertices[faces]
        all_points.append(vertices)
        if id(component) in base_ids:
            framing_points.append(vertices)
        normals = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
        lengths = np.linalg.norm(normals, axis=1)
        normals[lengths > 0] /= lengths[lengths > 0, None]
        intensity = np.clip(0.68 + 0.38 * (normals @ light), 0.48, 1.08)
        base = hex_rgb(component.color)
        colors = np.clip(base[None, :] * intensity[:, None] + 0.05, 0, 1)
        alpha = np.full((len(colors), 1), component.alpha)
        render_triangles.append(triangles)
        render_colors.append(np.hstack((colors, alpha)))

    # One global collection lets Matplotlib depth-sort every triangle together.
    # Separate collections caused hidden internal faces to bleed through the shell.
    collection = Poly3DCollection(
        np.concatenate(render_triangles, axis=0),
        facecolors=np.concatenate(render_colors, axis=0),
        edgecolors="none",
        linewidths=0,
        zsort="average",
    )
    ax.add_collection3d(collection)

    points = np.vstack(framing_points)
    mins, maxs = points.min(axis=0), points.max(axis=0)
    center = (mins + maxs) / 2
    span = max(maxs - mins) * 0.48
    ax.set_xlim(center[0] - span, center[0] + span)
    ax.set_ylim(center[1] - span, center[1] + span)
    ax.set_zlim(max(0, center[2] - span), center[2] + span)
    ax.set_box_aspect((1, 1, 1))
    ax.set_proj_type("ortho")
    ax.view_init(elev=elev, azim=azim)
    ax.set_axis_off()
    ax.set_position([0.01, 0.08, 0.98, 0.84])
    font_path = Path("C:/Windows/Fonts/msyh.ttc")
    font = fm.FontProperties(fname=str(font_path)) if font_path.exists() else None
    fig.text(
        0.04,
        0.94,
        title,
        color="#f8fafc",
        fontsize=18,
        weight="bold",
        fontproperties=font,
    )
    fig.text(
        0.04,
        0.035,
        note,
        color="#aab4c3",
        fontsize=10,
        fontproperties=font,
    )
    fig.savefig(path, facecolor=fig.get_facecolor(), bbox_inches="tight", pad_inches=0.18)
    plt.close(fig)


def render_components_raster(
    components: list[Component],
    path: Path,
    title: str,
    elev: float,
    azim: float,
    note: str,
    include_constraints: bool = False,
    exploded_wireframe: bool = False,
) -> None:
    """Orthographic software renderer with a real per-pixel Z buffer."""
    from PIL import Image, ImageDraw, ImageFont

    width, height = 1400, 900
    top_margin, bottom_margin, side_margin = 105, 80, 55
    background = np.array([11, 15, 20], dtype=np.uint8)
    pixels = np.empty((height, width, 3), dtype=np.uint8)
    pixels[:] = background
    zbuffer = np.full((height, width), -np.inf, dtype=np.float32)

    er, ar = math.radians(elev), math.radians(azim)
    camera_dir = np.array(
        [math.cos(er) * math.cos(ar), math.cos(er) * math.sin(ar), math.sin(er)],
        dtype=float,
    )
    camera_dir /= np.linalg.norm(camera_dir)
    world_up = np.array([0.0, 0.0, 1.0])
    right = np.cross(world_up, camera_dir)
    if np.linalg.norm(right) < 1e-6:
        right = np.array([1.0, 0.0, 0.0])
    right /= np.linalg.norm(right)
    up = np.cross(camera_dir, right)
    up /= np.linalg.norm(up)

    opaque = [
        c
        for c in components
        if not (exploded_wireframe and c.name == "lower chassis")
    ]
    framing = np.vstack([mesh_arrays(c.solid)[0] for c in opaque])
    projected_x = framing @ right
    projected_y = framing @ up
    min_x, max_x = float(projected_x.min()), float(projected_x.max())
    min_y, max_y = float(projected_y.min()), float(projected_y.max())
    usable_w = width - 2 * side_margin
    usable_h = height - top_margin - bottom_margin
    scale = min(usable_w / max(max_x - min_x, 1), usable_h / max(max_y - min_y, 1)) * 0.90
    center_x = (min_x + max_x) / 2
    center_y = (min_y + max_y) / 2

    def project(points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        sx = width / 2 + (points @ right - center_x) * scale
        sy = top_margin + usable_h / 2 - (points @ up - center_y) * scale
        depth = points @ camera_dir
        return np.column_stack((sx, sy)), depth

    light = np.array([-0.25, -0.55, 0.80], dtype=float)
    light /= np.linalg.norm(light)
    triangles_to_draw = []
    for component in opaque:
        vertices, faces = mesh_arrays(component.solid)
        for face in faces:
            tri3 = vertices[face]
            normal = np.cross(tri3[1] - tri3[0], tri3[2] - tri3[0])
            length = float(np.linalg.norm(normal))
            if length < 1e-10:
                continue
            normal /= length
            if float(normal @ camera_dir) <= 0.0001:
                continue
            tri2, depth = project(tri3)
            intensity = float(np.clip(0.62 + 0.42 * (normal @ light), 0.42, 1.05))
            color = np.clip(hex_rgb(component.color) * intensity + 0.055, 0, 1)
            triangles_to_draw.append((float(depth.mean()), tri2, depth, (color * 255).astype(np.uint8)))

    # Raster order is irrelevant for opaque geometry, but near-to-far improves cache locality.
    triangles_to_draw.sort(key=lambda item: item[0], reverse=True)
    for _, tri, depths, color in triangles_to_draw:
        min_px = max(side_margin, int(math.floor(tri[:, 0].min())))
        max_px = min(width - side_margin - 1, int(math.ceil(tri[:, 0].max())))
        min_py = max(top_margin, int(math.floor(tri[:, 1].min())))
        max_py = min(height - bottom_margin - 1, int(math.ceil(tri[:, 1].max())))
        if min_px > max_px or min_py > max_py:
            continue
        x0, y0 = tri[0]
        x1, y1 = tri[1]
        x2, y2 = tri[2]
        denom = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(denom) < 1e-8:
            continue
        xs = np.arange(min_px, max_px + 1, dtype=np.float32) + 0.5
        ys = np.arange(min_py, max_py + 1, dtype=np.float32) + 0.5
        grid_x, grid_y = np.meshgrid(xs, ys)
        a = ((y1 - y2) * (grid_x - x2) + (x2 - x1) * (grid_y - y2)) / denom
        b = ((y2 - y0) * (grid_x - x2) + (x0 - x2) * (grid_y - y2)) / denom
        c = 1.0 - a - b
        inside = (a >= -1e-5) & (b >= -1e-5) & (c >= -1e-5)
        if not inside.any():
            continue
        depth_values = a * depths[0] + b * depths[1] + c * depths[2]
        zregion = zbuffer[min_py : max_py + 1, min_px : max_px + 1]
        update = inside & (depth_values > zregion)
        if update.any():
            zregion[update] = depth_values[update]
            region = pixels[min_py : max_py + 1, min_px : max_px + 1]
            region[update] = color

    image = Image.fromarray(pixels, mode="RGB")
    draw = ImageDraw.Draw(image, "RGBA")

    def draw_polyline(points3: np.ndarray, fill, line_width=2, closed=False):
        pts2, _ = project(points3)
        pts = [(float(x), float(y)) for x, y in pts2]
        if closed and pts:
            pts.append(pts[0])
        draw.line(pts, fill=fill, width=line_width, joint="curve")

    if include_constraints:
        start = E["body_height_mm"] + E["top_deck_mm"] + E["ptz_plinth_height_mm"]
        theta = np.linspace(0, 2 * math.pi, 96, endpoint=False)
        for z in (start, start + 86):
            ring = np.column_stack((70 * np.cos(theta), 70 * np.sin(theta), np.full_like(theta, z)))
            draw_polyline(ring, (245, 158, 11, 120), 2, True)
        for angle in (0, math.pi / 2, math.pi, 3 * math.pi / 2):
            line = np.array(
                [
                    [70 * math.cos(angle), 70 * math.sin(angle), start],
                    [70 * math.cos(angle), 70 * math.sin(angle), start + 86],
                ]
            )
            draw_polyline(line, (245, 158, 11, 90), 2)
        lens_z = start + 74
        lens = np.array([0, -18, lens_z])
        far = np.array(
            [
                [-70, -170, lens_z - 48],
                [70, -170, lens_z - 48],
                [70, -170, lens_z + 48],
                [-70, -170, lens_z + 48],
            ]
        )
        for corner in far:
            draw_polyline(np.vstack((lens, corner)), (56, 189, 248, 90), 2)
        draw_polyline(far, (56, 189, 248, 90), 2, True)

    if exploded_wireframe:
        w, d, h = E["width_mm"], E["depth_mm"], E["body_height_mm"]
        corners = np.array(
            [
                [-w / 2, -d / 2, 0], [w / 2, -d / 2, 0],
                [w / 2, d / 2, 0], [-w / 2, d / 2, 0],
                [-w / 2, -d / 2, h], [w / 2, -d / 2, h],
                [w / 2, d / 2, h], [-w / 2, d / 2, h],
            ]
        )
        for a, b in (
            (0, 1), (1, 2), (2, 3), (3, 0),
            (4, 5), (5, 6), (6, 7), (7, 4),
            (0, 4), (1, 5), (2, 6), (3, 7),
        ):
            draw_polyline(corners[[a, b]], (148, 163, 184, 100), 2)

    title_font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 34)
    note_font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 18)
    draw.text((34, 24), title, font=title_font, fill=(248, 250, 252, 255))
    draw.text((34, height - 52), note, font=note_font, fill=(170, 180, 195, 255))
    image.save(path)


def validate_solid(name: str, solid: Manifold) -> dict:
    status = str(solid.status())
    vertices, faces = mesh_arrays(solid)
    edge_counts: Counter[tuple[int, int]] = Counter()
    for a, b, c in faces:
        edge_counts[tuple(sorted((int(a), int(b))))] += 1
        edge_counts[tuple(sorted((int(b), int(c))))] += 1
        edge_counts[tuple(sorted((int(c), int(a))))] += 1
    non_two = sum(1 for value in edge_counts.values() if value != 2)
    mins = vertices.min(axis=0)
    maxs = vertices.max(axis=0)
    result = {
        "status": status,
        "triangles": int(len(faces)),
        "vertices": int(len(vertices)),
        "volume_mm3": round(float(solid.volume()), 3),
        "surface_area_mm2": round(float(solid.surface_area()), 3),
        "bounds_min_mm": [round(float(v), 3) for v in mins],
        "bounds_max_mm": [round(float(v), 3) for v in maxs],
        "size_mm": [round(float(v), 3) for v in maxs - mins],
        "edges_not_shared_exactly_twice": non_two,
        "watertight_2_manifold": status.endswith("NoError") and non_two == 0,
    }
    if not result["watertight_2_manifold"] or result["volume_mm3"] <= 0:
        raise RuntimeError(f"{name} failed manifold validation: {result}")
    return result


def write_reports(validation: dict) -> None:
    (EXPORTS / "validation_report.json").write_text(
        json.dumps(validation, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    rows = [
        "# V2 关键尺寸与实体检查",
        "",
        f"版本：`{P['version']}`",
        "",
        "| 打印件 | X × Y × Z（mm） | 三角面 | 体积（cm³） | 二流形 |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, info in validation["parts"].items():
        size = " × ".join(f"{v:g}" for v in info["size_mm"])
        rows.append(
            f"| `{name}` | {size} | {info['triangles']} | "
            f"{info['volume_mm3'] / 1000:.1f} | {'是' if info['watertight_2_manifold'] else '否'} |"
        )
    rows += [
        "",
        "## 机械约束",
        "",
        f"- 壁厚：{E['wall_mm']} mm；底厚：{E['floor_mm']} mm；顶盖：{E['top_deck_mm']} mm。",
        f"- 装配间隙：{E['fit_clearance_mm']} mm；M3 通孔：{C['m3_clearance_mm']} mm。",
        f"- 板底绝缘高度：至少 {C['minimum_insulating_standoff_mm']} mm。",
        f"- 板间净距：至少 {C['minimum_board_separation_mm']} mm。",
        f"- 连接器拔插空间：至少 {C['minimum_connector_pull_space_mm']} mm。",
        f"- 摄像头 USB 动态弯曲半径设计目标：至少 {C['minimum_usb_dynamic_bend_radius_mm']} mm。",
        "",
        "## 证据边界",
        "",
        "- `watertight_2_manifold=是` 表示生成网格封闭且每条边恰好被两个三角面共享。",
        "- 尚未完成切片器逐层预览、首件打印或实物配合；不能据此标记为 hardware_fit_verified。",
        "- `dimensions.json` 中标记 pending_caliper 的尺寸必须在首件前复核。",
        "",
    ]
    (EXPORTS / "DIMENSIONS_AND_VALIDATION.md").write_text(
        "\n".join(rows), encoding="utf-8"
    )


def write_checksums() -> None:
    targets = sorted(
        [
            p
            for p in EXPORTS.rglob("*")
            if p.is_file()
            and p.name
            not in {"checksums.sha256", "generation_log.txt", "verification_log.txt"}
        ]
    )
    lines = []
    for path in targets:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        lines.append(f"{digest}  {path.relative_to(EXPORTS).as_posix()}")
    (EXPORTS / "checksums.sha256").write_text(
        "\n".join(lines) + "\n", encoding="ascii"
    )


def main() -> None:
    EXPORTS.mkdir(parents=True, exist_ok=True)
    RENDERS.mkdir(parents=True, exist_ok=True)
    parts = build_print_parts()
    validation = {
        "version": P["version"],
        "engine": "manifold3d",
        "parts": {},
    }
    for name, solid in parts.items():
        validation["parts"][name] = validate_solid(name, solid)
        (EXPORTS / f"{name}.stl").write_bytes(binary_stl_bytes(name, solid))

    assembled = build_assembled_components(False)
    exploded = build_assembled_components(True)
    write_obj(EXPORTS / "v2_assembly_reference.obj", assembled)

    render_components_raster(
        assembled,
        RENDERS / "01_front.png",
        "V2 正面｜嵌入式 ST7920 与隐藏式前框",
        6,
        -90,
        "正面无外露螺钉；屏幕模块从内部固定。橙色线框为云台运动边界。",
        include_constraints=True,
    )
    render_components_raster(
        assembled,
        RENDERS / "02_side.png",
        "V2 侧面｜低重心主机与云台活动余量",
        8,
        0,
        "主机与云台共用顶部基准；USB 导向弧位于云台后侧，不进入镜头视野。",
        include_constraints=True,
    )
    render_components_raster(
        assembled,
        RENDERS / "03_rear.png",
        "V2 背面｜集中 I/O、散热与检修",
        8,
        90,
        "从左到右：UNO USB、ESP32 USB、摄像头 USB、5V 圆口、舵机线；下排为进气槽。",
    )
    render_components_raster(
        exploded,
        RENDERS / "04_exploded_internal.png",
        "V2 爆炸与内部布局｜UNO、ESP32、PCA 全部纳入",
        24,
        -58,
        "蓝：UNO；紫：ESP32-S3；青：PCA9685。浅色块表示连接器插拔空间。",
        exploded_wireframe=True,
    )
    render_components_raster(
        assembled,
        RENDERS / "00_hero.png",
        "V2 黑色桌面人脸跟踪终端",
        22,
        -52,
        "独立 V2；V1 完整保留。当前为可审查工程模型，实物孔位仍按最小测量清单复核。",
        include_constraints=False,
    )
    write_reports(validation)
    write_checksums()
    print(json.dumps(validation, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
