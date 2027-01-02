# SPDX-License-Identifier: LGPL-2.1-or-later


import numpy as np
import pandas as pd
import pyarrow as pa
import pytest

import cryoglot as cg
from cryoglot import pose
from cryoglot.convention import RawTable
from cryoglot.conventions.cryosparc import WritePose, rotations, vectors
from cryoglot.formats.cryosparc import CsWriter

from .support import CS, POLISHED, assert_same

WRITTEN = [
	"image_path",
	"image_index",
	"micrograph_path",
	"transform",
	"defocus_u",
	"defocus_v",
	"defocus_angle",
	"phase_shift",
	"optics_group",
]


@pytest.fixture
def _raw():
	return np.load(CS)


def test_a_cs_file_written_back_keeps_every_field(tmp_path, _raw):
	out = tmp_path / "out.cs"

	cg.read(str(CS)).write(str(out))

	again = np.load(out)
	assert sorted(again.dtype.names) == sorted(_raw.dtype.names)
	assert again["uid"].tolist() == _raw["uid"].tolist()
	for name in _raw.dtype.names:
		if _raw.dtype[name].kind in "biuf" and name != "alignments3D/pose":
			np.testing.assert_allclose(again[name], _raw[name], atol=1e-3)
	paths = [p.removeprefix(b">") for p in _raw["blob/path"]]
	assert again["blob/path"].tolist() == paths


def test_a_cs_file_written_back_keeps_each_rotation(tmp_path, _raw):
	out = tmp_path / "out.cs"

	cg.read(str(CS)).write(str(out))

	written = np.load(out)["alignments3D/pose"].astype(float)
	source = _raw["alignments3D/pose"].astype(float)
	np.testing.assert_allclose(_matrices(written), _matrices(source), atol=1e-5)


def test_a_relion_file_converts_to_cs(tmp_path):
	source = cg.read(str(POLISHED))
	out = str(tmp_path / "out.cs")

	source.write(out)

	again = cg.read(out)
	left = source["particles"].to_pandas()
	right = again["particles"].to_pandas()
	shared = [c for c in WRITTEN if c in left.columns]
	assert_same(right[shared], left[shared])
	optics = ["voltage", "spherical_aberration", "amplitude_contrast"]
	assert_same(
		again["optics"].to_pandas()[optics].reset_index(drop=True),
		source["optics"].to_pandas()[optics].reset_index(drop=True),
	)


def test_a_cs_file_converted_to_relion_and_back_reads_the_same(tmp_path):
	star = str(tmp_path / "out.star")
	back = str(tmp_path / "back.cs")
	cg.read(str(CS)).write(star)

	cg.read(star).write(back)

	for name in ("particles", "optics"):
		assert_same(
			cg.read(back)[name].to_pandas(), cg.read(star)[name].to_pandas()
		)


@pytest.mark.parametrize(
	"vector",
	[
		pytest.param([0.0, 0.0, 0.0], id="none"),
		pytest.param([0.0, 0.0, 0.7], id="in-plane"),
		pytest.param([np.pi, 0.0, 0.0], id="half-turn-x"),
		pytest.param([0.0, np.pi, 0.0], id="half-turn-y"),
		pytest.param([np.pi / 2**0.5, -np.pi / 2**0.5, 0.0], id="half-turn-xy"),
		pytest.param([1e-9, 0.0, 0.0], id="tiny"),
		pytest.param([0.3, -1.2, 2.0], id="general"),
	],
)
def test_a_rotation_vector_comes_back_from_its_rotation(vector):
	given = np.array([vector])

	np.testing.assert_allclose(vectors(rotations(given)), given, atol=1e-12)


def test_a_rotation_vector_is_the_same_whatever_rows_it_is_read_with():
	rng = np.random.default_rng(3)
	given = rng.normal(size=(41, 3))
	a = rotations(given)

	whole = vectors(a)
	alone = [
		vectors(tuple(tuple(x[row : row + 1] for x in r) for r in a))
		for row in range(len(given))
	]

	assert whole.tolist() == [one[0].tolist() for one in alone]


