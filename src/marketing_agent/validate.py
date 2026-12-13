"""Checks a business's config.json and says what is wrong in plain words.

Messages name the field and what is expected. They never repeat the rejected value,
because someone may have pasted a secret there.
"""

import json
import math
import re
from collections.abc import Iterator
from functools import cache
from typing import Any
from zoneinfo import available_timezones

from jsonschema import Draft202012Validator, validators
from jsonschema.exceptions import ValidationError

from marketing_agent.resources import product_file

EXPECTED = {
    "type": "must be of type {0}",
    "const": "must be {0}",
    "pattern": "has the wrong format",
    "minLength": "must have at least {0} characters",
    "maxLength": "must have at most {0} characters",
    "minItems": "must have at least {0} entries",
    "maxItems": "must have at most {0} entries",
    "uniqueItems": "must not repeat an entry",
    "minimum": "must be {0} or more",
    "maximum": "must be {0} or less",
    "exclusiveMinimum": "must be more than {0}",
}


def _is_number(_: object, value: object) -> bool:
    if isinstance(value, float):
        return math.isfinite(value)
    return isinstance(value, int) and not isinstance(value, bool)


def _pattern(_: object, pattern: str, value: object, __: object) -> Iterator[ValidationError]:
    # In Python `$` also matches before a final line break, so that is refused separately.
    if isinstance(value, str) and (value.endswith("\n") or not re.search(pattern, value)):
        yield ValidationError("wrong format")


# Stricter than the standard: NaN and Infinity are not numbers, because no budget check would stop them.
_Validator = validators.extend(
    Draft202012Validator,
    validators={"pattern": _pattern},
    type_checker=Draft202012Validator.TYPE_CHECKER.redefine("number", _is_number),
)


@cache
def _validator() -> Any:
    return _Validator(json.loads(product_file("schemas/config.schema.json").read_text(encoding="utf-8")))


def config_problems(config: object, slug: str | None = None) -> list[str]:
    """One line per problem; empty when the config is valid. `slug` is the folder the config belongs to."""
    problems = {line for error in _validator().iter_errors(config) for line in _describe(error)}
    business = config.get("business") if isinstance(config, dict) else None
    if isinstance(business, dict):
        zone = business.get("timezone")
        if isinstance(zone, str) and zone not in _time_zones():
            problems.add("business.timezone: must be an IANA time zone, for example Asia/Kolkata")
        if slug is not None and isinstance(business.get("slug"), str) and business["slug"] != slug:
            problems.add(f"business.slug: must be '{slug}', the name of the business's folder")
    return sorted(problems)


@cache
def _time_zones() -> frozenset[str]:
    return frozenset(available_timezones() - {"Factory", "localtime", "posixrules"})


def _describe(error: ValidationError) -> list[str]:
    field = ".".join(str(part) for part in error.absolute_path)
    rule, limit, value = str(error.validator), error.validator_value, error.instance
    if rule == "required" and isinstance(limit, list):
        return [f"{_join(field, name)}: is missing" for name in limit if name not in value]
    if rule == "additionalProperties":
        known: dict[str, Any] = error.schema.get("properties", {}) if isinstance(error.schema, dict) else {}
        unknown = len([name for name in value if name not in known])
        return [f"{field or 'config'}: has {unknown} unknown setting(s); allowed: {', '.join(sorted(known))}"]
    if rule == "enum" and isinstance(limit, list):
        return [f"{field or 'config'}: must be one of {', '.join(str(item) for item in limit)}"]
    if isinstance(limit, list):
        limit = " or ".join(str(item) for item in limit)
    text = EXPECTED.get(rule, "is not allowed here").format(limit)
    hint = error.schema.get("description") if isinstance(error.schema, dict) else None
    return [f"{field or 'config'}: {text}" + (f" ({hint})" if hint else "")]


def _join(field: str, name: str) -> str:
    return f"{field}.{name}" if field else name
