# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""`cad2ascope build` on every fixture, checked against the independent oracle (expected.json) and golden files.

Set CAD2ASCOPE_UPDATE_GOLDEN=1 to rewrite tests/golden/<fixture>/config.json after an intended change, then review
the diff before committing.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import struct
from pathlib import Path

import numpy as np
import pytest
import trimesh
import yaml

from ascope_reference import component_world, config_object
from cad2ascope.build import build
from cad2ascope.errors import CadError
from cad2ascope.meshes import glb_bytes, load_mesh_file
from cad2ascope.reduce import OutMesh
from cad2ascope.render import load_glb
from test_fixtures import FIXTURES, INDEX, VALID, _link_frames, robot_from_world

GOLDEN = Path(__file__).resolve().parent / "golden"
INVALID = [f for f in INDEX if not f["valid"]]


def run_build(name: str, out: Path, config: Path | None = None):
    return build(FIXTURES / f"{name}.zip", config or FIXTURES / name / "advantagescope.yaml", out, repo_root=out)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("assets")
    return {name: run_build(name, out) for name in VALID}


def glb_json(path: Path) -> dict:
    data = path.read_bytes()
    assert data[:4] == b"glTF"
    n = struct.unpack("<I", data[12:16])[0]
    return json.loads(data[20 : 20 + n])


@pytest.mark.parametrize("name", VALID)
def test_config_json_matches_golden(name, built):
    actual = json.loads((built[name].folder / "config.json").read_text(encoding="utf-8"))
    golden = GOLDEN / name / "config.json"
    if os.environ.get("CAD2ASCOPE_UPDATE_GOLDEN"):
        golden.parent.mkdir(parents=True, exist_ok=True)
        golden.write_text(json.dumps(actual, indent=2) + "\n", encoding="utf-8", newline="\n")
    assert golden.is_file(), f"no golden file yet; run with CAD2ASCOPE_UPDATE_GOLDEN=1 and review {golden}"
    assert actual == json.loads(golden.read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", VALID)
def test_glb_files_match_golden(name, built):
    """The .glb bytes, so CI on Linux and Windows fails if they drift from the macOS build the hashes came from."""
    actual = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(built[name].folder.glob("model*.glb"))}
    golden = GOLDEN / name / "glb.sha256.json"
    if os.environ.get("CAD2ASCOPE_UPDATE_GOLDEN"):
        golden.parent.mkdir(parents=True, exist_ok=True)
        golden.write_text(json.dumps(actual, indent=2) + "\n")
    assert golden.is_file(), f"no golden file yet; run with CAD2ASCOPE_UPDATE_GOLDEN=1 and review {golden}"
    assert actual == json.loads(golden.read_text())


def test_glb_bytes_do_not_depend_on_triangle_order():
    """The same triangles in any vertex or face order write the same file (trimesh's order varies by platform)."""
    from cad2ascope.meshes import glb_bytes
    from cad2ascope.reduce import CREASE_ANGLE

    sphere = trimesh.graph.smooth_shade(trimesh.creation.icosphere(subdivisions=2), angle=CREASE_ANGLE)
    box = trimesh.creation.box(extents=[0.1, 0.2, 0.3])
    rng = np.random.default_rng(1076)

    def shuffled(mesh):
        perm = rng.permutation(len(mesh.vertices))
        faces = np.argsort(perm)[mesh.faces][rng.permutation(len(mesh.faces))]
        faces = np.roll(faces, int(rng.integers(3)), axis=1)  # a rotation keeps each triangle's winding
        return trimesh.Trimesh(mesh.vertices[perm], faces, process=False)

    def part(mesh, name):
        return type("P", (), {"name": name, "mesh": mesh, "color": (200, 120, 0, 255)})()

    for mesh in (sphere, box):
        reference = glb_bytes([part(mesh, "p")])
        for _ in range(3):
            assert glb_bytes([part(shuffled(mesh), "p")]) == reference


