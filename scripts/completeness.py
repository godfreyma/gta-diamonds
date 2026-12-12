"""Compare my diamond counts with published benchmarks, by municipality.

Reads docs/data/diamonds.geojson and data/benchmarks.csv, writes notes/completeness.md.
"""
import json

import pandas as pd

from common import DOCS_DATA, ROOT

feats = json.loads((DOCS_DATA / "diamonds.geojson").read_text())["features"]
df = pd.DataFrame([f["properties"] for f in feats])
t = df.pivot_table(index="muni", columns="source", values="id", aggfunc="count", fill_value=0)
for c in ("osm", "city", "model"):
    if c not in t:
        t[c] = 0
t["total"] = t[["osm", "city", "model"]].sum(axis=1)

bench = pd.read_csv(ROOT / "data" / "benchmarks.csv")
t = t.join(bench.set_index("muni")[["benchmark"]], how="outer").fillna({"osm": 0, "city": 0,
                                                                         "model": 0, "total": 0})
t["osm_share_of_benchmark"] = (t["osm"] / t["benchmark"] * 100).round(0)
t = t[["osm", "city", "model", "total", "benchmark", "osm_share_of_benchmark"]]
t = t.sort_values("total", ascending=False)
print(t.to_string())

notes = ROOT / "notes"
notes.mkdir(exist_ok=True)
(notes / "completeness.md").write_text(
    "# Completeness by municipality\n\n" + t.to_markdown() +
    "\n\nBenchmark sources are in data/benchmarks.csv.\n")
print("\nWrote notes/completeness.md")