"""Coletor para Câmaras com o portal "UpFiles" (ex.: Paineiras).
Lê as páginas públicas do site (vereadores, proposições, projetos, sessões e atas)
e grava um data.json no mesmo formato do coletor da Syssolution, para o montar.py.
Uso: CIDADE=paineiras python3 coletor/paineiras.py dados/paineiras/data.json"""
import datetime, html, json, os, re, sys, time, unicodedata, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cidades import C

SITE = C["camara"].rstrip("/").replace("://paineiras", "://www.paineiras")
DESDE = C.get("desde") or 2025
PAUSA = 0.8
UA = {"User-Agent": "RadarMG/0.1 (projeto civico, coleta lenta)"}

def get(caminho):
    url = caminho if caminho.startswith("http") else SITE + caminho
    for i in range(5):
        try:
            time.sleep(PAUSA)
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:
            if i == 4:
                raise
            time.sleep(5 * (i + 1))

def limpa(t):
    t = html.unescape(re.sub(r"<[^>]+>", " ", t or ""))
    return re.sub(r"\s+", " ", t.replace("\r", " ")).strip()

def sa(t):
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")

def sem_apelido(nome):
    return re.sub(r"\s*\(.*?\)\s*", " ", nome).strip()

def apelido_de(nome):
    m = re.search(r"\(([^)]+)\)", nome)
    return m.group(1).strip() if m else ""

# ---------- vereadores (legislatura atual, listados na página inicial) ----------
def vereadores():
    inicio = get("/")
    out = []
    for slug in sorted(set(re.findall(r'href="/vereador/([a-z0-9-]+)"', inicio))):
        p = get(f"/vereador/{slug}")
        nome = limpa(re.search(r"<h[1-3][^>]*>(.*?)</h[1-3]>", p, re.S).group(1)) if re.search(r"<h[1-3][^>]*>(.*?)</h[1-3]>", p, re.S) else slug
        corpo = limpa(p)
        i = corpo.find(nome)
        trecho = corpo[i:i + 300] if i >= 0 else corpo[:300]
        m = re.search(r"\(([A-Z0-9 ]{2,20})\)\s*([^\n]+?)\s{0,1}(Vereador\w*|Presidente|Vice-Presidente|Secret\w+|Vice-Secret\w+|Sobre Mim)", trecho)
        sigla = m.group(1).strip() if m else ""
        partido_nome = m.group(2).strip() if m else ""
        cargo = m.group(3) if m and m.group(3) != "Sobre Mim" else "Vereador(a)"
        out.append({
            "id": slug.rsplit("-", 1)[-1], "nome": sem_apelido(nome), "apelido": apelido_de(nome),
            "cargo": cargo, "partido": f"{partido_nome} - {sigla}" if sigla else partido_nome,
            "email": "", "estatisticas": {}, "url": f"{SITE}/vereador/{slug}",
        })
    return out

# ---------- documentos (proposições e projetos) ----------
TIPOS_PROP = {"indicacao": "INDICAÇÃO", "mocao": "MOÇÃO", "requerimento": "REQUERIMENTO"}
TIPOS_PROJ = {"projeto-de-lei-ordinaria": "Projeto de Lei", "projeto-de-lei-complementar": "Projeto de Lei Complementar",
              "projeto-de-resolucao": "Projeto de Resolução", "projeto-de-decreto-legislativo": "Projeto de Decreto Legislativo",
              "projeto-de-emendaa-lei-organica": "Projeto de Emenda à Lei Orgânica"}

def lista_documentos(grupo, tipo):
    itens, pg = [], 1
    while True:
        s = get(f"/documentos/{grupo}/{tipo}?pagina={pg}&ano=0&autor=0")
        blocos = re.findall(r'<a class="news-box news-box-dec" href="(/documento/[^"]+)">(.*?)</a>', s, re.S)
        novos = 0
        for href, b in blocos:
            data = re.search(r"Data:\s*(\d{2}/\d{2}/\d{4})", b)
            titulo = limpa((re.search(r"<h6>(.*?)</h6>", b, re.S) or [None, ""])[1])
            ementa = limpa((re.search(r"<p>(.*?)</p>", b, re.S) or [None, ""])[1])
            autores = [limpa(a) for a in re.findall(r"<span>(.*?)</span>", (re.search(r'class="autoria">(.*?)</div>', b, re.S) or [None, ""])[1], re.S)]
            if not autores:  # às vezes o autor vem como texto solto: "Autor(es): José Geraldo"
                m = re.search(r"Autor\(es\):\s*(.*?)</p>", b, re.S)
                if m:
                    autores = [a.strip() for a in re.split(r",|\s+e\s+", limpa(m.group(1))) if a.strip()]
            situ = re.search(r"Situa\S+:\s*([^<]+)", html.unescape(b))
            num = re.search(r"(\d+)\s*/\s*(\d{4})", titulo)
            if not data:
                continue
            ano = int(num.group(2)) if num else int(data.group(1)[-4:])
            if ano < DESDE:
                continue
            novos += 1
            itens.append({"href": href, "data": data.group(1), "titulo": titulo, "ementa": ementa, "autores": autores,
                          "situacao": situ.group(1).strip() if situ else "", "numero": str(int(num.group(1))) if num else "",
                          "ano": str(ano), "id": href.rsplit("-", 1)[-1]})
        if f"pagina={pg + 1}&" not in s or not blocos:
            return itens
        # listas em ordem da mais nova para a mais antiga: página inteira antiga encerra
        if blocos and not novos:
            return itens
        pg += 1