@pytest.mark.parametrize("name", VALID)
def test_origin_flip_matches_oracle(name, built):
    exp = json.loads((FIXTURES / name / "expected.json").read_text(encoding="utf-8"))
    result = built[name]
    assert result.model.origin_flipped == exp["origin_flipped"]
    manifest = json.loads((result.folder / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["origin_flipped"] == exp["origin_flipped"]
    report = (result.folder / "report.md").read_text(encoding="utf-8")
    assert ("turned the robot frame over" in report) == exp["origin_flipped"]
    # The flip is a note, never a warning.
    assert not any("turned the robot frame over" in w for w in result.warnings)
    too_close = [w for w in result.warnings if "blue Z arrow pointing up" in w]
    assert bool(too_close) == exp["origin_too_close_to_call"]


@pytest.mark.parametrize("entry", [f for f in INDEX if f.get("expect_warning_mentions")], ids=lambda f: f["name"])
def test_expected_warnings(entry, built):
    assert any(entry["expect_warning_mentions"] in w for w in built[entry["name"]].warnings)


def test_flipped_origin_builds_the_same_robot_as_upright(built):
    """single_revolute with ascope_origin turned over must give the same components, T0s and config, to 1e-9."""
    up, flipped = built["single_revolute"], built["flipped_origin"]
    assert flipped.model.origin_flipped and not up.model.origin_flipped
    assert [c.joint.name for c in up.model.components] == [c.joint.name for c in flipped.model.components]
    for a, b in zip(up.model.components, flipped.model.components, strict=True):
        np.testing.assert_allclose(a.T0, b.T0, atol=1e-9)
    for link in up.model.robot.links:
        if link == "ascope_origin":  # the connector itself is the frame that was turned over
            continue
        np.testing.assert_allclose(up.model.link_pose(link), flipped.model.link_pose(link), atol=1e-9)

    def same(a, b, path="config"):
        if isinstance(a, dict):
            assert a.keys() == b.keys(), path
            for k in a:
                if k != "name":
                    same(a[k], b[k], f"{path}.{k}")
        elif isinstance(a, list):
            assert len(a) == len(b), path
            for i, (x, y) in enumerate(zip(a, b, strict=True)):
                same(x, y, f"{path}[{i}]")
        elif isinstance(a, float | int) and not isinstance(a, bool):
            assert b == pytest.approx(a, abs=1e-9), path
        else:
            assert a == b, path

    same(
        json.loads((up.folder / "config.json").read_text(encoding="utf-8")),
        json.loads((flipped.folder / "config.json").read_text(encoding="utf-8")),
    )


@pytest.mark.parametrize("name", VALID)
def test_components_match_oracle(name, built):
    exp = json.loads((FIXTURES / name / "expected.json").read_text(encoding="utf-8"))
    result = built[name]
    assert [c.joint.name for c in result.model.components] == [c["joint"] for c in exp["components"]]
    assert sorted(j.name for j in result.model.frozen) == exp["frozen_joints"]
    cfg = json.loads((result.folder / "config.json").read_text(encoding="utf-8"))
    assert cfg["rotations"] == [] and cfg["position"] == [0.0, 0.0, 0.0]
    for comp, e in zip(cfg["components"], exp["components"], strict=True):
        # What AdvantageScope rebuilds from the written numbers must equal the oracle's inverse(T0).
        np.testing.assert_allclose(
            config_object(comp["zeroedRotations"], comp["zeroedPosition"]), e["zeroed"], atol=1e-8
        )
    for comp, e in zip(result.model.components, exp["components"], strict=True):
        np.testing.assert_allclose(comp.T0, e["T0"], atol=1e-9)


@pytest.mark.parametrize("name", VALID)
def test_cameras_and_frames_match_oracle(name, built):
    exp = json.loads((FIXTURES / name / "expected.json").read_text(encoding="utf-8"))
    result = built[name]
    cfg = json.loads((result.folder / "config.json").read_text(encoding="utf-8"))
    assert [c["name"] for c in cfg["cameras"]] == [c.name for c in result.cameras]
    assert {c["name"] for c in cfg["cameras"]} == set(exp["cameras"])
    for cam in cfg["cameras"]:
        np.testing.assert_allclose(
            config_object(cam["rotations"], cam["position"]), exp["cameras"][cam["name"]], atol=1e-8
        )
    assert {f.name: f.T for f in result.frames}.keys() == exp["frames"].keys()
    for f in result.frames:
        np.testing.assert_allclose(f.T, exp["frames"][f.name], atol=1e-9)


@pytest.mark.parametrize("name", VALID)
def test_every_mesh_is_where_the_urdf_puts_it(name, built):
    """Before reduction, each link's box is centered where FK of robot.urdf says, in its group."""
    from cad2ascope.export import load_export
    from cad2ascope.meshes import place_groups

    model = built[name].model
    world = _link_frames(FIXTURES / name / "robot.urdf")
    rfw = robot_from_world(name, world, model.config.robot.origin_frame)
    with load_export(FIXTURES / f"{name}.zip") as export:
        groups = place_groups(model, export)
    expected_files = {"model.glb": model.base_links} | {c.file: c.links for c in model.components}
    assert {g.file: g.links for g in groups} == expected_files
    for group in groups:
        by_name = {p.name: p for p in group.parts}
        for link in group.links:
            visuals = model.robot.links[link].visuals
            if not visuals:
                continue
            center_local = visuals[0].origin[:3, 3]
            expected = (rfw @ world[link] @ np.append(center_local, 1.0))[:3]
            np.testing.assert_allclose(by_name[link].mesh.bounds.mean(axis=0), expected, atol=1e-6)


@pytest.mark.parametrize("name", VALID)
def test_output_files_cover_their_placed_parts(name, built):
    """After merging by color, welding and re-shading, each .glb spans exactly what its placed parts did."""
    from cad2ascope.export import load_export
    from cad2ascope.meshes import place_groups

    result = built[name]
    with load_export(FIXTURES / f"{name}.zip") as export:
        groups = place_groups(result.model, export)
    for group in groups:
        scene = trimesh.load(result.folder / group.file, force="scene")
        lo = np.min([p.mesh.bounds[0] for p in group.parts], axis=0)
        hi = np.max([p.mesh.bounds[1] for p in group.parts], axis=0)
        np.testing.assert_allclose(scene.bounds, [lo, hi], atol=1e-6)


@pytest.mark.parametrize("name", VALID)
def test_components_line_up_with_base_when_t0_is_published(name, built):
    """PLAN §6.4: publishing T0 for every component draws each mesh exactly where it was exported (B3)."""
    result = built[name]
    cfg = json.loads((result.folder / "config.json").read_text(encoding="utf-8"))
    robot_pose = np.eye(4)
    robot_pose[:3, 3] = [3.0, -1.0, 0.0]  # anywhere on the field
    for comp in result.model.components:
        world = component_world(robot_pose, comp.T0, cfg, comp.index)
        np.testing.assert_allclose(world, robot_pose, atol=1e-8)


@pytest.mark.parametrize("name", VALID)
def test_glb_files_render_in_advantagescope(name, built):
    """B6: every primitive has normals and a material with a base color, or AdvantageScope drops or greys it."""
    result = built[name]
    files = ["model.glb"] + [c.file for c in result.model.components]
    assert sorted(p.name for p in result.folder.glob("*.glb")) == sorted(files)
    for file in files:
        g = glb_json(result.folder / file)
        for mesh in g.get("meshes", []):
            for prim in mesh["primitives"]:
                assert "NORMAL" in prim["attributes"], (file, mesh.get("name"))
                assert "COLOR_0" not in prim["attributes"]
                mat = g["materials"][prim["material"]]
                assert len(mat["pbrMetallicRoughness"]["baseColorFactor"]) == 4


def srgb(light: float) -> float:
    """Linear light as an sRGB channel, 0..255: what AdvantageScope does to show a color."""
    return 255 * (light * 12.92 if light <= 0.0031308 else 1.055 * light ** (1 / 2.4) - 0.055)


def test_fixture_colors_survive(built):
    """The file holds linear light, which AdvantageScope turns back into the color picked in CAD."""
    path = built["single_revolute"].folder / "model_0.glb"
    (material,) = glb_json(path)["materials"]
    color = material["pbrMetallicRoughness"]["baseColorFactor"]
    np.testing.assert_allclose(color, [0.715693501, 0.187820772, 0, 1], atol=1e-8)  # not 220/255, 120/255
    np.testing.assert_allclose([srgb(c) for c in color[:3]], [220, 120, 0], atol=1e-4)
    assert material["name"] == "color_dc7800ff"
    np.testing.assert_allclose(load_glb(path)[0].color, np.array([220, 120, 0, 255]) / 255)  # the previews


def test_every_shade_is_written_exactly(tmp_path):
    """Dark colors too: 8 bits of linear light would merge most of them. Alpha is not a color, so it is unchanged."""
    box = trimesh.creation.box()
    shades = [OutMesh(f"s{v}", box, (v, v, v, 128 if v == 55 else 255), False) for v in range(256)]
    path = tmp_path / "model.glb"
    path.write_bytes(glb_bytes(shades))
    written = {m["name"]: m["pbrMetallicRoughness"]["baseColorFactor"] for m in glb_json(path)["materials"]}
    assert len(written) == 256
    for v in range(256):
        *rgb, alpha = written[f"color_{v:02x}{v:02x}{v:02x}{128 if v == 55 else 255:02x}"]
        np.testing.assert_allclose([srgb(c) for c in rgb], [v] * 3, atol=1e-3)
        assert alpha == pytest.approx(128 / 255 if v == 55 else 1)
    assert sorted(round(m.color[0] * 255) for m in load_glb(path)) == list(range(256))


def test_onshapes_plain_srgb_color_is_read_unchanged(tmp_path):
    """Onshape puts #373737 in baseColorFactor as 55/255, not as linear light."""
    mesh = trimesh.creation.box()
    mesh.visual = trimesh.visual.TextureVisuals(
        material=trimesh.visual.material.PBRMaterial(baseColorFactor=[55, 55, 55, 255])
    )
    path = tmp_path / "part.glb"
    path.write_bytes(mesh.export(file_type="glb"))
    assert glb_json(path)["materials"][0]["pbrMetallicRoughness"]["baseColorFactor"][0] == pytest.approx(55 / 255)
    assert [color for _, color in load_mesh_file(path)] == [(55, 55, 55, 255)]


def one_triangle_gltf(path: Path, material: dict | None) -> Path:
    """A .gltf with one triangle, written by hand so that its material holds exactly what the test says."""
    points = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype="<f4").tobytes()
    primitive = {"attributes": {"POSITION": 0}}
    gltf = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [primitive]}],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3", "min": [0, 0, 0], "max": [1, 1, 0]}
        ],
        "bufferViews": [{"buffer": 0, "byteLength": 36}],
        "buffers": [
            {"byteLength": 36, "uri": "data:application/octet-stream;base64," + base64.b64encode(points).decode()}
        ],
    }
    if material is not None:
        gltf["materials"] = [material]
        primitive["material"] = 0
    path.write_text(json.dumps(gltf), encoding="utf-8", newline="\n")
    return path


