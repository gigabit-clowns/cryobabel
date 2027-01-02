# SPDX-License-Identifier: LGPL-2.1-or-later

"""What cryoSPARC's field names mean in canonical terms.

A 3D pose is a rotation vector in radians, its direction the axis and its
length the angle; Relion's `A` is its rotation's transpose, as pyem's
`csparc2star` takes it, so the rotation is the transform's. A 2D pose is
the angle of a turn in the plane, Relion's psi as pyem takes it. A shift is in
pixels of the alignment's `psize_A`, and the image index counts from
zero, as the canonical form does. A path that starts with `>` is
relative to the cryoSPARC project; the mark is dropped. An exposure group
counts from zero and an optics group from one. A single-precision number
is read as the shortest decimal that names it, 2.7 rather than
2.700000047683716.

A write spells each number in single precision, a pose as a rotation
vector and its shift in pixels of the particle's `pixel_size`, the optics
on every row, and paths as given, with no `>`.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import pyarrow as pa
import pyarrow.compute as pc

from cryoglot import pose
from cryoglot.convention import (
	ConventionBundle,
	ReadConvention,
	WriteConvention,
)

if TYPE_CHECKING:
	from collections.abc import Sequence

	import numpy as np

	from cryoglot.convention import ArrowColumn, RawSchema
	from cryoglot.pose import Matrix

_AXES = 3
_ALIGNMENTS = ("3D", "2D")
_FIELDS = ("pose", "shift", "psize_A")
_IMAGE_SIZE = "blob/psize_A"


class _Fields(ReadConvention):
	"""Applies where every field it reads is there."""

	def matches(self, raw: RawSchema) -> bool:
		"""Apply where every source field is present."""
		return raw.has(*self.source_columns)


class _Renaming(_Fields):
	"""A field under its canonical name, as a double."""

	def load(self, table: pa.Table) -> dict[str, ArrowColumn]:
		"""Return each field under its canonical name."""
		return {
			canonical: _double(table.column(source))
			for source, canonical in zip(
				self.source_columns, self.target_columns, strict=True
			)
		}


class ImageReference(_Fields):
	"""The particle's stack and its zero-based place in it."""

	source_columns = ("blob/path", "blob/idx")
	target_columns = ("image_path", "image_index")

	def load(self, table: pa.Table) -> dict[str, ArrowColumn]:
		"""Return the path, and the index as the canonical integer."""
		path, index = self.source_columns
		return {
			"image_path": _unmarked(table.column(path)),
			"image_index": pc.cast(table.column(index), pa.int64()),
		}


class MicrographName(_Fields):
	"""The micrograph a particle was picked from."""

	source_columns = ("location/micrograph_path",)
	target_columns = ("micrograph_path",)

	def load(self, table: pa.Table) -> dict[str, ArrowColumn]:
		"""Return the path without cryoSPARC's project mark."""
		(path,) = self.source_columns
		return {"micrograph_path": _unmarked(table.column(path))}


class Coordinates(_Fields):
	"""Where on the micrograph a particle sits, as a fraction of it."""

	source_columns = (
		"location/center_x_frac",
		"location/center_y_frac",
		"location/micrograph_shape",
	)
	target_columns = ("coord_x", "coord_y")

	def load(self, table: pa.Table) -> dict[str, ArrowColumn]:
		"""Return the centre in pixels; the shape is rows, then columns."""
		shape = _rows(table.column("location/micrograph_shape"), 2)
		x = _double(table.column("location/center_x_frac"))
		y = _double(table.column("location/center_y_frac"))
		return {
			"coord_x": pc.multiply(x, pa.array(shape[:, 1])),
			"coord_y": pc.multiply(y, pa.array(shape[:, 0])),
		}


