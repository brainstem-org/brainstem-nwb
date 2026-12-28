"""
Export format 3.0: the renamed free-form fields, extra field definitions and values, and 2.x files still read.

``extra_fields`` (tests/fixtures/scenarios.py) is a synthetic 3.0 export shaped as the server writes one;
``server_contract_3_0*.json`` were written by the server's own exporter (tests/test_contract.py).
"""

import copy
import json

import pytest

from brainstem_nwb import build_manifest, export_project
from brainstem_nwb._version import KNOWN_EXPORT_FORMATS
from brainstem_nwb.errors import ExportFormatError
from brainstem_nwb.normalize.kv import CustomField, extra_field_value, stored_value
from brainstem_nwb.retrieval.loader import is_newer_minor, load_export
from brainstem_nwb.store.datamodel import EXTRA_FIELD, FIELD_VALUE_LABELS, FIELD_VALUE_TABLES, inventory_data
from brainstem_nwb.store.graph import RecordStore
from brainstem_nwb.store.inventory import Inventory, get_inventory

from .conftest import EXPORTS, by_code, mapped_units, scenario, scenario_file
from .fixtures.scenarios import MISSING_DEFINITION

RENAMED_IN_3 = ("stem.project", "stem.session", "stem.subject", "stem.specimenset")


def as_format_2(payload: dict, version: str = "2.2") -> dict:
    """A 3.0 export as a 2.x server wrote the same records: no extra field labels or fields, and the free-form
    fields of projects, sessions, subjects and specimen sets under ``extra_content_json``."""
    payload = copy.deepcopy(payload)
    payload["export_info"]["format_version"] = version
    for label in (EXTRA_FIELD, *FIELD_VALUE_LABELS):
        payload["records"].pop(label, None)
        payload["export_info"]["counts"].pop(label, None)
    for label, records in payload["records"].items():
        for record in records:
            fields = record["fields"]
            fields.pop("extra_fields", None)
            if "free_form_fields" in fields:
                value = fields.pop("free_form_fields")
                if label in RENAMED_IN_3:
                    fields["extra_content_json"] = value
    return payload


@pytest.fixture(scope="module")
def unit():
    (mapped,), errors = mapped_units("extra_fields")
    assert errors == []
    return mapped


@pytest.fixture(scope="module")
def extended():
    (mapped,), _ = mapped_units("extra_fields", extensions=["brainstem"])
    return mapped


def custom_lines(mapped) -> list[str]:
    return mapped.nwb.nwbfile.notes.partition("Session custom fields:\n")[2].partition("\n\n")[0].splitlines()


class TestFormats:
    def test_reads_format_3(self):
        export = load_export(EXPORTS / "server_contract_3_0.json")
        assert (export.format_version, export.format_major, export.format_minor) == ("3.0", 3, 0)
        assert not is_newer_minor(export)
        assert {EXTRA_FIELD, *FIELD_VALUE_LABELS} <= set(export.records)
        manifest = build_manifest(export)
        assert manifest.source.format_version == "3.0" and manifest.source.unmapped_labels == []
        assert not {"EXPORT_MINOR_NEWER", "UNKNOWN_LABEL"} & set(by_code(manifest.warnings))

    def test_still_reads_format_2(self):
        for name, version in (("server_contract_2_1.json", "2.1"), ("server_contract_2_2.json", "2.2")):
            export = load_export(EXPORTS / name)
            assert (export.format_version, export.format_major) == (version, 2) and not is_newer_minor(export)
            manifest = build_manifest(export)
            assert not {"EXPORT_MINOR_NEWER", "UNKNOWN_LABEL"} & set(by_code(manifest.warnings))
            assert not any(w.code == "UNKNOWN_FIELD" for u in manifest.units for w in u.warnings)

    @pytest.mark.parametrize("version, known", [("2.9", "2.2"), ("3.4", "3.0")])
    def test_newer_minor_of_a_known_major_is_read_and_reported(self, version, known):
        payload = scenario("ephys") if version.startswith("3") else as_format_2(scenario("ephys"))
        payload["export_info"]["format_version"] = version
        export = load_export(payload)
        assert is_newer_minor(export)
        (warning,) = by_code(build_manifest(export).warnings)["EXPORT_MINOR_NEWER"]
        assert f"export format {version} is newer than this release knows ({known})" in warning.message

    @pytest.mark.parametrize("version", ["1.3", "4.0", "10.2"])
    def test_other_majors_are_refused(self, version):
        with pytest.raises(ExportFormatError, match=rf"export format {version} is not supported; this release "
                                                    r"reads format 2\.x and 3\.x"):
            load_export({"export_info": {"format_version": version}, "records": {}})

    def test_known_formats(self):
        assert KNOWN_EXPORT_FORMATS == {2: 2, 3: 0}


