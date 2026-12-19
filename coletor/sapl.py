"""Coletor para Câmaras que usam o SAPL (sistema público do Interlegis/Senado), como Luz.
Lê pela API aberta do SAPL: vereadores, matérias, votações com o voto de cada um e a lista de
presença de cada sessão. Grava data.json (mesmo formato do coletor da Syssolution) e
ausencias.json (ausências tiradas da lista de presença oficial, não das atas).
Uso: CIDADE=luz python3 coletor/sapl.py dados/luz/data.json [dados/luz/ausencias.json]"""
import datetime, json, os, re, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cidades import C

SITE = C["camara"].rstrip("/")
API = SITE + "/api"
DESDE = C.get("desde") or 2025
UA = "Mozilla/5.0 (RadarMG; projeto civico, coleta lenta)"
PAUSA = 0.4

def get(caminho):
    url = caminho if caminho.startswith("http") else API + caminho
    for i in range(5):
        try:
            time.sleep(PAUSA)
            out = subprocess.run(["curl", "-sS", "-f", "-m", "120", "-A", UA, url], capture_output=True, text=True, check=True).stdout
            return json.loads(out)
        except Exception:
            if i == 4:
                raise
            time.sleep(5 * (i + 1))

def todos(caminho):
    sep = "&" if "?" in caminho else "?"
    itens, pg = [], 1
    while True:
        d = get(f"{caminho}{sep}page_size=100&page={pg}")
        itens += d.get("results", [])
        if not (d.get("pagination") or {}).get("next_page"):
            return itens
        pg += 1

def br(data_iso):
    return f"{data_iso[8:10]}/{data_iso[5:7]}/{data_iso[:4]}"

def limpa(t):
    t = re.sub(r"<[^>]+>", " ", t or "")
    return re.sub(r"\s+", " ", t).strip()

def titulo_cap(nome):
    pequenas = {"de", "da", "do", "dos", "das", "e"}
    return " ".join(p.lower() if p.lower() in pequenas else p.capitalize() for p in nome.split())

PROPOSICOES = {"IND": "INDICAÇÃO", "MOC": "MOÇÃO", "REQ": "REQUERIMENTO"}
PROJETOS = {"PLC": "Projeto de Lei Complementar", "PR": "Projeto de Resolução", "PLO": "Projeto de Lei",
            "PDL": "Projeto de Decreto Legislativo", "PELOM": "Proposta de Emenda à Lei Orgânica",
            "PLLM": "Projeto de Lei", "PLCLM": "Projeto de Lei Complementar"}
VOTO = {"Sim": "favor", "Não": "contra", "Abstenção": "abstencao", "Não Votou": "naoVotou"}

