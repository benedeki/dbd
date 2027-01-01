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

import hashlib
import re
from typing import Any

from dbd.abstract.abstract_destination_system import AbstractDestinationSystem
from dbd.abstract.abstract_record_keeper import AbstractRecordKeeper
from dbd.abstract.abstract_source_provider import AbstractSourceProvider
from dbd.core.configurable import Configurable
from dbd.core.operation_status import OpFailure, OpSuccess, OpWarning
from dbd.core.simple_config import SimpleConfig


class Driver(Configurable):
    """Coordinate source discovery, change detection, and deployment."""

    def __init__(self,
                 config: SimpleConfig,
                 record_keeper: AbstractRecordKeeper,
                 source_provider: AbstractSourceProvider,
                 destination_system: AbstractDestinationSystem):
        """Initialize a deployment driver.

        :param config: Driver configuration, including source mappings.
        :param record_keeper: Component used to track deployment state.
        :param source_provider: Component used to discover and read sources.
        :param destination_system: Component used to deploy source content.
        :return: None.
        """
        super().__init__(config)
        self._record_keeper = record_keeper
        self._source_provider = source_provider
        self._destination_system = destination_system
        self._mappings = self._extract_mappings()

    def install(self) -> dict[str, str]:
        """Deploy changed sources and return non-fatal warnings.

        :return: Mapping of source names to warning messages.
        :raises Exception: A destination initialization exception is passed to
            the record keeper and re-raised. An ``OpFailure`` result's error
            is passed to the record keeper, which re-raises it. A source-read
            exception is also passed to the record keeper with an empty source
            hash. Other exceptions raised directly while processing a source
            propagate after the destination is closed as unsuccessful.
        """
        self._record_keeper.start_session()
        success = False
        try:
            self._destination_system.init()
        except Exception as e:
            self._record_keeper.fail_session("init", "", e)
            raise
        try:
            warnings = self._push_source()
            success = True
        finally:
            self._destination_system.close(success)
        self._record_keeper.end_session(warnings)
        return warnings

    @staticmethod
    def _compute_hash(source: str) -> str:
        """Compute the Git-compatible SHA-1 hash of source content.

        :param source: Source content to hash.
        :return: The hexadecimal SHA-1 blob hash.
        """
        data = source.encode("utf-8")
        header = f"blob {len(data)}\0".encode()
        return hashlib.sha1(header + data).hexdigest()

    def _extract_mappings(self) -> dict[str, str]:
        """Convert configured mapping names to source placeholders.

        :return: Mapping whose keys are wrapped in ``{{`` and ``}}`` and whose
            values are strings.
        """
        mapping: dict[str, Any] = self.config.get_as_dict("mappings", {})
        start_marker = "{{"
        end_marker = "}}"
        return {f"{start_marker}{k}{end_marker}": str(v) for k, v in mapping.items()}

    def _map_source_variables(self, source: str) -> str:
        """Replace configured placeholders in source content.

        :param source: Source content containing mapping placeholders.
        :return: Source content with placeholders replaced.
        """
        if not self._mappings:
            return source
        # Sort by key length descending so longer keys match before shorter ones
        # that might be substrings of them (e.g. "cat" vs "category")
        pattern = re.compile(
            "|".join(re.escape(k) for k in sorted(self._mappings, key=len, reverse=True))
        )
        return pattern.sub(lambda m: self._mappings[m.group(0)], source)

    def _push_source(self) -> dict[str, str]:
        """Deploy each source whose content hash has changed.

        :return: Mapping of source names to non-fatal deployment warnings.
        :raises Exception: When source processing or deployment raises
            directly, or when the record keeper re-raises an error from an
            ``OpFailure`` result.
        """
        warnings = {}
        for source_name in self._source_provider.get_sources_list():
            try:
                source_content = self._source_provider.get_source(source_name)
            except Exception as read_error:
                self._record_keeper.fail_session(source_name, "", read_error)
                raise
            source_content = self._map_source_variables(source_content)
            source_hash = self._compute_hash(source_content)
            recorded_hash = self._record_keeper.get_source_hash(source_name)
            if recorded_hash != source_hash:
                result = self._destination_system.deploy(source_content)
                match result:
                    case OpSuccess():
                        self._record_keeper.record_deploy(source_name, source_hash)
                    case OpWarning(msg):
                        warnings[source_name] = msg
                        self._record_keeper.record_deploy(source_name, source_hash)
                    case OpFailure(deploy_error):
                        self._record_keeper.fail_session(source_name, source_hash, deploy_error)
            else:
                self._record_keeper.source_checked(source_name)
        return warnings