class Pose(_Fields):
	"""An alignment's rotation and shift, as one transform.

	A 3D alignment's pose is a rotation vector; a 2D one's is an angle in
	radians, the rotation vector `(0, 0, angle)`. The shift is in pixels of
	the alignment's own size, or of the image's where the alignment names
	none, and is zero where the file has none.
	"""

	target_columns = ("transform",)

	def __init__(self, alignment: str | None = None) -> None:
		"""Read `alignment`, "3D" or "2D"; with none, 3D where there is one."""
		if alignment not in (None, *_ALIGNMENTS):
			named = ", ".join(_ALIGNMENTS)
			raise ValueError(f"alignment is one of {named}, not {alignment!r}")
		self._groups = tuple(
			f"alignments{name}"
			for name in _ALIGNMENTS
			if alignment in (None, name)
		)
		fields = (f"{g}/{field}" for g in self._groups for field in _FIELDS)
		self.source_columns = (*fields, _IMAGE_SIZE)

	def matches(self, raw: RawSchema) -> bool:
		"""Apply where the alignment's pose is there."""
		return any(raw.has(f"{group}/pose") for group in self._groups)

	def reads(self, raw: RawSchema) -> tuple[str, ...]:
		"""Name the fields of the one alignment read, and the image's size."""
		group = self._group(raw.column_names)
		return (*(f"{group}/{field}" for field in _FIELDS), _IMAGE_SIZE)

	def load(self, table: pa.Table) -> dict[str, ArrowColumn]:
		"""Return the rotation as Relion's `A`, the shift in Ångström."""
		import numpy as np

		group = self._group(table.column_names)
		column = table.column(f"{group}/pose")
		if group == "alignments3D":
			vectors = _rows(column, _AXES)
		else:
			angles = _double(column).to_numpy(zero_copy_only=False)
			vectors = np.zeros((len(angles), _AXES))
			vectors[:, 2] = angles
		a = rotations(vectors)
		return {"transform": pose.transforms(a, _origin(table, group))}

	def _group(self, names: Sequence[str]) -> str:
		return next(g for g in self._groups if f"{g}/pose" in names)


class Defocus(_Fields):
	"""The CTF's two defocus values, in Ångström, and their angle."""

	source_columns = ("ctf/df1_A", "ctf/df2_A", "ctf/df_angle_rad")
	target_columns = ("defocus_u", "defocus_v", "defocus_angle")

	def load(self, table: pa.Table) -> dict[str, ArrowColumn]:
		"""Return the angle in degrees, where the file holds radians."""
		u, v, angle = self.source_columns
		return {
			"defocus_u": _double(table.column(u)),
			"defocus_v": _double(table.column(v)),
			"defocus_angle": degrees(_double(table.column(angle))),
		}


class PhaseShift(_Fields):
	"""The phase plate's shift, in degrees."""

	source_columns = ("ctf/phase_shift_rad",)
	target_columns = ("phase_shift",)

	def load(self, table: pa.Table) -> dict[str, ArrowColumn]:
		"""Return the shift in degrees, where the file holds radians."""
		(shift,) = self.source_columns
		return {"phase_shift": degrees(_double(table.column(shift)))}


class OpticsGroup(_Fields):
	"""The exposure group a row belongs to, or describes as optics."""

	source_columns = ("ctf/exp_group_id",)
	target_columns = ("optics_group",)

	def load(self, table: pa.Table) -> dict[str, ArrowColumn]:
		"""Return the group counted from one."""
		(field,) = self.source_columns
		group = pc.cast(table.column(field), pa.int32())
		return {"optics_group": pc.add(group, pa.scalar(1, pa.int32()))}


class Voltage(_Renaming):
	"""The accelerating voltage, in kV."""

	source_columns = ("ctf/accel_kv",)
	target_columns = ("voltage",)


class SphericalAberration(_Renaming):
	"""The spherical aberration, in mm."""

	source_columns = ("ctf/cs_mm",)
	target_columns = ("spherical_aberration",)


class AmplitudeContrast(_Renaming):
	"""The fraction of contrast that is amplitude contrast."""

	source_columns = ("ctf/amp_contrast",)
	target_columns = ("amplitude_contrast",)


