# Data from MPES instruments

The reader supports [HDF5](https://www.hdfgroup.org/solutions/hdf5/) files created using the MPES instruments at the Department of Physical Chemistry of the [Fritz Haber Institute of the Max Planck Society (FHI)](https://pc.fhi-berlin.mpg.de).

The reader for can be found [here](https://github.com/FAIRmat-NFDI/pynxtools-mpes/blob/main/src/pynxtools_mpes/reader.py).

Example data for the MPES reader is available [here](https://github.com/FAIRmat-NFDI/pynxtools-mpes/tree/main/tests/data).

## Which files the reader reads

The reader reads binned HDF5 files. In such a file, the group `binned` holds the binned data, the group `axes` holds one dataset for each axis, and the group `metadata` holds the metadata of the measurement. The reader recognizes a binned file by the two groups `binned` and `axes`. If an HDF5 file does not have them, the reader does not read it, and the error message tells you why.

Besides the HDF5 file, you can give an ELN file (`.yaml`) with more metadata, and a config file (`.json`) that says where each value goes in the NeXus file.

## The config file

You don't have to give a config file. Without one, the reader uses the config file of the NOMAD example, [`config_file.json`](https://github.com/FAIRmat-NFDI/pynxtools-mpes/blob/main/src/pynxtools_mpes/nomad/example_uploads/example/config_file.json){:target="_blank" rel="noopener"}. If you want to write the data differently, give your own config file with `-c`. The reader then uses your file instead.

## Example

This command converts the example data with the default config file:
```console
pynx convert xarray_saved_small_calibration.h5 eln_data.yaml --reader mpes --nxdl NXmpes_arpes --output example_eln.nxs
```

To use your own config file, add it with `-c`:
```console
pynx convert xarray_saved_small_calibration.h5 eln_data.yaml -c config_file.json --reader mpes --nxdl NXmpes_arpes --output example_eln.nxs
```

Feel free to contact FAIRmat if you want to create a parser for your research data.

