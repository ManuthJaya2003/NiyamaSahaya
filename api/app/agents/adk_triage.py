"""Run the triage steps as a google-adk Workflow so each step is a visible event.

The steps are the same TriageRun methods the plain chain uses. ADK only provides
the ordered graph and the per-step events; no model decides the route.
"""

from itertools import pairwise
from typing import Any

from google.adk.runners import InMemoryRunner
from google.adk.workflow import START, Workflow
from google.genai import types

from app.agents.triage import STEPS, TriageResult, TriageRun

APP_NAME = "niyamasahaya-triage"


def _build_workflow(run: TriageRun) -> Workflow:
    nodes = []
    for name in STEPS:

        def node(node_input: Any = None, _name: str = name) -> dict:
            getattr(run, _name)()
            return {"step": _name, "summary": run.trace[-1].summary}

        node.__name__ = name
        nodes.append(node)

    edges = [(START, nodes[0]), *pairwise(nodes)]
    return Workflow(name="triage", edges=edges)


async def run_triage_adk(**kwargs: Any) -> TriageResult:
    run = TriageRun(**kwargs)
    runner = InMemoryRunner(node=_build_workflow(run), app_name=APP_NAME)
    session = await runner.session_service.create_session(app_name=APP_NAME, user_id="triage")
    message = types.Content(role="user", parts=[types.Part(text="triage")])
    async for _event in runner.run_async(
        user_id="triage", session_id=session.id, new_message=message
    ):
        pass  # step events are available here for a live trace view
    if run.case is None:
        raise RuntimeError("triage workflow ended before the explain step")
    return run.result()
