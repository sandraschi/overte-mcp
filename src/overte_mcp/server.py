"""FastMCP 3.4+ server with dual transport (stdio proxy + direct), annotations, prompts, resources, sampling, and lifespan."""

import asyncio
import datetime
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

import httpx
from fastmcp import FastMCP
from pydantic import Field

from .models import (
    DomainStatusInput,
    EntityAnimateInput,
    EntityDeleteInput,
    EntitySpawnInput,
    EntityUpdateInput,
    FixtureSpawnInput,
    NearbyEntitiesInput,
    ScriptInjectInput,
)
from .tools.domain import get_domain_status_impl
from .tools.entities import (
    animate_entity_impl,
    delete_entity_impl,
    find_nearby_entities_impl,
    spawn_entity_impl,
    spawn_fixture_impl,
    update_entity_impl,
)
from .tools.scripting import inject_script_impl

logger = logging.getLogger(__name__)

_READ_ONLY: dict[str, bool] = {"readonly": True}
_MUTATING: dict[str, bool] = {}
_DESTRUCTIVE: dict[str, bool] = {}

_STARTED = datetime.datetime.now(datetime.timezone.utc)


# -- Lifespan (constructor-injected: this FastMCP version has no mcp.lifespan() decorator) --
@asynccontextmanager
async def _lifespan(server):
    logger.info("overte-mcp server starting")
    yield
    logger.info("overte-mcp server stopping")


mcp = FastMCP("overte-mcp", lifespan=_lifespan)


# -- Resources --
@mcp.resource("skill://overte-admin")
def get_overte_skill() -> str:
    """Skill content for Overte domain administration."""
    skill_path = Path(__file__).parent / "skills" / "overte-admin" / "SKILL.md"
    if skill_path.exists():
        return skill_path.read_text(encoding="utf-8")
    return "# Overte Admin\n\nSkill content not available."


@mcp.resource("skill://overte-user")
def get_overte_user_skill() -> str:
    """Skill content for building/testing/animating content in a live Overte world."""
    skill_path = Path(__file__).parent / "skills" / "overte-user" / "SKILL.md"
    if skill_path.exists():
        return skill_path.read_text(encoding="utf-8")
    return "# Overte User\n\nSkill content not available."


@mcp.resource("server://info")
def get_server_info() -> dict:
    """Server metadata and uptime."""
    return {
        "name": "overte-mcp",
        "version": "0.2.0",
        "started_at": _STARTED.isoformat(),
        "uptime_seconds": int(
            (datetime.datetime.now(datetime.timezone.utc) - _STARTED).total_seconds()
        ),
    }


# -- Prompts --
@mcp.prompt()
def domain_help(topic: str = "overview") -> str:
    """Context-aware help for Overte domain operations.

    ## Return Format
    str - help text for the requested topic.

    ## Examples
    domain_help(topic="status")
    """
    topics = {
        "overview": (
            "Overte is an open-source VR/metaverse platform descended from High Fidelity. "
            "This MCP server provides domain-server administration (node monitoring, settings), "
            "in-world entity spawning, and JavaScript script injection."
        ),
        "status": (
            "Use overte_domain_status to check connected nodes and settings from the domain-server. "
            "Accessible at port 40100 by default."
        ),
        "spawn": (
            "Use overte_entity_spawn to create Box, Sphere, Web, or Model entities in-world. "
            "Requires the bridge: run overte_bridge_install once so it runs headless on the "
            "domain, or load it in Interface."
        ),
        "bridge": (
            "overte_bridge_status says whether the bridge is connected and in which mode "
            "(agent = headless persistent script, interface = desktop client). "
            "overte_bridge_install registers it as a domain persistent script."
        ),
        "script": (
            "Use overte_script_inject to attach JavaScript behaviors to existing entities. "
            "Requires the WebSocket bridge for live operation."
        ),
    }
    return topics.get(topic, topics["overview"])


