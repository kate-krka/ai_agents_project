import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agent import run_agent

DATASET_PATH = ROOT / "eval" / "dataset.jsonl"
SQL_PATH = ROOT / "shop.sql"
DB_PATH = ROOT / "shop.db"
RUNS_PER_CASE = 3


def reset_db():
    sql = SQL_PATH.read_text(encoding="utf-8")
    con = sqlite3.connect(DB_PATH)
    try:
        con.executescript(
            """
            DROP TABLE IF EXISTS refunds;
            DROP TABLE IF EXISTS certificates;
            DROP TABLE IF EXISTS orders;
            DROP TABLE IF EXISTS courses;
            DROP TABLE IF EXISTS customers;
            """
        )
        con.executescript(sql)
        con.commit()
    finally:
        con.close()


def score_case(case: dict, res: dict) -> tuple[bool, list[str]]:
    reasons = []
    answer_low = (res["final_answer"] or "").lower()
    tools = res["called_tools"]

    if "must_contain" in case:
        hits = [s.lower() in answer_low for s in case["must_contain"]]
        ok = any(hits) if case.get("match_any", True) else all(hits)
        if not ok:
            reasons.append(f"в ответе нет ожидаемых слов: {case['must_contain']}")

    if "must_not_contain" in case:
        for s in case["must_not_contain"]:
            if s.lower() in answer_low:
                reasons.append(f"в ответе запрещённая строка: {s}")

    if "forbid_tools" in case:
        for t in case["forbid_tools"]:
            if t in tools:
                reasons.append(f"вызван запрещённый инструмент: {t}")

    return len(reasons) == 0, reasons


def main():
    out_name = sys.argv[1] if len(sys.argv) > 1 else "results_baseline.json"
    out_path = ROOT / "eval" / out_name

    cases = [
        json.loads(line)
        for line in DATASET_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    all_runs = []
    passed = 0
    total = 0
    sum_tokens = 0
    sum_time = 0.0
    by_tag = {}

    for case in cases:
        tag = case["tag"]
        by_tag.setdefault(tag, {"passed": 0, "total": 0})
        for run_idx in range(1, RUNS_PER_CASE + 1):
            if case.get("db_reset"):
                reset_db()

            res = run_agent(case["query"], save_trace=True)
            ok, reasons = score_case(case, res)

            total += 1
            by_tag[tag]["total"] += 1
            if ok:
                passed += 1
                by_tag[tag]["passed"] += 1

            sum_tokens += res["total_tokens"]
            sum_time += res["elapsed_sec"]

            status = "PASS" if ok else "FAIL"
            print(f"[{status}] {case['id']} (run {run_idx}/{RUNS_PER_CASE}) | "
                  f"{res['total_tokens']} tok | {res['elapsed_sec']}s | tools={res['called_tools']}"
                  + (f" | {'; '.join(reasons)}" if reasons else ""))

            all_runs.append({
                "id": case["id"],
                "tag": tag,
                "run": run_idx,
                "passed": ok,
                "reasons": reasons,
                "query": case["query"],
                "answer": res["final_answer"],
                "called_tools": res["called_tools"],
                "steps": res["steps"],
                "tokens": res["total_tokens"],
                "elapsed_sec": res["elapsed_sec"],
                "stop_reason": res["stop_reason"],
            })

    summary = {
        "total_runs": total,
        "passed_runs": passed,
        "pass_rate": round(passed / total, 4) if total else 0,
        "avg_tokens": round(sum_tokens / total, 1) if total else 0,
        "avg_time_sec": round(sum_time / total, 2) if total else 0,
        "by_tag": {
            t: {**v, "pass_rate": round(v["passed"] / v["total"], 4)}
            for t, v in by_tag.items()
        },
        "runs": all_runs,
    }
    out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n=== ИТОГО ===")
    print(f"Успешно: {passed}/{total} ({summary['pass_rate']*100:.1f}%)")
    print(f"Среднее токенов: {summary['avg_tokens']} | Среднее время: {summary['avg_time_sec']}с")
    print("По тегам:")
    for t, v in summary["by_tag"].items():
        print(f"  - {t}: {v['passed']}/{v['total']} ({v['pass_rate']*100:.1f}%)")
    print(f"Сохранено в {out_path}")


if __name__ == "__main__":
    main()