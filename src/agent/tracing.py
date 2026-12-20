"""Optional Future AGI tracing setup (hackathon bonus points).

If FI_API_KEY / FI_SECRET_KEY are set and the Future AGI packages are
installed, every LLM call and tool call is exported as OpenTelemetry
traces to the Future AGI platform.
"""
from __future__ import annotations

import os


def setup_tracing():
    if not os.getenv("FI_API_KEY") or not os.getenv("FI_SECRET_KEY"):
        return None
    try:
        from fi_instrumentation import register
        from fi_instrumentation.fi_types import ProjectType
        from traceai_openai import OpenAIInstrumentor
    except ImportError:
        return None

    provider = register(
        project_name=os.getenv("FI_PROJECT_NAME", "guardpay"),
        project_type=ProjectType.OBSERVE,
    )
    OpenAIInstrumentor().instrument(tracer_provider=provider)
    return provider