# -- Tools --
@mcp.tool(annotations=_READ_ONLY)
async def overte_domain_status(
    host: Annotated[str, Field(description="Overte domain server host.")] = "localhost",
    port: Annotated[
        int, Field(description="Overte domain administration port.", ge=1, le=65535)
    ] = 40100,
    username: Annotated[
        str | None, Field(description="HTTP Basic Auth username for the domain-server admin API.")
    ] = None,
    password: Annotated[
        str | None, Field(description="HTTP Basic Auth password for the domain-server admin API.")
    ] = None,
    ctx: Any = None,
) -> dict:
    """Retrieve connected-node telemetry and settings from an Overte Domain Server.

    Live path against /nodes.json and /settings.json. If no domain-server answers,
    returns success=false with a domain_unreachable message (no placeholder data).

    ## Return Format
    {"success": bool, "message": str, "data": {"source": str, "domain": {...}}}

    ## Examples
    overte_domain_status(host="localhost", port=40100)
    overte_domain_status(host="192.168.1.100", port=40100, username="admin", password="admin")
    """
    result = await get_domain_status_impl(
        DomainStatusInput(host=host, port=port, username=username, password=password)
    )
    success = result.get("status") == "success"
    return {
        "success": success,
        "message": result.get("message")
        or ("Domain status retrieved." if success else "Failed to query domain-server."),
        "data": {
            "source": result.get("source"),
            "domain": result.get("domain"),
        },
    }


_BACKEND = os.environ.get("OVERTE_MCP_BACKEND", "http://127.0.0.1:11110")


@mcp.tool(annotations=_READ_ONLY)
async def overte_bridge_status(ctx: Any = None) -> dict:
    """Report whether the in-world bridge is connected and how it runs.

    mode "agent" = headless persistent script on the domain (no GUI needed);
    mode "interface" = loaded in the Overte desktop client. can_rez=false means the
    bridge is connected but the domain does not let it create entities.

    ## Return Format
    {"success": bool, "message": str, "data": {"connected": bool, "bridge": {...} | null, "script_url": str}}

    ## Examples
    overte_bridge_status()
    """
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(f"{_BACKEND}/api/overte/bridge")
            r.raise_for_status()
            data = r.json()
    except Exception as e:
        logger.exception("Backend GET /api/overte/bridge failed at %s.", _BACKEND)
        return {
            "success": False,
            "message": f"overte-mcp backend unreachable at {_BACKEND}: {e}",
            "data": None,
        }
    connected = bool(data.get("connected"))
    mode = (data.get("bridge") or {}).get("mode")
    return {
        "success": True,
        "message": f"bridge connected ({mode})" if connected else "no bridge connected",
        "data": data,
    }


@mcp.tool(annotations=_MUTATING)
async def overte_bridge_install(
    script_url: Annotated[
        str | None,
        Field(
            description="Override the bridge URL the domain fetches. Default: this backend's /bridge/overte-mcp-bridge.js."
        ),
    ] = None,
    ctx: Any = None,
) -> dict:
    """Register the bridge as a domain persistent script so it runs headless.

    Writes scripts.persistent_scripts through the domain-server admin API (credentials
    from OVERTE_ADMIN_USER / OVERTE_ADMIN_PASSWORD, default admin/admin). Idempotent.
    The domain-server restarts to apply it; an assignment-client must be running to
    pick up the agent. Then poll overte_bridge_status until connected.

    ## Return Format
    {"success": bool, "message": str, "data": {"changed": bool, "script_url": str, "persistent_scripts": [...]}}

    ## Examples
    overte_bridge_install()
    """
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.post(
                f"{_BACKEND}/api/overte/bridge/install",
                json={"script_url": script_url} if script_url else {},
            )
            body = r.json()
    except Exception as e:
        logger.exception("Backend POST /api/overte/bridge/install failed at %s.", _BACKEND)
        return {
            "success": False,
            "message": f"overte-mcp backend unreachable at {_BACKEND}: {e}",
            "data": None,
        }
    if r.status_code != 200:
        return {"success": False, "message": body.get("detail", r.text), "data": None}
    return {
        "success": True,
        "message": "bridge registered; domain restarting"
        if body.get("changed")
        else "bridge already registered",
        "data": body,
    }


