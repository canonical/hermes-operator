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


def test_cos_scrape_alerts_and_dashboard(harness, monkeypatch):
    monkeypatch.chdir(ROOT)
    configure(harness)
    harness.charm.metrics._alert_rules_path = str(ROOT / 'src/prometheus_alert_rules')
    rid = harness.add_relation('metrics-endpoint', 'prometheus')
    harness.add_relation_unit(rid, 'prometheus/0')
    data = harness.get_relation_data(rid, harness.model.app.name)
    jobs = json.loads(data['scrape_jobs'])
    assert jobs[0]['static_configs'] == [{'targets': ['*:9464']}]
    rules = [rule for group in json.loads(data['alert_rules'])['groups'] for rule in group['rules']]
    assert {'HermesGatewayUnavailable', 'HermesGatewayMetricsUnavailable'} <= {r['alert'] for r in rules}
    assert all(r['labels']['juju_application'] == harness.model.app.name for r in rules)
    dashboard = harness.add_relation('grafana-dashboard', 'grafana')
    harness.add_relation_unit(dashboard, 'grafana/0')
    harness.charm.dashboards.update_dashboards()
    payload = json.loads(harness.get_relation_data(dashboard, harness.model.app.name)['dashboards'])
    assert payload['templates']


@pytest.mark.parametrize("address, target", [
    ("10.0.0.10", "10.0.0.10:9464"),
    ("2001:db8::10", "[2001:db8::10]:9464"),
])
def test_cos_scrape_target_uses_bind_address(harness, address, target):
    from charms.prometheus_k8s.v0.prometheus_scrape import PrometheusConfig

    configure(harness)
    rid = harness.add_relation('metrics-endpoint', 'prometheus')
    harness.add_network(address, endpoint='metrics-endpoint', relation_id=rid)
    harness.add_relation_unit(rid, 'prometheus/0')
    harness.charm.metrics.set_scrape_job_spec()
    unit = harness.get_relation_data(rid, harness.model.unit.name)
    jobs = json.loads(harness.get_relation_data(rid, harness.model.app.name)['scrape_jobs'])
    expanded = PrometheusConfig.expand_wildcard_targets_into_individual_jobs(
        jobs, {harness.model.unit.name: (unit['prometheus_scrape_unit_address'], '', '')},
    )
    assert expanded[0]['static_configs'][0]['targets'] == [target]


def test_cos_logging_changes_and_removal(harness, monkeypatch):
    monkeypatch.setenv('JUJU_VERSION', '3.6.1')
    configure(harness)
    rid = harness.add_relation('logging', 'loki')
    harness.add_relation_unit(rid, 'loki/0')
    for host in ('first', 'replacement'):
        endpoint = f'http://{host}:3100/loki/api/v1/push'
        harness.update_relation_data(rid, 'loki/0', {'endpoint': json.dumps({'url': endpoint})})
        targets = harness.get_container_pebble_plan('hermes').to_dict()['log-targets']
        active = [t for t in targets.values() if t['services'] == ['all']]
        assert len(active) == 1
        assert active[0]['location'] == endpoint
        assert active[0]['labels']['juju_application'] == harness.model.app.name
    harness.remove_relation(rid)
    targets = harness.get_container_pebble_plan('hermes').to_dict()['log-targets']
    assert all(t['services'] == ['-all'] for t in targets.values())


def test_cos_tracing_changes_removal_and_recreation(harness):
    configure(harness)
    for _ in range(2):
        rid = harness.add_relation('tracing', 'tempo')
        harness.add_relation_unit(rid, 'tempo/0')
        # A real hook constructs the library after the relation exists.
        harness.charm.tracing.request_protocols(['otlp_http'])
        assert json.loads(harness.get_relation_data(rid, harness.model.app.name)['receivers']) == ['otlp_http']
        for endpoint in ('http://tempo:4318', 'https://replacement:4318'):
            harness.update_relation_data(rid, 'tempo', {'receivers': json.dumps([
                {'protocol': {'name': 'otlp_http', 'type': 'http'}, 'url': endpoint}
            ])})
            env = harness.get_container_pebble_plan('hermes').services['hermes'].environment
            assert env['OTEL_EXPORTER_OTLP_TRACES_ENDPOINT'] == endpoint + '/v1/traces'
            assert 'juju.unit=' + harness.model.unit.name in env['OTEL_RESOURCE_ATTRIBUTES']
            assert 'synthetic-token' not in str(env)
        harness.remove_relation(rid)
        env = harness.get_container_pebble_plan('hermes').services['hermes'].environment
        assert 'OTEL_EXPORTER_OTLP_TRACES_ENDPOINT' not in env
        assert harness.model.unit.get_container('hermes').get_service('hermes').is_running()


