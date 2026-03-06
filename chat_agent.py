import asyncio
import os
from contextlib import asynccontextmanager
from typing import List, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from mcp.client.stdio import stdio_client, StdioServerParameters
from mcp.client.session import ClientSession

from langchain.agents import AgentExecutor, create_openai_functions_agent
from langchain_openai import ChatOpenAI
from langchain_core.messages import BaseMessage, HumanMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain.tools import Tool

# Configuration for MCP servers
ISO8583_SERVER_PARAMS = StdioServerParameters(
    command="uv",
    args=["run", "iso8583_server.py"],
)

ISO20022_SERVER_PARAMS = StdioServerParameters(
    command="uv",
    args=["run", "iso20022_server.py"],
)

class AgentManager:
    def __init__(self):
        self.iso8583_session: Optional[ClientSession] = None
        self.iso20022_session: Optional[ClientSession] = None
        self.agent_executor: Optional[AgentExecutor] = None
        self.exit_stack = None

    async def connect_to_servers(self):
        self._iso8583_ctx = stdio_client(ISO8583_SERVER_PARAMS)
        self._iso20022_ctx = stdio_client(ISO20022_SERVER_PARAMS)

        read8583, write8583 = await self._iso8583_ctx.__aenter__()
        self.iso8583_session = ClientSession(read8583, write8583)
        await self.iso8583_session.__aenter__()
        await self.iso8583_session.initialize()

        read20022, write20022 = await self._iso20022_ctx.__aenter__()
        self.iso20022_session = ClientSession(read20022, write20022)
        await self.iso20022_session.__aenter__()
        await self.iso20022_session.initialize()

        # Create Langchain tools from MCP tools
        tools = await self._create_tools()

        # Initialize LLM
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            # Fallback to a fake LLM for testing if no key is provided
            from langchain_core.language_models.chat_models import BaseChatModel
            from langchain_core.outputs import ChatResult, ChatGeneration
            from langchain_core.messages import AIMessage
            import json

            class FakeISOAgent(BaseChatModel):
                def bind_tools(self, tools, **kwargs):
                    return self

                def _generate(self, messages, stop=None, run_manager=None, **kwargs):
                    # In Langchain, the HumanMessage might be earlier in the list if there are ToolMessages
                    human_messages = [m for m in messages if isinstance(m, HumanMessage)]
                    last_msg = human_messages[-1].content if human_messages else ""

                    # Simple mock routing and response logic
                    if "0100" in last_msg:
                        # First call: ask to use tool
                        if not any(isinstance(m, AIMessage) and m.tool_calls for m in messages):
                            message = AIMessage(
                                content="",
                                tool_calls=[{
                                    "name": "get_mti_info",
                                    "args": {"mti": "0100"},
                                    "id": "call_8583",
                                    "type": "tool_call"
                                }]
                            )
                            return ChatResult(generations=[ChatGeneration(message=message)])
                        else:
                            # Second call: tool result should be in history, provide final answer
                            return ChatResult(generations=[ChatGeneration(message=AIMessage(content="ISO-8583 MTI 0100 is an Authorization Request."))])

                    elif "pacs.008" in last_msg:
                        if not any(isinstance(m, AIMessage) and m.tool_calls for m in messages):
                            message = AIMessage(
                                content="",
                                tool_calls=[{
                                    "name": "get_message_info",
                                    "args": {"message_id": "pacs.008"},
                                    "id": "call_20022",
                                    "type": "tool_call"
                                }]
                            )
                            return ChatResult(generations=[ChatGeneration(message=message)])
                        else:
                            return ChatResult(generations=[ChatGeneration(message=AIMessage(content="ISO-20022 message pacs.008 is FIToFICustomerCreditTransfer."))])
                    else:
                        return ChatResult(generations=[ChatGeneration(message=AIMessage(content="I'm not sure which tool to use."))])

                @property
                def _llm_type(self) -> str:
                    return "fake-iso-agent"

            llm = FakeISOAgent()
            print("WARNING: OPENAI_API_KEY not set. Using FakeISOAgent for demonstration.")
        else:
            llm = ChatOpenAI(model="gpt-4o", openai_api_key=api_key)

        prompt = ChatPromptTemplate.from_messages([
            ("system", "You are a helpful assistant that answers questions about ISO-8583 and ISO-20022 message protocols. "
                       "Use the provided tools to fetch information. ISO-8583 is for traditional card-based transactions. "
                       "ISO-20022 is the newer XML-based standard for financial messaging."),
            MessagesPlaceholder(variable_name="chat_history"),
            ("human", "{input}"),
            MessagesPlaceholder(variable_name="agent_scratchpad"),
        ])

        from langchain.agents import create_tool_calling_agent
        agent = create_tool_calling_agent(llm, tools, prompt)
        self.agent_executor = AgentExecutor(agent=agent, tools=tools, verbose=True)

    async def _create_tools(self) -> List[Tool]:
        tools = []
        mcp_tools8583 = await self.iso8583_session.list_tools()
        for tool in mcp_tools8583.tools:
            tools.append(self._make_langchain_tool(self.iso8583_session, tool))

        mcp_tools20022 = await self.iso20022_session.list_tools()
        for tool in mcp_tools20022.tools:
            tools.append(self._make_langchain_tool(self.iso20022_session, tool))
        return tools

    def _make_langchain_tool(self, session: ClientSession, mcp_tool) -> Tool:
        async def call_tool(args=None, **kwargs):
            # Langchain Tool with coroutine often passes a single argument 'args' if it's a dict
            # or it might pass them as kwargs.
            tool_args = kwargs
            if isinstance(args, dict):
                tool_args.update(args)
            elif args is not None:
                # If it's not a dict, it might be the only argument
                # But MCP tools usually have named properties in a dict.
                # We'll try to guess the property name if there's only one.
                if len(mcp_tool.inputSchema.get("properties", {})) == 1:
                    prop_name = list(mcp_tool.inputSchema["properties"].keys())[0]
                    tool_args[prop_name] = args

            result = await session.call_tool(mcp_tool.name, tool_args)
            return "\n".join([c.text for c in result.content if hasattr(c, 'text')])

        return Tool(
            name=mcp_tool.name,
            func=None,
            coroutine=call_tool,
            description=mcp_tool.description
        )

    async def cleanup(self):
        if self.iso8583_session:
            await self.iso8583_session.__aexit__(None, None, None)
        if self.iso20022_session:
            await self.iso20022_session.__aexit__(None, None, None)
        if hasattr(self, '_iso8583_ctx'):
            await self._iso8583_ctx.__aexit__(None, None, None)
        if hasattr(self, '_iso20022_ctx'):
            await self._iso20022_ctx.__aexit__(None, None, None)

agent_manager = AgentManager()

@asynccontextmanager
async def lifespan(app: FastAPI):
    await agent_manager.connect_to_servers()
    yield
    await agent_manager.cleanup()

app = FastAPI(lifespan=lifespan)

class ChatRequest(BaseModel):
    message: str

@app.post("/chat")
async def chat(request: ChatRequest):
    if not agent_manager.agent_executor:
        raise HTTPException(status_code=500, detail="Agent not initialized")

    try:
        response = await agent_manager.agent_executor.ainvoke({
            "input": request.message,
            "chat_history": []
        })
        return {"response": response["output"]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8089)
