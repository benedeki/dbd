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

from collections.abc import Callable
from typing import Any, TypeVar, get_origin, get_type_hints

T = TypeVar("T")

class SimpleConfig:
    """Wrapper providing typed access to a configuration dictionary."""

    _data: dict[str, Any]

    def __init__(self, data: dict[str, Any]):
        """Initialize a configuration wrapper.

        :param data: Configuration values.
        :return: None.
        """
        self._data = data

    def __contains__(self, key: str) -> bool:
        """Check whether a configuration key exists.

        :param key: Key to look up.
        :return: ``True`` if the key exists, otherwise ``False``.
        """
        return key in self._data

    def get(self, key: str, fail_on_missing: bool = True) -> Any:
        """Return a raw configuration value.

        :param key: Key to look up.
        :return: The value associated with the key.
        :raises KeyError: If the key is absent
        """
        (value, _) = self._get_value(key, fail_on_missing=fail_on_missing)
        return value

    def get_as_str_optional(self, key: str) -> str | None:
        """Return a value as a string when present.

        :param key: Key to look up.
        :return: A string representation, or ``None`` if the key is absent or
            its value is ``None``.
        """
        (value, _) = self._get_value(key, fail_on_missing=False)
        if value is None:
            return None
        if isinstance(value, list):
            result = "\n".join(str(x) for x in value)
            return result
        return str(value)

    def get_as_str(self, key: str, default: str | None = None) -> str:
        """Return a required or defaulted string value.

        :param key: Key to look up.
        :param default: Value to return when the key is absent or its value is
            ``None``.
        :return: The value converted to a string.
        :raises KeyError: If the key is absent or its value is ``None`` and no
            default is provided.
        """
        return self._get_typed(key, self._to_str, default)

    def get_as_int(self, key: str, default: int | None = None) -> int:
        """Return a required or defaulted integer value.

        :param key: Key to look up.
        :param default: Value to return when the key is absent or its value is
            ``None``.
        :return: The value converted to an integer.
        :raises KeyError: If the key is absent or its value is ``None`` and no
            default is provided.
        """
        return self._get_typed(key, int, default)

    def get_as_bool(self, key: str, default: bool | None = None) -> bool:
        """Return a required or defaulted boolean value.

        :param key: Key to look up.
        :param default: Value to return when the key is absent or its value is
            ``None``.
        :return: The normalized boolean value.
        :raises KeyError: If the key is absent or its value is ``None`` and no
            default is provided.
        :raises ValueError: If the value cannot be interpreted as a boolean.
        """
        return self._get_typed(key, self._to_bool, default)

    def get_as_float(self, key: str, default: float | None = None) -> float:
        """Return a required or defaulted floating-point value.

        :param key: Key to look up.
        :param default: Value to return when the key is absent or its value is
            ``None``.
        :return: The value converted to a float.
        :raises KeyError: If the key is absent or its value is ``None`` and no
            default is provided.
        """
        return self._get_typed(key, float, default)

    def get_as_list(self, key: str, default: list[Any] | None = None) -> list[Any]:
        """Return a value as a list.

        :param key: Key to look up.
        :param default: Value to return when the key is absent or its value is
            ``None``.
        :return: The existing list or a single value wrapped in a list.
        :raises KeyError: If the key is absent or its value is ``None`` and no
            default is provided.
        """
        return self._get_typed(key, self._to_list, default)

    def get_as_dict(self, key: str, default: dict[str, Any] | None = None) -> dict[str, Any]:
        """Return a configuration value as a dictionary.

        :param key: Key to look up.
        :param default: Value to return when the key is absent or its value is
            ``None``.
        :return: The configuration dictionary.
        :raises KeyError: If the key is absent or its value is ``None`` and no
            default is provided.
        :raises ValueError: If the value is not a dictionary.
        """
        return self._get_typed(key, self._to_dict, default)

    def get_as_config(self, key: str, default: dict[str, Any] | None = None) -> SimpleConfig:
        """Return a nested configuration wrapper.

        :param key: Key containing the nested configuration.
        :param default: Dictionary to wrap when the key is absent or its value
            is ``None``.
        :return: A configuration wrapper around the nested dictionary.
        :raises KeyError: If the key is absent or its value is ``None`` and no
            default is provided.
        :raises ValueError: If the value is not a dictionary.
        """
        return SimpleConfig(self.get_as_dict(key, default))

    def _get_value(self, key: str, fail_on_missing: bool = False) -> tuple[Any, bool]:
        """Return a raw configuration value if it exists.

        :param key: Key to look up.
        :param fail_on_missing: Whether to raise an error if the key is missing.
        :return: A tuple containing the value and a boolean indicating whether the key exists.

        """
        if key in self._data:
            return self._data[key], True
        if fail_on_missing:
            raise KeyError(f"Configuration key '{key}' not found.")
        return None, False

    def _get_typed(
        self,
        key: str,
        convert: Callable[[Any], T],
        default: T | None = None,
    ) -> T:
        value, exists = self._get_value(key, fail_on_missing=False)
        if not exists or value is None:
            if default is not None:
                return default  # narrowed to T
            raise KeyError(f"Configuration key '{key}' not found.")
        try:
            return convert(value)
        except (TypeError, ValueError):
            target_type = convert if isinstance(convert, type) else get_type_hints(convert).get("return")
            target_type = get_origin(target_type) or target_type
            target_type_name = getattr(target_type, "__name__", "value")
            raise ValueError(
                f"Configuration key '{key}' cannot be converted to {target_type_name}"
            ) from None # to suppress the original exception that may contain sensitive information

    def _to_str(self, value: Any) -> str:
        if isinstance(value, list):
            return "\n".join(str(item) for item in value)
        return str(value)

    def _to_list(self, value: Any) -> list[Any]:
        return value if isinstance(value, list) else [value]

    def _to_bool(self, value: Any) -> bool:
        if isinstance(value, bool):
            return value
        lowered = str(value).strip().lower()
        if lowered in ("true", "1", "yes", "on"):
            return True
        if lowered in ("false", "0", "no", "off"):
            return False
        raise ValueError(f"Cannot interpret '{value}' as boolean")

    def _to_dict(self, value: Any) -> dict[str, Any]:
        if isinstance(value, dict):
            return value
        raise ValueError(f"'{value}' is not a dictionary.")
