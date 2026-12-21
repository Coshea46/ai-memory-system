"""Exercise Streamable HTTP via the independent Python SDK without a dashboard."""

import httpx
import pytest
from test_disclosure import ADMIN, QUERY, Fixture

pytest.importorskip("mcp")
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


@pytest.mark.asyncio
async def test_mcp_client(tmp_path):
    f = Fixture(tmp_path)
    await f.start()
    try:
        await f.settings(approval=True)
        response = await f.client.post(
            "/admin/connections",
            headers=ADMIN,
            json={"name": "SDK reader", "copy_from": "reader"},
        )
        account = response.raise_for_status().json()
        async with (
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=f.app),
                headers={"Authorization": "Bearer " + account["token"]},
            ) as client,
            streamable_http_client(account["url"], http_client=client) as (
                read,
                write,
                _,
            ),
            ClientSession(read, write) as sdk,
        ):
            server = await sdk.initialize()
            assert server.serverInfo.name == "astra-gateway"
            tools = await sdk.list_tools()
            assert {tool.name for tool in tools.tools} == {"mail_search", "mail_open"}
            assert (await f.client.get("/admin/activity")).json()["total"] == 0

            pending = await sdk.call_tool("mail_search", QUERY)
            assert set(pending.structuredContent) == {"status", "approval_ref"}
            args = {"approval_ref": pending.structuredContent["approval_ref"]}
            assert (await sdk.call_tool("mail_search", args)).isError
            reviews = (await f.client.get("/admin/activity?pending=true")).json()[
                "activity"
            ]
            assert (
                len(reviews) == 1
                and reviews[0]["integration_id"] == account["connection"]["id"]
            )
            path = "/admin/activity/" + reviews[0]["id"]
            approved = (
                (await f.client.post(path + "/approve", headers=ADMIN))
                .raise_for_status()
                .json()
            )
            shared = await sdk.call_tool("mail_search", args)
            assert not shared.isError
            assert shared.structuredContent == approved["content"]
            assert (
                shared.structuredContent["results"][0]["preview"]
                == "[hidden] notice original"
            )
            assert (await sdk.call_tool("mail_search", args)).isError
    finally:
        await f.client.aclose()
        f.providers.close()
