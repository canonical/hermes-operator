"""Exercise the workload contract with synthetic secrets and Pebble."""
import json
from pathlib import Path
from unittest.mock import patch

import ops
from ops.testing import Harness
import pytest
import yaml

from charm import HermesOperator, COMMAND, CONFIG

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def harness():
    document = yaml.safe_load((ROOT / "charmcraft.yaml").read_text())
    h = Harness(HermesOperator, meta=yaml.safe_dump(document),
                config=yaml.safe_dump(document["config"]), actions=yaml.safe_dump(document["actions"]))
    h.set_leader(True)
    h.set_planned_units(1)
    h.begin()
    h.set_can_connect("hermes", True)
    h.handle_exec("hermes", ["chown"], result=0)
    h.handle_exec("hermes", [COMMAND], result=0)
    yield h
    h.cleanup()


def configure(h):
    secret = h.add_user_secret({"example-token": "synthetic-token", "endpoint": "https://example.invalid"})
    h.grant_secret(secret, h.model.app.name)
    h.update_config({"configuration": secret})
    return secret


def test_configuration_stays_out_of_pebble_plan(harness):
    # Harness uses the test process owner for its local filesystem. Inspect the
    # request sent to Pebble for the requested container ownership.
    with patch.object(ops.Container, "push", autospec=True, side_effect=ops.Container.push) as pushed:
        configure(harness)
    assert pushed.call_args.kwargs["user_id"] == 1000
    assert pushed.call_args.kwargs["group_id"] == 1000
    assert isinstance(harness.model.unit.status, ops.ActiveStatus)
    container = harness.model.unit.get_container("hermes")
    assert container.get_service("hermes").is_running()
    assert json.loads(container.pull(CONFIG).read())["configuration"]["example-token"] == "synthetic-token"
    info = container.list_files(CONFIG)[0]
    assert info.permissions == 0o600
    assert "synthetic-token" not in str(container.get_plan().to_dict())
    assert container.get_plan().checks["gateway-ready"].exec["command"] == COMMAND + " --ready"


def test_rotation_restarts_and_changes_workload_configuration(harness):
    secret = configure(harness)
    with patch.object(ops.Container, "restart", autospec=True) as restart:
        harness.set_secret_content(secret, {"example-token": "rotated"})
    restart.assert_called_once()
    assert "rotated" in harness.model.unit.get_container("hermes").pull(CONFIG).read()


def test_unreadable_secret_stops_gateway(harness):
    configure(harness)
    harness.update_config({"configuration": "secret:unavailable"})
    assert isinstance(harness.model.unit.status, ops.BlockedStatus)


def test_single_unit_and_leader_required(harness):
    configure(harness)
    harness.set_planned_units(2)
    harness.charm.on.update_status.emit()
    assert isinstance(harness.model.unit.status, ops.BlockedStatus)
    assert not harness.model.unit.get_container("hermes").get_service("hermes").is_running()
    harness.set_planned_units(1)
    harness.set_leader(False)
    harness.charm.on.update_status.emit()
    assert isinstance(harness.model.unit.status, ops.BlockedStatus)


def test_disconnected_workload_waits(harness):
    harness.set_can_connect("hermes", False)
    harness.charm.on.update_status.emit()
    assert isinstance(harness.model.unit.status, ops.WaitingStatus)


def test_failed_preflight_stops_running_gateway(harness):
    configure(harness)
    harness.handle_exec("hermes", [COMMAND, "--check"], result=1)
    harness.charm.on.update_status.emit()
    assert isinstance(harness.model.unit.status, ops.BlockedStatus)
    assert not harness.model.unit.get_container("hermes").get_service("hermes").is_running()
    with pytest.raises(Exception):
        harness.run_action("restart")


def test_connections_must_be_ready(harness):
    configure(harness)
    harness.handle_exec("hermes", [COMMAND, "--ready"], result=1)
    harness.charm.on.update_status.emit()
    assert isinstance(harness.model.unit.status, ops.WaitingStatus)
    assert "connections" in harness.model.unit.status.message


def test_stopped_service_is_not_ready(harness):
    configure(harness)
    with patch.object(ops.Container, "get_service") as service:
        service.return_value.is_running.return_value = False
        harness.charm.on.update_status.emit()
    assert isinstance(harness.model.unit.status, ops.WaitingStatus)


def test_restart_action(harness):
    configure(harness)
    result = harness.run_action("restart")
    assert result.results == {"result": "gateway restarted"}


def test_direct_settings_without_image_secret(harness):
    secret = harness.add_user_secret({"value": "provider-secret"})
    harness.grant_secret(secret, harness.model.app.name)
    harness.update_config({
        "ai-provider": "openai", "ai-model": "example-model",
        "ai-base-url": "https://api.example/v1", "ai-api-key": secret,
        "max-turns": 120, "compression-enabled": False, "log-level": "debug",
    })
    container = harness.model.unit.get_container("hermes")
    payload = json.loads(container.pull(CONFIG).read())
    assert payload["version"] == 2
    assert payload["configuration"] == {}
    assert payload["options"]["ai-api-key"] == "provider-secret"
    assert payload["options"]["max-turns"] == 120
    assert payload["options"]["compression-enabled"] is False
    assert "provider-secret" not in str(container.get_plan().to_dict())
    assert "provider-secret" not in str(harness.model.unit.status)
    with patch.object(ops.Container, "restart", autospec=True) as restart:
        harness.set_secret_content(secret, {"value": "rotated-provider-secret"})
    restart.assert_called_once()
    assert json.loads(container.pull(CONFIG).read())["options"]["ai-api-key"] == "rotated-provider-secret"


def test_mattermost_secret_is_separate_and_removable(harness):
    configure(harness)
    secret = harness.add_user_secret({"value": "bot-secret"})
    harness.grant_secret(secret, harness.model.app.name)
    harness.update_config({"mattermost-token": secret, "mattermost-url": "https://chat.example"})
    container = harness.model.unit.get_container("hermes")
    payload = json.loads(container.pull(CONFIG).read())
    assert payload["options"]["mattermost-token"] == "bot-secret"
    assert payload["configuration"]["example-token"] == "synthetic-token"
    harness.update_config({"mattermost-token": ""})
    assert "mattermost-token" not in json.loads(container.pull(CONFIG).read())["options"]


@pytest.mark.parametrize("option", ["ai-api-key", "mattermost-token"])
def test_revoked_credentials_stop_gateway(harness, option):
    configure(harness)
    harness.update_config({option: "secret:unavailable"})
    assert isinstance(harness.model.unit.status, ops.BlockedStatus)
    assert not harness.model.unit.get_container("hermes").get_service("hermes").is_running()


@pytest.mark.parametrize("content", [{"wrong": "secret"}, {"value": ""}, {"value": "private\nsecret"}])
def test_invalid_credential_is_not_reported(harness, content):
    secret = harness.add_user_secret(content)
    harness.grant_secret(secret, harness.model.app.name)
    harness.update_config({"ai-api-key": secret})
    assert isinstance(harness.model.unit.status, ops.BlockedStatus)
    assert "private" not in harness.model.unit.status.message


@pytest.mark.parametrize("settings", [
    {"max-turns": 0}, {"max-turns": -1}, {"log-level": "private-value"},
    {"terminal-backend": "private-value"},
])
def test_invalid_options_stop_existing_gateway(harness, settings):
    configure(harness)
    harness.update_config(settings)
    assert isinstance(harness.model.unit.status, ops.BlockedStatus)
    assert "private-value" not in harness.model.unit.status.message
    assert not harness.model.unit.get_container("hermes").get_service("hermes").is_running()
