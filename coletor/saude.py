"""Dengue e chikungunya da cidade, semana a semana, pelo InfoDengue (Fiocruz e FGV).
Uso: CIDADE=<slug> python3 coletor/saude.py dados/<...>/saude.json"""
import datetime, json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cidades import C

API = "https://info.dengue.mat.br/api/alertcity"
UA = "Mozilla/5.0 (RadarMG; projeto civico)"

def busca(doenca, ano):
    url = (f"{API}?geocode={C['ibge']}&disease={doenca}&format=json"
           f"&ew_start=1&ew_end=53&ey_start={ano - 2}&ey_end={ano}")
    out = subprocess.run(["curl", "-sS", "-m", "120", "-A", UA, url], capture_output=True, text=True, check=True).stdout
    return sorted(json.loads(out), key=lambda r: r["SE"])

def main(saida):
    ano = datetime.date.today().year
    dados = {"fonte": "https://info.dengue.mat.br", "doencas": {}}
    for doenca in ("dengue", "chikungunya"):
        linhas = busca(doenca, ano)
        if not linhas:
            continue
        ult = linhas[-1]["SE"] // 100  # ano da semana mais recente
        este = [r for r in linhas if r["SE"] // 100 == ult]
        antes = [r for r in linhas if r["SE"] // 100 == ult - 1]
        dados["doencas"][doenca] = {
            "ano": ult, "semana": este[-1]["SE"] % 100, "nivel": este[-1]["nivel"],
            "casos_ano": sum(r["casos"] for r in este), "casos_ano_anterior": sum(r["casos"] for r in antes),
            "semanas": [r["casos"] for r in este],
        }
    assert "dengue" in dados["doencas"], "InfoDengue sem dados de dengue"
    json.dump(dados, open(saida, "w", encoding="utf-8"), ensure_ascii=False)
    d = dados["doencas"]["dengue"]
    print(f"ok: dengue {d['ano']} sem {d['semana']} nível {d['nivel']} casos {d['casos_ano']}")

if __name__ == "__main__":
    main(sys.argv[1])
