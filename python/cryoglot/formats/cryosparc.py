# SPDX-License-Identifier: LGPL-2.1-or-later

"""cryoSPARC's `.cs`, a NumPy structured array saved with `np.save`.

A file is one table, `""`, each field a column typed as declared. A field of
several values per row, such as `alignments3D/pose`, is a fixed-size list.
A write gives text as bytes as wide as its longest value, and a table
with no `uid` a random one per row, as cryoSPARC numbers its rows.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

import pyarrow as pa
import pyarrow.compute as pc

from cryoglot.abc import Reader, Writer
from cryoglot.convention import RawSchema, RawTable

if TYPE_CHECKING:
	from collections.abc import Iterable, Iterator, Set

	import numpy as np


class CsReader(Reader):
	"""Reads a cryoSPARC `.cs` file, mapped rather than loaded."""

	def read_tables(self, path: str) -> list[RawTable]:
		"""Read every row of the file at `path`."""
		return [_table(_open(path), None)]

	def read_schemas(self, path: str) -> list[RawSchema]:
		"""Name the file's fields, reading no row."""
		return [RawSchema("", _fields(_open(path)))]

	def read_tables_keeping(
		self, path: str, columns: Set[str]
	) -> list[RawTable]:
		"""Read only the fields `columns` names."""
		return [_table(_open(path), columns)]

	def read_chunks(
		self,
		path: str,
		size: int,
		columns: Set[str] | None = None,
		through: int | None = None,
	) -> Iterator[tuple[int, RawTable]]:
		"""Read `size` rows at a time from the mapped file."""
		array = _open(path)
		starts = range(0, len(array), size) if len(array) else range(1)
		for start in starts:
			yield 0, _table(array[start : start + size], columns)


class CsWriter(Writer):
	"""Writes a cryoSPARC `.cs` file, all its rows at once."""

	def write_tables(self, path: str, tables: Iterable[RawTable]) -> None:
		"""Write the one table a `.cs` holds to `path`."""
		import numpy as np

		written = list(tables)
		if len(written) != 1:
			shown = ", ".join(repr(raw.schema.table_name) for raw in written)
			raise ValueError(f"A .cs holds one table, not {shown or 'none'}")
		table = written[0].table
		if "uid" not in table.column_names:
			table = table.add_column(0, "uid", _uids(table.num_rows))
		fields = {
			name: _values(name, table.column(name).combine_chunks())
			for name in table.column_names
		}
		array = np.empty(
			table.num_rows,
			dtype=[
				(name, values.dtype, values.shape[1:])
				for name, values in fields.items()
			],
		)
		for name, values in fields.items():
			array[name] = values
		with Path(path).open("wb") as out:
			np.save(out, array, allow_pickle=False)


def _uids(rows: int) -> pa.Array:
	import numpy as np

	return pa.array(np.frombuffer(os.urandom(8 * rows), dtype="<u8"))


def _values(name: str, column: pa.Array) -> np.ndarray:
	import numpy as np

	if column.null_count:
		raise ValueError(
			f"Field '{name}' has an empty row, which a .cs cannot hold"
		)
	kind = column.type
	if pa.types.is_string(kind) or pa.types.is_large_string(kind):
		encoded = [text.encode() for text in column.to_pylist()]
		width = max(map(len, encoded), default=0)
		return np.array(encoded, dtype=f"S{max(width, 1)}")
	if pa.types.is_fixed_size_list(kind):
		_number(name, kind.value_type)
		flat = pc.list_flatten(column).to_numpy(zero_copy_only=False)
		return flat.reshape(len(column), kind.list_size)
	_number(name, kind)
	return column.to_numpy(zero_copy_only=False)


def _number(name: str, kind: pa.DataType) -> None:
	if not (
		pa.types.is_integer(kind)
		or pa.types.is_floating(kind)
		or pa.types.is_boolean(kind)
	):
		raise ValueError(f"Field '{name}' holds {kind}, which a .cs cannot")


def _open(path: str) -> np.ndarray:
	if not Path(path).is_file():
		raise FileNotFoundError(f"No such file: {path!r}")
	import numpy as np

	try:
		array = np.load(path, mmap_mode="r", allow_pickle=False)
	except ValueError as error:
		raise ValueError(f"{path} is not a cryoSPARC file: {error}") from None
	if array.dtype.names is None or array.ndim != 1:
		raise ValueError(f"{path} is not a cryoSPARC file: no fields")
	return array


def _fields(array: np.ndarray) -> tuple[str, ...]:
	return tuple(array.dtype.names or ())


def _table(array: np.ndarray, columns: Set[str] | None) -> RawTable:
	names = [n for n in _fields(array) if columns is None or n in columns]
	arrays = [_arrow(name, array[name]) for name in names]
	return RawTable.of("", pa.table(arrays, names=names))


def _arrow(name: str, values: np.ndarray) -> pa.Array:
	kind = values.dtype.kind
	if kind == "S":
		return pa.array(values).cast(pa.string())
	if kind not in "biuf":
		raise ValueError(f"Field '{name}' holds {values.dtype}, not a column")
	if values.ndim == 1:
		return pa.array(values)
	flat = pa.array(values.reshape(-1))
	return pa.FixedSizeListArray.from_arrays(flat, values.shape[1])