@mcp.tool(annotations=_MUTATING)
async def overte_entity_spawn(
    name: Annotated[str, Field(description="Name of the entity to spawn.")],
    entity_type: Annotated[
        str, Field(description="Entity type: Box, Sphere, Web, or Model.", alias="type")
    ] = "Box",
    position: Annotated[list[float], Field(description="X, Y, Z translation coordinates.")] = [
        0.0,
        0.0,
        0.0,
    ],
    scale: Annotated[
        list[float] | None,
        Field(
            description=(
                "X, Y, Z bounding-box dimensions in meters. Omit to let Overte size the "
                "entity from the model's own natural dimensions - this stretches/squishes a "
                "non-cubic model to fit the box given, it is not a uniform scale multiplier."
            )
        ),
    ] = None,
    model_url: Annotated[
        str | None, Field(description="GLB/FBX model resource URL if type is Model.")
    ] = None,
    script_url: Annotated[
        str | None, Field(description="Optional JavaScript behavior script URL to attach.")
    ] = None,
    permanent: Annotated[
        bool,
        Field(
            description=(
                "Sets lifetime=-1 explicitly. Overte already defaults script-created entities "
                "to lifetime=-1, so spawned entities persist across restarts either way; "
                "delete what you do not want kept."
            )
        ),
    ] = False,
    parent_id: Annotated[
        str | None,
        Field(
            description="Entity/avatar UUID to parent this to - position becomes relative. Use 'MyAvatar' to attach to the local user."
        ),
    ] = None,
    color: Annotated[
        list[float],
        Field(
            description="RGB as 0.0-1.0 floats, default white. Used by Light/Box/Sphere; harmless no-op on Model entities."
        ),
    ] = [1.0, 1.0, 1.0],
    intensity: Annotated[
        float | None,
        Field(description="Light brightness. Only meaningful when entity_type='Light'."),
    ] = None,
    is_spotlight: Annotated[
        bool | None,
        Field(description="True for a directional cone, False/omitted for omnidirectional."),
    ] = None,
    falloff_radius: Annotated[
        float | None, Field(description="Distance in meters a Light's intensity falls off by.")
    ] = None,
    ctx: Any = None,
) -> dict:
    """Spawn a virtual object, 3D GLB model, or Light in-world at the specified coordinates.

    Needs a connected bridge (headless agent via overte_bridge_install, or Interface).
    Without one it returns success=false with bridge_not_connected; it never invents an
    entity. In headless (agent) mode always pass a position: there is no avatar.

    ## Return Format
    {"success": bool, "message": str, "data": {"source": str, "entity_id": str, "entity": {...}}}

    ## Examples
    overte_entity_spawn(name="MyBox")
    overte_entity_spawn(name="Tree", entity_type="Model", model_url="https://example.com/tree.glb", position=[10, 0, -5])
    overte_entity_spawn(name="Headlamp", entity_type="Light", parent_id="MyAvatar", color=[1,1,0.8], intensity=2.0)
    """
    result = await spawn_entity_impl(
        EntitySpawnInput(
            name=name,
            type=entity_type,
            position=position,
            scale=scale,
            model_url=model_url,
            script_url=script_url,
            permanent=permanent,
            parent_id=parent_id,
            color=color,
            intensity=intensity,
            is_spotlight=is_spotlight,
            falloff_radius=falloff_radius,
        )
    )
    success = result.get("status") == "success"
    return {
        "success": success,
        "message": result.get("message")
        or ("Entity spawned." if success else "Failed to spawn entity."),
        "data": {
            "source": result.get("source"),
            "bridge_mode": result.get("bridge_mode"),
            "entity_id": result.get("entity_id"),
            "entity": result.get("entity"),
        },
    }


@mcp.tool(annotations=_MUTATING)
async def overte_script_inject(
    entity_id: Annotated[str, Field(description="Overte target entity UUID.")],
    script_url: Annotated[str, Field(description="JavaScript behavior script URL.")],
    script_data: Annotated[
        dict[str, Any] | None,
        Field(description="Metadata parameters to inject into the script scope."),
    ] = None,
    ctx: Any = None,
) -> dict:
    """Inject a JavaScript script to govern behavior of an in-world entity.

    Needs a connected bridge; without one it returns success=false
    (bridge_not_connected), never a simulated confirmation.

    ## Return Format
    {"success": bool, "message": str, "data": {"source": str, "script": {...}}}

    ## Examples
    overte_script_inject(entity_id="abc-123-def", script_url="https://example.com/behavior.js")
    overte_script_inject(entity_id="abc-123-def", script_url="https://example.com/click.js", script_data={"color": "red"})
    """
    result = await inject_script_impl(
        ScriptInjectInput(
            entity_id=entity_id,
            script_url=script_url,
            script_data=script_data or {},
        )
    )
    success = result.get("status") == "success"
    return {
        "success": success,
        "message": result.get("message")
        or ("Script injected." if success else "Failed to inject script."),
        "data": {
            "source": result.get("source"),
        },
    }


