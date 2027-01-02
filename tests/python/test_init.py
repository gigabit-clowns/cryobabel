# SPDX-License-Identifier: LGPL-2.1-or-later

import inspect
from collections.abc import Iterable
from importlib.metadata import version

import cryoglot
from cryoglot.abc import Reader
from cryoglot.convention import ConventionBundle


def test_the_version_is_the_installed_distributions():
	assert cryoglot.__version__ == version("cryoglot")


def test_the_public_signature_resolves_at_runtime():
	signature = inspect.signature(cryoglot.read, eval_str=True)

	assert signature.parameters["bundle"].annotation == (
		ConventionBundle | Iterable[ConventionBundle] | None
	)
	assert signature.parameters["reader"].annotation == Reader | None
