# Copyright 2026 David Benedeki, All rights reserved.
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

from __future__ import annotations

import pytest

from dbd.core.simple_config import SimpleConfig


def test_has_key_reports_whether_key_exists():
    config = SimpleConfig({"name": "example"})

    assert "name" in config
    assert "missing" not in config


def test_get_returns_configured_value_and_presence():
    value = {"nested": ["value"]}
    config = SimpleConfig({"value": value})

    result = config.get("value")

    assert result is value


def test_get_raises_for_missing_key():
    with pytest.raises(KeyError):
        SimpleConfig({}).get("missing")


def test_get_returns_missing_status_when_failure_is_disabled():
    assert SimpleConfig({}).get("missing", fail_on_missing=False) is None


def test_get_distinguishes_configured_none_from_missing_key():
    assert SimpleConfig({"value": None}).get("value") is None


def test_get_as_str_returns_value_and_joins_lists():
    config = SimpleConfig({"name": "example", "items": ["one", 2, True]})

    assert config.get_as_str("name") == "example"
    assert config.get_as_str("items") == "one\n2\nTrue"
    assert SimpleConfig({"value": 42}).get_as_str("value") == "42"


def test_get_as_str_optional_returns_none_for_missing_key():
    assert SimpleConfig({"name": None}).get_as_str_optional("name") is None


@pytest.mark.parametrize(
    ("getter", "value", "expected"),
    [
        ("get_as_int", "42", 42),
        ("get_as_bool", 1, True),
        ("get_as_float", "3.14", 3.14),
    ],
)
def test_scalar_getters_convert_values(getter, value, expected):
    config = SimpleConfig({"value": value})

    assert getattr(config, getter)("value") == expected


@pytest.mark.parametrize(
    ("getter", "value", "target_type"),
    [
        ("get_as_int", "not an integer", "int"),
        ("get_as_bool", "maybe", "bool"),
        ("get_as_float", "not a float", "float"),
        ("get_as_dict", "not a dictionary", "dict"),
    ],
)
def test_conversion_errors_report_target_type(getter, value, target_type):
    with pytest.raises(ValueError) as exc_info:
        getattr(SimpleConfig({"value": value}), getter)("value")

    assert str(exc_info.value) == f"Configuration key 'value' cannot be converted to {target_type}"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (True, True),
        (False, False),
        ("true", True),
        (" YES ", True),
        ("1", True),
        ("false", False),
        ("no", False),
        ("0", False),
    ],
)
def test_get_as_bool_converts_supported_values(value, expected):
    assert SimpleConfig({"value": value}).get_as_bool("value") is expected


def test_get_as_bool_rejects_invalid_value():
    with pytest.raises(ValueError, match="cannot be converted to bool"):
        SimpleConfig({"value": "maybe"}).get_as_bool("value")


def test_get_as_list_returns_list_or_wraps_scalar():
    config = SimpleConfig({"items": ["one", "two"], "item": "one"})

    assert config.get_as_list("items") == ["one", "two"]
    assert config.get_as_list("item") == ["one"]


def test_get_as_list_returns_configured_list_reference():
    value = ["one"]
    config = SimpleConfig({"items": value})

    assert config.get_as_list("items") is value


def test_get_as_config_returns_config_for_mapping():
    config = SimpleConfig({"nested": {"name": "example"}})

    nested = config.get_as_config("nested")

    assert isinstance(nested, SimpleConfig)
    assert nested._data == {"name": "example"}


def test_get_as_dict_returns_mapping_reference():
    value = {"nested": ["value"]}

    assert SimpleConfig({"value": value}).get_as_dict("value") is value


@pytest.mark.parametrize("value", ["example", 42, True, 3.14])
def test_get_as_dict_rejects_scalar_value(value):
    with pytest.raises(ValueError, match="cannot be converted to dict"):
        SimpleConfig({"value": value}).get_as_dict("value")


@pytest.mark.parametrize("value", ["example", 42, True, 3.14])
def test_get_as_config_rejects_scalar_value(value):
    with pytest.raises(ValueError, match="cannot be converted to dict"):
        SimpleConfig({"value": value}).get_as_config("value")


@pytest.mark.parametrize(
    "getter",
    [
        "get_as_str",
        "get_as_int",
        "get_as_bool",
        "get_as_float",
        "get_as_list",
        "get_as_dict",
        "get_as_config",
    ],
)
def test_getters_raise_for_missing_values(getter):
    with pytest.raises(KeyError):
        getattr(SimpleConfig({}), getter)("missing")


@pytest.mark.parametrize(
    ("getter", "default"),
    [
        ("get_as_str", "fallback"),
        ("get_as_int", 5),
        ("get_as_bool", False),
        ("get_as_float", 1.5),
        ("get_as_list", ["fallback"]),
        ("get_as_dict", {"fallback": True}),
        ("get_as_config", {"fallback": True}),
    ],
)
def test_getters_use_default_for_none_value(getter, default):
    config = SimpleConfig({"value": None})

    result = getattr(config, getter)("value", default)

    if getter == "get_as_config":
        assert isinstance(result, SimpleConfig)
        assert result._data == default
    else:
        assert result == default
