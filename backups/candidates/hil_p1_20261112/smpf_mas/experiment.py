"""A/B and memory-ablation runner (08/04): A vs B1 (MAS value), B1 vs B2
(supplementary cross-stage retrieval). Every condition gets the same case input
(same hash), the same frozen config and a fresh backend from the same spec;
runs, memory and logs are isolated per condition."""
from __future__ import annotations

from . import ENGINE_VERSION
from .baseline import run_single_llm
from .util import sha256_obj
from .workflow import MASRun, validate_config


def run_experiment(case, backend_factory, config: dict, runs_dir="runs", conditions=("A", "B1", "B2"),
                   reviewer=None) -> dict:
    cfg = validate_config(config)
    results = {}
    for cond in conditions:
        backend = backend_factory()
        if cond == "A":
            res = run_single_llm(case, backend, cfg, runs_dir)
        else:
            run = MASRun.create(case, cond, backend, cfg, runs_dir)
            if reviewer is not None:
                reviewer(run)
            else:
                run.advance()
            res = run.summary()
        res["input_hash"] = case.input_hash
        res["config_hash"] = sha256_obj(cfg)
        results[cond] = res
    hashes = {c: (r["input_hash"], r["config_hash"]) for c, r in results.items()}
    same_inputs = len(set(hashes.values())) == 1
    done = {c: r for c, r in results.items() if r.get("rankings")}
    rank_vectors = {c: {row["requirement_id"]: (row["qfd_only_rank"], row["multiplicative_rank"],
                                                row["weighted_additive_rank"]) for row in r["rankings"]}
                    for c, r in done.items()}
    return {"engine_version": ENGINE_VERSION, "case_id": case.case_id, "config_id": cfg["config_id"],
            "frozen": cfg["frozen"], "same_inputs_and_config": same_inputs,
            "results": {c: {k: r.get(k) for k in ("run_dir", "status", "phase", "final_method", "final_order")}
                        for c, r in results.items()},
            "rank_vectors": rank_vectors,
            "note": "Descriptive engineering comparison only; formal metrics follow 08/03 pre-registration."}
