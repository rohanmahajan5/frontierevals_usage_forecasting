import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_synthetic_end_to_end(tmp_path):
    runs, out = tmp_path / "runs", tmp_path / "out"
    subprocess.run([sys.executable, ROOT / "analysis/make_synthetic.py", runs], check=True)
    subprocess.run([sys.executable, ROOT / "analysis/analyze.py", runs, "--out", out], check=True)
    for name in ("per_task", "per_model", "shape_twins", "shape_twins_summary"):
        assert (out / f"{name}.csv").stat().st_size > 0
    report = (out / "report.md").read_text()
    assert "## Shape twins" in report

    sys.path.insert(0, str(ROOT / "analysis"))
    import analyze

    rows = analyze.load(analyze.discover(runs))
    assert len(rows) == 16
    models = {m["model"]: m for m in analyze.per_model(rows)}
    assert models["reader"]["mean_tests_pass_fraction"] == 1.0
    assert models["broken"]["mean_tests_pass_fraction"] == 0.875
    assert models["summer"]["summed_parallel_units_share"] == 0.75
    assert abs(models["reader"]["minutes_miss_factor"] - 1.0) < 1e-9
    assert models["adder"]["minutes_median_log_err"] < 0
    assert abs(models["adder"]["input_tokens_miss_factor"] - 2.0) < 1e-9
    assert models["broken"]["minutes_n"] == 1
    cols = set(rows[0]) | set(models["reader"])
    assert not [c for c in cols if any(w in c for w in ("band", "delivered", "cost", "reward"))]
    assert models["adder"]["mean_missing_true_deps"] > 0
    summary = {s["model"]: s for s in analyze.shape_twins(rows)[1]}
    assert abs(summary["reader"]["structure_tracking"] - 1.0) < 1e-9
    assert abs(summary["adder"]["structure_tracking"]) < 1e-9
    assert {r["shape"] for r in rows} == {"wide", "chain", "diamond", "hollowed"}


def test_metric_mean_reward(tmp_path):
    for dataset in ("shape_twins", "hollowed"):
        inp, out = tmp_path / "in.jsonl", tmp_path / "out.json"
        inp.write_text('{"reward": 1}\n{"reward": 0.5}\nnull\n')
        subprocess.run([sys.executable, ROOT / f"datasets/{dataset}/metric.py", "-i", inp, "-o", out], check=True)
        result = json.loads(out.read_text())
        assert result["reward"] == 0.5
        assert result["n_missing"] == 1.0


def test_task_without_scorecard_counts_as_zero(tmp_path):
    sys.path.insert(0, str(ROOT / "analysis"))
    import analyze

    model = tmp_path / "m"
    (model / "ok" / "verifier_output" / "verifier").mkdir(parents=True)
    (model / "ok" / "verifier_output" / "verifier" / "scorecard.json").write_text(
        json.dumps({"tests_pass_fraction": 1.0, "tests_pass": True}))
    (model / "errored" / "agent_output").mkdir(parents=True)
    rows = analyze.load([("m", model)])
    assert sorted(r["task_id"] for r in rows) == ["errored", "ok"]
    assert analyze.per_model(rows)[0]["mean_tests_pass_fraction"] == 0.5


def test_scorecardless_task_counted_per_run(tmp_path):
    sys.path.insert(0, str(ROOT / "analysis"))
    import analyze

    first, second = tmp_path / "r1", tmp_path / "r2"
    (first / "t" / "verifier_output").mkdir(parents=True)
    (first / "t" / "verifier_output" / "scorecard.json").write_text(json.dumps({"tests_pass_fraction": 1.0, "task_id": "t"}))
    (second / "t" / "agent_output").mkdir(parents=True)
    rows = analyze.load([("m", first), ("m", second)])
    assert [r["tests_pass_fraction"] for r in rows] == [1.0, 0.0]
