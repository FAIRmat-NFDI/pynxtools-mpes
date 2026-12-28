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
"""MPES reader implementation for the DataConverter."""

import logging
from dataclasses import dataclass
from functools import reduce
from importlib.resources import files
from typing import Any

import h5py
import numpy as np
import xarray as xr
from pynxtools.dataconverter.readers.multi.reader import MultiFormatReader
from pynxtools.dataconverter.readers.parsers.file_parser import FileParser
from pynxtools.dataconverter.readers.parsers.parsed_data import ParsedData
from pynxtools.dataconverter.readers.parsers.probe import FileProbe

logger = logging.getLogger("pynxtools")


def recursive_parse_metadata(
    node: h5py.Group | h5py.Dataset,
) -> dict:
    """Recurses through an hdf5 file, and parse it into a dictionary.

    Args:
        node (Union[h5py.Group, h5py.Dataset]): hdf5 group or dataset to parse into
            dictionary.

    Returns:
        dict: Dictionary of elements in the hdf5 path contained in node
    """
    if isinstance(node, h5py.Group):
        dictionary = {}
        for key, value in node.items():
            dictionary[key] = recursive_parse_metadata(value)

    else:
        entry = node[...]
        try:
            dictionary = entry.item()
            if isinstance(dictionary, (bytes, bytearray)) and dictionary is not None:
                dictionary = dictionary.decode()
        except ValueError:
            dictionary = entry

    return dictionary


def h5_to_xarray(faddr: str, mode: str = "r") -> xr.DataArray:
    """Read xarray data from formatted hdf5 file

    Args:
        faddr (str): complete file name (including path)
        mode (str, optional): hdf5 read/write mode. Defaults to "r".

    Raises:
        ValueError: Raised if data or axes are not found in the file.

    Returns:
        xr.DataArray: output xarray data
    """
    with h5py.File(faddr, mode) as h5_file:
        # Reading data array
        try:
            data = np.asarray(h5_file["binned"]["BinnedData"])
        except KeyError as exc:
            raise ValueError(
                "Wrong Data Format, the BinnedData was not found.",
            ) from exc

        # Reading the axes
        bin_axes = []
        bin_names = []

        try:
            for axis in h5_file["axes"]:
                bin_axes.append(h5_file["axes"][axis])
                bin_names.append(h5_file["axes"][axis].attrs["name"])
        except KeyError as exc:
            raise ValueError(
                "Wrong Data Format, the axes were not found.",
            ) from exc

        # load metadata
        metadata = None
        if "metadata" in h5_file:
            metadata = recursive_parse_metadata(h5_file["metadata"])

        # Segment to change Vset to V in lens voltages
        if "file" in metadata.keys():
            for k in list(metadata["file"]):
                if "VSet" in k:
                    key = k[:-3]
                    metadata["file"][key] = metadata["file"][k]
                    del metadata["file"][k]

        coords = {}
        for name, vals in zip(bin_names, bin_axes):
            coords[name] = vals

        xarray = xr.DataArray(data, dims=bin_names, coords=coords)

        for axis in range(len(bin_axes)):
            try:
                xarray[bin_names[axis]].attrs["unit"] = h5_file["axes"][
                    f"ax{axis}"
                ].attrs["unit"]
            except (KeyError, TypeError):
                # No unit in the file: leave it out instead of writing "".
                pass
        for name in ("units", "long_name"):
            try:
                xarray.attrs[name] = h5_file["binned"]["BinnedData"].attrs[name]
            except (KeyError, TypeError):
                # Not in the file: leave it out instead of writing "".
                pass

        if metadata is not None:
            xarray.attrs["metadata"] = metadata

        return xarray


def iterate_dictionary(dic, key_string):
    """Recursively iterate in dictionary and give back its values"""
    keys = key_string.split("/", 1)
    if keys[0] in dic:
        if len(keys) == 1:
            return dic[keys[0]]
        if not len(keys) == 1:
            return iterate_dictionary(dic[keys[0]], keys[1])
    else:
        return None


def rgetattr(obj, attr):
    """Get attributes recursively"""

    def _getattr(obj, attr):
        return getattr(obj, attr)

    if "index" in attr:
        axis = attr.split(".")[0]
        return obj.dims.index(f"{axis}")

    return reduce(_getattr, [obj] + attr.split("."))


@dataclass
class BinnedData(ParsedData):
    """What the parser read from a binned HDF5 file: one xarray.DataArray."""

    xarray: xr.DataArray | None = None


class BinnedHdf5Parser(FileParser):
    """
    Reads a binned HDF5 file: the binned data in the group ``binned``, one
    dataset per axis in the group ``axes``, and the metadata in ``metadata``.

    The file is recognized by the groups ``binned`` and ``axes`` at the top.
    """

    supported_file_extensions = (".h5", ".hdf5")

    @classmethod
    def matches_file(cls, probe: FileProbe) -> bool:
        return {"binned", "axes"} <= probe.hdf5_root_keys

    def _parse(self, probe: FileProbe, **options: Any) -> dict[str, ParsedData]:
        return {"entry": BinnedData(xarray=h5_to_xarray(str(probe.path)))}


class MPESReader(MultiFormatReader):
    """MPES-specific reader class"""

    supported_nxdls = ["NXmpes", "NXmpes_arpes"]
    file_parsers = [BinnedHdf5Parser]
    # The config of the NOMAD example is used when no config file is given.
    parser_configs = {
        BinnedHdf5Parser: files("pynxtools_mpes")
        / "nomad/example_uploads/example/config_file.json"
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # The xarray given as a Python object, see handle_objects.
        self.object_xarray: xr.DataArray | None = None

        self.extensions = {
            ".yml": self.handle_eln_file,
            ".yaml": self.handle_eln_file,
            ".json": self.set_config_file,
        }

    @property
    def data_xarray(self) -> xr.DataArray | None:
        """
        The xarray to write: the one read from the binned HDF5 file, or else
        the one given as a Python object.
        """
        parsed_entry = self.current_parsed_entry()
        if isinstance(parsed_entry, BinnedData) and parsed_entry.xarray is not None:
            return parsed_entry.xarray
        return self.object_xarray

    def handle_objects(self, objects: tuple[Any]) -> dict[str, Any]:
        if isinstance(objects, xr.DataArray):
            # Should normally be a tuple, but in the
            # past a single xarray object was passed.
            # This if-clause exists for backwards compatibility
            self.object_xarray = objects
            return {}
        if (
            isinstance(objects, tuple)
            and len(objects) > 0
            and isinstance(objects[0], xr.DataArray)
        ):
            self.object_xarray = objects[0]
            return {}

        logger.info(
            f"Error while reading objects: {objects} does not contain an xarray object."
            " Skipping the objects."
        )
        return {}

    def get_data(self, key: str, path: str) -> Any:
        try:
            value = rgetattr(obj=self.data_xarray, attr=path)
            if key.rsplit("/", maxsplit=1)[-1] == "@axes":
                return list(value)
            return value

        except ValueError:
            logger.warning(f"Incorrect axis name corresponding to the path {path}")

        except AttributeError:
            # An axis without a unit: then no unit is written.
            if path.endswith(".unit"):
                return None
            logger.warning(
                "Incorrect naming syntax or the xarray doesn't "
                f"contain entry corresponding to the path {path}"
            )

    def get_data_dims(self, key: str, path: str) -> list[str]:
        return list(map(str, self.data_xarray.dims))

    def get_attr(self, key: str, path: str) -> Any:
        return iterate_dictionary(self.data_xarray.attrs, path)


READER = MPESReader
