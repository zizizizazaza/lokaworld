"""Tests for generate_axes' tolerant parsing + retry (B2: the strings-only
filter silently dropped object-shaped arrays to zero, triggering the
'returned 0 axes — falling back' fallback on every affected run)."""

import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

class _AutoStub(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return type(name, (Exception,), {})

for _name in ("openai", "zep_cloud", "zep_cloud.client",
              "zep_cloud.external_clients",
              "zep_cloud.external_clients.ontology",
              "zep_cloud.core", "zep_cloud.core.api_error"):
    sys.modules.setdefault(_name, _AutoStub(_name))

from app.services.stakeholder_expander import generate_axes  # noqa: E402

STRS = ['Hotels: major hotel chains (MBS, Raffles, Mandarin)',
        'Airlines: carriers on the route (SIA, Scoot, AirAsia)',
        'Retail: shopping districts (Orchard Road, Jewel)',
        'Media: press covering the event (ST, CNA)',
        'Fans: visitor segments by origin (MY, ID, TH)']


def _fn(*responses):
    """complete_fn stub returning queued responses; records call count."""
    queue = list(responses)

    def fn(system, user):
        fn.calls += 1
        fn.last_user = user
        return queue.pop(0) if queue else ""
    fn.calls = 0
    return fn


class TestGenerateAxes:
    def test_plain_string_array(self):
        fn = _fn('["%s"]' % '", "'.join(STRS))
        assert generate_axes("t", "market", complete_fn=fn) == STRS
        assert fn.calls == 1

    def test_object_array_recomposed(self):
        import json
        objs = [{"short_name": s.split(':')[0],
                 "description": s.split(': ')[1].split(' (')[0],
                 "examples": ["A", "B"]} for s in STRS]
        fn = _fn(json.dumps(objs))
        out = generate_axes("t", "market", complete_fn=fn)
        assert out and len(out) == len(STRS)
        assert out[0].startswith("Hotels: ")
        assert "(A, B)" in out[0]

    def test_wrapper_dict_and_fences(self):
        import json
        fn = _fn("```json\n" + json.dumps({"axes": STRS}) + "\n```")
        assert generate_axes("t", None, complete_fn=fn) == STRS

    def test_prose_then_retry_succeeds(self):
        import json
        fn = _fn("I cannot produce axes without more context.",
                 json.dumps(STRS))
        out = generate_axes("t", "market", complete_fn=fn)
        assert out == STRS
        assert fn.calls == 2
        assert "REMINDER" in fn.last_user

    def test_two_bad_attempts_fall_back_none(self):
        fn = _fn("no json here", '["only", "two"]')  # 2 < 4 minimum
        assert generate_axes("t", "market", complete_fn=fn) is None
        assert fn.calls == 2

    def test_overlong_array_truncated_not_rejected(self):
        import json
        many = [f"Axis {i}: description (X, Y)" for i in range(20)]
        fn = _fn(json.dumps(many))
        out = generate_axes("t", "market", complete_fn=fn)
        assert out is not None and len(out) == 12


class TestAxisOwners:
    STRUCTURE = [{"name": "Economic Development Board", "mandate": "econ",
                  "children": []},
                 {"name": "Tourism Board", "mandate": "tourism",
                  "children": []}]

    def test_owner_objects_returned_aligned(self):
        import json
        objs = [{"axis": s, "owner": "Tourism Board" if i % 2 else "Economic Development Board"}
                for i, s in enumerate(STRS)]
        fn = _fn(json.dumps(objs))
        res = generate_axes("t", "market", complete_fn=fn,
                            structure=self.STRUCTURE, return_owners=True)
        assert res is not None
        axes, owners = res
        assert axes == STRS
        assert len(owners) == len(axes)
        assert owners[0] == "Economic Development Board"
        assert owners[1] == "Tourism Board"
        # structure prompt asks for the object form
        assert '"owner"' in fn.last_user

    def test_plain_strings_still_ok_with_return_owners(self):
        # attempt-2 string fallback (or a model ignoring the object ask)
        # degrades to empty owners, never to a failure
        fn = _fn('["%s"]' % '", "'.join(STRS))
        res = generate_axes("t", "market", complete_fn=fn,
                            structure=self.STRUCTURE, return_owners=True)
        assert res is not None
        axes, owners = res
        assert axes == STRS
        assert owners == [""] * len(STRS)

    def test_default_call_shape_unchanged(self):
        # run-time callers (workflow_nodes) keep getting a plain list
        import json
        objs = [{"axis": s, "owner": "Tourism Board"} for s in STRS]
        fn = _fn(json.dumps(objs))
        out = generate_axes("t", "market", complete_fn=fn,
                            structure=self.STRUCTURE)
        assert out == STRS