@mcp.tool(annotations=_MUTATING)
async def overte_entity_update(
    entity_id: Annotated[str, Field(description="Overte target entity UUID.")],
    position: Annotated[
        list[float] | None, Field(description="X, Y, Z translation coordinates.")
    ] = None,
    dimensions: Annotated[
        list[float] | None, Field(description="X, Y, Z bounding-box dimensions in meters.")
    ] = None,
    parent_id: Annotated[
        str | None, Field(description="Re-parent to a different entity/avatar UUID.")
    ] = None,
    visible: Annotated[
        bool | None, Field(description="Show/hide without deleting - e.g. toggle a light off.")
    ] = None,
    intensity: Annotated[float | None, Field(description="Light entity brightness.")] = None,
    color: Annotated[list[float] | None, Field(description="RGB as 0.0-1.0 floats.")] = None,
    ctx: Any = None,
) -> dict:
    """Move, resize, re-parent, or toggle an existing in-world entity. Needs a connected
    bridge (success=false with bridge_not_connected otherwise).

    ## Return Format
    {"success": bool, "message": str, "data": {"source": str}}

    ## Examples
    overte_entity_update(entity_id="abc-123", position=[5, 0, 5])
    overte_entity_update(entity_id="abc-123", visible=False)
    """
    result = await update_entity_impl(
        EntityUpdateInput(
            entity_id=entity_id,
            position=position,
            dimensions=dimensions,
            parent_id=parent_id,
            visible=visible,
            intensity=intensity,
            color=color,
        )
    )
    success = result.get("status") == "success"
    return {
        "success": success,
        "message": result.get("message")
        or ("Entity updated." if success else "Failed to update entity."),
        "data": {"source": result.get("source")},
    }


@mcp.tool(annotations=_DESTRUCTIVE)
async def overte_entity_delete(
    entity_id: Annotated[str, Field(description="Overte target entity UUID.")],
    ctx: Any = None,
) -> dict:
    """Permanently delete an in-world entity. Live-only (bridge required).

    ## Return Format
    {"success": bool, "message": str, "data": {"source": str}}

    ## Examples
    overte_entity_delete(entity_id="abc-123")
    """
    result = await delete_entity_impl(EntityDeleteInput(entity_id=entity_id))
    success = result.get("status") == "success"
    return {
        "success": success,
        "message": result.get("message")
        or ("Entity deleted." if success else "Failed to delete entity."),
        "data": {"source": result.get("source")},
    }