def test_frames_built_in_memory_write_a_cs_file(tmp_path):
	out = str(tmp_path / "built.cs")
	particles = pd.DataFrame(
		{
			"image_path": ["a.mrcs", "b.mrcs"],
			"image_index": [0, 3],
		}
	)

	cg.write(out, {"particles": particles})

	array = np.load(out)
	assert array.dtype.names == ("uid", "blob/path", "blob/idx")
	assert array["blob/path"].tolist() == [b"a.mrcs", b"b.mrcs"]
	assert array["blob/idx"].dtype == np.uint32
	assert len(set(array["uid"].tolist())) == 2


def _posed(shift):
	transform = pose.transforms(rotations(np.zeros((1, 3))), shift)
	return {"transform": transform}


def test_a_shift_with_no_pixel_size_is_refused():
	canonical = _posed((np.array([2.0]), np.zeros(1), np.zeros(1)))

	with pytest.raises(ValueError, match="no pixel_size"):
		WritePose().store(canonical)


def test_a_pose_with_no_shift_needs_no_pixel_size():
	canonical = _posed((np.zeros(1), np.zeros(1), np.zeros(1)))

	written = WritePose().store(canonical)

	assert list(written) == ["alignments3D/pose"]


def test_a_shift_is_written_in_pixels():
	canonical = _posed((np.array([3.0]), np.array([-1.5]), np.zeros(1)))
	canonical["pixel_size"] = pa.array([1.5])

	written = WritePose().store(canonical)

	assert written["alignments3D/shift"].to_pylist() == [[2.0, -1.0]]
	assert written["alignments3D/psize_A"].to_pylist() == [1.5]


def test_a_mirrored_transform_is_refused():
	mirror = pa.array([[-1.0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0]], pose.TRANSFORM)

	with pytest.raises(ValueError, match="scales, shears or mirrors"):
		WritePose().store({"transform": mirror})


def _tables(*tables):
	return [RawTable.of("", pa.table(table)) for table in tables]


def _write(tmp_path, *tables):
	path = tmp_path / "out.cs"
	CsWriter().write_tables(str(path), _tables(*tables))
	return path


def test_a_cs_holds_one_table(tmp_path):
	tables = _tables({"a": [1]}, {"b": [2]})
	writer = CsWriter()

	with pytest.raises(ValueError, match="holds one table"):
		writer.write_tables(str(tmp_path / "out.cs"), tables)


def test_a_field_with_an_empty_row_is_refused(tmp_path):
	tables = _tables({"a": pa.array([1.0, None])})
	writer = CsWriter()

	with pytest.raises(ValueError, match="Field 'a' has an empty row"):
		writer.write_tables(str(tmp_path / "out.cs"), tables)


def test_a_field_that_is_not_a_number_or_text_is_refused(tmp_path):
	tables = _tables({"a": pa.array([0], pa.date32())})
	writer = CsWriter()

	with pytest.raises(ValueError, match="Field 'a' holds date32"):
		writer.write_tables(str(tmp_path / "out.cs"), tables)


def test_text_is_as_wide_as_its_longest_value_and_keeps_its_uid(tmp_path):
	path = _write(
		tmp_path,
		{
			"uid": pa.array([7, 9], pa.uint64()),
			"name": ["é", "abc"],
			"pair": pa.array(
				[[1.0, 2.0], [3.0, 4.0]], pa.list_(pa.float32(), 2)
			),
		},
	)

	array = np.load(path)

	assert array.dtype["name"] == np.dtype("S3")
	assert array["name"].tolist() == ["é".encode(), b"abc"]
	assert array["uid"].tolist() == [7, 9]
	assert array.dtype["pair"] == np.dtype(("<f4", (2,)))


def _matrices(given):
	a = rotations(given)
	return np.array([[a[i][j] for j in range(3)] for i in range(3)])


def test_a_table_of_no_rows_writes_a_cs_of_no_rows(tmp_path):
	path = _write(
		tmp_path,
		{
			"name": pa.array([], pa.string()),
			"pair": pa.array([], pa.list_(pa.float32(), 2)),
		},
	)

	array = np.load(path)

	assert len(array) == 0
	assert array.dtype.names == ("uid", "name", "pair")
