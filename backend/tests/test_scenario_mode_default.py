"""The default scenario mode is triple, and one constant decides it everywhere.

Measured over 81 shipped reports: `dual` was honoured in 11 of 80 runs. The
model wrote Bull/Base/Bear regardless, and the single `triple` run complied
exactly — so the setting was not being ignored, it was being fought. A base case
is what a decision-maker anchors on, and dropping it to satisfy a count of two
made the chapter worse. Defaulting to what the work actually wants ends a
spec-violation that was never a quality problem.

The literal was spread across nine sites in six backend files plus three
frontend ones, two of them "is this non-default?" tests that INVERT when the
default moves — `if scenario_mode != "dual"` would have started appending a
scenario directive to every ordinary run and omitting it from the one case that
needs it. This session already shipped a bug of exactly that shape (a fix
applied to run_twitter_simulation.py while run_parallel_simulation.py was the
script that actually ran), so the constant is the point, not the value.
"""

import re
import sys
import types
from pathlib import Path

import pytest

_BACKEND = Path(__file__).resolve().parents[1]
_ROOT = _BACKEND.parent
sys.path.insert(0, str(_BACKEND))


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

from app.config import Config  # noqa: E402


class TestTheConstant:
    def test_the_default_is_triple(self):
        assert Config.DEFAULT_SCENARIO_MODE == "triple"

    def test_the_default_is_a_valid_mode(self):
        assert Config.DEFAULT_SCENARIO_MODE in Config.SCENARIO_MODES

    def test_all_three_modes_remain_selectable(self):
        # Changing the default must not remove the reader's choice.
        assert set(Config.SCENARIO_MODES) == {"single", "dual", "triple"}


# Every backend file that decides or validates the mode.
_BACKEND_FILES = [
    "app/api/report.py",
    "app/api/workflow.py",
    "app/api/project.py",
    "app/services/report_agent.py",
    "app/services/chart_aggregator.py",
    "app/services/report_fact_sheet.py",
    "app/services/workflow_nodes.py",
    "app/services/workflow_planner.py",
]


@pytest.mark.parametrize("rel", _BACKEND_FILES)
class TestNoBackendLiterals:
    def test_no_hardcoded_default(self, rel):
        src = (_BACKEND / rel).read_text(encoding="utf-8")
        # Comments and docstrings may discuss "dual"; code may not default to it.
        code = re.sub(r"#.*", "", src)
        for pat in (r"""or\s+['"]dual['"]""",
                    r"""=\s*['"]dual['"]\s*[,)\n]""",
                    r"""!=\s*['"]dual['"]"""):
            assert not re.search(pat, code), \
                f"{rel} still hardcodes a 'dual' default — it will not follow " \
                f"Config.DEFAULT_SCENARIO_MODE"

    def test_no_hardcoded_mode_tuple(self, rel):
        code = re.sub(r"#.*", "", (_BACKEND / rel).read_text(encoding="utf-8"))
        assert not re.search(r"""\(\s*['"]single['"]\s*,\s*['"]dual['"]""", code), \
            f"{rel} inlines the mode list instead of Config.SCENARIO_MODES"


class TestFrontendAgrees:
    """The UI default is what actually gets POSTed, so a stale value there
    reintroduces the mismatch even with the backend fixed."""

    @pytest.mark.parametrize("rel,pattern", [
        ("src/screens/studio.js", r"mode:\s*'(\w+)'"),
        ("src/screens/plan.js", r"currentScenarioMode\s*=\s*'(\w+)'"),
        ("src/screens/input.js", r"scenarioMode\s*=\s*'(\w+)'"),
    ])
    def test_the_js_default_matches_the_backend(self, rel, pattern):
        src = (_ROOT / rel).read_text(encoding="utf-8")
        m = re.search(pattern, src)
        assert m, f"no scenario default found in {rel}"
        assert m.group(1) == Config.DEFAULT_SCENARIO_MODE

    def test_the_highlighted_button_is_the_default(self):
        # A selector showing "Dual" while POSTing triple is worse than either.
        src = (_ROOT / "src/screens/input.js").read_text(encoding="utf-8")
        on = re.findall(r'data-val="(\w+)"[^>]*class="is-on"', src)
        assert on == [Config.DEFAULT_SCENARIO_MODE], \
            f"the pre-selected button is {on}, not the default"

    def test_the_hint_text_describes_the_default_first(self):
        src = (_ROOT / "src/screens/input.js").read_text(encoding="utf-8")
        hint = re.search(r'sc-param__hint">([^<]+)</div>', src[src.index("seg-scenario-mode"):])
        assert hint and hint.group(1).strip().lower().startswith("triple")
