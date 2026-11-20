"""Phase 4 evaluation infrastructure (08_Evaluation_Protocol): measurement and
packaging only.

* fairness  - fair-comparison check of A / B1 / B2 runs of one case (08/04)
* ablation  - B1 vs B2 mechanism-ablation integrity (only supplementary retrieval differs)
* metrics   - objective metrics with operational definitions (08/03)
* report    - descriptive A vs B1 and B1 vs B2 report (JSON + Markdown)
* blind     - expert blind-review packages, blinding key, leak scanner (08/02)
* ratings   - import, validation and descriptive summary of returned ratings

It never declares a winner, never chooses primary outcomes, k, metric variants
or randomisation schemes (pre-registration, 08/03), never aligns items of
different runs automatically, and never writes into a run directory.
"""

EVALUATION_VERSION = "0.1.0"

__all__ = ["EVALUATION_VERSION"]
