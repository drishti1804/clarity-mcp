"""
Microsoft Clarity MCP Server
-----------------------------
Exposes Microsoft Clarity's Data Export API as MCP tools so Claude can
query live website analytics (traffic, engagement, rage clicks, etc.)

Setup:
  1. In Clarity: Settings -> Data Export -> Generate new API token
  2. Set env vars CLARITY_API_TOKEN (and optionally CLARITY_PROJECT_ID)
  3. Run locally for Claude Desktop/Code (stdio), or deploy remotely and
     run with `--http` for a claude.ai custom connector (Streamable HTTP)

IMPORTANT API LIMITS (as of Clarity's public docs):
  - Only 10 requests per day, per project
  - numOfDays accepts 1, 2, or 3 (last 24h/48h/72h only, no older data)
  - Max 3 dimensions per call, max ~1000 rows returned, no pagination
  Because of this, avoid calling repeatedly in a short span -- batch your
  questions and request all the dimensions you need in one call.
"""

import os
import sys
import argparse
import httpx
from mcp.server.fastmcp import FastMCP

CLARITY_API_URL = "https://www.clarity.ms/export-data/api/v1/project-live-insights"

# Dimensions Clarity supports for breaking down insights (per public docs).
VALID_DIMENSIONS = {
    "Browser", "Device", "Country", "OS", "Source", "Medium",
    "Campaign", "Channel", "URL",
}

mcp = FastMCP("microsoft-clarity")


def _get_token() -> str:
    token = os.environ.get("CLARITY_API_TOKEN")
    if not token:
        raise RuntimeError(
            "CLARITY_API_TOKEN is not set. Generate one in Clarity under "
            "Settings -> Data Export, then set it as an environment variable."
        )
    return token


@mcp.tool()
def get_clarity_insights(
    num_of_days: int = 1,
    dimension1: str | None = None,
    dimension2: str | None = None,
    dimension3: str | None = None,
) -> dict:
    """
    Fetch Microsoft Clarity dashboard insights (traffic, engagement,
    rage clicks, dead clicks, scroll depth, etc.) for the last 1-3 days.

    Args:
        num_of_days: 1, 2, or 3 -- how many days back to pull (last 24h/48h/72h).
        dimension1: Optional breakdown dimension, e.g. "Browser", "Device",
            "Country", "OS", "Source", "Medium", "Campaign", "Channel", "URL".
        dimension2: Optional second breakdown dimension.
        dimension3: Optional third breakdown dimension.

    Note: Clarity limits this API to 10 calls/day per project. Batch your
    questions into as few calls as possible (use multiple dimensions in one
    call rather than calling repeatedly).
    """
    if num_of_days not in (1, 2, 3):
        return {"error": "num_of_days must be 1, 2, or 3 (Clarity API limitation)."}

    for d in (dimension1, dimension2, dimension3):
        if d and d not in VALID_DIMENSIONS:
            return {
                "error": f"Unknown dimension '{d}'. Valid options: {sorted(VALID_DIMENSIONS)}"
            }

    params = {"numOfDays": num_of_days}
    if dimension1:
        params["dimension1"] = dimension1
    if dimension2:
        params["dimension2"] = dimension2
    if dimension3:
        params["dimension3"] = dimension3

    headers = {
        "Authorization": f"Bearer {_get_token()}",
        "Content-Type": "application/json",
    }

    try:
        resp = httpx.get(CLARITY_API_URL, headers=headers, params=params, timeout=30.0)
        resp.raise_for_status()
        return {"data": resp.json()}
    except httpx.HTTPStatusError as e:
        return {
            "error": f"Clarity API returned {e.response.status_code}",
            "detail": e.response.text[:500],
        }
    except Exception as e:
        return {"error": str(e)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--http",
        action="store_true",
        help="Run as a remote Streamable HTTP server (for claude.ai custom connectors) "
        "instead of local stdio (for Claude Desktop/Code).",
    )
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    if args.http:
        mcp.settings.host = "0.0.0.0"
        mcp.settings.port = args.port
        mcp.run(transport="streamable-http")
    else:
        mcp.run(transport="stdio")
