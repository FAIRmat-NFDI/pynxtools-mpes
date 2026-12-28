#
# Copyright The NOMAD Authors.
#
# This file is part of NOMAD. See https://nomad-lab.eu for further info.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
"""Tests for the parser of binned HDF5 files."""

from pathlib import Path

import h5py
import numpy as np
import pytest
import xarray as xr
from pynxtools.dataconverter.readers.parsers.probe import FileProbe

from pynxtools_mpes.reader import BinnedData, BinnedHdf5Parser, MPESReader

data_dir = Path(__file__).parent / "data"
binned_file = data_dir / "xarray_saved_small_calibration.h5"
config_file = data_dir / "config_file.json"


def write_h5(path: Path, groups: list[str]) -> Path:
    """
    Write a small HDF5 file that only has the given groups at the top.

    Example: ["binned", "axes"] gives a file with the empty groups
    /binned and /axes.
    """
    with h5py.File(path, "w") as file:
        for group in groups:
            file.create_group(group)
    return path


# The parser must take a file only if it has both groups, "binned" and "axes".
@pytest.mark.parametrize(
    "groups, expected",
    [
        pytest.param(["binned", "axes", "metadata"], True, id="binned-file"),
        pytest.param(["binned", "axes"], True, id="without-metadata-group"),
        pytest.param(["binned"], False, id="without-axes"),
        pytest.param(["axes"], False, id="without-binned"),
        pytest.param(["entry"], False, id="nexus-like-file"),
    ],
)
def test_matches_file(tmp_path, groups, expected):
    """Check which HDF5 files the parser takes, by the groups at the top."""
    probe = FileProbe.from_path(write_h5(tmp_path / "file.h5", groups))
    assert bool(BinnedHdf5Parser.match(probe)) is expected


def test_parse_reads_the_xarray():
    """
    Read the example file. The parser gives one entry, named "entry",
    with the data as an xarray, and remembers which file it came from.
    """
    parser = BinnedHdf5Parser()
    parser.parse(FileProbe.from_path(binned_file))
    assert list(parser.data) == ["entry"]
    entry = parser.data["entry"]
    assert isinstance(entry, BinnedData)
    assert isinstance(entry.xarray, xr.DataArray)
    assert entry.source == binned_file


def test_other_h5_file_is_not_read(tmp_path):
    """
    An HDF5 file without the groups "binned" and "axes" is not read.
    The error message names the parser, so the user knows what was tried.
    """
    other = write_h5(tmp_path / "raw.h5", ["entry"])
    with pytest.raises(Exception, match="BinnedHdf5Parser"):
        MPESReader().read(template={}, file_paths=(str(other), str(config_file)))


def test_xarray_object_is_still_read():
    """
    An xarray can also be given in Python instead of a file, as before.
    Its data and axis names must end up in the NeXus template.
    """
    xarray = xr.DataArray(
        np.ones((2, 3)),
        dims=["kx", "ky"],
        coords={"kx": [1.0, 2.0], "ky": [1.0, 2.0, 3.0]},
    )
    template = MPESReader().read(
        template={}, file_paths=(str(config_file),), objects=(xarray,)
    )
    assert np.array_equal(template["/ENTRY[entry]/DATA[data]/data"], xarray.values)
    assert template["/ENTRY[entry]/DATA[data]/@axes"] == ["kx", "ky"]


def test_axis_without_unit_gives_no_unit(tmp_path):
    """
    Write a binned file whose axis "E" has no unit. The axis is still
    written, but without a unit. Before, the unit was an empty text "".
    """
    path = tmp_path / "no_units.h5"
    with h5py.File(path, "w") as file:
        file["binned/BinnedData"] = np.ones(3)
        file["axes/ax0"] = np.arange(3.0)
        file["axes/ax0"].attrs["name"] = "E"
        file.create_group("metadata")
    template = MPESReader().read(template={}, file_paths=(str(path), str(config_file)))
    assert "/ENTRY[entry]/DATA[data]/AXISNAME[E]" in template
    assert template.get("/ENTRY[entry]/DATA[data]/AXISNAME[E]/@units") is None


def test_default_config_is_used_without_config_file():
    """
    Convert the example file without giving a config file. The reader then
    uses the config file of the NOMAD example, and the data is written.
    """
    reader = MPESReader()
    template = reader.read(template={}, file_paths=(str(binned_file),))
    assert str(reader.config_file).endswith(
        "nomad/example_uploads/example/config_file.json"
    )
    assert template["/ENTRY[entry]/DATA[data]/DATA[data]"] is not None


def test_given_config_file_wins_over_default():
    """A config file given by the user is used instead of the default one."""
    reader = MPESReader()
    reader.read(template={}, file_paths=(str(binned_file), str(config_file)))
    assert reader.config_file == str(config_file)