class PixelSize(_Renaming):
	"""The pixel size of the particle images, in Ångström."""

	source_columns = (_IMAGE_SIZE,)
	target_columns = ("pixel_size",)


class ImageSize(_Fields):
	"""The box edge in pixels, and how many edges the shape has."""

	source_columns = ("blob/shape",)
	target_columns = ("image_size", "image_dimensionality")

	def load(self, table: pa.Table) -> dict[str, ArrowColumn]:
		"""Return the first edge of each image's shape, and its length."""
		shape = table.column(self.source_columns[0])
		edges = pc.list_value_length(shape)
		return {
			"image_size": pc.cast(pc.list_element(shape, 0), pa.int64()),
			"image_dimensionality": pc.cast(edges, pa.int32()),
		}


class _Spelling(WriteConvention):
	"""A canonical column under cryoSPARC's name, as `dtype`."""

	dtype: pa.DataType = pa.float32()

	def store(
		self, canonical: dict[str, ArrowColumn]
	) -> dict[str, ArrowColumn]:
		"""Return each canonical column under its field name."""
		return {
			field: pc.cast(canonical[source], self.dtype)
			for source, field in zip(
				self.source_columns, self.target_columns, strict=True
			)
		}


class WriteImageReference(_Spelling):
	"""The particle's stack and its zero-based place in it."""

	source_columns = ImageReference.target_columns
	target_columns = ImageReference.source_columns

	def store(
		self, canonical: dict[str, ArrowColumn]
	) -> dict[str, ArrowColumn]:
		"""Return the path, and the index as cryoSPARC's unsigned one."""
		path, index = self.target_columns
		return {
			path: canonical["image_path"],
			index: pc.cast(canonical["image_index"], pa.uint32()),
		}


class WriteMicrographName(_Spelling):
	"""The micrograph a particle was picked from."""

	source_columns = MicrographName.target_columns
	target_columns = MicrographName.source_columns
	dtype = pa.string()


class WritePose(WriteConvention):
	"""A transform as a rotation vector and a shift in pixels.

	The shift is in pixels of the particle's `pixel_size`, which is also
	the alignment's; a shift with no pixel size to put it in raises, and
	a transform that scales, shears or mirrors has no rotation vector.
	"""

	source_columns = ("transform",)
	target_columns = (
		"alignments3D/pose",
		"alignments3D/shift",
		"alignments3D/psize_A",
	)

	def store(
		self, canonical: dict[str, ArrowColumn]
	) -> dict[str, ArrowColumn]:
		"""Return the vector in radians, the shift and its pixel size."""
		import numpy as np

		a, origin = pose.relion(canonical["transform"])
		pose.check_rotation(a)
		written: dict[str, ArrowColumn] = {
			"alignments3D/pose": _list(vectors(a))
		}
		size = canonical.get("pixel_size")
		if size is None:
			if np.any(np.column_stack(origin[:2])):
				raise ValueError(
					"A .cs holds a shift in pixels, and the particles have "
					"no pixel_size to put theirs in"
				)
			return written
		angstrom = _double(size).to_numpy(zero_copy_only=False)
		pixels = np.column_stack([axis / angstrom for axis in origin[:2]])
		written["alignments3D/shift"] = _list(pixels)
		written["alignments3D/psize_A"] = pc.cast(size, pa.float32())
		return written


class WriteDefocus(_Spelling):
	"""The CTF's two defocus values, in Ångström, and their angle."""

	source_columns = Defocus.target_columns
	target_columns = Defocus.source_columns

	def store(
		self, canonical: dict[str, ArrowColumn]
	) -> dict[str, ArrowColumn]:
		"""Return the angle in radians, where the canonical form has degrees."""
		spelled = super().store(canonical)
		spelled[self.target_columns[-1]] = radians(canonical["defocus_angle"])
		return spelled


