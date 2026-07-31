"""Independent checks for generated V2 binary STL files and checksums."""

from __future__ import annotations

import hashlib
import json
import struct
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXPORTS = ROOT / "exports"


def inspect_binary_stl(path: Path) -> dict:
    data = path.read_bytes()
    if len(data) < 84:
        raise ValueError(f"{path.name}: file too short")
    triangles = struct.unpack_from("<I", data, 80)[0]
    expected = 84 + triangles * 50
    if len(data) != expected:
        raise ValueError(
            f"{path.name}: binary length {len(data)} != expected {expected}"
        )
    edges: Counter[tuple[tuple[float, ...], tuple[float, ...]]] = Counter()
    finite = True
    offset = 84
    for _ in range(triangles):
        values = struct.unpack_from("<12fH", data, offset)
        offset += 50
        verts = [
            tuple(round(float(v), 5) for v in values[3:6]),
            tuple(round(float(v), 5) for v in values[6:9]),
            tuple(round(float(v), 5) for v in values[9:12]),
        ]
        finite &= all(abs(v) < 1e9 for vertex in verts for v in vertex)
        for a, b in ((verts[0], verts[1]), (verts[1], verts[2]), (verts[2], verts[0])):
            edges[tuple(sorted((a, b)))] += 1
    non_two = sum(1 for count in edges.values() if count != 2)
    return {
        "triangles": triangles,
        "binary_length_ok": len(data) == expected,
        "finite_coordinates": finite,
        "edges_not_shared_exactly_twice": non_two,
        "watertight_by_edge_count": finite and non_two == 0,
    }


def main() -> None:
    report = {"stl": {}}
    for path in sorted(EXPORTS.glob("v2_*.stl")):
        result = inspect_binary_stl(path)
        if not result["watertight_by_edge_count"]:
            raise SystemExit(f"{path.name} failed: {result}")
        report["stl"][path.name] = result
    report_path = EXPORTS / "export_verification.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    targets = sorted(
        p
        for p in EXPORTS.rglob("*")
        if p.is_file()
        and p.name
        not in {"checksums.sha256", "generation_log.txt", "verification_log.txt"}
    )
    lines = []
    for path in targets:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        lines.append(f"{digest}  {path.relative_to(EXPORTS).as_posix()}")
    (EXPORTS / "checksums.sha256").write_text(
        "\n".join(lines) + "\n", encoding="ascii"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
