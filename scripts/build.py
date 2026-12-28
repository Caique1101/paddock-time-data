"""Monta o f1.json do app Paddock Time a partir dos dados da F1DB (CC BY 4.0).

Uso: python scripts/build.py <pasta da f1db> <arquivo de saida>
"""
import datetime as dt
import json
import os
import sys

import yaml

SHORT = {"united-kingdom": "UK", "united-states-of-america": "USA", "united-arab-emirates": "UAE"}
CITY = {"Miami Gardens": "Miami"}
# Cores proprias do app, so para diferenciar as equipes na tela.
COLOR = {"mercedes": 0x00D7B6, "red-bull": 0x4781D7, "ferrari": 0xED1131, "mclaren": 0xFF8000, "racing-bulls": 0x8FA8FF,
         "alpine": 0xFF87BC, "haas": 0xB6BABD, "audi": 0xE0533D, "williams": 0x64C4FF, "aston-martin": 0x2FA877,
         "cadillac": 0xD4B45A}
SESSIONS = [("FP1", "freePractice1"), ("FP2", "freePractice2"), ("FP3", "freePractice3"),
            ("SQ", "sprintQualifying"), ("SR", "sprintRace"), ("Q", "qualifying"), ("R", "")]


def load(*path):
    path = os.path.join(*path)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return yaml.load(f, Loader=yaml.BaseLoader)  # tudo como texto: 15:00 nao vira numero


def main(root, now):
    data = os.path.join(root, "src", "data")

    def place(race):
        circuit = load(data, "circuits", race["circuitId"] + ".yml")
        country = load(data, "countries", circuit["countryId"] + ".yml")
        return {"c": SHORT.get(country["id"], country["name"]), "p": CITY.get(circuit["placeName"], circuit["placeName"])}

    def races(year):
        base = os.path.join(data, "seasons", str(year), "races")
        names = sorted(os.listdir(base)) if os.path.isdir(base) else []
        return [(os.path.join(base, n), load(base, n, "race.yml")) for n in names]

    def team(cid):
        return load(data, "constructors", cid + ".yml")["name"]

    def code(did):
        d = load(data, "drivers", did + ".yml")
        return d.get("abbreviation") or d["lastName"][:3].upper()

    def last(did):
        return load(data, "drivers", did + ".yml")["lastName"]

    def color(cid):
        return COLOR.get(cid, 0x9AA3AD)

    # Linhas: [posicao, sigla ou equipe, texto, equipe, cor, sobrenome]. Campos novos entram sempre no fim.
    # Calendario: depois de 15 de dezembro ja vale o ano seguinte (mesma regra do app).
    year = now.year + 1 if (now.month == 12 and now.day > 15) else now.year
    cal = []
    for _, r in races(year):
        s = []
        for sid, key in SESSIONS:
            date = r.get(key + "Date") if key else r.get("date")
            time = r.get(key + "Time") if key else r.get("time")
            if date and time:
                t = dt.datetime.fromisoformat(f"{date}T{time}:00+00:00")
                s.append([sid, int(t.timestamp())])
        s.sort(key=lambda x: x[1])
        cal.append({**place(r), "d": r["date"], "x": 1 if r.get("sprintRaceDate") else 0, "s": s})

    # Ultima corrida com resultado, neste ano ou no anterior.
    res = None
    for y in (now.year, now.year - 1):
        for path, r in reversed(races(y)):
            rows = load(path, "race-results.yml")
            if rows:
                out = []
                for i, x in enumerate(rows):
                    text = x.get("time") if i == 0 else x.get("gap")
                    out.append([x["position"], code(x["driverId"]), text or x.get("reasonRetired") or x["position"],
                                team(x["constructorId"]), color(x["constructorId"]), last(x["driverId"])])
                res = {**place(r), "rows": out}
                break
        if res:
            break

    def standings(name):
        for y in (now.year, now.year - 1):
            rows = load(data, "seasons", str(y), name)
            if rows:
                return str(y), rows
        return None, []

    dy, drows = standings("driver-standings.yml")
    ty, trows = standings("constructor-standings.yml")
    teams = {}  # equipe mais recente de cada piloto
    for path, _ in races(int(dy)) if dy else []:
        for x in load(path, "race-results.yml") or []:
            teams[x["driverId"]] = x["constructorId"]

    if not cal or not res or not drows or not trows:
        raise SystemExit("Dados incompletos: mantendo o arquivo anterior.")

    return {
        "v": 1,
        "src": "F1DB (github.com/f1db/f1db), CC BY 4.0, resumido",
        "cal": {"year": year, "races": cal},
        "res": res,
        "drv": {"name": dy, "rows": [[x["position"], code(x["driverId"]), x["points"],
                                      team(teams[x["driverId"]]) if x["driverId"] in teams else "",
                                      color(teams.get(x["driverId"])), last(x["driverId"])] for x in drows]},
        "tms": {"name": ty, "rows": [[x["position"], team(x["constructorId"]), x["points"], "", color(x["constructorId"])] for x in trows]},
    }


if __name__ == "__main__":
    out = main(sys.argv[1], dt.datetime.now(dt.timezone.utc))
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print("ok", os.path.getsize(sys.argv[2]), "bytes")
