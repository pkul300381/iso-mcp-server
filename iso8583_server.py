import asyncio
from mcp.server.models import InitializationOptions
from mcp.server import NotificationOptions, Server
from mcp.server.stdio import stdio_server
import mcp.types as types

server = Server("iso8583-server")

ISO8583_INFO = {
    "MTI": {
        "0100": "Authorization Request",
        "0110": "Authorization Request Response",
        "0200": "Financial Request",
        "0210": "Financial Request Response",
        "0400": "Reversal Request",
        "0410": "Reversal Request Response",
        "0800": "Network Management Request",
        "0810": "Network Management Request Response",
    },
    "DE": {
        "1": "Bit Map (Extended)",
        "2": "Primary Account Number (PAN)",
        "3": "Processing Code",
        "4": "Amount, Transaction",
        "7": "Transmission Date & Time",
        "11": "Systems Trace Audit Number (STAN)",
        "12": "Time, Local Transaction",
        "13": "Date, Local Transaction",
        "22": "Point of Service Entry Mode",
        "37": "Retrieval Reference Number",
        "38": "Authorization Identification Response",
        "39": "Response Code",
        "41": "Card Acceptor Terminal Identification",
        "42": "Card Acceptor Identification Code",
        "43": "Card Acceptor Name/Location",
        "48": "Additional Data - Private",
        "49": "Currency Code, Transaction",
        "55": "Integrated Circuit Card (ICC) System Related Data",
    }
}

@server.list_tools()
async def handle_list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name="get_mti_info",
            description="Get information about an ISO-8583 Message Type Indicator (MTI)",
            inputSchema={
                "type": "object",
                "properties": {
                    "mti": {"type": "string", "description": "The 4-digit MTI (e.g., '0100')"}
                },
                "required": ["mti"],
            },
        ),
        types.Tool(
            name="get_de_info",
            description="Get information about an ISO-8583 Data Element (DE)",
            inputSchema={
                "type": "object",
                "properties": {
                    "de": {"type": "string", "description": "The Data Element number (e.g., '3')"}
                },
                "required": ["de"],
            },
        ),
        types.Tool(
            name="list_common_de",
            description="List common ISO-8583 Data Elements",
            inputSchema={
                "type": "object",
                "properties": {},
            },
        ),
    ]

@server.call_tool()
async def handle_call_tool(
    name: str, arguments: dict | None
) -> list[types.TextContent | types.ImageContent | types.EmbeddedResource]:
    if name == "get_mti_info":
        mti = arguments.get("mti")
        info = ISO8583_INFO["MTI"].get(mti, "Unknown MTI")
        return [types.TextContent(type="text", text=f"MTI {mti}: {info}")]

    elif name == "get_de_info":
        de = arguments.get("de")
        info = ISO8583_INFO["DE"].get(de, "Unknown Data Element")
        return [types.TextContent(type="text", text=f"DE {de}: {info}")]

    elif name == "list_common_de":
        common_de = "\n".join([f"DE {k}: {v}" for k, v in ISO8583_INFO["DE"].items()])
        return [types.TextContent(type="text", text=f"Common ISO-8583 Data Elements:\n{common_de}")]

    else:
        raise ValueError(f"Unknown tool: {name}")

async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            InitializationOptions(
                server_name="iso8583-server",
                server_version="0.1.0",
                capabilities=server.get_capabilities(
                    notification_options=NotificationOptions(),
                    experimental_capabilities={},
                ),
            ),
        )

if __name__ == "__main__":
    asyncio.run(main())