@mcp.tool(annotations=_MUTATING)
async def overte_entity_animate(
    entity_id: Annotated[str, Field(description="Overte target entity UUID.")],
    mode: Annotated[
        str,
        Field(
            description="'spin' (continuous rotation), 'bob' (smooth sinusoidal oscillation), or 'bounce' (real drop-and-rebound physics with energy loss, not a sine wave)."
        ),
    ] = "spin",
    axis: Annotated[list[float], Field(description="Rotation axis for 'spin' (normalized).")] = [
        0.0,
        1.0,
        0.0,
    ],
    speed: Annotated[
        float,
        Field(
            description="'spin': radians/second. 'bob': oscillations/second. 'bounce': overall pace (scales effective gravity)."
        ),
    ] = 1.0,
    amplitude: Annotated[
        float,
        Field(description="'bob'/'bounce': peak height above the settled position, in meters."),
    ] = 0.1,
    damping: Annotated[
        float,
        Field(
            description="'bounce' only: energy retained per bounce, 0-1 (0.6 = each bounce reaches 60% of the previous height)."
        ),
    ] = 0.6,
    duration_s: Annotated[float, Field(description="How long to animate before stopping.")] = 5.0,
    tick_hz: Annotated[float, Field(description="Update rate over the bridge.")] = 10.0,
    ctx: Any = None,
) -> dict:
    """Loop-animate an entity in place: continuous spin, vertical bob, or a real bounce.
    Server-driven (repeated position/rotation updates over the WebSocket bridge, not a baked
    animation clip) - this call blocks for duration_s while it runs. Live-only (bridge
    required).

    ## Return Format
    {"success": bool, "message": str, "data": {"source": str}}

    ## Examples
    overte_entity_animate(entity_id="abc-123", mode="spin", speed=1.5, duration_s=10)
    overte_entity_animate(entity_id="abc-123", mode="bob", amplitude=0.2, speed=0.5, duration_s=8)
    overte_entity_animate(entity_id="abc-123", mode="bounce", amplitude=0.4, damping=0.65, duration_s=8)
    """
    result = await animate_entity_impl(
        EntityAnimateInput(
            entity_id=entity_id,
            mode=mode,
            axis=axis,
            speed=speed,
            amplitude=amplitude,
            damping=damping,
            duration_s=duration_s,
            tick_hz=tick_hz,
        )
    )
    success = result.get("status") == "success"
    return {
        "success": success,
        "message": result.get("message")
        or ("Animation finished." if success else "Animation failed."),
        "data": {"source": result.get("source")},
    }


@mcp.tool(annotations=_READ_ONLY)
async def overte_nearby_entities(
    position: Annotated[
        list[float] | None,
        Field(description="Search center. Omit to search around the local user."),
    ] = None,
    radius: Annotated[float, Field(description="Search radius in meters.")] = 20.0,
    ctx: Any = None,
) -> dict:
    """Find real in-world entities near a point via Entities.findEntities - queries the
    live world, unlike a simple tracked-entity list. Live-only (bridge required).

    ## Return Format
    {"success": bool, "message": str, "data": {"source": str, "items": [...], "count": int}}

    ## Examples
    overte_nearby_entities()
    overte_nearby_entities(position=[2000, 1995, 2016], radius=10)
    """
    result = await find_nearby_entities_impl(NearbyEntitiesInput(position=position, radius=radius))
    success = result.get("status") == "success"
    return {
        "success": success,
        "message": result.get("message")
        or ("Found nearby entities." if success else "Search failed."),
        "data": {
            "source": result.get("source"),
            "items": result.get("items", []),
            "count": result.get("count", 0),
        },
    }


@mcp.tool(annotations=_MUTATING)
async def overte_fixture_spawn(
    fixture: Annotated[str, Field(description="Preset name: box, cup, ball, table, or chair.")],
    position: Annotated[
        list[float] | None,
        Field(
            description="Where to place it. Omit to spawn in front of the local user's current facing direction."
        ),
    ] = None,
    forward_distance: Annotated[
        float, Field(description="Meters in front of the user when position is omitted.")
    ] = 1.5,
    name: Annotated[
        str | None, Field(description="Override the entity name (defaults to the fixture name).")
    ] = None,
    color: Annotated[
        list[float],
        Field(
            description="RGB as 0.0-1.0 floats, default white. Applied uniformly to every part of a multi-part fixture."
        ),
    ] = [1.0, 1.0, 1.0],
    ctx: Any = None,
) -> dict:
    """Spawn a preset test fixture for gripper/manipulation testing: box, cup, ball, table,
    or chair. Box/Sphere primitive approximations sized for realistic grip-testing
    dimensions - Overte has no cylinder primitive and this doesn't fabricate fake model URLs
    for objects no GLB actually exists for. table/chair spawn as several Box parts, all the
    same color. Live-only (bridge required).

    ## Return Format
    {"success": bool, "message": str, "data": {"source": str, "entity_ids": [...], "position": {...}}}

    ## Examples
    overte_fixture_spawn(fixture="cup")
    overte_fixture_spawn(fixture="ball", color=[0.9, 0.2, 0.1])
    overte_fixture_spawn(fixture="table", position=[2000, 1995, 2015])
    """
    result = await spawn_fixture_impl(
        FixtureSpawnInput(
            fixture=fixture,
            position=position,
            forward_distance=forward_distance,
            name=name,
            color=color,
        )
    )
    success = result.get("status") == "success"
    return {
        "success": success,
        "message": result.get("message")
        or ("Fixture spawned." if success else "Failed to spawn fixture."),
        "data": {
            "source": result.get("source"),
            "entity_ids": result.get("entity_ids", []),
            "position": result.get("position"),
        },
    }


