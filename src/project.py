"""
Projection layer -- the "configurable output" requirement.

Takes the internal canonical candidate record (full schema, always
complete) and a runtime config, and produces the requested output shape.
The canonical engine never changes; only this layer interprets config.

Config shape (see assignment spec / config/example_config.json):
{
  "fields": [
    {"path": "full_name", "type": "string", "required": true},
    {"path": "primary_email", "from": "emails[0]", "type": "string", "required": true},
    {"path": "phone", "from": "phones[0]", "type": "string", "normalize": "E164"},
    {"path": "skills", "from": "skills[].name", "type": "string[]", "normalize": "canonical"}
  ],
  "include_confidence": true,
  "on_missing": "null"   // "null" | "omit" | "error"
}
"""
import re


class ProjectionError(Exception):
    pass


def _resolve_path(record, path):
    """
    Resolve a simple path against the canonical record. Supports:
      field
      field[0]
      field[].subfield   (maps over a list of dicts, returns list of subfield)
    """
    list_map_match = re.match(r"^([a-zA-Z_]+)\[\]\.(.+)$", path)
    if list_map_match:
        field, sub = list_map_match.groups()
        items = record.get(field) or []
        return [item.get(sub) for item in items if isinstance(item, dict)]

    index_match = re.match(r"^([a-zA-Z_]+)\[(\d+)\]$", path)
    if index_match:
        field, idx = index_match.groups()
        items = record.get(field) or []
        idx = int(idx)
        return items[idx] if idx < len(items) else None

    return record.get(path)


def project(canonical_record, field_confidence, overall_confidence, provenance, config):
    fields_cfg = config.get("fields")
    include_confidence = config.get("include_confidence", False)
    include_provenance = config.get("include_provenance", config.get("include_confidence", False))
    on_missing = config.get("on_missing", "null")

    output = {}

    if not fields_cfg:
        # No projection requested -> return full canonical schema as-is.
        output = dict(canonical_record)
        if include_confidence:
            output["overall_confidence"] = overall_confidence
        if include_provenance:
            output["provenance"] = provenance
        return output

    for f in fields_cfg:
        out_path = f["path"]
        source_path = f.get("from", out_path)
        required = f.get("required", False)

        value = _resolve_path(canonical_record, source_path)

        is_missing = value in (None, [], "")
        if is_missing:
            if required and on_missing == "error":
                raise ProjectionError(f"Required field '{out_path}' is missing")
            if on_missing == "omit":
                continue
            value = None  # "null" policy, including for required-but-missing

        output[out_path] = value

    if include_confidence:
        output["overall_confidence"] = overall_confidence
        output["field_confidence"] = field_confidence
    if include_provenance:
        output["provenance"] = provenance

    return output