class WritePhaseShift(_Spelling):
	"""The phase plate's shift, in radians."""

	source_columns = PhaseShift.target_columns
	target_columns = PhaseShift.source_columns

	def store(
		self, canonical: dict[str, ArrowColumn]
	) -> dict[str, ArrowColumn]:
		"""Return the shift in radians, where the canonical form has degrees."""
		(shift,) = self.target_columns
		return {shift: radians(canonical["phase_shift"])}


class WriteOpticsGroup(_Spelling):
	"""The optics group, as an exposure group counted from zero."""

	source_columns = OpticsGroup.target_columns
	target_columns = OpticsGroup.source_columns

	def store(
		self, canonical: dict[str, ArrowColumn]
	) -> dict[str, ArrowColumn]:
		"""Return the group counted from zero."""
		(field,) = self.target_columns
		group = pc.subtract(canonical["optics_group"], pa.scalar(1, pa.int32()))
		return {field: pc.cast(group, pa.uint32())}


class WriteVoltage(_Spelling):
	"""The accelerating voltage, in kV."""

	source_columns = Voltage.target_columns
	target_columns = Voltage.source_columns


class WriteSphericalAberration(_Spelling):
	"""The spherical aberration, in mm."""

	source_columns = SphericalAberration.target_columns
	target_columns = SphericalAberration.source_columns


class WriteAmplitudeContrast(_Spelling):
	"""The fraction of contrast that is amplitude contrast."""

	source_columns = AmplitudeContrast.target_columns
	target_columns = AmplitudeContrast.source_columns


class WritePixelSize(_Spelling):
	"""The pixel size of the particle images, in Ångström."""

	source_columns = PixelSize.target_columns
	target_columns = PixelSize.source_columns


class WriteImageSize(_Spelling):
	"""The box edge, as a square image's shape."""

	source_columns = ("image_size",)
	target_columns = ImageSize.source_columns

	def store(
		self, canonical: dict[str, ArrowColumn]
	) -> dict[str, ArrowColumn]:
		"""Return the shape of a square of that edge."""
		import numpy as np

		edge = pc.cast(canonical["image_size"], pa.uint32()).to_numpy(
			zero_copy_only=False
		)
		(shape,) = self.target_columns
		return {shape: _list(np.column_stack([edge, edge]))}


def degrees(radians: ArrowColumn) -> ArrowColumn:
	"""Return an angle in radians in degrees."""
	return pc.multiply(radians, pa.scalar(180.0 / math.pi))


def radians(degrees: ArrowColumn) -> ArrowColumn:
	"""Return an angle in degrees in radians, in single precision."""
	turned = pc.multiply(pc.cast(degrees, pa.float64()), math.pi / 180.0)
	return pc.cast(turned, pa.float32())


def _list(rows: np.ndarray) -> pa.FixedSizeListArray:
	import numpy as np

	dtype = np.uint32 if rows.dtype.kind in "iu" else np.float32
	flat = pa.array(np.ascontiguousarray(rows, dtype=dtype).reshape(-1))
	return pa.FixedSizeListArray.from_arrays(flat, rows.shape[1])


def _double(column: ArrowColumn) -> ArrowColumn:
	if pa.types.is_float32(column.type):
		return pc.cast(pc.cast(column, pa.string()), pa.float64())
	return pc.cast(column, pa.float64())


def _unmarked(path: ArrowColumn) -> ArrowColumn:
	return pc.replace_substring_regex(path, pattern="^>", replacement="")


def _rows(column: ArrowColumn, width: int) -> np.ndarray:
	import numpy as np

	flat = pc.list_flatten(column).to_numpy(zero_copy_only=False)
	return np.asarray(flat, dtype=np.float64).reshape(-1, width)


def _origin(table: pa.Table, group: str) -> tuple[np.ndarray, ...]:
	import numpy as np

	shift = f"{group}/shift"
	sizes = (f"{group}/psize_A", _IMAGE_SIZE)
	if shift not in table.column_names:
		return tuple(np.zeros(table.num_rows) for _ in range(_AXES))
	size = next((name for name in sizes if name in table.column_names), None)
	if size is None:
		raise ValueError(
			f"{shift} is in pixels, and the file has none of "
			f"{', '.join(sizes)} to put it in Ångström"
		)
	pixels = _rows(table.column(shift), 2)
	angstrom = _double(table.column(size)).to_numpy()
	x, y = (np.ascontiguousarray(pixels[:, i]) * angstrom for i in range(2))
	return x, y, np.zeros(table.num_rows)


