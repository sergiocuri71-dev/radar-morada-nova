"""Monta a página a partir de dados/data.json e dados/ausencias.json (dados oficiais da Câmara).
Uso: python3 montar.py dados site/index.html"""
import json, re, sys, os, datetime
sys.path.insert(0, os.path.dirname(__file__))
from pedido import pedido, autores
from lugares import indexar, tema
from classificar import classificar_proposicao, classificar_projeto, GRUPOS, EXPLICA
from cidades import C as CFG, CIDADES, MENU, PADRAO

SITE = CFG["camara"]
raiz = sys.argv[1] if len(sys.argv) > 1 else "dados"          # onde estão data.json e ausencias.json
saida = sys.argv[2] if len(sys.argv) > 2 else f"{raiz}/index.html"  # onde gravar a página
if CFG.get("sem_camara") and not os.path.exists(f"{raiz}/data.json"):
    d = {"vereadores": [], "proposicoes": [], "projetos": [], "votacoes": [], "coletado_em": datetime.datetime.now(datetime.timezone.utc).isoformat()}
else:
    d = json.load(open(f"{raiz}/data.json", encoding="utf-8"))

def resumo(t):
    r = pedido(t)
    return re.sub(r'\s*Nestes termos,?\s*[Pp]ede deferimento\.?\s*$', '', r).strip()

vereadores = []
for v in d["vereadores"]:
    sigla = v["partido"].split(" - ")[-1].strip() if " - " in v["partido"] else v["partido"].strip()
    vereadores.append({
        "id": v["id"], "nome": v["nome"], "apelido": (v.get("apelido") or "").strip(),
        "email": (v.get("email") or "").strip(),
        "cargo": re.sub(r'\s+', ' ', v["cargo"]).strip(), "partido": v["partido"].strip(), "sigla": sigla,
        "presenca": v["estatisticas"].get("presenca"),
        "oficialProp": sum(x["quantia"] for x in v["estatisticas"].get("proposicoes", [])) if v["estatisticas"].get("proposicoes") else None,
        "url": v.get("url") or f"{SITE}/vereador/{v['id']}",
    })
nomes = {v["nome"] for v in d["vereadores"]}
lista_nomes = sorted(nomes)
props = []
for p in d["proposicoes"]:
    props.append({
        "grupo": "homenagem" if p["tipo"].startswith("MENÇÃO") else classificar_proposicao(p["tipo"], pedido(p.get("texto_completo") or p.get("texto") or "", 3000)),
        "id": p["id"], "tipo": p["tipo"].strip().capitalize().replace("Indicação", "Indicação"),
        "numero": p["numero"], "ano": p["ano"], "data": p["data"], "autor": p["autoria"],
        "autores": ([n for n in [p["autoria"]] + p["coautores"] if n in nomes] or [p["autoria"]]) if CFG.get("sapl_conta_coautores")
                   else autores(p.get("texto_completo") or "", lista_nomes, p["autoria"]),
        "dest": (p.get("destinatario") or "").strip(), "pedido": resumo(p.get("texto_completo") or p.get("texto")),
        "url": p.get("url") or f"{SITE}/Proposicao/{p['id']}",
    })
for x in d.get("projetos", []):
    if x["autoria"] not in nomes or int(x["ano"]) < 2025:
        continue  # Executivo e Mesa Diretora não entram na conta de um vereador
    assunto = re.sub(r'\s+', ' ', re.sub(r'["“”]', '', x.get("assunto") or "")).strip().rstrip('.').strip() + '.'
    props.append({
        "grupo": classificar_projeto(x["tipo"], assunto), "id": x["cod"], "tipo": x["tipo"],
        "numero": x["numero"], "ano": x["ano"], "data": x["data_recebimento"], "autor": x["autoria"],
        "autores": [x["autoria"]] + [c for c in (x.get("coautores") or []) if isinstance(c, str) and c in nomes],
        "dest": "", "pedido": assunto[:1].upper() + assunto[1:].lower() if assunto.isupper() else assunto,
        "url": x.get("url") or f"{SITE}/Projeto/{x['cod']}", "projeto": True,
    })
# Texto na íntegra só das propostas que ainda vão para a pauta (as próximas reuniões),
# para a página "Próxima reunião" mostrar o documento inteiro sem pesar o site.
def _limpa(t):
    t = (t or "").replace("\r", "").replace("\t", " ")
    t = re.sub(r"[ \u00a0]+", " ", t)
    t = re.sub(r" *\n *", "\n", t)
    return re.sub(r"\n{3,}", "\n\n", t).strip()
def _dnum(s):
    try: dd, mm, aa = s.split("/"); return int(aa) * 10000 + int(mm) * 100 + int(dd)
    except Exception: return 0