class TestFormat2StillConverts:
    """A 2.x file names the free-form fields ``extra_content_json``; the result is that of the 3.0 file."""

    @pytest.mark.parametrize("name", ["ephys", "edge_cases", "exvivo_specimen"])
    def test_same_nwb_file_as_from_the_3_0_export(self, name):
        payload = scenario(name)
        old = as_format_2(payload, "2.9" if name == "edge_cases" else "2.2")
        assert "extra_content_json" in old["records"]["stem.session"][0]["fields"]
        assert "free_form_fields" not in json.dumps(old)
        new_units, old_units = _map(payload), _map(old)
        # Everything but where the file came from: the provenance names the source format and its checksum
        assert [u.nwb.model_dump(exclude={"provenance"}) for u in old_units] == [
            u.nwb.model_dump(exclude={"provenance"}) for u in new_units]
        assert [u.output.nwb_identifier for u in old_units] == [u.output.nwb_identifier for u in new_units]
        for old_unit in old_units:
            assert old_unit.nwb.provenance["source_format_version"] == old["export_info"]["format_version"]

    @pytest.mark.parametrize("name", ["ephys", "exvivo_specimen"])
    def test_same_extension_tables_as_from_the_3_0_export(self, name):
        """The ndx-brainstem tables differ only in the column a 2.x record has no field for: its (empty) list of
        extra fields is '[]' from a 3.0 file and empty from a 2.x file."""
        payload = scenario(name)
        (new_unit,), (old_unit,) = _map(payload, extensions=["brainstem"]), _map(as_format_2(payload),
                                                                                  extensions=["brainstem"])
        new_tables, old_tables = new_unit.nwb.brainstem.tables, old_unit.nwb.brainstem.tables
        assert [(t.name, t.columns) for t in old_tables] == [(t.name, t.columns) for t in new_tables]
        differing = set()
        for old_table, new_table in zip(old_tables, new_tables, strict=True):
            for old_row, new_row in zip(old_table.rows, new_table.rows, strict=True):
                differing |= {(column, old_row[column], new_row[column]) for column in new_row
                              if old_row[column] != new_row[column]}
        assert differing == {("extra_fields", "", "[]")}

    def test_custom_fields_of_a_2_x_file_are_mapped(self):
        (old_unit,) = _map(as_format_2(scenario("ephys")))
        assert "Session custom fields:\nroomTemperature: 22 C" in old_unit.nwb.nwbfile.notes
        (edge,) = _map(as_format_2(scenario("edge_cases"), "2.2"))
        assert "cage: C-12." in edge.nwb.subject.description and "legacy: list form" in edge.nwb.nwbfile.notes
        # The old field name is not reported as unknown, and not as left unmapped
        assert len(by_code(edge.warnings)["UNKNOWN_FIELD"]) == 1  # only the scenario's 'new_field'
        session = next(r for r in edge.records if r.label == "stem.session")
        assert "extra_content_json" not in session.fields and session.fields["free_form_fields"]
        assert session.unmapped_fields == ["new_field"]

    def test_the_loaded_export_keeps_the_file_as_it_is(self):
        payload = as_format_2(scenario("ephys"))
        export = load_export(payload)
        assert "extra_content_json" in export.records["stem.session"][0]["fields"]
        store = RecordStore(export)
        session = store.all("stem.session")[0]
        assert session.get("free_form_fields") == {"roomTemperature": "22 C"}
        assert "extra_content_json" not in session.fields
        assert payload == as_format_2(scenario("ephys"))  # the caller's dict is not changed

    def test_written_file_validates(self, tmp_path):
        result = export_project(export=as_format_2(scenario("ephys")), output_dir=tmp_path,
                                extensions=["brainstem"])
        assert result.exit_code == 0 and result.report.summary["error"] == 0
        assert result.manifest.source.format_version == "2.2"

    def test_data_model_of_a_2_x_server(self):
        """A server that still writes 2.x publishes the old field name; it is read under the new one."""
        documents = {
            "manifest.json": {"data_model": "specimen-1", "export_format_version": "2.2"},
            "datamodel_graph.json": {"nodes": [{"id": "stem.session", "fields": [
                {"name": "name", "kind": "char"}, {"name": "extra_content_json", "kind": "json"}]}], "edges": []},
            "api_surface.json": {"resources": []},
            "schemas.json": {"families": []},
        }
        inventory = Inventory(inventory_data(documents))
        assert set(inventory.fields("stem.session")) == {"name", "free_form_fields"}
        # The value tables are described by this release when the server's documents leave them out
        assert inventory.relation("modules.behaviorfieldvalue", "behavior").target == "modules.behavior"
        assert inventory.relation("stem.sessionfieldvalue", "definition").target == EXTRA_FIELD
        assert inventory.fields("stem.sessionfieldvalue")["value_number"] == {"type": "float"}


