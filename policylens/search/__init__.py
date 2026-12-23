"""Search over the policy chunks."""

import os

# LangChain can send traces to LangSmith when these are set. Policy text and
# questions should only go to OpenAI, so tracing is always off.
for _name in ("LANGSMITH_TRACING_V2", "LANGCHAIN_TRACING_V2", "LANGSMITH_TRACING", "LANGCHAIN_TRACING"):
    os.environ[_name] = "false"
