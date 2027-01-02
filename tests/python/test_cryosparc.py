# SPDX-License-Identifier: LGPL-2.1-or-later


import numpy as np
import pyarrow as pa
import pytest

import cryoglot as cg
from cryoglot import pose
from cryoglot.convention import RawSchema
from cryoglot.conventions.cryosparc import Pose, cryosparc_bundle
from cryoglot.formats.cryosparc import CsReader

from .support import CS, assert_same, relion_matrix, rodrigues


@pytest.fixture
def _raw():
	return np.load(CS)


def test_a_cs_file_is_one_table_typed_as_declared():
	reader = CsReader()

	(table,) = reader.read_tables(str(CS))

	assert table.schema.table_name == ""
	assert len(table.table.column_names) == 85
	assert table.table.schema.field("alignments3D/pose").type == (
		pa.list_(pa.float32(), 3)
	)
	assert reader.read_schemas(str(CS)) == [table.schema]


def test_a_cs_file_reads_a_chunk_at_a_time(_raw):
	chunks = list(CsReader().read_chunks(str(CS), 4, {"uid"}))

	assert [len(chunk.table) for _, chunk in chunks] == [4, 4, 2]
	assert chunks[0][1].table.column_names == ["uid"]


def test_the_particles_come_back_canonical(_raw):
	df = cg.read(str(CS))["particles"].to_pandas()

	paths = [p.decode().removeprefix(">") for p in _raw["blob/path"]]
	assert df["image_path"].tolist() == paths
	assert df["image_index"].tolist() == _raw["blob/idx"].tolist()
	shape = _raw["location/micrograph_shape"]
	expected_x = _raw["location/center_x_frac"].astype(float) * shape[:, 1]
	assert df["coord_x"].tolist() == pytest.approx(expected_x.tolist())


def test_a_pose_becomes_its_rotation(_raw):
	df = cg.read(str(CS))["particles"].to_pandas()

	rotations = pose.matrices(df["transform"])[:, :, :3]

	for row, vector in enumerate(_raw["alignments3D/pose"].astype(float)):
		np.testing.assert_allclose(rotations[row], rodrigues(vector), atol=1e-6)


@pytest.mark.parametrize(
	"vector",
	[
		pytest.param([0.0, 0.0, 0.0], id="none"),
		pytest.param([0.0, 0.0, 0.7], id="in-plane-only"),
		pytest.param([np.pi, 0.0, 0.0], id="upside-down"),
	],
)
def test_a_pose_with_no_tilt_or_a_half_turn_is_still_the_rotation(vector):
	column = pa.array([vector], pa.list_(pa.float32(), 3))

	out = Pose().load(pa.table({"alignments3D/pose": column}))

	angles = [angle[0] for angle in pose.euler(out["transform"])]
	np.testing.assert_allclose(
		relion_matrix(*angles), rodrigues(np.array(vector)).T, atol=1e-6
	)


def test_a_pose_has_the_angles_pyem_gives_it():
	df = cg.read(str(CS))["particles"].to_pandas()

	angles = np.column_stack(pose.euler(df["transform"]))[:3]

	pyem = [
		[-124.6902, 52.7161, 95.4607],
		[-144.4572, 123.1574, -95.1281],
		[63.5803, 99.7979, 120.2737],
	]
	np.testing.assert_allclose(angles, pyem, atol=1e-3)


def test_a_pose_comes_back_the_same_whatever_rows_it_is_read_with():
	rng = np.random.default_rng(7)
	poses = pa.array(list(rng.normal(size=(37, 3))), pa.list_(pa.float32()))
	table = pa.table({"alignments3D/pose": poses})

	whole = Pose().load(table)
	alone = [Pose().load(table.slice(row, 1)) for row in range(len(table))]

	for name, column in whole.items():
		rows = [one[name].to_pylist()[0] for one in alone]
		assert column.to_pylist() == rows


def test_a_shift_comes_back_in_angstrom(_raw):
	df = cg.read(str(CS))["particles"].to_pandas()

	_, origin = pose.relion(df["transform"])
	size = _raw["alignments3D/psize_A"].astype(float)
	expected = _raw["alignments3D/shift"][:, 0].astype(float) * size
	assert origin[0].tolist() == pytest.approx(expected.tolist(), abs=1e-4)
	assert origin[2].tolist() == pytest.approx([0.0] * len(df), abs=1e-4)