_hoje = int(datetime.date.today().strftime("%Y%m%d"))
_orig = {p["id"]: p for p in d["proposicoes"]}
for p in props:
    if not p.get("projeto") and _dnum(p["data"]) > _hoje:
        o = _orig.get(p["id"], {})
        p["integra"] = _limpa(o.get("texto_completo") or o.get("texto"))[:12000]
# Passo 4: lugares citados e tema de cada pedido (só requerimentos, indicações e moções)
textos = {p["id"]: pedido(p.get("texto_completo") or p.get("texto") or "", 5000) for p in d["proposicoes"]}
mapa_lugares, por_item = indexar(list(textos.items()))
for p in props:
    if p.get("projeto"):
        continue
    p["lugares"] = sorted(por_item.get(p["id"], []))
    p["tema"] = tema(textos[p["id"]])
    p["busca"] = textos[p["id"]][:1500]
rep = {}
for p in props:
    if not p.get("tema"):
        continue
    for k in p.get("lugares", []):
        rep.setdefault((k, p["tema"]), []).append(p["id"])
repetidos = sorted(([k, t, ids] for (k, t), ids in rep.items() if len(ids) >= 2), key=lambda x: (-len(x[2]), x[0]))
lugares_saida = {k: {"nome": v["nome"], "tipo": v["tipo"]} for k, v in mapa_lugares.items()}
pedido_por_id = {p["id"]: p["pedido"] for p in props}
votacoes, vistos = [], {}
for x in d["votacoes"]:
    chave = (x["id"], x["data"], x.get("turno") if CFG.get("votos_das_atas") else None, json.dumps(x["votos"], sort_keys=True))
    if chave in vistos:  # a Câmara às vezes publica a mesma votação repetida, idêntica
        vistos[chave]["repeticoes"] += 1
        continue
    votacoes.append({
        "id": x["id"], "titulo": x["titulo"], "data": x["data"], "sessao": x.get("sessao"),
        "resultado": x.get("resultado"), "totais": x["totais"],
        "ementa": pedido_por_id.get(x["id"]) or resumo(x.get("ementa") or "") if x["link"] == "proposicao" else re.sub(r'\s+', ' ', re.sub(r'["“”]', '', x.get("ementa") or "")).strip(),
        "votos": [{"v": y["vereador"], "voto": y["voto"]} for y in x["votos"]],
        "url": x.get("url") or f"{SITE}/{'Proposicao' if x['link']=='proposicao' else 'Projeto'}/{x['id']}",
        "repeticoes": 1, **({"obs": x["observacao"]} if CFG.get("votos_das_atas") and x.get("observacao") else {}),
    })
    vistos[chave] = votacoes[-1]
# Passo 5: ausências registradas nas atas e votações que não batem com a ata do dia
atas = []
if os.path.exists(f"{raiz}/ausencias.json"):
    atas = json.load(open(f"{raiz}/ausencias.json", encoding="utf-8"))["reunioes"]
ata_do_dia = {}
for a in atas:
    ata_do_dia.setdefault(a["data"], []).append(a)
for v in vereadores:
    v["ausencias"] = [{"data": a["data"], "nome": a["nome"], "url": a["url"], "justificada": a["ausentes"][v["nome"]]}
                      for a in atas if v["nome"] in a["ausentes"]]
nome_por_id = {v["id"]: v["nome"] for v in vereadores}
for x in ([] if CFG.get("votos_das_atas") else votacoes):  # se o voto vem da própria ata, não há o que confrontar
    do_dia = ata_do_dia.get(x["data"])
    if not do_dia:
        continue
    texto = " ".join(a["texto"] for a in do_dia)
    ausentes = set().union(*[a["ausentes"].keys() for a in do_dia])
    m = re.match(r"\D+?\s*(\d+)/(\d+)", x["titulo"])
    problemas = []
    if m and texto.strip() and not re.search(r"\b0*" + m.group(1) + r"\s*/\s*" + m.group(2), texto):
        problemas.append("a ata desta reunião não cita esta proposta")
    fonte_aus = "a lista de presença" if CFG.get("coletor") == "sapl" else "a ata"
    votou_ausente = [nome_por_id.get(y["v"], "") for y in x["votos"] if y["voto"] not in ("ausente",) and nome_por_id.get(y["v"]) in ausentes]
    if votou_ausente:
        problemas.append(fonte_aus + " registra como ausente quem aparece votando: " + ", ".join(votou_ausente))
    if m and int(m.group(2)) < 2025:
        problemas.insert(0, f"o projeto é de {m.group(2)}, da legislatura anterior, mas a votação aparece com data de {x['data']} e com os votos dos vereadores atuais, vários dos quais não eram vereadores em {m.group(2)}")
    if problemas:
        x["conflito"] = "; ".join(problemas)
pagamentos = None
if os.path.exists(f"{raiz}/pagamentos.json"):
    pagamentos = json.load(open(f"{raiz}/pagamentos.json", encoding="utf-8"))