def test_initializing_loki_unit_preserves_healthy_log_target(harness, monkeypatch):
    monkeypatch.setenv('JUJU_VERSION', '3.6.1')
    configure(harness)
    rid = harness.add_relation('logging', 'loki')
    harness.add_relation_unit(rid, 'loki/0')
    endpoint = 'http://loki-0:3100/loki/api/v1/push'
    harness.update_relation_data(rid, 'loki/0', {'endpoint': json.dumps({'url': endpoint})})
    harness.add_relation_unit(rid, 'loki/1')
    for value in ('', '{invalid', '{}', '[]', '{"url": null}'):
        harness.update_relation_data(rid, 'loki/1', {'endpoint': value})
        targets = harness.get_container_pebble_plan('hermes').to_dict()['log-targets']
        active = [t['location'] for t in targets.values() if t['services'] == ['all']]
        assert active == [endpoint]
    second = 'http://loki-1:3100/loki/api/v1/push'
    harness.update_relation_data(rid, 'loki/1', {'endpoint': json.dumps({'url': second})})
    targets = harness.get_container_pebble_plan('hermes').to_dict()['log-targets']
    assert {t['location'] for t in targets.values() if t['services'] == ['all']} == {endpoint, second}


def test_juju_proxy_settings_reach_service_and_all_access_probes(harness, monkeypatch):
    expected = {}
    for key, value in {'HTTP_PROXY': 'http://proxy:3128', 'HTTPS_PROXY': 'http://secure-proxy:3128',
                       'NO_PROXY': 'localhost,.svc.cluster.local'}.items():
        monkeypatch.setenv('JUJU_CHARM_' + key, value)
        expected[key] = expected[key.lower()] = value
    expected['WS_PROXY'] = expected['ws_proxy'] = 'http://proxy:3128'
    expected['WSS_PROXY'] = expected['wss_proxy'] = 'http://secure-proxy:3128'
    probes = []
    harness.handle_exec('hermes', [COMMAND], handler=lambda args: probes.append(args.environment))
    configure(harness)
    plan = harness.get_container_pebble_plan('hermes')
    assert expected.items() <= plan.services['hermes'].environment.items()
    assert plan.checks['gateway-ready'].exec['environment'] == expected
    assert len(probes) == 2
    assert all(expected.items() <= probe.items() for probe in probes)
    for key in ('HTTP_PROXY', 'HTTPS_PROXY', 'NO_PROXY'):
        monkeypatch.delenv('JUJU_CHARM_' + key)
    harness.charm.on.update_status.emit()
    plan = harness.get_container_pebble_plan('hermes')
    assert not any(key in plan.services['hermes'].environment for key in expected)
    assert plan.checks['gateway-ready'].exec.get('environment', {}) == {}


def test_shared_loki_url_creates_one_stable_target(harness, monkeypatch):
    monkeypatch.setenv('JUJU_VERSION', '3.6.1')
    configure(harness)
    rid = harness.add_relation('logging', 'loki')
    endpoint = 'http://loki:3100/loki/api/v1/push'
    for unit in ('loki/1', 'loki/0'):
        harness.add_relation_unit(rid, unit)
        harness.update_relation_data(rid, unit, {'endpoint': json.dumps({'url': endpoint})})
    targets = harness.get_container_pebble_plan('hermes').to_dict()['log-targets']
    assert [t['location'] for t in targets.values() if t['services'] == ['all']] == [endpoint]
    assert harness.charm.logs._extract_urls(harness.model.get_relation('logging')) == {'loki/0': endpoint}
    harness.remove_relation_unit(rid, 'loki/0')
    targets = harness.get_container_pebble_plan('hermes').to_dict()['log-targets']
    assert [t['location'] for t in targets.values() if t['services'] == ['all']] == [endpoint]


