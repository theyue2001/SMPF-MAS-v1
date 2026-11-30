"""Shared helpers for the R3 tests: drive a run through its user-consensus pauses with the registered DEVELOPMENT
generator (A7), through exactly the import path a person uses (consensus.import_file)."""
from smpf_mas import consensus
from smpf_mas.util import now_iso


def waiting(run) -> dict | None:
    st = run.state() if hasattr(run, "state") and not hasattr(run, "steps") else run.result()
    return st.get("waiting_user_rating") if st.get("status") == "waiting_user_rating" else None


def fill_consensus(run, seed: int = 808) -> dict:
    """Answer the run's open pending list with SIMULATED_USER_CONSENSUS and import it as the person would."""
    w = waiting(run)
    assert w, "the run is not waiting for user ratings"
    sim = consensus.simulate_file(run.ctx, run.run_dir, w["step"], seed, now_iso())
    return consensus.import_file(run.ctx, run.run_dir, sim["file"], "test-researcher", now_iso())