def main(saida, saida_aus=None):
    saida_aus = saida_aus or os.path.join(os.path.dirname(os.path.abspath(saida)), "ausencias.json")
    # ---------- legislatura atual e vereadores ----------
    leg = next(l for l in todos("/parlamentares/legislatura/") if "Atual" in l["__str__"])
    mandatos = todos(f"/parlamentares/mandato/?legislatura={leg['id']}")
    partidos = {p["id"]: p for p in todos("/parlamentares/partido/")}
    filiacoes = todos("/parlamentares/filiacao/")
    autores = {a["id"]: a for a in todos("/base/autor/")}
    nome_oficial = {a["object_id"]: a["nome"] for a in autores.values() if a.get("tipo") == 2}
    vereadores, por_id = [], {}
    for m in mandatos:
        p = get(f"/parlamentares/parlamentar/{m['parlamentar']}/")
        fil = sorted((f for f in filiacoes if f["parlamentar"] == p["id"] and not f["data_desfiliacao"]), key=lambda f: f["data"])
        part = partidos.get(fil[-1]["partido"]) if fil else None
        # algumas fichas trazem nome civil e nome parlamentar trocados: o cadastro de autores tem o nome civil
        cands = [n for n in (nome_oficial.get(p["id"]), p["nome_completo"], p["nome_parlamentar"]) if n]
        civil = max(cands, key=lambda n: len(n.split()))  # o mais longo; empate fica com o do cadastro de autores
        outros = [n for n in (p["nome_parlamentar"], p["nome_completo"]) if n.strip().upper() != civil.strip().upper()]
        v = {"id": str(p["id"]), "nome": titulo_cap(civil), "apelido": titulo_cap(outros[0]) if outros else "",
             "cargo": "Vereador(a)", "partido": f"{part['nome']} - {part['sigla']}" if part else "",
             "email": p.get("email") or "", "estatisticas": {}, "url": f"{SITE}/parlamentar/{p['id']}",
             "_inicio": m["data_inicio_mandato"], "_fim": m["data_fim_mandato"] or "9999-12-31", "_ativo": p["ativo"]}
        vereadores.append(v)
        por_id[p["id"]] = v
    def nome_autor(aid):
        a = autores.get(aid) or {}
        v = por_id.get(a.get("object_id")) if a.get("content_type") == 2 or a.get("tipo") == 2 else None
        if v:
            return v["nome"]
        if a.get("tipo") == 7:
            return f"Prefeito {titulo_cap(a.get('nome') or '')}".strip()
        return re.sub(r"\s+-\s+[A-Z]+$", "", titulo_cap(a.get("nome") or ""))

    # ---------- matérias ----------
    tipos = {t["id"]: t for t in todos("/materia/tipomaterialegislativa/")}
    resultados = {t["id"]: t for t in todos("/sessao/tiporesultadovotacao/")}
    registros = todos("/sessao/registrovotacao/")
    resultado_materia = {}
    for r in sorted(registros, key=lambda r: r["data_hora"]):
        resultado_materia[r["materia"]] = resultados.get(r["tipo_resultado_votacao"], {}).get("nome", "")
    props, projs, materias = [], [], {}
    for ano in range(DESDE, datetime.date.today().year + 1):
        for m in todos(f"/materia/materialegislativa/?ano={ano}"):
            t = tipos.get(m["tipo"], {})
            materias[m["id"]] = (m, t)
    autorias = {}
    for a in todos("/materia/autoria/"):
        autorias.setdefault(a["materia"], []).append(a)
    for mid, (m, t) in materias.items():
        aut = sorted(autorias.get(mid, []), key=lambda a: not a["primeiro_autor"])
        nomes = [nome_autor(a["autor"]) for a in aut]
        data = br(m["data_apresentacao"] or f"{m['ano']}-01-01")
        ementa = limpa(m["ementa"])
        url = f"{SITE}/materia/{mid}"
        situ = resultado_materia.get(mid) or limpa(m.get("resultado"))
        if t.get("sigla") in PROPOSICOES:
            props.append({"id": mid, "texto": ementa, "texto_completo": ementa, "tipo": PROPOSICOES[t["sigla"]],
                          "data": data, "numero": str(m["numero"]), "ano": str(m["ano"]),
                          "autoria": nomes[0] if nomes else "", "coautores": nomes[1:], "destinatario": "",
                          "eventos": [{"situacao": situ}] if situ else [], "url": url})
        elif t.get("sigla") in PROJETOS:
            projs.append({"cod": mid, "data_recebimento": data, "tipo": PROJETOS[t["sigla"]], "numero": str(m["numero"]),
                          "ano": str(m["ano"]), "autoria": nomes[0] if nomes else "", "coautores": nomes[1:],
                          "assunto": ementa, "situacao": situ, "url": url})
    # ---------- votações com voto de cada vereador ----------
    votos_por_reg = {}
    for v in todos("/sessao/votoparlamentar/"):
        votos_por_reg.setdefault(v["votacao"], []).append(v)
    sessoes = {s["id"]: s for ano in range(DESDE, datetime.date.today().year + 1)
               for s in todos(f"/sessao/sessaoplenaria/?data_inicio__year={ano}")}
    tipos_sessao = {t["id"]: t["nome"] for t in todos("/sessao/tiposessaoplenaria/")}
    ordens = {o["id"]: o for o in todos("/sessao/ordemdia/")}
    expedientes = {e["id"]: e for e in todos("/sessao/expedientemateria/")}
    votacoes = []
    for r in registros:
        vs = votos_por_reg.get(r["id"])
        if not vs or r["materia"] not in materias:
            continue  # votação simbólica: a Câmara não registra o voto de cada um
        m, t = materias[r["materia"]]
        item = ordens.get(r["ordem"]) or expedientes.get(r["expediente"]) or {}
        s = sessoes.get(item.get("sessao_plenaria"), {})
        votos = [{"vereador": str(v["parlamentar"]), "voto": VOTO.get(v["voto"], "naoVotou")} for v in vs if v["parlamentar"] in por_id]
        tot = {"favor": 0, "contra": 0, "abstencao": 0, "impedido": 0, "naoExigido": 0, "naoVotou": 0, "ausente": 0}
        for v in votos:
            tot[v["voto"]] += 1
        sigla = t.get("sigla", "")
        nome_tipo = PROPOSICOES.get(sigla) or (PROJETOS.get(sigla) or t.get("descricao", "")).upper()
        votacoes.append({"id": r["materia"], "link": "proposicao" if sigla in PROPOSICOES else "projeto",
                         "titulo": f"{nome_tipo} {m['numero']}/{m['ano']}", "ementa": limpa(m["ementa"]),
                         "sessao": tipos_sessao.get(s.get("tipo"), "").replace("Sessão ", ""),
                         "data": br(r["data_hora"][:10]), "turno": None,
                         "resultado": resultados.get(r["tipo_resultado_votacao"], {}).get("nome", ""),
                         "observacao": limpa(r.get("observacao")) or None, "secreta": False,
                         "totais": tot, "votos": votos, "url": f"{SITE}/materia/{r['materia']}"})
    # ---------- presença oficial de cada sessão ----------
    presencas = {}
    for p in todos("/sessao/sessaoplenariapresenca/"):
        presencas.setdefault(p["sessao_plenaria"], set()).add(p["parlamentar"])
    justificadas = {(j["sessao_plenaria"], j["parlamentar"]) for j in todos("/sessao/justificativaausencia/")}
    reunioes, contagem = [], {v["id"]: [0, 0] for v in vereadores}
    for sid, s in sorted(sessoes.items(), key=lambda kv: kv[1]["data_inicio"]):
        if s["tipo"] not in (3, 4) or not s.get("finalizada") or sid not in presencas:
            continue  # só ordinárias e extraordinárias já encerradas e com presença registrada
        dia = s["data_inicio"]
        no_cargo = [v for v in vereadores if v["_inicio"] <= dia <= v["_fim"]]
        ausentes = {}
        for v in no_cargo:
            contagem[v["id"]][0] += 1
            if int(v["id"]) in presencas[sid]:
                contagem[v["id"]][1] += 1
            else:
                ausentes[v["nome"]] = (sid, int(v["id"])) in justificadas
        reunioes.append({"data": br(dia), "data_site": None, "nome": s["__str__"].split(" da ")[0],
                         "url": s.get("upload_ata") or f"{SITE}/sessao/{sid}", "ausentes": ausentes, "texto": ""})
    for v in vereadores:
        tot, pres = contagem[v["id"]]
        v["estatisticas"] = {"presenca": str(round(100 * pres / tot)) if tot else None}
        for k in ("_inicio", "_fim", "_ativo"):
            v.pop(k)
    # vereadores em exercício hoje (suplentes que já saíram ficam de fora da lista)
    hoje = datetime.date.today().isoformat()
    ativos = {str(m["parlamentar"]) for m in mandatos if m["data_inicio_mandato"] <= hoje <= (m["data_fim_mandato"] or "9999")}
    vereadores = [v for v in vereadores if v["id"] in ativos]
    dados = {"coletado_em": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "fonte": SITE,
             "vereadores": vereadores, "proposicoes": props, "projetos": projs, "votacoes": votacoes}
    assert len(vereadores) >= C.get("min_vereadores", 9), "menos vereadores que o esperado"
    json.dump(dados, open(saida, "w", encoding="utf-8"), ensure_ascii=False)
    json.dump({"reunioes": reunioes}, open(saida_aus, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"ok: {len(vereadores)} vereadores, {len(props)} proposições, {len(projs)} projetos, "
          f"{len(votacoes)} votações nominais, {len(reunioes)} sessões com presença")

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
