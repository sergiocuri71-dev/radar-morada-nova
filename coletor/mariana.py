"""Coletor da Câmara Municipal de Mariana (portal Sirius/Imlupe, páginas HTML).
A API de dados abertos que o site divulga não existe no DNS (testado em 24/12/2026), então lemos as páginas públicas.
Grava data.json (vereadores, propostas, projetos, votações lidas nas atas) e ausencias.json (presença lida nas atas).
A lista "Registros de Presenças" do site não é usada: em 5 de 61 sessões ela não bate com a ata, e parou em 21/09/2026.
Uso: CIDADE=mariana python3 coletor/mariana.py novo/mariana/data.json
Reaproveita dados/mariana/ (propostas já lidas e atas já passadas por OCR)."""
import datetime, difflib, html, json, os, re, subprocess, sys, tempfile, time, unicodedata, urllib.request
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from cidades import C

SITE = C["camara"].rstrip("/")
DESDE = C.get("desde") or 2025
PAUSA = 0.7
UA = {"User-Agent": "RadarMG/0.1 (projeto civico, coleta lenta)"}
BASE = os.path.join(AQUI, "..", "dados", C["slug"])  # última versão boa
CACHE = os.path.join(BASE, "atas")

def baixar(url):
    url = url if url.startswith("http") else SITE + url
    for i in range(5):
        try:
            time.sleep(PAUSA)
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                return r.read()
        except Exception:
            if i == 4:
                raise
            time.sleep(8 * (i + 1))

def get(url):
    return baixar(url).decode("utf-8", "ignore")

def limpa(t):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t or ""))).strip()

def sa(t):
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn").lower()

def titulo_cap(nome):
    pequenas = {"de", "da", "do", "dos", "das", "e"}
    return " ".join(p.lower() if p.lower() in pequenas else p.capitalize() for p in nome.split())

# ---------- vereadores ----------
def vereadores():
    lista = get("/a-camara/vereadores/")
    out = []
    for slug in dict.fromkeys(re.findall(r'/a-camara/vereadores/([a-z0-9-]+)/', lista)):
        p = get(f"/a-camara/vereadores/{slug}/")
        corpo = limpa(re.sub(r"<!--.*?-->", " ", re.sub(r"<(script|style).*?</\1>", " ", p, flags=re.S), flags=re.S))
        nome = re.search(r"Nome Completo:\s*(.+?)\s*Nascimento:", corpo)
        part = re.search(r"Partido:\s*([A-ZÀ-Úa-z]+)\s*-\s*(.+?)\s*(?:Redes Sociais|Biografia|\d{3}ª Legislatura)", corpo)
        apelido = limpa(re.search(r"<title>(.*?)\|", p, re.S).group(1)) if re.search(r"<title>(.*?)\|", p, re.S) else slug
        mail = re.search(r'href="mailto:([^"?]+@[^"?]+)"', p)
        if not nome:
            print(f"AVISO: sem nome completo na ficha {slug}")
            continue
        out.append({"id": slug, "nome": titulo_cap(nome.group(1)), "apelido": apelido, "cargo": "Vereador(a)",
                    "partido": f"{titulo_cap(part.group(2))} - {part.group(1).upper()}" if part else "",
                    "email": mail.group(1).strip().lower() if mail else "", "estatisticas": {},
                    "url": f"{SITE}/a-camara/vereadores/{slug}/"})
    mesa = limpa(re.sub(r"<!--.*?-->", " ", get("/a-camara/mesa-diretora/"), flags=re.S))
    for cargo, nome in re.findall(r"(Presidente|Vice-Presidente|[12]º Secretário) ([A-ZÀ-Ú][A-ZÀ-Ú ]{8,}[A-ZÀ-Ú])(?= )", mesa):
        for v in out:
            if sa(nome).startswith(sa(v["nome"])):
                v["cargo"] = cargo
    return out

# ---------- propostas e projetos (as listas já trazem data, texto e autores) ----------
LISTAS = {"indicacoes": "/legislacoes/proposicoes/tipo/indicacoes/", "mocoes": "/legislacoes/proposicoes/tipo/mencoes-e-mocoes/",
          "requerimentos": "/legislacoes/proposicoes/tipo/requerimentos/", "projetos": "/legislacoes/proposicoes/projetos/"}

