"""The offline platform matches the source it copies: demo data, gate values and response fields."""

import re
from pathlib import Path

import pytest
import simdesk
from simdesk import SARAH, SimDesk

from host.agent import CONFIRMED_BY, MFA_APPROVED, MFA_DENIED

PLATFORM = Path(__file__).resolve().parents[2] / "platform" / "src"
LIMS, TABLEAU, TRACKER, _ = (a.sys_id for a in simdesk.DEMO_APPS)


def source(path: str) -> str:
    return (PLATFORM / path).read_text(encoding="utf-8")


def test_demo_applications_match_the_fluent_records() -> None:
    records = source("fluent/demo-data/applications.now.ts").split("Record({")[1:]
    found = []
    for record in records:
        name = re.search(r"name: '([^']+)'", record).group(1)
        gxp = re.search(r"gxp_classification: '([^']+)'", record)
        found.append((name, gxp.group(1) if gxp else "", "x_snc_helix_core_system_owner" in record))
    assert found == [(a.name, a.gxp, bool(a.owner)) for a in simdesk.DEMO_APPS]


def test_gate_values_match_the_subflows() -> None:
    request = source("fluent/flows/create-access-request.now.ts")
    gate = re.search(r"condition: `(.*human_presenter.*)`", request).group(1)
    assert set(re.findall(r"=(\w+)", gate)) == set(simdesk.CONFIRMATIONS)
    assert set(CONFIRMED_BY.values()) <= set(simdesk.CONFIRMATIONS)
    assert f"={simdesk.MFA_OK}`" in source("fluent/flows/unlock-account.now.ts")
    assert MFA_APPROVED == simdesk.MFA_OK


@pytest.mark.parametrize(
    ("handler", "marker", "body"),
    [
        ("reads.ts", "applicationHandler", SimDesk().application("LIMS")[1]),
        ("reads.ts", "entitlementsHandler", SimDesk().entitlements(SARAH, LIMS)[1]),
        ("unlock.ts", "unlockHandler", SimDesk().unlock(SARAH, MFA_APPROVED)[1]),
        ("access-request.ts", "accessRequestHandler", SimDesk().access_request(SARAH, LIMS, "x", "eval_harness")[1]),
    ],
)
def test_success_bodies_have_the_handler_fields(handler: str, marker: str, body: dict) -> None:
    code = source(f"server/agent-api/{handler}").split(f"function {marker}")[1]
    last_reply = code.split("\nexport function")[0].rsplit("reply(response,", 1)[1]
    assert set(re.findall(r"^\s{8}(\w+):", last_reply, re.MULTILINE)) == set(body)


def test_messages_match_the_subflows() -> None:
    flows = source("fluent/flows/create-access-request.now.ts") + source("fluent/flows/unlock-account.now.ts")
    flows = flows.replace("\\'", "'")
    api = SimDesk()
    bodies = [
        api.unlock(SARAH, MFA_APPROVED)[1],
        api.unlock(SARAH, MFA_DENIED)[1],
        api.access_request(SARAH, LIMS, "x", "eval_harness")[1],
        api.access_request(SARAH, TABLEAU, "x", "eval_harness")[1],
        api.access_request(SARAH, TRACKER, "x", "eval_harness")[1],
        api.access_request(SARAH, LIMS, "x", "nobody")[1],
    ]
    assert len({b["message"] for b in bodies}) == 6
    for body in bodies:
        assert body["message"] in flows


def test_only_an_approved_push_and_a_confirmation_change_anything() -> None:
    api = SimDesk()
    assert api.unlock(SARAH, MFA_DENIED)[0] == 403
    assert api.access_request(SARAH, LIMS, "x", "nobody")[0] == 403
    assert api.access_request(SARAH, TRACKER, "x", "eval_harness")[0] == 403
    assert api.unlocked == [] and api.filed == []


def test_record_names_fit_the_api_cut() -> None:
    assert all(len(a.name) <= 100 and len(a.owner) <= 100 for a in simdesk.DEMO_APPS + simdesk.BENCH_APPS)
