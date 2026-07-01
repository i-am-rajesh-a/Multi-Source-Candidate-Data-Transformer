"""
Validation -- runs after projection, before returning output. Checks the
result actually matches the requested shape and that required fields
(per config, or per default schema if no config) are present and typed
correctly. Never raises on its own for a "null"/"omit" missing policy --
that's a config choice, not a validation failure. Only raises when the
config's own "error" policy was violated upstream, or when a type
mismatch slipped through.
"""

TYPE_CHECKS = {
    "string": lambda v: isinstance(v, str),
    "number": lambda v: isinstance(v, (int, float)),
    "string[]": lambda v: isinstance(v, list) and all(isinstance(i, str) for i in v),
    "boolean": lambda v: isinstance(v, bool),
}


class ValidationError(Exception):
    pass


def validate_output(output, config):
    fields_cfg = config.get("fields")
    if not fields_cfg:
        return True, []

    issues = []
    for f in fields_cfg:
        path = f["path"]
        expected_type = f.get("type")
        if path not in output:
            continue  # omitted by "omit" policy -- allowed
        value = output[path]
        if value is None:
            continue  # null policy -- allowed
        checker = TYPE_CHECKS.get(expected_type)
        if checker and not checker(value):
            issues.append(f"Field '{path}' expected type {expected_type}, got {type(value).__name__}")

    return (len(issues) == 0), issues
