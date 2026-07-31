"""Generate the V1 enclosure and mounting parts as dependency-free ASCII STL.

The models intentionally use simple printable solids.  Dimensions are loaded
from enclosure_params.json so a caliper pass can update the design without
rewriting the geometry.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

Vec3 = tuple[float, float, float]
Triangle = tuple[Vec3, Vec3, Vec3]


@dataclass
class Mesh:
    name: str
    triangles: list[Triangle] = field(default_factory=list)

    def add(self, other: "Mesh") -> "Mesh":
        self.triangles.extend(other.triangles)
        return self

    def translated(self, dx: float, dy: float, dz: float) -> "Mesh":
        return Mesh(
            self.name,
            [
                tuple((x + dx, y + dy, z + dz) for x, y, z in tri)
                for tri in self.triangles
            ],
        )

    def rotated_y(self, degrees: float) -> "Mesh":
        angle = math.radians(degrees)
        ca, sa = math.cos(angle), math.sin(angle)
        return Mesh(
            self.name,
            [
                tuple((x * ca + z * sa, y, -x * sa + z * ca) for x, y, z in tri)
                for tri in self.triangles
            ],
        )

    @property
    def bounds(self) -> tuple[Vec3, Vec3]:
        points = [p for tri in self.triangles for p in tri]
        return (
            tuple(min(p[i] for p in points) for i in range(3)),
            tuple(max(p[i] for p in points) for i in range(3)),
        )


def box(name: str, width: float, depth: float, height: float, center: Vec3) -> Mesh:
    cx, cy, cz = center
    x0, x1 = cx - width / 2, cx + width / 2
    y0, y1 = cy - depth / 2, cy + depth / 2
    z0, z1 = cz - height / 2, cz + height / 2
    v = [
        (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
        (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
    ]
    faces = [
        (0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7),
        (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5),
        (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7),
    ]
    return Mesh(name, [(v[a], v[b], v[c]) for a, b, c in faces])


def ring(
    name: str,
    outer_diameter: float,
    inner_diameter: float,
    height: float,
    center: Vec3,
    segments: int = 32,
) -> Mesh:
    cx, cy, cz = center
    ro, ri = outer_diameter / 2, inner_diameter / 2
    z0, z1 = cz - height / 2, cz + height / 2
    tris: list[Triangle] = []
    for i in range(segments):
        a0, a1 = 2 * math.pi * i / segments, 2 * math.pi * (i + 1) / segments
        o0 = (cx + ro * math.cos(a0), cy + ro * math.sin(a0))
        o1 = (cx + ro * math.cos(a1), cy + ro * math.sin(a1))
        i0 = (cx + ri * math.cos(a0), cy + ri * math.sin(a0))
        i1 = (cx + ri * math.cos(a1), cy + ri * math.sin(a1))
        tris.extend(
            [
                ((o0[0], o0[1], z0), (o1[0], o1[1], z0), (o1[0], o1[1], z1)),
                ((o0[0], o0[1], z0), (o1[0], o1[1], z1), (o0[0], o0[1], z1)),
                ((i1[0], i1[1], z0), (i0[0], i0[1], z0), (i0[0], i0[1], z1)),
                ((i1[0], i1[1], z0), (i0[0], i0[1], z1), (i1[0], i1[1], z1)),
                ((i0[0], i0[1], z1), (o0[0], o0[1], z1), (o1[0], o1[1], z1)),
                ((i0[0], i0[1], z1), (o1[0], o1[1], z1), (i1[0], i1[1], z1)),
                ((i1[0], i1[1], z0), (o1[0], o1[1], z0), (o0[0], o0[1], z0)),
                ((i1[0], i1[1], z0), (o0[0], o0[1], z0), (i0[0], i0[1], z0)),
            ]
        )
    return Mesh(name, tris)


def panel_with_rect_holes(
    name: str,
    width: float,
    depth: float,
    thickness: float,
    z_center: float,
    holes: Iterable[tuple[float, float, float, float]],
) -> Mesh:
    """Build a panel as non-overlapping cells around rectangular through holes."""
    holes = list(holes)
    xs = {-width / 2, width / 2}
    ys = {-depth / 2, depth / 2}
    for hx, hy, hw, hd in holes:
        xs.update((max(-width / 2, hx - hw / 2), min(width / 2, hx + hw / 2)))
        ys.update((max(-depth / 2, hy - hd / 2), min(depth / 2, hy + hd / 2)))
    xs, ys = sorted(xs), sorted(ys)
    result = Mesh(name)
    for x0, x1 in zip(xs, xs[1:]):
        for y0, y1 in zip(ys, ys[1:]):
            if x1 - x0 <= 1e-6 or y1 - y0 <= 1e-6:
                continue
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            inside_hole = any(
                abs(mx - hx) < hw / 2 and abs(my - hy) < hd / 2
                for hx, hy, hw, hd in holes
            )
            if not inside_hole:
                result.add(
                    box(
                        f"{name}_cell",
                        x1 - x0,
                        y1 - y0,
                        thickness,
                        ((x0 + x1) / 2, (y0 + y1) / 2, z_center),
                    )
                )
    return result


def segmented_wall_y(
    name: str,
    x: float,
    depth: float,
    thickness: float,
    height: float,
    z_center: float,
    openings: Iterable[tuple[float, float]],
) -> Mesh:
    bounds = [-depth / 2, depth / 2]
    for center, size in openings:
        bounds.extend((center - size / 2, center + size / 2))
    bounds = sorted(max(-depth / 2, min(depth / 2, v)) for v in bounds)
    result = Mesh(name)
    for y0, y1 in zip(bounds, bounds[1:]):
        mid = (y0 + y1) / 2
        if y1 - y0 > 1e-6 and not any(abs(mid - c) < s / 2 for c, s in openings):
            result.add(box(name, thickness, y1 - y0, height, (x, mid, z_center)))
    return result


def build_electronics_base(p: dict) -> Mesh:
    w, d, h = p["outer_width"], p["outer_depth"], p["base_height"]
    floor, wall = p["floor_thickness"], p["wall_thickness"]
    mesh = Mesh("electronics_base")
    strap_holes = [
        (-28, -18, 16, 4), (-28, 18, 16, 4),
        (0, -18, 16, 4), (0, 18, 16, 4),
        (28, -18, 16, 4), (28, 18, 16, 4),
    ]
    mesh.add(panel_with_rect_holes("base_floor", w, d, floor, floor / 2, strap_holes))
    side_z = floor + (h - floor) / 2
    mesh.add(segmented_wall_y("left_wall", -w / 2 + wall / 2, d, wall, h - floor, side_z,
                              [(-18, p["usb_opening_width"]), (18, p["usb_opening_width"])]))
    mesh.add(segmented_wall_y("right_wall", w / 2 - wall / 2, d, wall, h - floor, side_z,
                              [(0, p["power_opening_width"])]))
    mesh.add(box("front_wall", w - 2 * wall, wall, h - floor,
                 (0, -d / 2 + wall / 2, side_z)))
    # Rear wall is split into ribs to create passive ventilation.
    rib_w = 10.0
    for x in range(-45, 46, 15):
        mesh.add(box("rear_vent_rib", rib_w, wall, h - floor,
                     (float(x), d / 2 - wall / 2, side_z)))
    inset = p["corner_screw_inset"]
    for x in (-w / 2 + inset, w / 2 - inset):
        for y in (-d / 2 + inset, d / 2 - inset):
            mesh.add(ring("m3_boss", 8.0, p["m3_clearance"], h - floor,
                          (x, y, side_z)))
    # Two adhesive/foam mounting rails avoid assuming clone-board hole positions.
    mesh.add(box("mount_rail", 72, 4, 3, (0, -12, floor + 1.5)))
    mesh.add(box("mount_rail", 72, 4, 3, (0, 12, floor + 1.5)))
    return mesh


def build_lid(p: dict) -> Mesh:
    w, d, t = p["outer_width"], p["outer_depth"], p["lid_thickness"]
    inset, hole = p["corner_screw_inset"], p["m3_clearance"]
    holes = []
    for x in (-w / 2 + inset, w / 2 - inset):
        for y in (-d / 2 + inset, d / 2 - inset):
            holes.append((x, y, hole, hole))
    for x in (-30, -20, -10, 0, 10, 20, 30):
        holes.append((x, 0, 4, 34))
    lid = panel_with_rect_holes("electronics_lid", w, d, t, t / 2, holes)
    # Four locating tabs sit just inside the base walls.
    for x in (-w / 2 + 6, w / 2 - 6):
        lid.add(box("lid_tab", 3, 12, 4, (x, 0, -2)))
    for y in (-d / 2 + 6, d / 2 - 6):
        lid.add(box("lid_tab", 12, 3, 4, (0, y, -2)))
    return lid


def build_camera_cradle(p: dict) -> Mesh:
    w, d, t = p["plate_width"], p["plate_depth"], p["plate_thickness"]
    sx = p["strap_slot_offset_x"]
    holes = [
        (-sx, 0, p["strap_slot_width"], p["strap_slot_depth"]),
        (sx, 0, p["strap_slot_width"], p["strap_slot_depth"]),
        (0, -9, p["interface_slot_length"], p["interface_slot_width"]),
        (0, 9, p["interface_slot_length"], p["interface_slot_width"]),
    ]
    cradle = panel_with_rect_holes("camera_cradle", w, d, t, t / 2, holes)
    # Low lips stop a camera sliding while leaving the front view unobstructed.
    cradle.add(box("rear_lip", w, 3, 8, (0, d / 2 - 1.5, t + 4)))
    cradle.add(box("left_stop", 3, d, 8, (-w / 2 + 1.5, 0, t + 4)))
    cradle.add(box("right_stop", 3, d, 8, (w / 2 - 1.5, 0, t + 4)))
    return cradle


def build_pan_servo_mount(p: dict, servo: dict) -> Mesh:
    w, d, t = p["plate_width"], p["plate_depth"], p["plate_thickness"]
    pocket_w = servo["body_width"] + p["servo_pocket_clearance"]
    pocket_d = servo["body_depth"] + p["servo_pocket_clearance"]
    holes = [(0, 0, pocket_w, pocket_d)]
    inset, m3 = p["corner_screw_inset"], p["m3_clearance"]
    for x in (-w / 2 + inset, w / 2 - inset):
        for y in (-d / 2 + inset, d / 2 - inset):
            holes.append((x, y, m3, m3))
    mount = panel_with_rect_holes("pan_servo_mount", w, d, t, t / 2, holes)
    # Two low rails locate the servo flange without hiding the servo body.
    rail_y = pocket_d / 2 + 2
    mount.add(box("servo_flange_rail", servo["flange_width"] + 2, 3, 3,
                  (0, -rail_y, t + 1.5)))
    mount.add(box("servo_flange_rail", servo["flange_width"] + 2, 3, 3,
                  (0, rail_y, t + 1.5)))
    return mount


def build_cable_relief(p: dict) -> Mesh:
    bw, bd, bt = p["base_width"], p["base_depth"], p["base_thickness"]
    pw, ph, gap = p["prong_width"], p["prong_height"], p["cable_gap"]
    mesh = Mesh("cable_relief")
    mount_holes = [(-bw / 2 + 5, 0, 3.4, 3.4), (bw / 2 - 5, 0, 3.4, 3.4)]
    mesh.add(panel_with_rect_holes("relief_base", bw, bd, bt, bt / 2, mount_holes))
    offset = gap / 2 + pw / 2
    mesh.add(box("relief_prong", pw, bd, ph, (-offset, 0, bt + ph / 2)))
    mesh.add(box("relief_prong", pw, bd, ph, (offset, 0, bt + ph / 2)))
    mesh.add(box("relief_bridge", 2 * offset + pw, bd, 3, (0, 0, bt + ph + 1.5)))
    return mesh


def triangle_normal(tri: Triangle) -> Vec3:
    a, b, c = tri
    u = tuple(b[i] - a[i] for i in range(3))
    v = tuple(c[i] - a[i] for i in range(3))
    n = (
        u[1] * v[2] - u[2] * v[1],
        u[2] * v[0] - u[0] * v[2],
        u[0] * v[1] - u[1] * v[0],
    )
    length = math.sqrt(sum(x * x for x in n))
    return (0.0, 0.0, 0.0) if length == 0 else tuple(x / length for x in n)


def write_stl(mesh: Mesh, path: Path) -> None:
    with path.open("w", encoding="ascii", newline="\n") as f:
        f.write(f"solid {mesh.name}\n")
        for tri in mesh.triangles:
            nx, ny, nz = triangle_normal(tri)
            f.write(f"  facet normal {nx:.8g} {ny:.8g} {nz:.8g}\n    outer loop\n")
            for x, y, z in tri:
                f.write(f"      vertex {x:.8g} {y:.8g} {z:.8g}\n")
            f.write("    endloop\n  endfacet\n")
        f.write(f"endsolid {mesh.name}\n")


def mesh_preview_svg(
    meshes: list[tuple[Mesh, str]],
    path: Path,
    title: str = "桌面人脸跟踪监视器 V1 · 机械爆炸预览",
    legend: str = "蓝：电子舱底座　灰：上盖　橙：摄像头托架　绿：线缆减载件",
) -> None:
    raw_points = [
        ((x - y) * 0.82, (x + y) * 0.34 - z)
        for mesh, _ in meshes
        for tri in mesh.triangles
        for x, y, z in tri
    ]
    min_x = min(p[0] for p in raw_points)
    max_x = max(p[0] for p in raw_points)
    min_y = min(p[1] for p in raw_points)
    max_y = max(p[1] for p in raw_points)
    scale = min(650 / max(max_x - min_x, 1), 360 / max(max_y - min_y, 1))

    def project(point: Vec3) -> tuple[float, float]:
        x, y, z = point
        px, py = (x - y) * 0.82, (x + y) * 0.34 - z
        return (35 + (px - min_x) * scale, 78 + (py - min_y) * scale)

    faces = []
    for mesh, color in meshes:
        for tri in mesh.triangles:
            projected = [project(p) for p in tri]
            depth = sum(p[0] + p[1] + p[2] * 0.4 for p in tri) / 3
            faces.append((depth, projected, color))
    faces.sort(key=lambda item: item[0])
    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="720" height="520" viewBox="0 0 720 520">',
        '<rect width="720" height="520" fill="#111827"/>',
        f'<text x="28" y="38" fill="#f9fafb" font-family="Segoe UI, sans-serif" font-size="19">{title}</text>',
    ]
    for _, tri, color in faces:
        points = " ".join(f"{x:.1f},{y:.1f}" for x, y in tri)
        lines.append(f'<polygon points="{points}" fill="{color}" fill-opacity="0.78" stroke="#0f172a" stroke-opacity="0.24" stroke-width="0.25"/>')
    lines.extend([
        f'<text x="28" y="486" fill="#cbd5e1" font-family="Segoe UI, sans-serif" font-size="14">{legend}</text>',
        '<text x="28" y="508" fill="#94a3b8" font-family="Segoe UI, sans-serif" font-size="12">示意图仅用于结构检查；打印前以 STL 和实物卡尺尺寸为准。</text>',
        '</svg>',
    ])
    path.write_text("\n".join(lines), encoding="utf-8")


def build_mg90s_reference(p: dict, name: str = "mg90s_reference") -> Mesh:
    w, d, h = p["body_width"], p["body_depth"], p["body_height"]
    mesh = Mesh(name)
    mesh.add(box("servo_body", w, d, h, (0, 0, h / 2)))
    mesh.add(
        box(
            "servo_flange",
            p["flange_width"],
            d,
            p["flange_thickness"],
            (0, 0, h * 0.68),
        )
    )
    mesh.add(box("servo_output", 5.5, 5.5, 3.0, (w * 0.22, 0, h + 1.5)))
    return mesh


def build_system_reference(params: dict) -> list[tuple[Mesh, str]]:
    servo_p = params["mg90s_reference"]
    mount = build_pan_servo_mount(params["pan_servo_mount"], servo_p)
    pan_servo = build_mg90s_reference(servo_p, "pan_servo").translated(0, 0, 4)
    rotating_plate = box("pan_rotating_plate", 42, 30, 3, (0, 0, 36.5))
    left_arm = box("u_bracket_left", 3, 30, 37, (-25, 0, 55))
    right_arm = box("u_bracket_right", 3, 30, 37, (25, 0, 55))
    crossbar = box("u_bracket_crossbar", 53, 30, 3, (0, 0, 38))
    tilt_servo = (
        build_mg90s_reference(servo_p, "tilt_servo")
        .rotated_y(90)
        .translated(25, 0, 60)
    )
    cradle = build_camera_cradle(params["camera_cradle"]).translated(0, 0, 76)
    camera_body = box("camera_reference", 68, 24, 22, (0, 0, 91))
    camera_lens = box("camera_lens_reference", 13, 4, 13, (0, -14, 92))
    # Control electronics are intentionally separate from the compact moving head.
    electronics = build_electronics_base(params["electronics_case"]).translated(108, 0, 0)
    lid = build_lid(params["electronics_case"]).translated(108, 0, 27)
    return [
        (mount, "#334155"),
        (pan_servo, "#2563eb"),
        (rotating_plate, "#94a3b8"),
        (left_arm, "#94a3b8"),
        (right_arm, "#94a3b8"),
        (crossbar, "#94a3b8"),
        (tilt_servo, "#7c3aed"),
        (cradle, "#f59e0b"),
        (camera_body, "#1f2937"),
        (camera_lens, "#020617"),
        (electronics, "#0f766e"),
        (lid, "#cbd5e1"),
    ]


def validate(mesh: Mesh) -> dict:
    if not mesh.triangles:
        raise ValueError(f"{mesh.name}: empty mesh")
    zero_area = 0
    for tri in mesh.triangles:
        if not all(math.isfinite(v) for p in tri for v in p):
            raise ValueError(f"{mesh.name}: non-finite coordinate")
        if triangle_normal(tri) == (0.0, 0.0, 0.0):
            zero_area += 1
    if zero_area:
        raise ValueError(f"{mesh.name}: {zero_area} zero-area triangles")
    low, high = mesh.bounds
    return {
        "triangles": len(mesh.triangles),
        "bounds_min_mm": [round(v, 3) for v in low],
        "bounds_max_mm": [round(v, 3) for v in high],
        "size_mm": [round(high[i] - low[i], 3) for i in range(3)],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--params", type=Path, default=Path(__file__).with_name("enclosure_params.json"))
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("exports"))
    args = parser.parse_args()
    params = json.loads(args.params.read_text(encoding="utf-8"))
    args.output.mkdir(parents=True, exist_ok=True)

    base = build_electronics_base(params["electronics_case"])
    lid = build_lid(params["electronics_case"])
    cradle = build_camera_cradle(params["camera_cradle"])
    pan_mount = build_pan_servo_mount(
        params["pan_servo_mount"], params["mg90s_reference"]
    )
    relief = build_cable_relief(params["cable_relief"])
    parts = [base, lid, cradle, pan_mount, relief]
    manifest = {"model_version": params["model_version"], "parts": {}}
    for mesh in parts:
        write_stl(mesh, args.output / f"{mesh.name}.stl")
        manifest["parts"][mesh.name] = validate(mesh)

    exploded = [
        (base, "#2563eb"),
        (lid.translated(0, 0, 42), "#d1d5db"),
        (cradle.translated(0, 0, 78), "#f59e0b"),
        (relief.translated(0, 36, 82), "#22c55e"),
        (pan_mount.translated(0, -38, 78), "#334155"),
    ]
    preview_mesh = Mesh("assembly_exploded")
    for mesh, _ in exploded:
        preview_mesh.add(mesh)
    write_stl(preview_mesh, args.output / "assembly_exploded.stl")
    manifest["parts"]["assembly_exploded"] = validate(preview_mesh)
    mesh_preview_svg(exploded, args.output / "assembly_preview.svg")
    system_reference = build_system_reference(params)
    system_mesh = Mesh("system_layout_reference")
    for mesh, _ in system_reference:
        system_mesh.add(mesh)
    write_stl(system_mesh, args.output / "system_layout_reference.stl")
    manifest["parts"]["system_layout_reference"] = validate(system_mesh)
    mesh_preview_svg(
        system_reference,
        args.output / "system_layout_preview.svg",
        title="修正版：小长方体舵机云台 + 旁置控制盒",
        legend="蓝：底部水平舵机　紫：侧面俯仰舵机　黑：摄像头　青：旁置控制盒",
    )
    (args.output / "model_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    dimension_rows = [
        "# 自动生成尺寸清单",
        "",
        f"模型版本：`{params['model_version']}`",
        "",
        "| 零件 | X × Y × Z 包络（mm） | 三角面 | 用途 |",
        "|---|---:|---:|---|",
    ]
    purpose = {
        "electronics_base": "电子舱底座",
        "electronics_lid": "可拆上盖（Z 包含向下定位片）",
        "camera_cradle": "通用摄像头托架",
        "pan_servo_mount": "底部水平舵机安装底板",
        "cable_relief": "USB 线缆减载件",
        "assembly_exploded": "爆炸预览，不直接打印",
        "system_layout_reference": "含双 MG90S 与支架的整机参考，不直接打印",
    }
    for name, info in manifest["parts"].items():
        size = " × ".join(f"{v:g}" for v in info["size_mm"])
        dimension_rows.append(
            f"| `{name}` | {size} | {info['triangles']} | {purpose[name]} |"
        )
    dimension_rows.extend(
        [
            "",
            "> 包络是网格几何自动计算结果，不代表实物配合已验证。打印前仍需按 `../README.md` 复核。",
            "",
        ]
    )
    (args.output / "dimensions.md").write_text(
        "\n".join(dimension_rows), encoding="utf-8"
    )
    checksum_targets = sorted(
        list(args.output.glob("*.stl"))
        + list(args.output.glob("*.svg"))
        + [
            args.output / "model_manifest.json",
            args.output / "dimensions.md",
        ]
    )
    checksum_lines = []
    for target in checksum_targets:
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        checksum_lines.append(f"{digest}  {target.name}")
    (args.output / "checksums.sha256").write_text(
        "\n".join(checksum_lines) + "\n", encoding="ascii"
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
