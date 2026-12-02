"""Write the case blueprint: one row per case with the intended answer and the settings the writer
must follow. Deterministic for a given seed, so the set can be regenerated or extended.

    python study/casegen/blueprint.py --out OUT/blueprint.csv            # 300 cases
    python study/casegen/blueprint.py --out OUT/blueprint.csv --n 400

300 (default, the $40 plan): 13 listed conditions x 21 (10 yes, 11 no) = 273 + 27 non-listed.
400: 13 x 28 (13 yes, 15 no) = 364 + 36 non-listed.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import random
from pathlib import Path

from conditions import DIFFICULTY, LISTED, MIXES, NONLISTED, SCENARIOS

FIRST_F = ("Maria Aisha Brenda Carmen Danielle Elena Fatima Gloria Hannah Imani Jasmine Keiko Latoya Linh Monique "
           "Nadia Olivia Priya Rosa Shanice Tamara Ursula Valeria Wanda Yesenia Zoe Beth Christine Deborah Erin "
           "Francesca Grace Ines Joanne Kateri Lorraine Mei Noor Patricia Renee Sofia Teresa").split()
FIRST_M = ("Aaron Bashir Carlos Darnell Eduardo Farid Gregory Hector Isaac Jamal Kenji Luis Marcus Nathan Omar Pedro "
           "Quentin Rashad Samuel Tyrone Uriel Victor Wesley Xavier Yusuf Zachary Anthony Brian Curtis Dmitri Ernesto "
           "Frank Gary Hoang Ivan Joseph Kevin Leon Malik Neil Raymond Steven").split()
LAST = ("Abernathy Acosta Adeyemi Alvarez Banks Becker Bennett Bui Castillo Chavez Chen Coleman Cruz Dawson Delgado "
        "Diaz Dubois Ellis Esposito Fischer Flores Foster Garcia Gomez Grant Hall Harrington Hernandez Hoang Holt "
        "Ibrahim Jackson Jensen Kaur Kelly Khan Kim Kowalski Lambert Le Lopez Lucero Mahmoud Martin Mendoza Morales "
        "Murphy Nakamura Nguyen Novak Okafor Olsen Ortega Owens Park Patel Perez Petrov Quinn Ramirez Reyes Rivera "
        "Robinson Romero Ruiz Sanchez Santos Schmidt Shah Silva Singh Soto Sullivan Tanaka Thompson Torres Tran "
        "Turner Vargas Vasquez Walker Washington Watts Whitaker Williams Wong Yamamoto Young Zamora Zielinski").split()
STATES = ["Illinois", "Ohio", "Texas", "California", "Georgia", "Pennsylvania", "Michigan", "Arizona", "North Carolina",
          "Washington", "New York", "Florida", "Minnesota", "Missouri", "Colorado", "Tennessee", "Oregon", "Kentucky"]
JOBS = ["warehouse associate", "registered nurse", "truck driver", "line cook", "elementary school teacher",
        "electrician", "home health aide", "bank teller", "construction laborer", "retail store manager",
        "machinist", "accountant", "hair stylist", "bus driver", "dental assistant", "software tester",
        "custodian", "auto mechanic", "call center representative", "farmworker", "insurance claims adjuster",
        "roofer", "pharmacy technician", "security guard", "landscaper", "paralegal", "forklift operator",
        "cashier", "welder", "office manager", "plumber", "certified nursing assistant", "delivery driver",
        "real estate agent", "factory assembler", "chef", "postal carrier", "graphic designer", "barber",
        "hotel housekeeper"]
EDU = ["10", "11", "12", "12", "12", "GED", "college1", "college2", "college2", "college4"]
COMPLETED = ["self"] * 7 + ["spouse", "adult child", "sibling", "parent"]


def rows(n: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    plan: list[tuple[str, str]] = []
    m = MIXES[300 if n < 400 else 400]
    for key in LISTED:
        mix = {**m["yes"], **(m["no_sci"] if key == "sci" else m["no"])}
        plan += [(key, sc) for sc, k in mix.items() for _ in range(k)]
    plan += [("nonlisted", "N_nonlisted")] * max(0, n - len(plan))
    rng.shuffle(plan)

    used_names, used_ssn, out = set(), set(), []
    nl_cycle = list(range(len(NONLISTED)))
    rng.shuffle(nl_cycle)
    look_i: dict[str, int] = {}
    nl_count = 0
    for i, (key, sc) in enumerate(plan[:n], 1):
        cond = LISTED.get(key)
        sex = "F" if key == "breast" else rng.choice("FM")
        while True:
            name = f"{rng.choice(FIRST_F if sex == 'F' else FIRST_M)} {chr(65 + rng.randrange(26))}. {rng.choice(LAST)}"
            if name not in used_names:
                used_names.add(name)
                break
        while True:
            ssn = f"000-{rng.randrange(10, 99)}-{rng.randrange(1000, 9999)}"
            if ssn not in used_ssn:
                used_ssn.add(ssn)
                break
        lo, hi = cond["ages"] if cond else (25, 64)
        age = rng.randint(lo, hi)
        filed = dt.date(2026, 1, 15) + dt.timedelta(days=rng.randrange(0, 290))
        dob = filed - dt.timedelta(days=int(age * 365.25) + rng.randrange(0, 360))
        printed = min(filed + dt.timedelta(days=rng.randint(35, 120)), dt.date(2026, 11, 30))
        extra = ""
        if sc == "N_lookalike":
            j = look_i.get(key, 0)
            look_i[key] = j + 1
            extra = cond["lookalikes"][j % len(cond["lookalikes"])]
        elif sc == "Y_screen_missed":
            extra = rng.choice(cond["lay"])
        elif sc == "N_nonlisted":
            nl = NONLISTED[nl_cycle[nl_count % len(NONLISTED)]]
            nl_count += 1
            extra = f"{nl[0]} | claimant wording: {rng.choice(nl[1])}"
        n_rec = {"easy": rng.randint(2, 3), "medium": rng.randint(3, 4), "hard": rng.randint(4, 6)}[DIFFICULTY[sc]]
        out.append({
            "case_id": f"X{i:03d}", "condition_key": key,
            "condition": cond["name"] if cond else "Not on the fast-track list",
            "scenario": sc, "fast_track": SCENARIOS[sc]["fast_track"], "failed_check": SCENARIOS[sc]["failed"] or "",
            "difficulty": DIFFICULTY[sc], "scenario_detail": extra, "n_records": n_rec,
            "claimant": name, "sex": sex, "dob": dob.strftime("%m/%d/%Y"), "age_at_filing": age, "ssn": ssn,
            "state": rng.choice(STATES), "claim_type": rng.choice(["SSDI (Title II)"] * 7 + ["Concurrent (Title II and XVI)"] * 3),
            "filed": filed.strftime("%m/%d/%Y"), "screen_printed": printed.strftime("%m/%d/%Y"),
            "occupation": rng.choice(JOBS), "education": rng.choice(EDU), "forms_completed_by": rng.choice(COMPLETED),
        })
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--seed", type=int, default=20261202)
    a = ap.parse_args()
    r = rows(a.n, a.seed)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(r[0]))
        w.writeheader()
        w.writerows(r)
    yes = sum(x["fast_track"] for x in r)
    print(f"{len(r)} cases ({yes} fast track, {len(r) - yes} regular review) -> {a.out}")


if __name__ == "__main__":
    main()