def rotations(vectors: np.ndarray) -> Matrix:
	"""Return Relion's `A` of each vector, its Rodrigues rotation transposed."""
	import numpy as np

	x, y, z = (np.ascontiguousarray(vectors[:, i]) for i in range(_AXES))
	angle = np.sqrt(x * x + y * y + z * z)
	length = np.where(angle > 0, angle, 1.0)
	x, y, z = x / length, y / length, z / length
	sin = pose.each("sin", angle)
	turn = 1 - pose.each("cos", angle)
	return (
		(
			1 - turn * (y * y + z * z),
			sin * z + turn * (x * y),
			turn * (x * z) - sin * y,
		),
		(
			turn * (x * y) - sin * z,
			1 - turn * (x * x + z * z),
			sin * x + turn * (y * z),
		),
		(
			sin * y + turn * (x * z),
			turn * (y * z) - sin * x,
			1 - turn * (x * x + y * y),
		),
	)


def vectors(a: Matrix) -> np.ndarray:
	"""Return the rotation vector of each Relion `A`, undoing `rotations`.

	The vector goes through the rotation's unit quaternion, taken from the
	largest of its four squares, so a half turn keeps its axis.
	"""
	import numpy as np

	r = [[a[j][i] for j in range(_AXES)] for i in range(_AXES)]
	(xx, xy, xz), (yx, yy, yz), (zx, zy, zz) = r
	products = np.stack(
		[
			np.stack([1 + xx + yy + zz, zy - yz, xz - zx, yx - xy]),
			np.stack([zy - yz, 1 + xx - yy - zz, xy + yx, xz + zx]),
			np.stack([xz - zx, xy + yx, 1 - xx + yy - zz, yz + zy]),
			np.stack([yx - xy, xz + zx, yz + zy, 1 - xx - yy + zz]),
		]
	)
	rows = np.arange(products.shape[-1])
	largest = np.argmax(np.diagonal(products).T, axis=0)
	chosen = products[largest, :, rows]
	square = chosen[rows, largest]
	quaternion = chosen / (2 * np.sqrt(np.maximum(square, 0)))[:, None]
	quaternion[quaternion[:, 0] < 0] *= -1
	axis = quaternion[:, 1:]
	sine = np.sqrt(np.sum(axis * axis, axis=1))
	angle = 2 * pose.each("atan2", sine, quaternion[:, 0])
	scale = np.where(sine > 0, angle / np.where(sine > 0, sine, 1.0), 0.0)
	return axis * scale[:, None]


def cryosparc_bundle(alignment: str | None = None) -> ConventionBundle:
	"""Return the conventions that read and write a cryoSPARC `.cs` file.

	The pose is the `alignment` named, "3D" or "2D"; with none, the 3D one
	where the file has it and the 2D one where not.
	"""
	return ConventionBundle(
		"cryosparc",
		read={
			"particles": [
				ImageReference(),
				MicrographName(),
				Coordinates(),
				Pose(alignment),
				Defocus(),
				PhaseShift(),
				OpticsGroup(),
			],
			"optics": [
				OpticsGroup(),
				Voltage(),
				SphericalAberration(),
				AmplitudeContrast(),
				PixelSize(),
				ImageSize(),
			],
		},
		write={
			"particles": [
				WriteImageReference(),
				WriteMicrographName(),
				WritePose(),
				WriteDefocus(),
				WritePhaseShift(),
				WriteOpticsGroup(),
				WriteVoltage(),
				WriteSphericalAberration(),
				WriteAmplitudeContrast(),
				WritePixelSize(),
				WriteImageSize(),
			],
		},
	)