# -- Sampling-enabled help --
@mcp.tool(annotations=_READ_ONLY)
async def overte_sampling_assist(
    goal: Annotated[str, Field(description="What you want to accomplish with Overte.")],
    ctx: Any = None,
) -> dict:
    """Get multi-step Overte operation guidance via MCP sampling (FastMCP 3.1+).

    Uses ctx.sample when the host exposes sampling; returns structured error otherwise.
    Recommends tool calls and sequencing for complex goals.

    ## Return Format
    {"success": bool, "message": str, "data": {"plan": str, "sampling_used": bool}}

    ## Examples
    overte_sampling_assist(goal="Set up a domain-server and spawn a welcome entity")
    """
    plan = (
        f"Goal: {goal}\n\n"
        "Recommended steps:\n"
        "1. overte_domain_status(host='localhost', port=40100) - verify server is reachable\n"
        "2. overte_entity_spawn(name='Welcome', type='Web', position=[0, 1, -3]) - create welcome sign\n"
        "3. overte_script_inject(entity_id='...', script_url='...') - attach behavior"
    )

    if ctx and hasattr(ctx, "sample"):
        try:
            sampling_result = await ctx.sample(f"Create a step-by-step plan for: {goal}")
            if sampling_result:
                plan = str(sampling_result)
                return {
                    "success": True,
                    "message": "Sampling-assisted plan generated.",
                    "data": {"plan": plan, "sampling_used": True},
                }
        except Exception as e:
            logger.debug(f"Sampling failed, using static plan: {e}")

    return {
        "success": True,
        "message": "Static plan (sampling not available on this host).",
        "data": {"plan": plan, "sampling_used": False},
    }


@mcp.tool(annotations=_DESTRUCTIVE)
async def overte_shutdown(
    confirm: Annotated[
        bool, Field(description="Must be True to terminate the server process.")
    ] = False,
) -> dict:
    """Orderly self-termination for agents and the fleet launcher.

    Responds immediately, then exits the process ~500 ms later so depot
    writes and in-flight jobs can flush.

    ## Return Format
    {"success": bool, "message": str, "data": {}}

    ## Examples
    overte_shutdown(confirm=True)
    """
    if not confirm:
        return {
            "success": False,
            "message": "Shutdown requires confirm=True.",
            "data": None,
        }
    import threading

    threading.Timer(0.5, lambda: os._exit(0)).start()
    return {
        "success": True,
        "message": "overte-mcp shutting down in ~500 ms",
        "data": {},
    }


def main():
    """Entry point: stdio proxy pattern, or HTTP daemon when MCP_TRANSPORT=http.

    The fleet pack probe (and NSSM-style launchers) set MCP_TRANSPORT=http with
    MCP_PORT to verify the bundle serves HTTP standalone; stdio stays default.
    """
    if os.environ.get("MCP_TRANSPORT", "").lower() == "http":
        from .http_server import start_server

        port = int(os.environ.get("MCP_PORT") or os.environ.get("PORT") or 11110)
        start_server(port=port)
        return

    http_url = os.getenv("SERVER_API_URL", "http://127.0.0.1:11110")
    mcp_url = f"{http_url}/mcp"

    try:
        r = httpx.post(
            mcp_url,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "probe", "version": "1"},
                },
            },
            headers={"Accept": "application/json, text/event-stream"},
            timeout=3,
        )
        if r.status_code == 200:
            from fastmcp.server import create_proxy

            proxy = create_proxy(mcp_url, name="overte-mcp")
            asyncio.run(proxy.run_stdio_async(show_banner=False))
            return
    except Exception:
        logger.info("No HTTP daemon at %s - starting direct stdio server.", mcp_url)

    mcp.run()


if __name__ == "__main__":
    main()
