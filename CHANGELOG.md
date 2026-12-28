# Changelog

All notable changes to brainstem-nwb are documented here. The project follows semantic versioning. The mapping version, which tracks changes to what is written to NWB files, is listed separately.

## 0.2.0 (unreleased)

### Export format 3.0 (mapping version 1.4.0)

BrainSTEM now writes project and session exports in format 3.0, which 0.1.1 refuses ("export format 3.0 is not supported"). This release reads 3.0 and still reads 2.x files.

- **Both formats.** Format 3.0 renamed the field `extra_content_json` of projects, sessions, subjects and specimen sets to `free_form_fields`. A 2.x file is read under the new name, so both formats give the same NWB file from the same records. A newer minor version of either major (2.3, 3.1, ...) is read with the `EXPORT_MINOR_NEWER` notice; other majors are refused, as before.
- **Extra fields.** 3.0 adds extra fields: `stem.extrafield` holds the definitions (key, label, type, unit, limits, options), and each value is a record of its own in the table of its kind of record (`stem.sessionfieldvalue`, `stem.subjectfieldvalue`, `modules.behaviorfieldvalue` and nine more). A value is joined with its definition and written where custom fields already went:
  - a session's values in `NWBFile.notes` (section *Session custom fields*) as `Label (key): value unit`, after its free-form fields (`key: value`);
  - a subject's values in `Subject.description`, the same way;
  - a project's values in the manifest's project section (`custom_fields`, with `label`, `unit`, `value_type` and `definition` next to `key` and `value`).
- **Other kinds of record.** Values and free-form fields of behaviors, data acquisitions, procedures, specimen sets, specimens, specimen procedures, experimental interfaces, equipment and consumable stocks have no core NWB destination. They are kept in the manifest and named in each file's notes (*Kept in the conversion manifest only*, `UNMAPPED_FIELDS`), like every other field without one.
- **`--extension brainstem`.** Two new `ndx-brainstem` tables: `extra_fields` (the definitions) and `extra_field_values` (one row per value, linked to its definition and to the row of its record). Every record's `extra_fields` column links its definitions, and `free_form_fields` holds its free-form fields. No new extension release is needed (`ndx-brainstem` 0.2.x).
- **Left out of the NWB file, kept in the manifest:** values of a record that is itself left out (a procedure after the session, a planned procedure); a consumable stock's free-form fields; and values of extra fields in the categories *ordering* and *storage*, which are inventory management like a stock's cost and storage.
- **New warning** `EXTRA_FIELD_DEFINITION_MISSING`: a value names a definition that is not in the export, so it is written with the definition's id, without key, label and unit.
- **Whole numbers.** A whole number of the type Number is exported as `4.0` and written to the text as `4`, as BrainSTEM shows it. The `ndx-brainstem` tables keep the stored value.
- **Contract fixtures.** `tests/fixtures/exports/server_contract_3_0*.json` were written by the server's own exporter (`scripts/make_contract_export.py`) and hold a value for each of the twelve kinds of record. The synthetic scenarios and the example export are now in format 3.0; `extra_fields` is a new scenario. The 2.1 and 2.2 contract files are unchanged and still tested.
- `KNOWN_EXPORT_FORMATS` in `_version.py` lists the formats read (`{2: 2, 3: 0}`); `SUPPORTED_EXPORT_MAJOR` and `KNOWN_EXPORT_MINOR` now name the format the server writes (3.0).

### Fixed

- A device, device model, electrode group or stimulus site whose BrainSTEM name contains `:` (for example an equipment named "Ti:Sapphire laser") no longer fails the whole file with "name cannot contain a '/' or ':'": the colon is written as `-`, like `/` already was.

## 0.1.1 (2026-11-08)

### Export format 2.2

- Reads BrainSTEM project and session exports in format 2.2 without the `EXPORT_MINOR_NEWER` notice. In 2.2, data acquisitions and manipulations link to biology through their experimental interfaces only, which is how 0.1.0 already reads 2.1 exports, so the files written are unchanged (mapping version 1.3.0).
- The contract tests run against server-built exports in formats 2.1 and 2.2 (`tests/fixtures/exports/server_contract_2_2*.json`).
- The proposal to carry JSON schemas in the export is renumbered to a future 2.x format, since 2.2 is the interface-only format.

## 0.1.0 (2026-11-07)

### The BrainSTEM data model is read from the server (mapping version 1.3.0)

