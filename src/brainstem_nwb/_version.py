"""Version numbers of the package and of the formats it reads and writes."""

__version__ = "0.2.0"

# Bumped whenever a mapping rule changes what is written to an NWB file. It is part of every
# file's identifier, so the same BrainSTEM records exported with a different mapping get a new one.
MAPPING_VERSION = "1.4.0"

# Version of the conversion manifest (brainstem-nwb-manifest.json) and of the validation report.
MANIFEST_SCHEMA_VERSION = "1.0.0"
REPORT_SCHEMA_VERSION = "1.0.0"

# The BrainSTEM export formats this release reads: major version -> the newest minor version it knows.
# A newer minor of a known major is read too (minor versions only add labels and keys) and reported as
# EXPORT_MINOR_NEWER; another major is refused. Format 3.0 renamed ``extra_content_json`` to
# ``free_form_fields`` and added extra fields (``stem.extrafield`` and the ``*fieldvalue`` labels).
KNOWN_EXPORT_FORMATS = {2: 2, 3: 0}
# The format the BrainSTEM server writes now, which the mapping is described for.
SUPPORTED_EXPORT_MAJOR = 3
KNOWN_EXPORT_MINOR = KNOWN_EXPORT_FORMATS[SUPPORTED_EXPORT_MAJOR]

# Generations of the BrainSTEM data model (``data_model`` in the server's reference manifest) the mapping
# is written for. The data model itself is read from the server at run time.
SUPPORTED_DATA_MODELS = ("specimen-1",)

PACKAGE_URL = "https://github.com/brainstem-org/brainstem-nwb"
