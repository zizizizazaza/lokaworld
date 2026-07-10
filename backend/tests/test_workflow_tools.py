"""Workflow integration: the new population/survey tools are registered + valid."""

import importlib.util
import os
import sys

import pytest

_WF = os.path.join(os.path.dirname(__file__), "..", "app", "models", "workflow.py")


def _load():
    spec = importlib.util.spec_from_file_location("wf_models", _WF)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["wf_models"] = mod   # so pydantic can resolve forward refs
    spec.loader.exec_module(mod)
    return mod


wf = _load()
# Path-loading defers pydantic forward refs; resolve them before constructing.
for _m in ("DecisionPoint", "WorkflowNode", "WorkflowDAG"):
    try:
        getattr(wf, _m).model_rebuild()
    except Exception:
        pass


def test_new_tools_registered():
    assert "population_build" in wf.AVAILABLE_TOOLS
    assert "survey_run" in wf.AVAILABLE_TOOLS


def test_tool_node_accepts_new_tools():
    for tool in ("population_build", "survey_run"):
        node = wf.WorkflowNode(id="n1", name="pop", description="build a population",
                               type="tool", tool=tool)
        assert node.tool == tool


def test_unknown_tool_rejected():
    with pytest.raises(Exception):
        wf.WorkflowNode(id="n1", name="x", description="y", type="tool", tool="bogus_tool")