- brainstem-nwb no longer ships a copy of the BrainSTEM data model. It reads the record types, fields, links and type vocabularies from the server's reference documents (`/reference/data/`), caches them per server for an hour, and uses the cached copy when the server cannot be reached (`DATA_MODEL_CACHED`). `BRAINSTEM_NWB_DATA_MODEL` names a directory with the documents for offline machines; `brainstem-nwb data-model` fetches and shows the model.
- The manifest's `data_model` names the server, the data model generation, the export format and a checksum of the model used. A generation this release was not written for is reported as `DATA_MODEL_UNSUPPORTED`.
- Follows the production data model (`specimen-1`): data acquisitions and manipulations link procedures only through their interfaces, as the server's session export does; specimens record `laterality` (no `hemisphere` or `baseline_conditions`).
- Planned and cancelled sessions get no file (`SESSION_NOT_PERFORMED`); planned and cancelled procedures and specimen procedures are left out of the file and kept in the manifest (`PROCEDURE_NOT_PERFORMED`). Records without a status are performed.
- The code is MIT. The BrainSTEM data model and schemas are © BrainSTEM, all rights reserved; embedded schemas carry BrainSTEM's notice in the `schemas` table description.

### NWB extensions (mapping version 1.2.0)

- `--extension brainstem` writes every included BrainSTEM record, with every field and the links between them, as `ndx-brainstem` tables (pre-release extension, 0.2.x; install with `pip install "brainstem-nwb[extensions]"`).
- With `--extension brainstem`, coordinates of procedures and interfaces in stereotaxic absolute and Allen CCF systems are also written as `ndx-anatomical-localization` tables, linked to their `ndx-brainstem` rows (`--extension localization` is the same option).
- The `ndx-brainstem` schema table (extension 0.2.0) lists every BrainSTEM JSON schema the file's tables name, with its stable URL. `--embed-schemas` fetches the schemas from the server's public schema service and embeds them. Coordinates get their own `coordinates_schema` column.
- Materials link directly to their catalog consumable (`catalog_entry`), also when the usage names a stock. Stocks keep only their typed details (batch, titer, volume, aliquots).
- `--herd` writes ontology terms for species, strains, regions and device models as a HERD zip next to each file.
- Licenses, data storages and inventories are no longer written to NWB files (NWBFile.protocol lists protocols only); they stay in the manifest.
- An NWB Inspector check that crashes is reported as a warning, not an error.

### Export format 2.1 (mapping version 1.1.0)

- **Session exports.** Reads session exports (`export_info.scope`, `session_id`, `project_ids`). `export --session UUID` fetches one session's export through `BrainstemClient.export_session` when the API tools provide it. A session in several projects lists all of them in `experiment_description` and `keywords`.
- **Catalog records the export now includes:**
  - Brain regions and atlases: electrode-group and stimulus-site `location` from region acronyms, with full names and atlas in descriptions and procedure text.
  - Suppliers: `DeviceModel` with manufacturer and model number for hardware devices and probe designs; suppliers in material descriptions.
  - Publications: `related_publications` DOIs.
  - User names: who performed each procedure, episode personnel, and opt-in `experimenter_source = "session_creator"`.
  - Log entries: `Subject.weight` from the latest weighing before the session.
  - Behavioral paradigms and categories, setup types, regulatory authorities.
- **Restricted lab resources.** Resources the exporting user cannot read (`export_info.restricted`) are named in the text and reported as `RESTRICTED_LAB_RESOURCES`.
- **Contract fixtures.** Regenerated from the server's export builder, as a project export and a session export.

### First version

First release: metadata-only export. Mapping version 1.0.0. Manifest and validation report schemas 1.0.0.

#### Input

- Reads BrainSTEM project exports (format 2.x), from a downloaded file (`.json` or `.json.gz`) or fetched with `BrainstemClient.export_project()`.

#### Export units

- One NWB file per session and subject, named `sub-<subject>/sub-<subject>_ses-<session>.nwb`.
- Each record is attributed to the subject it belongs to, and every decision is documented.
- Specimen (ex vivo) sessions are supported.

#### What is written

**Session and subject**

- Session fields and project context.
- `Subject`: species, optionally as an NCBI Taxonomy IRI; strain; sex; date of birth; age; genotype.

**Procedures and manipulations**

- Surgery, virus and pharmacology narratives, from procedures and their materials.
- Stimulus notes, from manipulations.

**Devices**

- Devices from equipment and experimental interfaces.
- Electrode groups.
- Optogenetic stimulus sites.

**Other**

- The epochs table.
- Ex vivo slices.
- Behaviors in the notes.
- A provenance block.

#### Manifest and validation

- **Conversion manifest:** a value state for every NWB destination, coded warnings, raw-data references, and the records used.
- **Validation:**
  - pynwb schema validation.
  - NWB Inspector, with the DANDI configuration.
  - BrainSTEM semantic checks.
  - Reports in JSON and text.

#### Tools

- **CLI:** `export`, `manifest`, `validate`, `fetch`, `mapping`, `schema`.
- **Python API:** `export_project`, `export_session`, `build_manifest`, `validate_output`, `load_export`, `fetch_export`.

#### Reproducibility

- Deterministic NWB identifiers.
- `--reproducible` mode.
- Idempotent re-runs: files that are already up to date are kept.

#### Raw data (Phase 4)

- Designed only: the converter protocol, registry, data-path file and NeuroConv metadata hand-off.