def _map(payload, **options):
    from brainstem_nwb.config import ExportOptions
    from brainstem_nwb.mapping.pipeline import map_unit
    from brainstem_nwb.normalize.units import plan_units

    export = load_export(payload)
    store = RecordStore(export)
    opts = ExportOptions(**options)
    units, _errors = plan_units(store, allow_no_subject=opts.allow_no_subject, infer_subjects=opts.infer_subjects,
                                subject_label_field=opts.subject.label_field, sessions=opts.sessions)
    return [map_unit(store, planned, opts, export) for planned in units]


class TestValues:
    def test_value_tables_are_those_of_the_server_data_model(self):
        """Each kind of record links its extra fields through the value table this release reads."""
        inventory = get_inventory()
        assert len(FIELD_VALUE_TABLES) == 12
        for label, (value_label, parent_field) in FIELD_VALUE_TABLES.items():
            relation = inventory.relation(label, "extra_fields")
            assert relation is not None and (relation.target, relation.through) == (EXTRA_FIELD, value_label), label
            assert inventory.relation(value_label, parent_field).target == label
            assert "free_form_fields" in inventory.fields(label), label

    @pytest.mark.parametrize("fields, expected", [
        ({"value_integer": 120}, 120),
        ({"value_number": 4.0}, 4),  # a whole number of the type Number, as the server shows it
        ({"value_number": 87.5}, 87.5),
        ({"value_boolean": False}, False),  # false is a value
        ({"value_date": "2024-01-23"}, "2024-01-23"),
        ({"value_text": "Group"}, "Group"),
        ({"value_number": None, "value_integer": None, "value_text": None}, None),
    ])
    def test_stored_value(self, fields, expected):
        value = stored_value(fields)
        assert value == expected and type(value) is type(expected)

    def test_value_joined_with_its_definition(self):
        definition = {"key": "rewardVolume", "label": "Reward volume", "unit": "µL", "value_type": "number"}
        field = extra_field_value({"value_number": 4.0}, definition, "d-1")
        assert field == CustomField(key="rewardVolume", value="4", label="Reward volume", unit="µL",
                                    value_type="number", definition="d-1")
        assert field.text() == "Reward volume (rewardVolume): 4 µL"
        assert field.as_dict() == {"key": "rewardVolume", "value": "4", "label": "Reward volume", "unit": "µL",
                                   "value_type": "number", "definition": "d-1"}
        flag = extra_field_value({"value_boolean": False}, {"key": "bleeding", "label": "Bleeding", "unit": "",
                                                            "value_type": "boolean"}, "d-2")
        assert flag.text() == "Bleeding (bleeding): false" and "unit" not in flag.as_dict()
        orphan = extra_field_value({"value_text": "kept"}, None, "d-3")
        assert orphan.text() == "extra field d-3: kept"
        assert CustomField(key="rig", value="B").text() == "rig: B"
        assert CustomField(key="rig", value="B").as_dict() == {"key": "rig", "value": "B"}

    def test_store_reads_the_values_of_a_record(self):
        store = RecordStore(load_export(scenario("extra_fields")))
        session = store.all("stem.session")[0]
        pairs = store.field_values(session)
        assert [(d.get("label") if d else None, d.get("key") if d else None) for _v, d in pairs] == [
            (None, None), ("Completed trials", "nTrials"), ("Number of trials", "nTrials"),
            ("Reward volume", "rewardVolume"), ("Sleep scored", "sleepScored")]
        assert all(v.label == "stem.sessionfieldvalue" and v.get("session") == session.pk for v, _d in pairs)
        assert store.field_values(store.all("stem.epoch")[0]) == []  # an epoch holds no extra fields


