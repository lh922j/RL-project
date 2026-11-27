"""답변 라벨 골든셋 채점 — golden/protocol.yaml의 사전 규칙을 적용한다.

    uv run python -m welfare_rl.eval.golden

입력: golden/filled/blind_sheet_{A,B[,C]}.csv (판정자가 채운 시트), golden/answer_key_DO_NOT_SHARE.csv
출력: runs/eval/golden.json, 콘솔 요약
규칙: 사람 판정자 2명 이상이고 '값이 정해지는가'의 Cohen κ ≥ min_kappa일 때만 usable=true.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

GOLDEN = Path("golden")
FILLED = GOLDEN / "filled"
OUT = Path("runs/eval/golden.json")
DET_COL, VAL_COL = "값이 정해지는가(예/아니오)", "값"


def cohen_kappa(a: np.ndarray, b: np.ndarray) -> float:
    a, b = np.asarray(a, bool), np.asarray(b, bool)
    po = (a == b).mean()
    pe = a.mean() * b.mean() + (1 - a.mean()) * (1 - b.mean())
    return float((po - pe) / (1 - pe)) if pe < 1 else 1.0


def norm_value(v) -> str:
    s = str(v).strip().replace(",", "")
    try:
        f = float(s)
        return str(int(f)) if f.is_integer() else str(f)
    except ValueError:
        return {"true": "True", "false": "False", "예": "True", "아니오": "False"}.get(s.lower(), s)


def load_sheet(name: str) -> pd.DataFrame:
    df = pd.read_csv(FILLED / f"blind_sheet_{name}.csv", dtype=str).fillna("")
    det = df[DET_COL].str.strip()
    bad = ~det.isin(["예", "아니오"])
    if bad.any():
        raise SystemExit(f"{name}: '{DET_COL}'가 비었거나 예/아니오가 아닌 문항 {int(bad.sum())}개")
    return pd.DataFrame({"item_id": df["item_id"], f"det_{name}": det == "예",
                         f"val_{name}": [norm_value(v) if d == "예" else "" for v, d in zip(df[VAL_COL], det)]})


def adjudicate(m: pd.DataFrame, has_c: bool) -> pd.DataFrame:
    agree = (m["det_A"] == m["det_B"]) & (~m["det_A"] | (m["val_A"] == m["val_B"]))
    m["golden_det"] = np.where(agree, m["det_A"], m["det_C"] if has_c else np.nan)
    m["golden_val"] = np.where(agree, m["val_A"], m["val_C"] if has_c else np.nan)
    m["resolved"] = agree | has_c
    return m


def main() -> None:
    proto = yaml.safe_load((GOLDEN / "protocol.yaml").read_text())
    names = sorted(p.stem.split("_")[-1] for p in FILLED.glob("blind_sheet_*.csv")) if FILLED.exists() else []
    humans = [n for n in names if n in ("A", "B")]
    if len(humans) < proto["annotators"]["min_humans"]:
        msg = (f"사람 판정 시트가 {len(humans)}개 — 프로토콜상 {proto['annotators']['min_humans']}개 이상 필요. "
               f"golden/blind_sheet_A.csv·B.csv를 채워 {FILLED}/에 넣으세요.")
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps({"usable": False, "reason": msg}, ensure_ascii=False, indent=2))
        print(msg)
        return

    m = load_sheet("A").merge(load_sheet("B"), on="item_id")
    has_c = "C" in names
    if has_c:
        m = m.merge(load_sheet("C"), on="item_id")
    kappa = cohen_kappa(m["det_A"], m["det_B"])
    both = m["det_A"] & m["det_B"]
    value_agree = float((m.loc[both, "val_A"] == m.loc[both, "val_B"]).mean()) if both.any() else float("nan")
    m = adjudicate(m, has_c)
    usable = kappa >= proto["agreement"]["min_kappa"]

    key = pd.read_csv(GOLDEN / "answer_key_DO_NOT_SHARE.csv", dtype=str)
    g = m[m["resolved"]].merge(key, on="item_id")
    determinate_label = g["type"].isin(["clean", "hard"])
    g["label_valid"] = np.where(determinate_label,
                                g["golden_det"].astype(bool) & (g["golden_val"] == g["true_value"].map(norm_value)),
                                ~g["golden_det"].astype(bool))
    validity = g.groupby("type")["label_valid"].mean().round(3).to_dict()

    with Path("data/parses/parses.jsonl").open() as f:
        parses = pd.DataFrame(map(json.loads, f))
    pg = g.merge(parses, on=["answer_id", "attr"])
    pg["ok"] = [bool(r.unknown) if not r.golden_det else (not r.unknown and norm_value(r.value) == r.golden_val)
                for r in pg.itertuples()]
    acc = pg.groupby(["parser", pg["golden_det"].map({True: "정해짐", False: "정할 수 없음"})])["ok"].mean()

    result = {"usable": bool(usable), "annotators": names, "n_items": len(m), "kappa": round(kappa, 3),
              "min_kappa": proto["agreement"]["min_kappa"], "value_agreement": round(value_agree, 3),
              "resolved": int(m["resolved"].sum()), "label_validity_by_type": validity,
              "parser_accuracy": {f"{p}|{d}": round(v, 3) for (p, d), v in acc.items()}}
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not usable:
        print(f"κ={kappa:.3f} < {proto['agreement']['min_kappa']} → 프로토콜상 결론에 사용하지 않는다")


if __name__ == "__main__":
    main()
