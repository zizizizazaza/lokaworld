"""Every locked number must tell the reader where it came from.

The fact sheet has tagged each metric WEB / MODELED / ASSUMED since it was
built, but that tag only ever reached the section PROMPT. Measured across 58
shipped sheets and 813 metrics: 79.5% MODELED, 15.4% WEB, 5.2% ASSUMED — and
the words "MODELED" and "ASSUMED" appear ZERO times in the reports a reader
sees. A forward-looking simulation is mostly estimates and that is fine;
presenting an estimate and an observation identically is not.

This summary is rendered outside the narrative, so it costs nothing from the
chapter word budget.
"""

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

from app.services.report_fact_sheet import provenance_summary  # noqa: E402


def _sheet(**over):
    fs = {
        "currency_unit": "AED",
        "metrics": [
            {"key": "a", "label": "DRG tariff rate", "value": 45000,
             "unit": "AED per case", "source": "WEB", "note": "DOH tariff list"},
            {"key": "b", "label": "Margin per case", "value": [1, 2],
             "unit": "AED", "source": "MODELED", "note": "simulated"},
            {"key": "c", "label": "Uptake", "value": 0.4, "unit": "share",
             "source": "ASSUMED", "note": "working assumption"},
        ],
        "baseline_facts": [
            {"key": "loc", "label": "UAE spend per capita", "value": 1200,
             "unit": "USD", "jurisdiction": "United Arab Emirates",
             "is_proxy": False, "note": "PMC article"},
            {"key": "px", "label": "Medicare IPPS base rate", "value": 10000,
             "unit": "USD", "jurisdiction": "United States",
             "is_proxy": True, "note": "used as a proxy"},
        ],
    }
    fs.update(over)
    return fs


class TestCounts:
    def test_counts_every_source_class(self):
        pv = provenance_summary(_sheet())
        assert pv["counts"] == {"WEB": 1, "MODELED": 1, "ASSUMED": 1, "UNSTATED": 0}
        assert pv["metrics_total"] == 3

    def test_external_share_is_the_headline(self):
        assert provenance_summary(_sheet())["external_share"] == round(1 / 3, 3)

    def test_an_untagged_metric_is_not_silently_counted_as_sourced(self):
        fs = _sheet()
        fs["metrics"].append({"key": "d", "label": "X", "value": 1, "unit": "u"})
        pv = provenance_summary(fs)
        assert pv["counts"]["UNSTATED"] == 1
        assert pv["counts"]["WEB"] == 1

    def test_lowercase_source_tags_still_count(self):
        fs = _sheet()
        fs["metrics"][0]["source"] = "web"
        assert provenance_summary(fs)["counts"]["WEB"] == 1


class TestItems:
    def test_每_metric_一行_with_its_basis(self):
        pv = provenance_summary(_sheet())
        first = pv["items"][0]
        assert first["label"] == "DRG tariff rate"
        assert first["source"] == "WEB"
        assert "DOH" in first["note"]
        assert first["unit"] == "AED per case"

    def test_ranges_render_readably(self):
        pv = provenance_summary(_sheet())
        assert "1" in pv["items"][1]["value"] and "2" in pv["items"][1]["value"]

    def test_proxies_are_flagged_for_the_reader(self):
        pv = provenance_summary(_sheet())
        proxies = [b for b in pv["baseline_facts"] if b["is_proxy"]]
        assert len(proxies) == 1
        assert proxies[0]["jurisdiction"] == "United States"

    def test_notes_are_truncated_not_dropped(self):
        fs = _sheet()
        fs["metrics"][0]["note"] = "x" * 500
        assert len(provenance_summary(fs)["items"][0]["note"]) == 220


class TestDegenerate:
    def test_no_sheet_means_no_section(self):
        assert provenance_summary(None) is None
        assert provenance_summary({}) is None
        assert provenance_summary({"metrics": []}) is None
        assert provenance_summary("not a dict") is None

    def test_non_dict_metrics_are_skipped(self):
        fs = _sheet()
        fs["metrics"].append("garbage")
        assert provenance_summary(fs)["metrics_total"] == 3
