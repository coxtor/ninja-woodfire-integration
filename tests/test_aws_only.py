"""#4: grills onboarded after the Ayla -> AWS migration are only on the AWS backend."""
from unittest.mock import AsyncMock, patch

from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.ninja_woodfire._lib.api.auth0 import Auth0Session
from custom_components.ninja_woodfire._lib.api.aws import AwsCloudClient, device_summary
from custom_components.ninja_woodfire._lib.api.errors import TransportError
from custom_components.ninja_woodfire._lib.capabilities import WOODFIRE_PRO_XL
from custom_components.ninja_woodfire._lib.const import make_region
from custom_components.ninja_woodfire.coordinator import NinjaWoodfireCoordinator

from .conftest import DOMAIN, DSN, aws_device, jwt, mk_state, mock_aws, setup_integration

AUTH0 = "https://logineu.sharkninja.com/oauth/token"
AWS = "https://stakra.rannsaka.thor.skegox.com"
HOUSEHOLDS = f"{AWS}/householdsEndUser"
DEVICES = f"{AWS}/devicesEndUserController/hh1/users/user1"


def _record(**extra):
    """An AWS record the way an AWS-only OG901EU reported it (#4)."""
    device = aws_device()
    device["registry"].update(modelNumber="OG900-EU", OTA_FW_VERSION="2.1.7")
    device.update(extra)
    return device


def _ayla(devices=()):
    client = AsyncMock()
    client.get_devices = AsyncMock(return_value=list(devices))
    client.get_combined_state = AsyncMock(side_effect=TransportError("unknown dsn"))
    return client


def test_device_summary_maps_an_aws_record():
    summary = device_summary(_record(metadata={"name": "Balcony"}))
    assert summary == {
        "dsn": "SND1",
        "product_name": "Balcony",
        "oem_model": "OG900-EU",
        "model": "OG900-EU",
        "sw_version": "2.1.7",
        "key": 0,
    }


def test_device_summary_skips_records_without_an_id():
    assert device_summary({"registry": {}}) is None
    assert device_summary("junk") is None


async def test_list_devices(hass, aioclient_mock):
    aioclient_mock.post(AUTH0, json={"id_token": jwt("auth0|user1")})
    aioclient_mock.get(HOUSEHOLDS, json={"households": ["hh1"]})
    aioclient_mock.get(DEVICES, json={"items": [_record(), "junk"]})
    region = make_region("EU")
    aws = AwsCloudClient(Auth0Session("a@b.c", "pw", region), region, async_get_clientsession(hass))
    assert [d["deviceId"] for d in await aws.list_devices()] == ["SND1"]


async def _cloud_flow(hass, ayla, aws):
    with patch("custom_components.ninja_woodfire.config_flow.AylaCloudClient", return_value=ayla), \
         patch("custom_components.ninja_woodfire.config_flow.AwsCloudClient", return_value=aws), \
         patch("custom_components.ninja_woodfire.async_setup_entry", return_value=True):
        r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {"next_step_id": "cloud"})
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {"email": "a@b.c", "password": "x"})
        if r.get("step_id") == "pick_device":
            r = await hass.config_entries.flow.async_configure(r["flow_id"], {"dsn": "SND1"})
    return r


async def test_flow_falls_back_to_the_aws_listing(hass):
    aws = mock_aws()
    aws.list_devices = AsyncMock(return_value=[_record()])
    r = await _cloud_flow(hass, _ayla(), aws)
    assert r["type"] is FlowResultType.CREATE_ENTRY
    assert r["result"].data["dsn"] == "SND1"


async def test_flow_without_grills_anywhere_says_so(hass):
    aws = mock_aws()
    aws.list_devices = AsyncMock(return_value=[])
    r = await _cloud_flow(hass, _ayla(), aws)
    assert r["errors"] == {"base": "no_devices"}


async def test_flow_with_aws_down_says_no_grills(hass):
    aws = mock_aws()
    aws.list_devices = AsyncMock(side_effect=TransportError("503"))
    r = await _cloud_flow(hass, _ayla(), aws)
    assert r["errors"] == {"base": "no_devices"}


async def test_flow_prefers_ayla_when_it_lists_grills(hass):
    from .conftest import DEVICE

    aws = mock_aws()
    aws.list_devices = AsyncMock(return_value=[_record()])
    with patch("custom_components.ninja_woodfire.config_flow.AylaCloudClient", return_value=_ayla([DEVICE])), \
         patch("custom_components.ninja_woodfire.config_flow.AwsCloudClient", return_value=aws):
        r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {"next_step_id": "cloud"})
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {"email": "a@b.c", "password": "x"})
    assert DSN in r["data_schema"].schema["dsn"].container
    aws.list_devices.assert_not_awaited()


async def _setup_aws_only(hass, entry, ayla=None):
    hass.config_entries.async_update_entry(entry, data={**entry.data, "dsn": "SND1"})
    aws = mock_aws(_record())
    aws.get_combined_state = AsyncMock(return_value=mk_state())
    await setup_integration(hass, entry, ayla or _ayla(), aws)
    return aws


async def test_an_aws_only_grill_sets_up_on_aws(hass, entry):
    ayla = _ayla()
    aws = await _setup_aws_only(hass, entry, ayla)
    assert entry.state is ConfigEntryState.LOADED
    coordinator = entry.runtime_data
    assert coordinator.backend == "aws"
    assert coordinator.device_info_extra["sw_version"] == "2.1.7"
    aws.get_combined_state.assert_awaited()
    ayla.get_combined_state.assert_not_awaited()


async def test_an_aws_only_grill_cooks_over_aws(hass, entry):
    aws = await _setup_aws_only(hass, entry)
    await entry.runtime_data.async_start_cook()
    assert aws.start_cook.await_count == 1


async def test_an_aws_only_grill_never_switches_to_ayla(hass, entry):
    ayla = _ayla()
    aws = await _setup_aws_only(hass, entry, ayla)
    offline = mk_state()
    offline.online = False
    aws.get_combined_state.return_value = offline
    coordinator = entry.runtime_data
    coordinator._backend_check_at = 0
    await coordinator._async_update_data()
    assert coordinator.backend == "aws"
    ayla.get_combined_state.assert_not_awaited()


async def test_a_grill_on_neither_backend_retries(hass, entry):
    hass.config_entries.async_update_entry(entry, data={**entry.data, "dsn": "SND1"})
    await setup_integration(hass, entry, _ayla(), mock_aws(None))
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_aws_down_at_boot_retries(hass, entry):
    hass.config_entries.async_update_entry(entry, data={**entry.data, "dsn": "SND1"})
    aws = mock_aws()
    aws.find_device.side_effect = TransportError("503")
    await setup_integration(hass, entry, _ayla(), aws)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_ble_failure_of_an_aws_only_grill_falls_back_to_aws(hass, entry):
    ayla = _ayla()
    aws = AsyncMock()
    aws.get_combined_state.return_value = mk_state()
    ble = AsyncMock()
    ble.get_combined_state.side_effect = TransportError("out of range")
    c = NinjaWoodfireCoordinator(
        hass, entry, ayla, "SND1", WOODFIRE_PRO_XL, 0, aws=aws, ble=ble, aws_only=True
    )
    await c._async_update_data()
    assert c.backend == "aws"
    ayla.get_combined_state.assert_not_awaited()
