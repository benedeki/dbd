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

from unittest.mock import Mock

import pytest

from dbd.core.driver import Driver
from dbd.core.operation_status import OpFailure, OpSuccess, OpWarning
from dbd.core.simple_config import SimpleConfig


def make_driver(record_keeper=None, source_provider=None, destination_system=None):
    return Driver(
        SimpleConfig({"mappings": {}}),
        record_keeper or Mock(),
        source_provider or Mock(),
        destination_system or Mock(),
    )


def test_compute_hash_uses_git_blob_hash_format():
    assert Driver._compute_hash("hello") == "b6fc4c620b67d95f953a5c1c1230aaab5db5a1b0"


def test_map_source_variables_returns_source_when_no_mappings():
    driver = make_driver()

    assert driver._map_source_variables("SELECT '{{name}}'") == "SELECT '{{name}}'"


def test_install_records_successful_deployment():
    record_keeper = Mock()
    record_keeper.get_source_hash.return_value = None
    source_provider = Mock()
    source_provider.get_sources_list.return_value = ["users"]
    source_provider.get_source.return_value = "CREATE TABLE users;"
    destination_system = Mock()
    destination_system.deploy.return_value = OpSuccess()
    driver = make_driver(record_keeper, source_provider, destination_system)

    warnings = driver.install()

    source_hash = Driver._compute_hash("CREATE TABLE users;")
    assert warnings == {}
    record_keeper.start_session.assert_called_once_with()
    destination_system.deploy.assert_called_once_with("CREATE TABLE users;")
    record_keeper.record_deploy.assert_called_once_with("users", source_hash)
    record_keeper.end_session.assert_called_once_with({})


def test_install_passes_initialization_exception_to_record_keeper():
    error = RuntimeError("initialization failed")
    record_keeper = Mock()
    destination_system = Mock()
    destination_system.init.side_effect = error
    driver = make_driver(record_keeper, destination_system=destination_system)

    with pytest.raises(RuntimeError, match="initialization failed") as exc_info:
        driver.install()

    assert exc_info.value is error
    record_keeper.fail_session.assert_called_once_with("init", "", error)


def test_install_records_source_read_exception():
    error = OSError("could not read source")
    record_keeper = Mock()
    source_provider = Mock()
    source_provider.get_sources_list.return_value = ["users"]
    source_provider.get_source.side_effect = error
    destination_system = Mock()
    driver = make_driver(record_keeper, source_provider, destination_system)

    with pytest.raises(OSError, match="could not read source") as exc_info:
        driver.install()

    assert exc_info.value is error
    record_keeper.fail_session.assert_called_once_with("users", "", error)
    destination_system.close.assert_called_once_with(False)
    record_keeper.end_session.assert_not_called()


@pytest.mark.parametrize(
    ("status", "expected_warnings"),
    [
        (OpWarning("applied with caution"), {"users": "applied with caution"}),
        (OpFailure(RuntimeError("deployment failed")), {}),
    ],
)
def test_install_handles_deployment_statuses(status, expected_warnings):
    record_keeper = Mock()
    record_keeper.get_source_hash.return_value = None
    source_provider = Mock()
    source_provider.get_sources_list.return_value = ["users"]
    source_provider.get_source.return_value = "CREATE TABLE users;"
    destination_system = Mock()
    destination_system.deploy.return_value = status
    driver = make_driver(record_keeper, source_provider, destination_system)

    if isinstance(status, OpFailure):
        record_keeper.fail_session.side_effect = status.error
        with pytest.raises(RuntimeError, match="deployment failed") as exc_info:
            driver.install()
        assert exc_info.value is status.error
        record_keeper.fail_session.assert_called_once_with(
            "users",
            Driver._compute_hash("CREATE TABLE users;"),
            status.error,
        )
        destination_system.close.assert_called_once_with(False)
        record_keeper.end_session.assert_not_called()
    else:
        warnings = driver.install()

        assert warnings == expected_warnings
        record_keeper.record_deploy.assert_called_once()
        destination_system.close.assert_called_once_with(True)
        record_keeper.end_session.assert_called_once_with(expected_warnings)


def test_install_skips_sources_that_do_not_need_deployment():
    record_keeper = Mock()
    source_provider = Mock()
    source_provider.get_sources_list.return_value = ["users"]
    source_provider.get_source.return_value = "CREATE TABLE users;"
    destination_system = Mock()
    driver = make_driver(record_keeper, source_provider, destination_system)
    record_keeper.get_source_hash.return_value = Driver._compute_hash("CREATE TABLE users;")

    assert driver.install() == {}

    destination_system.deploy.assert_not_called()
    record_keeper.record_deploy.assert_not_called()
    record_keeper.fail_session.assert_not_called()
    record_keeper.source_checked.assert_called_once_with("users")
    record_keeper.end_session.assert_called_once_with({})