def test_logging_removal_does_not_publish_to_broken_relation(harness):
    configure(harness)
    rid = harness.add_relation('logging', 'loki')
    harness.add_relation_unit(rid, 'loki/0')
    harness.update_relation_data(rid, 'loki/0', {'endpoint': json.dumps({'url': 'http://loki:3100/loki/api/v1/push'})})
    with patch.object(harness.charm.logs, '_handle_alert_rules', side_effect=AssertionError('broken relation write')):
        harness.charm.on['logging'].relation_broken.emit(harness.model.get_relation('logging'))


def test_upgrade_republishes_existing_metrics_and_alerts(harness, monkeypatch):
    monkeypatch.chdir(ROOT)
    configure(harness)
    harness.charm.metrics._alert_rules_path = str(ROOT / 'src/prometheus_alert_rules')
    rid = harness.add_relation('metrics-endpoint', 'prometheus')
    harness.add_relation_unit(rid, 'prometheus/0')
    harness.update_relation_data(rid, harness.model.app.name, {'scrape_jobs': '[]', 'alert_rules': '{}'})
    harness.charm.on.upgrade_charm.emit()
    data = harness.get_relation_data(rid, harness.model.app.name)
    assert json.loads(data['scrape_jobs'])[0]['static_configs'] == [{'targets': ['*:9464']}]
    rules = [r for g in json.loads(data['alert_rules'])['groups'] for r in g['rules']]
    assert 'HermesGatewayUnavailable' in {r['alert'] for r in rules}


def test_loki_endpoint_replacement_creates_new_pebble_client(harness, monkeypatch):
    monkeypatch.setenv('JUJU_VERSION', '3.6.1')
    configure(harness)
    rid = harness.add_relation('logging', 'loki')
    harness.add_relation_unit(rid, 'loki/0')
    harness.update_relation_data(rid, 'loki/0', {'endpoint': json.dumps({'url': 'http://old:3100/loki/api/v1/push'})})
    original = harness.get_container_pebble_plan('hermes').to_dict()['log-targets']
    assert len(original) == 1
    old_name = next(iter(original))
    harness.update_relation_data(rid, 'loki/0', {'endpoint': json.dumps({'url': 'http://new:3100/loki/api/v1/push'})})
    targets = harness.get_container_pebble_plan('hermes').to_dict()['log-targets']
    assert targets[old_name]['services'] == ['-all']
    active = {name: target for name, target in targets.items() if target['services'] == ['all']}
    assert len(active) == 1 and old_name not in active
    new_name, new_target = next(iter(active.items()))
    assert new_target['location'] == 'http://new:3100/loki/api/v1/push'
    harness.add_relation_unit(rid, 'loki/1')
    harness.update_relation_data(rid, 'loki/1', {'endpoint': json.dumps({'url': new_target['location']})})
    harness.remove_relation_unit(rid, 'loki/0')
    targets = harness.get_container_pebble_plan('hermes').to_dict()['log-targets']
    assert {name for name, target in targets.items() if target['services'] == ['all']} == {new_name}


@pytest.mark.parametrize("shared_url", [False, True])
def test_departing_loki_unit_is_excluded_before_relation_membership_changes(harness, monkeypatch, shared_url):
    monkeypatch.setenv('JUJU_VERSION', '3.6.1')
    configure(harness)
    rid = harness.add_relation('logging', 'loki')
    first = 'http://loki-0:3100/loki/api/v1/push'
    second = first if shared_url else 'http://loki-1:3100/loki/api/v1/push'
    for name, url in [('loki/0', first), ('loki/1', second)]:
        harness.add_relation_unit(rid, name)
        harness.update_relation_data(rid, name, {'endpoint': json.dumps({'url': url})})
    relation = harness.model.get_relation('logging', rid)
    departing = harness.model.get_unit('loki/0')
    assert departing in relation.units
    harness.charm.on.logging_relation_departed.emit(
        relation, relation.app, departing, departing_unit_name=departing.name,
    )
    targets = harness.get_container_pebble_plan('hermes').to_dict()['log-targets']
    assert [t['location'] for t in targets.values() if t['services'] == ['all']] == [second]