def cartoes(t):
    for b in re.split(r'<li class="g-brd-around\s+g-brd-left-3', t)[1:]:
        m = re.search(r'<h5[^>]*><a href="([^"]+)"[^>]*>(.*?)</a>', b, re.S)
        if not m:
            continue
        dica = lambda nome: limpa((re.search(rf'title="{nome}[^"]*">(.*?)</span>', b, re.S) or [None, ""])[1])
        yield {"url": m[1], "titulo": limpa(m[2]), "autoria_tipo": dica("Autoria da"), "data": dica("Data da"), "tema": dica("Tema da"),
               "ementa": limpa((re.search(r'<p class="text-justify">(.*?)</p>', b, re.S) or [None, ""])[1]),
               "autores": [html.unescape(a).strip() for a in re.findall(r"<li class='list-inline-item mr-1'><img[^>]*alt='([^']*)'", b)]}

def ler_lista(caminho, conhecidos, paginas_novas=12, filtro=""):
    """Da mais nova para a mais antiga. Para quando a página inteira é de antes de DESDE; se já temos
    a coleta anterior, relê só as primeiras páginas (o resto é aproveitado)."""
    itens, pg, velhas = {}, 1, 0
    while True:
        cs = list(cartoes(get(caminho + (f"pagina/{pg}/" if pg > 1 else "") + filtro)))
        if not cs:
            break
        novos = 0
        for c in cs:
            n = re.search(r"([\d.]+)\s*/\s*(\d{4})", c["titulo"])
            ano = int(n[2]) if n else int((c["data"] or "0000")[-4:] or 0)
            if ano < DESDE:
                continue
            novos += 1
            c.update(numero=str(int(n[1].replace(".", ""))) if n else "", ano=str(ano))
            itens[c["url"]] = c
        velhas = 0 if novos else velhas + 1
        if velhas >= 2 or (conhecidos and pg >= paginas_novas):
            break
        pg += 1
    print(f"  {caminho}{filtro}: {len(itens)} itens em {pg} páginas", flush=True)
    return itens

def propostas():
    arq = os.path.join(BASE, "listas.json")
    antigo = json.load(open(arq, encoding="utf-8")) if os.path.exists(arq) else {}
    out = {}
    for k, c in LISTAS.items():
        if k == "indicacoes" and not antigo.get(k):
            # primeira coleta: são milhares, e as páginas antigas da lista geral levam até 28 s cada no servidor
            # da Câmara; filtrando por autor a mesma página leva 1 a 3 s
            sel = re.search(r'<select name="autor".*?</select>', get(c), re.S)[0]
            out[k] = {}
            for a in re.findall(r'<option value=[\'"]([a-z0-9-]+)', sel):
                out[k].update(ler_lista(c, None, filtro=f"?autor={a}"))
        else:
            out[k] = {**antigo.get(k, {}), **ler_lista(c, antigo.get(k))}
    os.makedirs(BASE, exist_ok=True)
    json.dump(out, open(arq, "w", encoding="utf-8"), ensure_ascii=False)
    return out

# ---------- atas: presença e votações ----------
MESES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]
PLENARIO = re.compile(r"(sessao|reuniao)-(extra)?ordinaria", re.I)  # só o plenário: comissões, audiências, visitas e reuniões temáticas ficam de fora