class TestMapping:
    def test_session_values_go_to_the_notes(self, unit):
        assert custom_lines(unit) == [
            "rig: B", "roomTemperature: 22.5",  # free-form fields
            f"extra field {MISSING_DEFINITION}: kept",  # its definition is not in the export
            "Completed trials (nTrials): 95", "Number of trials (nTrials): 120",  # two definitions of one key
            "Reward volume (rewardVolume): 4 µL", "Sleep scored (sleepScored): false",
        ]
        (mapping,) = [m for m in unit.mappings if m.rule_id == "notes.session_fields"]
        assert mapping.state == "present"
        assert sorted((s.label, s.pk) for s in mapping.sources) == [
            ("stem.session", unit.session.id), *[("stem.sessionfieldvalue", str(pk)) for pk in range(1, 6)]]

    def test_subject_values_go_to_the_description(self, unit):
        assert unit.nwb.subject.description == (
            "Strain RRID: RRID:IMSR_JAX:000664. cage: C-12. Housing (housing): Group. "
            f"Weaning date (weaningDate): 2024-01-23. BrainSTEM subject: {unit.subject.id}.")

    def test_project_values_are_in_the_manifest(self):
        manifest = build_manifest(scenario_file("extra_fields"))
        (project,) = manifest.projects
        grant = next(r for r in load_export(scenario("extra_fields")).records[EXTRA_FIELD]
                     if r["fields"]["key"] == "grantNumber")
        assert project.custom_fields == [
            {"key": "funder", "value": "Example Foundation"},
            {"key": "grantNumber", "value": "SYN-0001", "label": "Grant number", "value_type": "text",
             "definition": grant["pk"]},
        ]

    def test_every_value_is_in_the_unit_or_reported(self, unit):
        """Nothing is dropped silently: each value record is kept in the manifest with its role, and what has no
        core NWB destination is named in the notes and warned about."""
        export = load_export(scenario("extra_fields"))
        values = {(label, str(r["pk"])) for label in FIELD_VALUE_LABELS for r in export.records[label]}
        in_unit = {(e.label, e.pk): e for e in unit.records if e.label in FIELD_VALUE_LABELS}
        assert set(in_unit) == values and len(values) == 15
        left_out = {key for key, entry in in_unit.items() if entry.roles == ["extra_field_value_left_out"]}
        assert left_out == {("modules.procedurefieldvalue", "2"), ("modules.consumablestockfieldvalue", "2")}
        assert all(entry.roles == ["extra_field_value"] for key, entry in in_unit.items() if key not in left_out)
        # Mapped values are not reported as unmapped; the others are, by the column that holds the value
        unmapped = {f"{e.label}.{name}" for e in unit.records for name in e.unmapped_fields}
        assert not any(name.startswith(("stem.sessionfieldvalue", "stem.subjectfieldvalue")) for name in unmapped)
        assert {"modules.behaviorfieldvalue.value_number", "modules.dataacquisitionfieldvalue.value_text",
                "modules.procedurefieldvalue.value_boolean", "modules.equipmentfieldvalue.value_date",
                "modules.consumablestockfieldvalue.value_boolean", "stem.projectfieldvalue.value_text",
                "modules.behavior.free_form_fields", "modules.procedure.free_form_fields",
                "modules.consumablestock.free_form_fields", "stem.project.free_form_fields"} <= unmapped
        notes = unit.nwb.nwbfile.notes
        assert "modules.behaviorfieldvalue.value_number" in notes.partition("Kept in the conversion manifest only")[2]
        assert "UNMAPPED_FIELDS" in by_code(unit.warnings)
        # The administrative value is attributed with its reason
        (excluded,) = [a for a in unit.attribution if a.label == "modules.consumablestockfieldvalue"]
        assert excluded.decision == "excluded" and "ordering" in excluded.reason

    def test_definitions_follow_their_values(self, unit):
        export = load_export(scenario("extra_fields"))
        by_key = {(r["fields"]["key"], r["fields"]["label"]): r["pk"] for r in export.records[EXTRA_FIELD]}
        roles = {e.pk: e.roles for e in unit.records if e.label == EXTRA_FIELD}
        assert by_key[("notUsed", "Not used")] not in roles  # no value names it
        assert roles[by_key[("unitPrice", "Unit price")]] == ["extra_field_left_out"]
        assert roles[by_key[("bleeding", "Bleeding")]] == ["extra_field", "extra_field_left_out"]
        assert roles[by_key[("nTrials", "Number of trials")]] == ["extra_field"]
        manifest = build_manifest(scenario_file("extra_fields"))
        assert manifest.coverage.records_unreached == {EXTRA_FIELD: [by_key[("notUsed", "Not used")]]}

    def test_missing_definition_is_warned(self, unit):
        (warning,) = by_code(unit.warnings)["EXTRA_FIELD_DEFINITION_MISSING"]
        assert warning.severity == "warning" and "1 extra field value(s)" in warning.message
        (plain,), _ = mapped_units("ephys")
        assert "EXTRA_FIELD_DEFINITION_MISSING" not in by_code(plain.warnings)

    def test_no_unknown_labels_or_fields(self, unit):
        manifest = build_manifest(scenario_file("extra_fields"))
        assert manifest.source.unmapped_labels == []
        assert not {"UNKNOWN_LABEL", "EXPORT_MINOR_NEWER"} & set(by_code(manifest.warnings))
        assert "UNKNOWN_FIELD" not in by_code(unit.warnings)

    def test_written_file_holds_the_values(self, tmp_path):
        from brainstem_nwb.nwb.canonical import canonical_summary

        result = export_project(export_file=scenario_file("extra_fields"), output_dir=tmp_path)
        assert result.exit_code == 0 and result.report.summary["error"] == 0
        summary = canonical_summary(result.files[0])
        assert "Reward volume (rewardVolume): 4 µL" in summary["notes"]
        assert "Housing (housing): Group." in summary["subject"]["description"]


