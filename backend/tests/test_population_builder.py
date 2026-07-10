"""Unit tests for population_builder (Phase 1 IPF + sampling + calibration)."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app", "services"))
import population_builder as pb  # noqa: E402


MARGINALS = {
    "age":    {"18-24": 0.13, "25-34": 0.21, "35-49": 0.28, "50-64": 0.24, "65+": 0.14},
    "gender": {"male": 0.49, "female": 0.51},
    "income": {"low": 0.30, "mid": 0.50, "high": 0.20},
}


# ── IPF ───────────────────────────────────────────────────────

def test_ipf_matches_marginals_independent_seed():
    joint, dims = pb.fit_ipf(MARGINALS)
    assert abs(sum(joint.values()) - 1.0) < 1e-9
    # achieved marginal per dim ≈ target
    for i, d in enumerate(dims):
        cur = {}
        for cell, w in joint.items():
            cur[cell[i]] = cur.get(cell[i], 0.0) + w
        for cat, target in MARGINALS[d].items():
            assert abs(cur[cat] - target) < 1e-3


def test_ipf_rakes_skewed_seed_back_to_marginals():
    # deliberately skewed seed joint (correlates old age with high income)
    joint0, dims = pb.fit_ipf(MARGINALS)
    skewed = {c: (5.0 if (c[0] == "65+" and c[2] == "high") else 1.0) * joint0[c]
              for c in joint0}
    raked, dims = pb.fit_ipf(MARGINALS, seed_joint=skewed)
    # even from a skewed seed, marginals are restored
    for i, d in enumerate(dims):
        cur = {}
        for cell, w in raked.items():
            cur[cell[i]] = cur.get(cell[i], 0.0) + w
        for cat, target in MARGINALS[d].items():
            assert abs(cur[cat] - target) < 1e-3


# ── build_population ──────────────────────────────────────────

def test_build_population_size_geo_and_calibration():
    personas, report = pb.build_population(
        MARGINALS, size=3000, geo_id="US-CA", population_id="ca", rng_seed=42
    )
    assert len(personas) == 3000
    assert all(p.geo_id == "US-CA" for p in personas)
    assert personas[0].persona_id == "ca-000000"
    assert personas[0].demographics.age_band in MARGINALS["age"]
    # sampled marginals within 3% of target at n=3000
    for d in MARGINALS:
        assert report[d]["max_abs_error"] < 0.03


def test_build_population_reproducible_with_seed():
    a, _ = pb.build_population(MARGINALS, size=500, rng_seed=7)
    b, _ = pb.build_population(MARGINALS, size=500, rng_seed=7)
    assert [p.demographics.age_band for p in a] == [p.demographics.age_band for p in b]


def test_upper_layer_hook_fills_l2_l3():
    def fake_llm(demos):
        # pretend LLM returned a narrative per persona
        return [{"narrative": f"bio for {d.age_band} {d.gender}"} for d in demos]

    personas, _ = pb.build_population(
        MARGINALS, size=10, upper_layer_fn=fake_llm, gen_model="test-model"
    )
    assert all(p.narrative.startswith("bio for") for p in personas)
    assert personas[0].provenance.gen_model == "test-model"
