"""Índices de desenvolvimento das cidades da região da represa (roda à mão, uma vez por ano).
- IFDM (Firjan): planilha de ranking da edição mais recente.
- IDHM (PNUD, Ipea e FJP): Censos de 1991, 2000 e 2010, pela API do Ipeadata.
Uso: python3 coletor/indices.py <url da planilha de ranking do IFDM> dados/indices_regiao.json
Grava as 10 cidades com valores, posição em Minas e as três áreas de cada índice."""
import json, subprocess, sys, tempfile

REGIAO = {  # código IBGE: nome
    "3143500": "Morada Nova de Minas", "3169356": "Três Marias", "3100203": "Abaeté", "3125705": "Felixlândia",
    "3107000": "Biquinhas", "3146404": "Paineiras", "3161700": "São Gonçalo do Abaeté", "3152006": "Pompéu",
    "3115607": "Cedro do Abaeté", "3153707": "Quartel Geral",
}
UA = "Mozilla/5.0 (RadarMG; projeto civico)"

def baixar(url, destino):
    subprocess.run(["curl", "-sSL", "-m", "300", "-A", UA, "-o", destino, url], check=True)

def ipea(serie):
    with tempfile.NamedTemporaryFile(suffix=".json") as t:
        baixar(f"https://www.ipeadata.gov.br/api/odata4/ValoresSerie(SERCODIGO='{serie}')", t.name)
        return json.load(open(t.name))["value"]

def main(url_ifdm, saida):
    import openpyxl
    out = {c: {"nome": n, "ibge": c} for c, n in REGIAO.items()}
    # IDHM
    for serie, campo in [("ADH_IDHM", "idhm"), ("ADH_IDHM_R", "idhm_renda"), ("ADH_IDHM_E", "idhm_educacao"), ("ADH_IDHM_L", "idhm_longevidade")]:
        vals = ipea(serie)
        mg2010 = sorted((v["VALVALOR"] for v in vals if v["TERCODIGO"].startswith("31") and len(v["TERCODIGO"]) == 7 and v["VALDATA"][:4] == "2010"), reverse=True)
        for v in vals:
            if v["TERCODIGO"] in out:
                ano = v["VALDATA"][:4]
                if campo == "idhm":
                    out[v["TERCODIGO"]].setdefault("idhm_serie", {})[ano] = v["VALVALOR"]
                if ano == "2010":
                    out[v["TERCODIGO"]][campo] = v["VALVALOR"]
                    if campo == "idhm":
                        out[v["TERCODIGO"]]["idhm_pos_mg"] = mg2010.index(v["VALVALOR"]) + 1
                        out[v["TERCODIGO"]]["idhm_total_mg"] = len(mg2010)
    # IFDM
    with tempfile.NamedTemporaryFile(suffix=".xlsx") as t:
        baixar(url_ifdm, t.name)
        wb = openpyxl.load_workbook(t.name, read_only=True)
        ws = wb.worksheets[0]
        titulo = str(next(ws.iter_rows(values_only=True))[0])  # "IFDM 2025 | Ano-base 2023 | ..."
        ano_base = next((p.split()[-1] for p in titulo.split("|") if "Ano-base" in p), "")
        nomes = {n: c for c, n in REGIAO.items()}
        total_mg = 0
        for row in ws.iter_rows(values_only=True):
            if len(row) > 8 and row[3] == "MG":
                total_mg += 1
                if row[4] in nomes:
                    o = out[nomes[row[4]]]
                    o.update({"ifdm": row[5], "ifdm_educacao": row[6], "ifdm_saude": row[7], "ifdm_renda": row[8], "ifdm_pos_mg": row[1]})
        for o in out.values():
            o["ifdm_total_mg"] = total_mg
    faltando = [o["nome"] for o in out.values() if "ifdm" not in o or "idhm" not in o]
    assert not faltando, f"sem dados para {faltando}"
    json.dump({"ifdm_edicao": titulo.split("|")[0].strip(), "ifdm_ano_base": ano_base, "fonte_ifdm": url_ifdm,
               "fonte_idhm": "https://www.ipeadata.gov.br (Atlas do Desenvolvimento Humano)",
               "cidades": sorted(out.values(), key=lambda o: o["nome"])},
              open(saida, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"ok: {len(out)} cidades, {titulo.split('|')[0].strip()} (ano-base {ano_base})")

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