def test_the_optics_are_one_row_per_exposure_group_counted_from_one(_raw):
	result = cg.read(str(CS))

	optics = result["optics"].to_pandas()

	assert _raw["ctf/exp_group_id"].tolist() == [0] * 10
	assert optics["optics_group"].tolist() == [1]
	assert optics["pixel_size"].tolist() == pytest.approx(
		[_raw["blob/psize_A"][0]]
	)
	assert optics["spherical_aberration"].tolist() == pytest.approx(
		[_raw["ctf/cs_mm"][0]]
	)
	assert result["particles"].to_pandas()["optics_group"].eq(1).all()


def test_a_cs_file_converts_to_relion(tmp_path):
	source = cg.read(str(CS))
	out = str(tmp_path / "out.star")

	source.write(out)

	again = cg.read(out)
	assert again.raw.names == ("optics", "particles")
	for name in source.names:
		assert_same(again[name].to_pandas(), source[name].to_pandas())


@pytest.mark.parametrize(
	"view",
	[
		pytest.param(lambda r: r["particles"], id="particles"),
		pytest.param(lambda r: r["optics"], id="optics"),
		pytest.param(lambda r: r.joined("particles"), id="joined"),
	],
)
def test_a_cs_file_reads_in_chunks_as_it_reads_whole(view):
	table = view(cg.read(str(CS)))

	chunks = [chunk.to_arrow() for chunk in table.chunks(3)]

	assert pa.concat_tables(chunks).equals(table.to_arrow())


def test_a_file_that_is_not_a_cs_says_so(tmp_path):
	path = tmp_path / "not.cs"
	path.write_text("data_\n")
	reader = CsReader()

	with pytest.raises(ValueError, match="not a cryoSPARC file"):
		reader.read_tables(str(path))


def _shifted(**sizes):
	columns = {
		"alignments3D/pose": pa.array(
			[[0.0, 0.0, 0.0]], pa.list_(pa.float32(), 3)
		),
		"alignments3D/shift": pa.array([[2.0, 0.0]], pa.list_(pa.float32(), 2)),
	}
	columns.update({name: pa.array([size]) for name, size in sizes.items()})
	return pa.table(columns)


def test_a_shift_takes_the_images_pixel_size_where_the_alignment_has_none():
	table = _shifted(**{"blob/psize_A": 1.5})

	(transform,) = Pose().load(table).values()

	assert pose.matrices(transform)[0, 0, 3] == pytest.approx(3.0)


def test_a_shift_with_no_pixel_size_is_refused():
	table = _shifted()
	convention = Pose()

	with pytest.raises(ValueError, match="alignments3D/shift is in pixels"):
		convention.load(table)


def test_a_missing_cs_file_raises_file_not_found(tmp_path):
	with pytest.raises(FileNotFoundError, match="No such file"):
		CsReader().read_tables(str(tmp_path / "missing.cs"))


@pytest.mark.parametrize(
	"array",
	[
		pytest.param(np.zeros(3), id="no-fields"),
		pytest.param(
			np.zeros((2, 2), dtype=[("a", "f4")]), id="two-dimensional"
		),
	],
)
def test_an_array_that_is_not_a_table_is_refused(tmp_path, array):
	path = tmp_path / "plain.cs"
	with path.open("wb") as out:
		np.save(out, array)

	with pytest.raises(ValueError, match="not a cryoSPARC file: no fields"):
		CsReader().read_tables(str(path))


def test_a_field_that_is_not_a_column_says_which(tmp_path):
	path = tmp_path / "text.cs"
	with path.open("wb") as out:
		np.save(out, np.zeros(1, dtype=[("ok", "f4"), ("name", "U4")]))

	with pytest.raises(ValueError, match="Field 'name' holds <U4"):
		CsReader().read_tables(str(path))


def test_a_cs_file_of_no_rows_is_one_empty_chunk(tmp_path):
	path = tmp_path / "empty.cs"
	with path.open("wb") as out:
		np.save(out, np.zeros(0, dtype=[("uid", "u8")]))

	chunks = list(CsReader().read_chunks(str(path), 4))

	assert [(o, t.table.num_rows) for o, t in chunks] == [(0, 0)]
	assert chunks[0][1].table.column_names == ["uid"]


