import asyncio
from mcp.server.models import InitializationOptions
from mcp.server import NotificationOptions, Server
from mcp.server.stdio import stdio_server
import mcp.types as types

server = Server("iso20022-server")

ISO20022_INFO = {
    "Messages": {
        "pacs.008": "FIToFICustomerCreditTransfer: Used to send a credit transfer instruction from the debtor financial institution to the creditor financial institution.",
        "pacs.009": "FinancialInstitutionCreditTransfer: Used for fund movements between financial institutions.",
        "pacs.002": "FIToFIPaymentStatusReport: Used to inform about the status of a previously sent payment instruction.",
        "camt.053": "BankToCustomerStatement: Used to provide the customer with detailed information on all transactions booked to their account.",
        "camt.054": "BankToCustomerDebitCreditNotification: Used to notify the customer of a specific debit or credit entry on their account.",
        "pain.001": "CustomerCreditTransferInitiation: Used by a customer to initiate a credit transfer from their account.",
        "pain.002": "CustomerPaymentStatusReport: Used to provide the customer with the status of a previously initiated payment.",
    },
    "BusinessAreas": {
        "pacs": "Payments Clearing and Settlement",
        "camt": "Cash Management",
        "pain": "Payments Initiation",
        "tsmt": "Trade Services Management",
        "seev": "Securities Events",
    }
}

@server.list_tools()
async def handle_list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name="get_message_info",
            description="Get information about an ISO-20022 message definition (e.g., 'pacs.008')",
            inputSchema={
                "type": "object",
                "properties": {
                    "message_id": {"type": "string", "description": "The message identifier (e.g., 'pacs.008')"}
                },
                "required": ["message_id"],
            },
        ),
        types.Tool(
            name="get_business_area_info",
            description="Get information about an ISO-20022 business area (e.g., 'pacs')",
            inputSchema={
                "type": "object",
                "properties": {
                    "area_code": {"type": "string", "description": "The 4-letter business area code (e.g., 'pacs')"}
                },
                "required": ["area_code"],
            },
        ),
    ]

@server.call_tool()
async def handle_call_tool(
    name: str, arguments: dict | None
) -> list[types.TextContent | types.ImageContent | types.EmbeddedResource]:
    if name == "get_message_info":
        msg_id = arguments.get("message_id")
        info = ISO20022_INFO["Messages"].get(msg_id, "Unknown Message Definition")
        return [types.TextContent(type="text", text=f"Message {msg_id}: {info}")]

    elif name == "get_business_area_info":
        area_code = arguments.get("area_code")
        info = ISO20022_INFO["BusinessAreas"].get(area_code, "Unknown Business Area")
        return [types.TextContent(type="text", text=f"Business Area {area_code}: {info}")]

    else:
        raise ValueError(f"Unknown tool: {name}")

async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            InitializationOptions(
                server_name="iso20022-server",
                server_version="0.1.0",
                capabilities=server.get_capabilities(
                    notification_options=NotificationOptions(),
                    experimental_capabilities={},
                ),
            ),
        )

if __name__ == "__main__":
    asyncio.run(main())