financas = None
if os.path.exists(f"{raiz}/financas.json"):
    financas = json.load(open(f"{raiz}/financas.json", encoding="utf-8"))
cidade = None
if os.path.exists(f"{raiz}/cidade.json"):
    cidade = json.load(open(f"{raiz}/cidade.json", encoding="utf-8"))
coletado = datetime.datetime.fromisoformat(d["coletado_em"]).astimezone(datetime.timezone(datetime.timedelta(hours=-3)))
repo = os.environ.get("GITHUB_REPOSITORY", "")
pre = "" if CFG["slug"] == PADRAO else "../"
menu = [{"slug": k, "nome": CIDADES[k]["nome"], "selo": selo, "atual": k == CFG["slug"],
         "href": pre + ("" if k == PADRAO else k + "/")} for k, selo in MENU]
aqui = os.path.dirname(os.path.abspath(__file__))
arq_ind = os.path.join(aqui, "..", "dados", f"indices_{CFG.get('grupo', 'represa')}.json")
indices = json.load(open(arq_ind, encoding="utf-8")) if os.path.exists(arq_ind) else None
if indices and not any(c["ibge"] == CFG["ibge"] for c in indices["cidades"]):
    indices = None
arq_saude = f"{raiz}/saude.json"
saude = json.load(open(arq_saude, encoding="utf-8")) if os.path.exists(arq_saude) else None
arte = os.path.join(os.path.dirname(__file__), "arte", CFG["slug"])  # ilustração da abertura, se a cidade tiver
atraso = (datetime.datetime.now(datetime.timezone.utc) - datetime.datetime.fromisoformat(d["coletado_em"])).days
dados = {"falar": CFG["slug"] == PADRAO, "presencaLista": CFG.get("coletor") == "sapl", "camaraAtraso": atraso if atraso >= 2 and not CFG.get("sem_camara") else 0, "abertura": os.path.isdir(arte), "saude": saude, "indices": indices, "ibge": CFG["ibge"], "semCamara": CFG.get("sem_camara"), "cidades": menu, "slug": CFG["slug"], "cidadeNome": CFG["nome"], "cidadeIntro": CFG["intro"], "guia": CFG.get("guia"), "repo": repo, "atualizado": coletado.strftime("%d/%m/%Y às %H:%M"), "site": SITE,
         "vereadores": vereadores, "props": props, "votacoes": votacoes, "totalAtas": len(atas), "fin": financas, "pag": pagamentos, "cidade": cidade,
         "lugares": lugares_saida, "repetidos": repetidos,
         "grupos": [{"id": k, "nome": GRUPOS[k], "explica": EXPLICA[k]} for k in GRUPOS]}
os.makedirs(os.path.dirname(saida) or ".", exist_ok=True)
if CFG.get("partes"):  # milhares de propostas: a página leva só o resumo; os textos vão em arquivos por autor
    BASE_URL = SITE + "/legislacoes/proposicoes/"
    chave_autor, partes = {}, {}
    for p in props:
        k = chave_autor.setdefault(p["autores"][0], len(chave_autor))
        texto = textos.get(p["id"]) or p["pedido"]
        if len(texto) > 700:
            texto = texto[:700].rsplit(" ", 1)[0] + "…"
        partes.setdefault(k, []).append([p["id"], texto, p.pop("url").replace(BASE_URL, ""), p.pop("integra", None)])
        p["k"] = k
        for c in ("pedido", "busca", "dest"):
            p.pop(c, None)
    for k, itens in partes.items():
        with open(os.path.join(os.path.dirname(saida) or ".", f"textos-{k}.js"), "w", encoding="utf-8") as f:
            f.write(f"__TEXTOS({k}, " + json.dumps(itens, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + ");")
    dados.update({"partes": len(partes), "baseUrl": BASE_URL, "versao": coletado.strftime("%Y%m%d%H%M")})
dados.update({"votosDasAtas": bool(CFG.get("votos_das_atas")), "avisosFonte": CFG.get("avisos_fonte")})
tpl = open(os.path.join(os.path.dirname(__file__), "modelo.html"), encoding="utf-8").read()
tpl = (tpl.replace("{{CIDADE_UP}}", CFG["nome"].upper()).replace("{{CIDADE}}", CFG["nome"])
          .replace("{{CAMARA}}", CFG["camara"]))
js = json.dumps(dados, ensure_ascii=False).replace("</", "<\\/")
os.makedirs(os.path.dirname(saida) or ".", exist_ok=True)
if os.path.isdir(arte):
    import shutil
    for f in os.listdir(arte):
        shutil.copy(os.path.join(arte, f), os.path.join(os.path.dirname(saida) or ".", f))
open(saida, "w", encoding="utf-8").write(tpl.replace("/*DADOS*/null", js))
print("ok", len(vereadores), len(props), len(votacoes))