def casa(autor, nomes):
    """Nome completo do vereador a partir do que a Câmara escreveu (às vezes só parte do nome ou o apelido)."""
    a = sa(sem_apelido(autor)).split()
    ap = sa(apelido_de(autor))
    for n in nomes:
        if sa(n) == " ".join(a):
            return n
    cands = [n for n in nomes if a and all(w in sa(n).split() for w in a)]
    if len(cands) == 1:
        return cands[0]
    return sem_apelido(autor)

def proposicoes(nomes):
    out = []
    for tipo, rotulo in TIPOS_PROP.items():
        for x in lista_documentos("proposicoes", tipo):
            autor = casa(x["autores"][0], nomes) if x["autores"] else ""
            out.append({"id": x["id"], "texto": x["ementa"], "texto_completo": x["ementa"], "tipo": rotulo, "data": x["data"],
                        "numero": x["numero"], "ano": x["ano"], "autoria": autor,
                        "coautores": [casa(a, nomes) for a in x["autores"][1:]], "destinatario": "",
                        "eventos": [{"situacao": x["situacao"]}] if x["situacao"] else [], "url": SITE + x["href"]})
    return out

def projetos(nomes):
    out = []
    for tipo, rotulo in TIPOS_PROJ.items():
        for x in lista_documentos("projetos", tipo):
            autor = casa(x["autores"][0], nomes) if x["autores"] else ""
            out.append({"cod": x["id"], "data_recebimento": x["data"], "tipo": rotulo, "numero": x["numero"], "ano": x["ano"],
                        "autoria": autor, "coautores": [casa(a, nomes) for a in x["autores"][1:]],
                        "assunto": x["ementa"], "situacao": x["situacao"], "url": SITE + x["href"]})
    return out

# ---------- sessões e atas ----------
def atas():
    """Cada sessão publica a ata da reunião ANTERIOR. A data da ata vem da sessão de mesmo número."""
    sessoes, pg = [], 1
    while True:
        s = get(f"/sessoes?pagina={pg}")
        blocos = re.findall(r'<a class="news-box news-box-dec" href="(/sessao/[^"]+)">(.*?)</a>', s, re.S)
        antigas = 0
        for href, b in blocos:
            d = re.search(r"(\d{2})/(\d{2})/(\d{4})", b)
            nome = limpa((re.search(r"<h6>(.*?)</h6>", b, re.S) or [None, ""])[1])
            if not d:
                continue
            if int(d.group(3)) < DESDE:
                antigas += 1
                continue
            sessoes.append({"href": href, "data": f"{d.group(3)}-{d.group(2)}-{d.group(1)}", "nome": nome})
        if not blocos or antigas == len(blocos) or f"pagina={pg + 1}" not in s:
            break
        pg += 1
    ORD = {"primeira": 1, "segunda": 2, "terceira": 3, "quarta": 4, "quinta": 5, "sexta": 6, "setima": 7, "oitava": 8, "nona": 9, "decima": 10}
    def chave(nome, ano):
        n = re.search(r"(\d+)\s*[ªº°a]", nome)
        if not n:
            w = next((str(v) for k, v in ORD.items() if re.search(r"\b" + k + r"\b", sa(nome))), None)
            if w:
                n = re.match(r"(\d+)", w)
        tipo = "extra" if re.search(r"extraord", nome, re.I) else "sol" if re.search(r"solene|especial|itiner", nome, re.I) else "ord"
        return (n.group(1) if n else nome, tipo, ano)
    por_chave = {chave(x["nome"], x["data"][:4]): x for x in sessoes}
    out, vistos = [], set()
    for x in sessoes:
        s = get(x["href"])
        parte = s[s.find('id="atas"'):]
        parte = parte[:parte.find('role="tabpanel"', 10)] if 'role="tabpanel"' in parte[10:] else parte
        for link, nome in re.findall(r'<h6><a href="([^"]+\.pdf)"[^>]*>(.*?)</a></h6>', parte, re.S | re.I):
            link, nome = html.unescape(link), limpa(nome)
            if link in vistos:
                continue
            vistos.add(link)
            ano = x["data"][:4]
            alvo = por_chave.get(chave(nome, ano)) or por_chave.get(chave(nome, str(int(ano) - 1)))
            if not alvo:
                print(f"AVISO: não achei a sessão da '{nome}' ({x['nome']})")
                continue
            out.append({"data": alvo["data"], "nome": "Ata da " + alvo["nome"], "link": link})
    return out

def main(saida):
    vs = vereadores()
    nomes = [v["nome"] for v in vs]
    props = proposicoes(nomes)
    projs = projetos(nomes)
    lista_atas = atas()
    dados = {"coletado_em": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "fonte": SITE,
             "vereadores": vs, "proposicoes": props, "projetos": projs, "votacoes": [], "atas": lista_atas}
    assert len(vs) >= C.get("min_vereadores", 9), "menos vereadores que o esperado"
    json.dump(dados, open(saida, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"ok: {len(vs)} vereadores, {len(props)} proposições, {len(projs)} projetos, {len(lista_atas)} atas")

if __name__ == "__main__":
    main(sys.argv[1])