def test_a_cs_file_reads_only_the_fields_named(_raw):
	reader = CsReader()

	(table,) = reader.read_tables_keeping(str(CS), {"uid", "blob/psize_A"})
	(schema,) = reader.read_schemas(str(CS))

	assert table.table.column_names == ["uid", "blob/psize_A"]
	assert table.table.column("uid").to_pylist() == _raw["uid"].tolist()
	assert schema.column_names == _raw.dtype.names


def test_a_particles_ctf_comes_back_in_angstrom_and_degrees(_raw):
	df = cg.read(str(CS))["particles"].to_pandas()

	assert df["defocus_u"].tolist() == pytest.approx(
		_raw["ctf/df1_A"].astype(float).tolist()
	)
	assert df["defocus_v"].tolist() == pytest.approx(
		_raw["ctf/df2_A"].astype(float).tolist()
	)
	angle = np.degrees(_raw["ctf/df_angle_rad"].astype(float))
	assert df["defocus_angle"].tolist() == pytest.approx(angle.tolist())
	shift = np.degrees(_raw["ctf/phase_shift_rad"].astype(float))
	assert df["phase_shift"].tolist() == pytest.approx(shift.tolist())


def test_a_2d_pose_is_the_psi_pyem_gives_it(_raw):
	bundle = cryosparc_bundle(alignment="2D")
	df = cg.read(str(CS), bundle=bundle)["particles"].to_pandas()

	rot, tilt, psi = pose.euler(df["transform"])

	pyem = np.degrees(_raw["alignments2D/pose"].astype(float))
	np.testing.assert_allclose(rot, 0.0, atol=1e-9)
	np.testing.assert_allclose(tilt, 0.0, atol=1e-9)
	turn = np.mod(psi - pyem + 180, 360) - 180
	np.testing.assert_allclose(turn, 0, atol=1e-4)


def test_a_2d_shift_comes_back_in_angstrom(_raw):
	bundle = cryosparc_bundle(alignment="2D")
	df = cg.read(str(CS), bundle=bundle)["particles"].to_pandas()

	_, origin = pose.relion(df["transform"])

	size = _raw["alignments2D/psize_A"].astype(float)
	for axis in range(2):
		expected = _raw["alignments2D/shift"][:, axis].astype(float) * size
		np.testing.assert_allclose(origin[axis], expected, atol=1e-4)


def test_a_2d_pose_is_the_3d_pose_of_its_turn_about_z():
	angle = pa.array([0.7], pa.float32())
	vector = pa.array([[0.0, 0.0, 0.7]], pa.list_(pa.float32(), 3))

	flat = Pose().load(pa.table({"alignments2D/pose": angle}))
	turned = Pose().load(pa.table({"alignments3D/pose": vector}))

	assert flat["transform"].to_pylist() == turned["transform"].to_pylist()


@pytest.mark.parametrize(
	("alignment", "field"),
	[
		pytest.param(None, "alignments3D/pose", id="3D-first"),
		pytest.param("3D", "alignments3D/pose", id="3D"),
		pytest.param("2D", "alignments2D/pose", id="2D"),
	],
)
def test_a_pose_is_the_alignment_named_or_3d_first(alignment, field):
	table = pa.table(
		{
			"alignments3D/pose": pa.array(
				[[0.0, 0.0, 0.2]], pa.list_(pa.float32(), 3)
			),
			"alignments2D/pose": pa.array([0.5], pa.float32()),
		}
	)
	only = table.select([field])

	assert Pose(alignment).load(table) == Pose().load(only)


@pytest.mark.parametrize(
	("alignment", "field", "applies"),
	[
		pytest.param(None, "alignments2D/pose", True, id="2D-where-no-3D"),
		pytest.param("3D", "alignments2D/pose", False, id="3D-of-a-2D"),
		pytest.param("2D", "alignments3D/pose", False, id="2D-of-a-3D"),
	],
)
def test_a_pose_applies_where_its_alignment_is_there(alignment, field, applies):
	raw = RawSchema("", (field, "blob/psize_A"))

	assert Pose(alignment).matches(raw) is applies


def test_an_alignment_that_is_not_3d_or_2d_is_refused():
	with pytest.raises(ValueError, match="one of 3D, 2D, not '1D'"):
		cryosparc_bundle(alignment="1D")