@pytest.mark.parametrize(
    "material, expected",
    [
        # Onshape's white part: the name has the color, and baseColorFactor is missing.
        (
            {"name": "1.000000_1.000000_1.000000_0.000000_0.000000", "pbrMetallicRoughness": {"metallicFactor": 0.0}},
            (255, 255, 255, 255),
        ),
        ({}, (255, 255, 255, 255)),
        # A texture and no color: textures are dropped, which leaves white.
        ({"pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}}, (255, 255, 255, 255)),
        ({"pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 0.5]}}, (255, 255, 255, 128)),
        ({"pbrMetallicRoughness": {"baseColorFactor": [0, 0, 0, 1]}}, (0, 0, 0, 255)),
        # Nearly black, and fully see-through, so that every number is 1 or less.
        ({"pbrMetallicRoughness": {"baseColorFactor": [1 / 255, 1 / 255, 1 / 255, 0]}}, (1, 1, 1, 0)),
        (None, (180, 180, 180, 255)),  # no material at all: cad2ascope's own grey
    ],
)
def test_gltf_material_colors(tmp_path, material, expected):
    """A glTF material without a base color is white. White parts used to come out #666666."""
    path = one_triangle_gltf(tmp_path / "part.gltf", material)
    assert [color for _, color in load_mesh_file(path)] == [expected]


def test_other_formats_without_a_color_stay_grey(tmp_path):
    """Only glTF says that a missing color means white."""
    for kind in ("stl", "obj", "ply", "off"):
        path = tmp_path / f"part.{kind}"
        trimesh.creation.box().export(path)
        assert [color for _, color in load_mesh_file(path)] == [(180, 180, 180, 255)], kind


@pytest.mark.parametrize("name", VALID)
def test_manifest_records_the_build(name, built):
    result = built[name]
    m = json.loads((result.folder / "manifest.json").read_text(encoding="utf-8"))
    assert m["source"]["input"] == f"{name}.zip"
    assert len(m["source"]["sha256"]) == 64
    assert [c["joint"] for c in m["components"]] == [c.joint.name for c in result.model.components]
    assert m["frozen_joints"] == [j.name for j in result.model.frozen]
    assert m["warnings"] == result.warnings
    for c in m["components"]:
        assert (result.folder / c["file"]).stat().st_size == c["bytes"]


def test_build_is_deterministic(tmp_path):
    a = run_build("nested_chain", tmp_path / "a").folder
    b = run_build("nested_chain", tmp_path / "b").folder
    for f in sorted(a.iterdir()):
        assert f.read_bytes() == (b / f.name).read_bytes(), f.name


def test_rebuild_removes_stale_component_files(tmp_path):
    folder = run_build("coupled", tmp_path).folder
    assert (folder / "model_2.glb").exists()
    cfg = (FIXTURES / "coupled" / "advantagescope.yaml").read_text(encoding="utf-8")
    cfg = cfg.replace("  j_wrist:             {signal: wrist, zero_offset_deg: 10}\n", "")
    path = tmp_path / "fewer.yaml"
    path.write_text(cfg, encoding="utf-8", newline="\n")
    run_build("coupled", tmp_path, config=path)
    assert sorted(p.name for p in folder.glob("*.glb")) == ["model.glb", "model_0.glb", "model_1.glb"]


@pytest.mark.parametrize("entry", INVALID, ids=[f["name"] for f in INVALID])
def test_invalid_fixtures_fail_and_name_the_problem(entry, tmp_path):
    with pytest.raises(CadError) as err:
        run_build(entry["name"], tmp_path)
    assert entry["expect_error_mentions"] in str(err.value)
    assert not any(tmp_path.rglob("*.glb")), "a failed build must not write files"


def test_frozen_joint_is_merged_into_base(built):
    result = built["frozen"]
    assert "flap" in result.model.base_links
    assert any("Revolute 7" in w for w in result.warnings)


def test_coupled_chain_parents(built):
    comps = built["coupled"].model.components
    assert [(c.joint.name, c.parent) for c in comps] == [
        ("j_elevator_stage1", None),
        ("j_elevator_carriage", 0),
        ("j_wrist", 1),
    ]


def test_rotated_visual_origin_is_applied(tmp_path):
    """Real Onshape exports rotate and offset some meshes inside their link (findings A3); the fixtures do not."""
    import math

    export = tmp_path / "export"
    (export / "meshes").mkdir(parents=True)
    box = trimesh.creation.box(extents=(0.02, 0.02, 0.02))
    box.apply_translation((0.1, 0.0, 0.0))  # off-center in its own mesh frame, so rotation moves it
    box.export(export / "meshes" / "part.glb")
    (export / "robot.urdf").write_text(
        f"""<robot name="r">
  <link name="base"/><link name="ascope_origin"/>
  <link name="arm"><visual><origin xyz="0 0.2 0" rpy="0 0 {math.pi / 2!r}"/>
    <geometry><mesh filename="meshes/part.glb"/></geometry></visual></link>
  <joint name="o" type="fixed"><parent link="base"/><child link="ascope_origin"/></joint>
  <joint name="j_arm" type="revolute"><parent link="base"/><child link="arm"/><origin xyz="0 0 0.5"/>
    <axis xyz="0 1 0"/><limit lower="-1" upper="1" effort="1" velocity="1"/></joint>
</robot>""",
        encoding="utf-8",
        newline="\n",
    )
    cfg = tmp_path / "c.yaml"
    cfg.write_text(
        'robot: {name: "r", folder: Robot_r, origin_frame: ascope_origin}\n'
        "signals: {arm: {units: rad}}\njoints: {j_arm: {signal: arm}}\n",
        encoding="utf-8",
        newline="\n",
    )
    result = build(export, cfg, tmp_path / "out", repo_root=tmp_path)
    geom = next(iter(trimesh.load(result.folder / "model_0.glb", force="scene").geometry.values()))
    # yaw 90° takes the mesh's +X offset to +Y: 0.5 m up, 0.2 + 0.1 m to the left.
    np.testing.assert_allclose(geom.bounds.mean(axis=0), [0.0, 0.3, 0.5], atol=1e-9)


def test_full_quality_raises_the_budget_and_never_lowers_it(tmp_path):
    source = (FIXTURES / "coupled" / "advantagescope.yaml").read_text(encoding="utf-8")
    for budget, full, expected in ((300_000, False, 300_000), (300_000, True, 800_000), (900_000, True, 900_000)):
        doc = yaml.safe_load(source)
        doc["mesh"] = {**doc.get("mesh", {}), "triangle_budget": budget}
        config = tmp_path / "advantagescope.yaml"
        config.write_text(yaml.safe_dump(doc), encoding="utf-8")
        folder = build(
            FIXTURES / "coupled.zip", config, tmp_path / "out", tmp_path, sweep_log=None, full_quality=full
        ).folder
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        assert manifest["mesh"]["triangle_budget"] == expected