class TestExtensionTables:
    ndx_brainstem = pytest.importorskip("ndx_brainstem")

    def test_definitions_and_values_are_tables(self, extended):
        tables = {t.name: t for t in extended.nwb.brainstem.tables}
        definitions, values = tables["extra_fields"], tables["extra_field_values"]
        assert definitions.brainstem_models == [EXTRA_FIELD]
        assert set(values.brainstem_models) <= set(FIELD_VALUE_LABELS) and len(values.brainstem_models) == 8
        links = {c.name: c.link_table for c in values.columns if c.link_table}
        assert links == {"definition": "extra_fields", "session": "sessions", "subject": "subjects",
                         "project": "projects", "behavior": "behaviors", "data_acquisition": "acquisitions",
                         "procedure": "procedures", "equipment": "lab_resources",
                         "consumable_stock": "lab_resources"}
        reward = next(r for r in values.rows if r["value_number"] == "4.0")  # the value as stored
        assert reward["brainstem_model"] == "stem.sessionfieldvalue"
        definition = definitions.rows[reward["definition"][0]]
        assert (definition["key"], definition["label"], definition["unit"], definition["value_type"]) == (
            "rewardVolume", "Reward volume", "µL", "number")
        assert tables["sessions"].rows[reward["session"][0]]["record_name"] == "SM07_task"
        flag = next(r for r in values.rows if r["brainstem_model"] == "modules.procedurefieldvalue")
        assert flag["value_boolean"] == "false" and tables["procedures"].rows[flag["procedure"][0]]["type"] == (
            "VirusInjection")
        orphan = next(r for r in values.rows if r["value_text"] == "kept")
        assert orphan["definition"] == [] and json.loads(orphan["unresolved_links"]) == {
            "definition": [MISSING_DEFINITION]}

    def test_records_link_their_definitions_and_keep_free_form_fields(self, extended):
        tables = {t.name: t for t in extended.nwb.brainstem.tables}
        (session,) = tables["sessions"].rows
        keys = sorted(tables["extra_fields"].rows[i]["key"] for i in session["extra_fields"])
        assert keys == ["nTrials", "nTrials", "rewardVolume", "sleepScored"]
        assert json.loads(session["free_form_fields"]) == {"rig": "B", "roomTemperature": 22.5}
        (behavior,) = tables["behaviors"].rows
        assert json.loads(behavior["free_form_fields"]) == {"cueSet": "A"}

    def test_values_left_out_of_the_file(self, extended):
        tables = {t.name: t for t in extended.nwb.brainstem.tables}
        text = extended.nwb.brainstem.model_dump_json()
        assert "120.5" not in text and "unitPrice" not in text  # ordering: inventory management
        assert "shelf" not in text  # a stock's free-form fields
        procedure_values = [r for r in tables["extra_field_values"].rows
                            if r["brainstem_model"] == "modules.procedurefieldvalue"]
        assert [r["value_boolean"] for r in procedure_values] == ["false"]  # not the later procedure's "true"
        stock_values = [r for r in tables["extra_field_values"].rows
                        if r["brainstem_model"] == "modules.consumablestockfieldvalue"]
        assert [r["value_boolean"] for r in stock_values] == ["true"]  # quality control is kept

    def test_written_file_validates(self, tmp_path):
        result = export_project(export_file=scenario_file("extra_fields"), output_dir=tmp_path,
                                extensions=["brainstem"])
        assert result.exit_code == 0
        assert result.report.summary["error"] == 0 and result.report.summary["warning"] == 0
        from pynwb import NWBHDF5IO

        with NWBHDF5IO(str(result.files[0]), "r") as io:
            metadata = io.read().lab_meta_data["brainstem"]
            assert metadata.export_format_version == "3.0"
            values = metadata.brainstem_tables["extra_field_values"].to_dataframe()
            assert len(values) == 13
            definitions = metadata.brainstem_tables["extra_fields"].to_dataframe()
            assert "Reward volume" in set(definitions["label"])

    @pytest.mark.parametrize("name", ["server_contract_3_0.json", "server_contract_3_0_session.json"])
    def test_server_built_export_with_the_extension(self, tmp_path, name):
        result = export_project(export_file=EXPORTS / name, output_dir=tmp_path, extensions=["brainstem"])
        assert result.exit_code == 0 and result.report.summary["error"] == 0
        (planned,) = result.manifest.units
        tables = {t.name: t for t in planned.nwb.brainstem.tables}
        rows = tables["extra_field_values"].rows
        # The values of the records in the file; those of the specimen set (not part of the session) are not
        assert sorted({r["brainstem_model"] for r in rows}) == [
            "modules.behaviorfieldvalue", "modules.consumablestockfieldvalue", "modules.dataacquisitionfieldvalue",
            "modules.equipmentfieldvalue", "modules.experimentalinterfacefieldvalue", "modules.procedurefieldvalue",
            "stem.projectfieldvalue", "stem.sessionfieldvalue", "stem.subjectfieldvalue"]
        stock = [r for r in rows if r["brainstem_model"] == "modules.consumablestockfieldvalue"]
        assert [(r["value_boolean"], r["value_date"]) for r in stock] == [("true", "")]  # 'opened on' is storage
        unreached = result.manifest.coverage.records_unreached
        assert {"stem.specimensetfieldvalue", "stem.specimenfieldvalue",
                "modules.specimenprocedurefieldvalue"} <= set(unreached)