def lista_atas():
    """Sessões do plenário com ata publicada desde DESDE. Guarda o que já foi visto em dados/<slug>/atas.json."""
    arq = os.path.join(BASE, "atas.json")
    antigas = {a["slug"]: a for a in json.load(open(arq, encoding="utf-8"))} if os.path.exists(arq) else {}
    out, pg, base = dict(antigas), 1, "/atividade-legislativa/atas/"
    while True:
        t = get(base + (f"pagina/{pg}/" if pg > 1 else ""))
        slugs = list(dict.fromkeys(re.findall(re.escape(SITE + base) + r'([a-z0-9][a-z0-9-]{12,})/"', t)))
        novos = 0
        for s in slugs:
            if s in antigas or not PLENARIO.search(s):
                continue
            p = get(base + s + "/")
            corpo = limpa(re.sub(r"<!--.*?-->", " ", p[p.find("Atas das Atividades"):], flags=re.S))
            d = re.search(r"(\d{2})/(\d{2})/(20\d{2})", corpo)
            links = [x for x in re.findall(r'href="([^"]*/download/legislativo/documento/[^"]*)"', p) if "/ata" in x.lower()]
            if not d or int(d[3]) < DESDE:
                continue
            novos += 1
            if not links:
                print(f"AVISO: {s} sem ata publicada")
                continue
            nome = limpa((re.search(r"<title>(.*?)\|", p, re.S) or [None, s])[1])
            out[s] = {"slug": s, "data": d[0], "nome": re.sub(r" da \d+ª Sessão Legislativa.*", "", nome),
                      "id": links[0].rstrip("/").split("/")[-2], "link": links[0], "pagina": SITE + base + s + "/"}
        if not slugs or (antigas and not novos and pg >= 3) or (not novos and pg > 1 and all(s not in antigas for s in slugs)):
            break
        pg += 1
    json.dump(list(out.values()), open(arq, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    return list(out.values())

def texto_ata(a):
    os.makedirs(CACHE, exist_ok=True)
    txt = os.path.join(CACHE, a["id"] + ".txt")
    if os.path.exists(txt) and os.path.getsize(txt) > 500:
        return open(txt, encoding="utf-8").read()
    with tempfile.TemporaryDirectory() as tmp:
        pdf = os.path.join(tmp, "a.pdf")
        open(pdf, "wb").write(baixar(a["link"]))
        t = subprocess.run(["pdftotext", "-layout", pdf, "-"], capture_output=True, text=True).stdout
        if len(t.strip()) < 1500:  # escaneada
            subprocess.run(["pdftoppm", "-r", "150", "-gray", pdf, os.path.join(tmp, "p")], check=True)
            t = "\n".join(subprocess.run(["tesseract", os.path.join(tmp, p), "-", "-l", "por", "--psm", "4"], capture_output=True, text=True).stdout
                          for p in sorted(os.listdir(tmp)) if p.endswith(".pgm"))
    open(txt, "w", encoding="utf-8").write(t)
    return t

def chaves(v):
    """Formas em que o vereador aparece nas atas: nome completo, dois primeiros nomes, primeiro + sobrenome, nome parlamentar."""
    n = [p for p in sa(v["nome"]).split() if p not in ("de", "do", "da", "dos", "das", "e")]
    f = {" ".join(n[:2]), n[0] + " " + n[-1], sa(v["apelido"])}
    f |= {n[0] + " " + x for x in n[1:]}
    return {x for x in f if len(x) >= 4}

def achar(trecho, vs):
    """Vereadores citados num trecho curto de texto (já sem acento), tolerando pequenos erros do OCR."""
    t = " " + re.sub(r"\b(de|do|da|dos|das|e)\b", " ", re.sub(r"[^a-z ]", " ", trecho)) + " "
    t = re.sub(r"\s+", " ", t)
    achados, primeiros = [], {}
    for v in vs:
        primeiros.setdefault(sa(v["nome"]).split()[0], []).append(v)
    toks = t.split()
    for v in vs:
        ks = {re.sub(r"\s+", " ", re.sub(r"\b(de|do|da|dos|das|e)\b", " ", k)).strip() for k in chaves(v)}
        pos = next((t.find(" " + k + " ") for k in ks if " " + k + " " in t), -1)
        if pos < 0:  # OCR: "joao posco" = "joao bosco"; duas palavras seguidas parecidas com o nome
            for i in range(len(toks) - 1):
                par = toks[i] + " " + toks[i + 1]
                if any(" " in k and difflib.SequenceMatcher(None, par, k).ratio() >= 0.88 for k in ks):
                    pos = len(" ".join(toks[:i])) + 1
                    break
        if pos < 0:  # só o primeiro nome, quando nenhum outro vereador tem o mesmo
            pr = sa(v["nome"]).split()[0]
            if len(primeiros[pr]) == 1 and re.search(rf" {pr} ", t) and len(pr) > 4:
                pos = t.find(f" {pr} ")
        if pos >= 0:
            achados.append((pos, v["nome"]))
    return [n for _, n in sorted(achados)]

def presenca(t, vs):
    """Lê a abertura: "Estiveram presentes: os Vereadores A, B... Ausente(s): C. Registrou presença..." """
    m = re.search(r"(?:estiveram|estavam|encontravam-se|fizeram-se)?\s*presentes\s*[:;,]?\s*(?:os|as|o)?\s*(?:senhores\s*)?ve[a-z]{2,4}ador\w*", t[:6000])
    if not m:
        return None
    fim = re.search(r"registr\w+ (?:a )?presen|abertura|declar\w+ abert", t[m.end():m.end() + 3500])
    bloco = t[m.end(): m.end() + (fim.start() if fim else 1500)]
    aus = re.search(r"\b(ausen\w+|justific\w+|nao comparec\w+|falt(?:a|ou|aram)\b)", bloco)
    pres = achar(bloco[:aus.start()] if aus else bloco, vs)
    falt = achar(bloco[aus.start():], vs) if aus else []
    just = bool(re.search(r"justific|atestado|licen", bloco[aus.start():])) if aus else False
    # quem preside: "o Presidente Fulano ... declarou abertos"
    ab = re.search(r"abertura.{0,40}?president\w*(?: da (?:reuniao|camara|sessao))?,?(?: o)?(?: vereador)? (.{10,60})", t[m.end():m.end() + 5000])
    preside = (achar(ab[1], vs) or [None])[0] if ab else None
    return {"presentes": pres, "ausentes": [f for f in falt if f not in pres], "justificada": just, "preside": preside,
            "sem_citacao": [v["nome"] for v in vs if v["nome"] not in pres and v["nome"] not in falt]}

TIPO_MAT = (r"(projeto de lei complementar(?: substitutivo)?|projeto de lei substitutivo|projeto substitutivo|projeto de lei|projeto de resolucao|"
            r"projeto de decreto(?: legislativo)?|projeto de emenda a lei organica|proposta de emenda(?: \w+)?(?: a lei organica)?(?: municipal)?|"
            r"requerimento|indicacao|mocao(?: de \w+)?|veto(?: \w+)?|emenda(?: \w+)?)")
CAB = re.compile(TIPO_MAT + r"\s*n[^\d]{0,5}\s*(\d[\d.]*)\s*[/ ]\s*(20\d\d)\s*,?\s*(\(?\s*auto[rl]\w+[^)]{0,200}?\)|\(?\s*auto[rl]\w+|[:\"“])")
RES = re.compile(r"(?:sendo |foi |foram )?(?P<r>apr[a-z]{2}ad\w*|reprovad\w*|rejeitad\w*|mantid\w*|derrubad\w*)[ ,;.]*(?:o \w+ )?"
                 r"(?P<q>p\w{1,3} \S{0,3}nimidade|com (?:o )?(?:\w+ )?votos? contr\w+[^.]{0,260}|p\w{1,3} (?:maioria|\w+ votos)[^.]{0,300}|em \S{2,8} discus\S+[^.]{0,220}votos? contr[^.]{0,260}|(?:em \S{2,8} discus\S+[^.]{0,60}))")

def votacoes_ata(t, vs):
    """Cada resultado proclamado pertence à última matéria anunciada antes dele. Só entram resultados de discussão e
    votação de matéria numerada: aprovações de ata, de pedido verbal ou de item sem número ficam de fora."""
    cabs = list(CAB.finditer(t))
    out = []
    for k, c in enumerate(cabs):
        fim = cabs[k + 1].start() if k + 1 < len(cabs) else min(len(t), c.end() + 20000)
        # "Emenda nº 9/2026 ao Projeto de Lei nº 120/2026 (Autoria...)": o voto é da emenda, não do projeto
        pre = re.search(r"(veto|emenda)(?:(?!veto|emenda|aprovad|reprovad|unanim|[\"“”]).){0,150}?\b(?:ao|a|o)\s*(?:\1)?$", t[max(0, c.start() - 220):c.start()].rstrip())
        sobre = ""
        if pre and not c[1].startswith("emenda"):
            antes_ = t[max(0, c.start() - 220):c.start()]
            sobre = "Veto a emenda ao " if "veto" in antes_[max(0, pre.start() - 60):] and "emenda" in antes_ else "Veto ao " if pre[1] == "veto" else "Emenda ao "
        corte = re.search(r"\bmocao de \w+: |\bindicacoes: |\bleitura d[aeo]s? |\bencerramento: |\bpalavra livre: ", t[c.end():fim])
        bloco = t[c.end():c.end() + corte.start()] if corte else t[c.end():fim]
        achados = {}
        for r in RES.finditer(bloco):
            volta = bloco[r.start():r.end() + 110]
            antes = bloco[max(0, r.start() - 1500):r.start()]
            nominal = re.search(r"votacao nominal,? proced\w+.{0,80}?presidente:(.*)$", antes)
            previo = re.search(r"em (\w+) discus\w+ e vota\w+,? (?:sendo|foi)? ?(?:o \w+ )?$", bloco[max(0, r.start() - 70):r.start()])
            if not re.search(r"discus", volta) and not previo and not nominal and not re.search(r"votos|contr\w+", r["q"]):
                continue
            turno = re.search(r"em (\w+)(?: e (\w+))? discus", volta)
            turno = " e ".join(x for x in turno.groups() if x) if turno and turno.start() < 70 else previo[1] if previo else ""
            turno = re.sub(r"^t?.?.?nica$", "unica", turno)  # "túnica", "umca": erro do OCR
            item = {"sobre": sobre, "tipo": c[1], "numero": str(int(c[2].replace(".", ""))), "ano": c[3], "r": r["r"], "como": volta if "contr" in volta or "absten" in volta or "votos" in volta else r["q"],
                    "turno": turno, "nominal": nominal[1] if nominal else "", "ini": c.end(), "pos": c.end() + r.start()}
            disputa = lambda x: bool(x["nominal"] or re.search(r"contr\w+|absten|abdic", x["como"]))
            if turno not in achados or (disputa(item) and not disputa(achados[turno])):
                achados[turno] = item
        out += achados.values()
    return out

NUM = {k: v for v, k in enumerate("um dois tres quatro cinco seis sete oito nove dez onze doze treze quatorze quinze".split(), 1)}

def votos_de(x, pr, vs):
    """Voto de cada um: chamada nominal quando a ata traz; senão, unanimidade "por todos presentes" ou os nomes citados."""
    presentes = [n for n in pr["presentes"]]
    voto = {v["nome"]: "ausente" for v in vs if v["nome"] in pr["ausentes"]}
    aviso = ""
    if x["nominal"]:
        for ped in re.split(r"[;,]| e (?=\w+ \w+ ?[-—–])", x["nominal"]):
            m = re.search(r"(favorav|rejeit|contr|abst)", ped)
            nome = achar(ped[:m.start()], vs) if m else []
            if nome:
                voto[nome[0]] = {"favorav": "favor", "abst": "abstencao"}.get(m[1], "contra")
        for n in presentes:
            voto.setdefault(n, "presidiu" if n == pr["preside"] else "naoVotou")
        return voto, aviso
    q = re.split(r"\. (?=[a-z])", x["como"])[0] if not re.search(r"^p\w+ \w+ votos", x["como"]) else x["como"]
    contra = abst = []
    m = re.search(r"votos? contr\w+(.*)", q)
    if m:
        resto = re.split(r"absten|abdic|absteve", m[1])
        contra = achar(resto[0], vs)
        abst = achar(resto[1], vs) if len(resto) > 1 else []
        if not contra:
            return {**voto, **{n: "naoVotou" for n in presentes}}, "a ata cita voto contrário, mas o nome não foi reconhecido"
    elif re.search(r"absten|abdic|absteve", q):
        abst = achar(re.split(r"absten|abdic|absteve", q)[1], vs)
    for n in presentes:
        voto[n] = "contra" if n in contra else "abstencao" if n in abst else "presidiu" if n == pr["preside"] else "favor"
    tot = re.search(r"p\w+ (\w+) votos fav", q)
    if tot:  # a ata dá o número: se não bate com os presentes, não atribui voto a favor a quem não foi citado
        dito = int(tot[1]) if tot[1].isdigit() else NUM.get(tot[1], 0)
        if dito != sum(v == "favor" for v in voto.values()):
            voto = {n: ("naoVotou" if v == "favor" else v) for n, v in voto.items()}
            aviso = f"a ata informa {dito} votos a favor, sem dizer de quem"
    return voto, aviso

def data_documento(t, site):
    """A Câmara às vezes publica a ata de outra reunião no lugar certo da lista: vale a data escrita no documento."""
    m = re.search(r"\(\s*(\d\d?)\s*[-/.]\s*(\d\d?)\s*[-/.]\s*(20\d\d)\s*\)", t[:4000])
    try:
        return datetime.date(int(m[3]), int(m[2]), int(m[1])).strftime("%d/%m/%Y") if m else site
    except ValueError:
        return site

TIPOS = [("indica", "INDICAÇÃO"), ("requerimento", "REQUERIMENTO"), ("moc", "MOÇÃO"), ("menc", "MENÇÃO HONROSA")]
ROTULO = {"projeto de emenda a lei organica": "Proposta de Emenda à Lei Orgânica", "projeto de resolucao": "Projeto de Resolução",
          "indicacao": "Indicação", "mocao": "Moção", "mencao": "Menção"}

def rotulo(tipo):
    t = re.sub(r"\s+", " ", sa(tipo)).strip()
    if "organica" in t:
        return ROTULO["projeto de emenda a lei organica"]
    if t in ROTULO:
        return ROTULO[t]
    pequenas = {"de", "da", "do", "a"}
    r = " ".join(w if w in pequenas else w.capitalize() for w in t.split())
    for a, b in (("Resolucao", "Resolução"), ("Mocao", "Moção"), ("Reconhecime", "Reconhecimento"), ("Repudio", "Repúdio"), ("Substititivo", "Substitutivo"), ("Indicacao", "Indicação"), ("Projeto de Lei Ordinaria", "Projeto de Lei")):
        r = r.replace(a, b)
    return re.sub(r"^Projeto de Lei Projeto de Lei", "Projeto de Lei", r)

def conferidas():
    """Votações divididas ou nominais lidas uma a uma na ata (coletor/mariana_conferidas.json). Valem no lugar da leitura automática."""
    arq = os.path.join(AQUI, "mariana_conferidas.json")
    return json.load(open(arq, encoding="utf-8")) if os.path.exists(arq) else []

DIVIDIDA = re.compile(r"(apr[a-z]{1,3}ad\w*|rejeitad\w*|reprovad\w*|mantid\w|derrubad\w)[^.]{0,120}?(contrari|absten|absteve|abdic|voto favoravel d)|(?:reprovad|rejeitad)\w* (?:por|com|em) |votacao nominal")

def montar(vs, listas, atas):
    hoje = datetime.date.today()
    por_apelido = {sa(v["apelido"]): v["nome"] for v in vs}
    nome_de = lambda a: por_apelido.get(sa(a), a)
    def data_ok(x):
        try:
            d = datetime.datetime.strptime(x["data"], "%d/%m/%Y").date()
        except ValueError:
            return f"01/01/{x['ano']}"
        if d.year != int(x["ano"]) and (d - hoje).days > 60:  # ano digitado errado no cadastro ("18/12/2027")
            d = d.replace(year=int(x["ano"]))
        return d.strftime("%d/%m/%Y")
    props, projs, vistos, materia = [], [], set(), {}
    for grupo, itens in listas.items():
        for url, x in itens.items():
            t = re.split(r"\s+N[º°o]", x["titulo"])[0]
            slug = url.rstrip("/").split("/")[-1]
            if slug in vistos:
                continue
            vistos.add(slug)
            aut = [nome_de(a) for a in x["autores"]]
            if x["autoria_tipo"] in ("Prefeito Municipal", "Poder Executivo"):
                aut = [f"Prefeito {a}" for a in aut] or ["Prefeito"]
            elif x["autoria_tipo"] == "Mesa Diretora":
                aut = ["Mesa Diretora"]
            tipo = next((r for k, r in TIPOS if sa(t).startswith(k)), None)
            base = {"numero": x["numero"], "ano": x["ano"], "autoria": aut[0] if aut else "", "coautores": aut[1:], "url": url}
            if tipo:
                props.append({"id": slug, "texto": x["ementa"], "texto_completo": x["ementa"] or x["titulo"], "tipo": tipo, "data": data_ok(x),
                              "destinatario": "", "eventos": [], **base})
            else:
                projs.append({"cod": slug, "data_recebimento": data_ok(x), "tipo": rotulo(t), "assunto": x["ementa"], "situacao": "", **base})
            fam = "projeto" if not tipo else sa(tipo)[:6]
            materia.setdefault((fam, "substitu" in sa(t), "complementar" in sa(t), x["numero"], x["ano"]), (slug, x["ementa"], url))
    reunioes, votacoes, usadas, sem_unanimidade = [], [], {}, []
    id_de = {v["nome"]: v["id"] for v in vs}
    supl, feitas = C.get("suplentes", []), conferidas()
    todos = vs + [{"nome": n, "apelido": a, "id": f"{n} (suplente)"} for n, a in supl]
    id_de.update({v["nome"]: v["id"] for v in todos})
    for a in sorted(atas, key=lambda a: (a["data"][6:], a["data"][3:5], a["data"][:2])):
        try:
            original = re.sub(r"\s+", " ", unicodedata.normalize("NFC", texto_ata(a)))
        except Exception as e:
            print(f"AVISO: ata {a['slug']} não lida ({e})")
            continue
        t = sa(original)
        if len(t) != len(original):
            original = t
        data = data_documento(t, a["data"])
        ordinal = re.search(r"ata d\w (.{5,60}?) r?eal[il]", t[:3000])
        extra = "extraord" in (ordinal[1] if ordinal else a["slug"])
        if (data, extra) in usadas:
            print(f"AVISO: o site publica em {a['data']} a mesma ata de {data}; a de {a['data']} fica de fora")
            continue
        usadas[(data, extra)] = a["slug"]
        pr = presenca(t, todos)
        if not pr:
            print(f"AVISO: presença não reconhecida na ata de {data}")
            continue
        if pr["preside"] and pr["preside"] not in pr["presentes"]:
            pr["presentes"].append(pr["preside"])
            pr["sem_citacao"] = [n for n in pr["sem_citacao"] if n != pr["preside"]]
        tem_suplente = any(n in pr["presentes"] for n, _ in supl)
        falta = [n for n in pr["sem_citacao"] if n not in [s for s, _ in supl]]
        if falta and not tem_suplente:
            print(f"AVISO: ata de {data} não cita: {', '.join(falta)} (não conta como falta)")
        if data != a["data"]:
            print(f"AVISO: ata publicada em {a['data']} é da reunião de {data}")
        nome = a["nome"] if data == a["data"] else ("Sessão " + (ordinal[1].replace("reuniao", "").strip() if ordinal else ""))
        reunioes.append({"data": data, "data_site": a["data"] if data != a["data"] else None, "nome": nome, "url": a["link"],
                         "ausentes": {n: pr["justificada"] for n in pr["ausentes"] if n in id_de and "(suplente)" not in id_de[n]},
                         "presentes": len(pr["presentes"]), "texto": ""})
        manuais = [m for m in feitas if m["data"] == data and (m.get("extra", extra) == extra)]
        n_div = len(DIVIDIDA.findall(t))
        if n_div and not manuais:
            print(f"CONFERIR: a ata de {data} tem votação dividida ou nominal ainda não conferida à mão")
        for m in manuais:
            if m.get("ignorar"):
                continue
            voto = {n: "ausente" for n in pr["ausentes"] if n in id_de}
            nomes = {sa(v["apelido"]): v["nome"] for v in todos}
            for k in ("favor", "contra", "abstencao", "naoVotou"):
                voto.update({nomes[sa(n)]: k for n in m.get(k, []) if n != "*"})
            for n in pr["presentes"]:
                if n not in voto:
                    voto[n] = "presidiu" if n == pr["preside"] else next((k for k in ("favor", "contra") if "*" in m.get(k, [])), "naoVotou")
            tot = {k: 0 for k in ("favor", "contra", "abstencao", "impedido", "naoExigido", "naoVotou", "ausente", "presidiu")}
            for v in voto.values():
                tot[v] += 1
            tot.update(m.get("totais", {}))
            mat = materia.get(tuple(m["materia"])) if m.get("materia") else None
            votacoes.append({"id": mat[0] if mat else f"ata-{data[6:]}{data[3:5]}{data[:2]}-{len(votacoes)}", "link": "projeto", "titulo": m["titulo"], "ementa": m.get("ementa") or (mat[1][:320] if mat else ""),
                             "sessao": nome, "data": data, "turno": m.get("turno", ""), "resultado": m["resultado"], "observacao": m.get("obs"), "secreta": False,
                             "nominal": bool(m.get("nominal")), "conferida": True, "totais": tot, "votos": [{"vereador": id_de[n], "voto": v} for n, v in voto.items()], "url": a["link"]})
        for x in votacoes_ata(t, todos):
            if not DESDE - 4 <= int(x["ano"]) <= int(data[6:]):  # "2076": erro do OCR
                x["ano"] = data[6:]
            dividida = bool(re.search(r"contrari|absten|abdic|reprov|rejeit", x["r"] + x["como"]) or x["nominal"])
            if x["numero"] == "0":  # número ilegível no OCR
                continue
            if dividida:  # só entra depois de conferida à mão
                continue
            if "nimidade" not in x["como"]:  # a ata não diz como foi: não atribuímos voto a ninguém
                sem_unanimidade.append(f"{x['tipo']} {x['numero']}/{x['ano']} em {data}")
                continue
            if any(f"{m['titulo']} {m.get('ementa', '')}".find(f"{x['numero']}/{x['ano']}") >= 0 and "veto" in m["titulo"].lower() for m in manuais):
                continue
            voto, aviso = votos_de(x, pr, todos)
            fam = "projeto" if re.match(r"proj|prop", x["tipo"]) else x["tipo"][:6]
            chave = (fam, "substitu" in x["tipo"], "complementar" in x["tipo"], x["numero"], x["ano"])
            mat = materia.get(chave) or materia.get((fam, not chave[1], *chave[2:]))
            if x["sobre"]:
                mat = (f"{x['sobre'].strip().lower().replace(' ', '-')}-{x['numero']}-{x['ano']}", (mat or ("", "", ""))[1], a["link"])
            if not mat:
                aspas = re.search(r"[\"“'‘](.{20,600}?)[\"”’]", original[x["ini"]:x["ini"] + 900])
                mat = (f"{fam}-{x['numero']}-{x['ano']}", aspas[1] if aspas else "", a["link"])
            tot = {k: 0 for k in ("favor", "contra", "abstencao", "impedido", "naoExigido", "naoVotou", "ausente", "presidiu")}
            for v in voto.values():
                tot[v] += 1
            if aviso.startswith("a ata informa"):
                tot["favor"] = int(re.search(r"\d+", aviso)[0])
            ruim = x["r"].startswith(("reprov", "rejeit", "derrub"))
            una = not tot["contra"] and not tot["abstencao"] and "nimidade" in x["como"] or (x["nominal"] and not tot["contra"] and not tot["abstencao"])
            votacoes.append({"id": mat[0], "link": "projeto", "titulo": f"{x['sobre']}{rotulo(x['tipo'])} {x['numero']}/{x['ano']}", "ementa": mat[1] if len(mat[1]) <= 320 else mat[1][:320].rsplit(" ", 1)[0] + "…", "sessao": nome,
                             "data": data, "turno": x["turno"], "resultado": ("Rejeitado" if ruim else "Aprovado") + (" por unanimidade" if una else "") +
                             (f", em {x['turno'].replace('unica', 'única')} discussão" if x["turno"] else ""),
                             "observacao": aviso or None, "secreta": False, "nominal": bool(x["nominal"]), "totais": tot,
                             "votos": [{"vereador": id_de[n], "voto": v} for n, v in voto.items()], "url": a["link"],
                             "trecho": original[max(0, x["pos"] - 60):x["pos"] + 260]})
    if sem_unanimidade:
        print(f"AVISO: {len(sem_unanimidade)} aprovações sem dizer se foi por unanimidade (fora da lista): " + "; ".join(sem_unanimidade[:8]))
    return props, projs, votacoes, reunioes

def main(saida, coletar=True):
    if coletar:
        vs, listas, atas = vereadores(), propostas(), lista_atas()
    else:  # só remonta com o que já está em dados/ (testes)
        ler = lambda n: json.load(open(os.path.join(BASE, n), encoding="utf-8"))
        vs, listas, atas = ler("vereadores.json"), ler("listas.json"), ler("atas.json")
    if coletar:
        json.dump(vs, open(os.path.join(BASE, "vereadores.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    props, projs, votacoes, reunioes = montar(vs, listas, atas)
    assert len(vs) >= C["min_vereadores"], "menos vereadores que o esperado"
    assert len(props) >= C["min_props"] and len(projs) >= C["min_projetos"], "poucas propostas: coleta suspeita"
    dados = {"coletado_em": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "fonte": SITE,
             "vereadores": vs, "proposicoes": props, "projetos": projs, "votacoes": votacoes}
    os.makedirs(os.path.dirname(os.path.abspath(saida)), exist_ok=True)
    json.dump(dados, open(saida, "w", encoding="utf-8"), ensure_ascii=False)
    json.dump({"reunioes": reunioes}, open(os.path.join(os.path.dirname(os.path.abspath(saida)), "ausencias.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print(f"ok: {len(vs)} vereadores, {len(props)} proposições, {len(projs)} projetos, {len(votacoes)} votações, {len(reunioes)} atas")

if __name__ == "__main__":
    main(sys.argv[1], "--sem-coleta" not in sys.argv)
