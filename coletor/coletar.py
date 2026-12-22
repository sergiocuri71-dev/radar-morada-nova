"""Coleta os dados oficiais da Câmara Municipal (Morada Nova de Minas, Abaeté e Três Marias)
pela API oficial de Dados Abertos da Syssolution (indicada pela Câmara em 18/12/2026;
documentação em <site da Câmara>/dadosabertos).
Gera data.json. Uso: python3 coletar.py saida/data.json"""
import json, os, re, sys, time, urllib.parse, urllib.request, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cidades import C, PADRAO

BASE = "https://api.syssolution.com.br"
SITE = C["camara"]
DESDE = C.get("desde")  # se definido, só coleta o que é deste ano em diante
# A API oficial identifica a Câmara pelo header sys-api-entidade (o domínio do site).
# Sem ele, as chamadas caem na proteção anti-robô (403), que barrou a coleta em 16/12/2026.
HEADERS = {"sys-api-entidade": urllib.parse.urlparse(SITE).netloc,
           "Origin": SITE, "Referer": SITE + "/",
           "User-Agent": "RadarMoradaNova/0.1 (projeto civico, coleta lenta)"}
PAUSA = 4.2  # segundos entre chamadas (limite oficial: 15 por minuto; acima disso vem 403)

# Nesse ritmo, buscar o detalhe de todas as proposições todo dia levaria ~40 min em Morada Nova,
# ~80 em Abaeté e ~60 em Três Marias, mais que o limite do robô. Por isso o texto e a tramitação já
# guardados em dados/ são reaproveitados. São buscados de novo: as proposições novas ou alteradas
# na lista, a tramitação das recentes e, em rodízio, uma parte das antigas (todas em RODIZIO dias).
DIAS_RECENTES = 45
RODIZIO = 30
ANTERIOR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dados",
                        "" if C["slug"] == PADRAO else C["slug"], "data.json")

def api(caminho, tentativas=5):
    for i in range(tentativas):
        try:
            req = urllib.request.Request(BASE + caminho, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=40) as r:
                dado = json.loads(r.read().decode("utf-8"))
            time.sleep(PAUSA)
            if isinstance(dado, str):  # a API às vezes devolve a mensagem de erro como texto JSON
                raise RuntimeError(dado)
            if isinstance(dado, dict) and str(dado.get("statusDescriptor", "")).startswith(("4", "5")):
                raise RuntimeError(dado["statusDescriptor"])
            return dado
        except Exception as e:
            if i == tentativas - 1:
                raise
            time.sleep(10 * (i + 1))

def ano_de(x):
    for k in ("ano",):
        if str(x.get(k) or "").isdigit():
            return int(x[k])
    m = re.search(r"(\d{4})", str(x.get("data") or x.get("data_recebimento") or ""))
    return int(m.group(1)) if m else 9999

def paginado(caminho_fmt):
    """Lê todas as páginas. Com DESDE, guarda só o que é recente e para quando
    uma página inteira já é anterior a DESDE (as listas vêm da mais nova para a mais antiga)."""
    itens, pg = [], 1
    while True:
        d = api(caminho_fmt.format(pg=pg))
        pagina = d.get("data") or []
        if DESDE:
            novos = [x for x in pagina if ano_de(x) >= DESDE]
            itens += novos
            if pagina and not novos:
                return itens
        else:
            itens += pagina
        if pg >= int(d.get("totalPaginas") or 1):
            return itens
        pg += 1

def anteriores():
    """Proposições da última coleta boa, por id (vazio na primeira coleta da cidade)."""
    try:
        with open(ANTERIOR, encoding="utf-8") as f:
            return {p["id"]: p for p in json.load(f)["proposicoes"]}
    except (OSError, ValueError, KeyError) as e:
        print(f"AVISO: sem coleta anterior para reaproveitar ({e}); buscando tudo")
        return {}

def recente(p, hoje):
    try:
        d = datetime.datetime.strptime(p.get("data") or "", "%d/%m/%Y").date()
    except ValueError:
        return True  # sem data confiável: busca de novo
    return (hoje - d).days <= DIAS_RECENTES

def detalhar(props, antes, hoje):
    """Completa cada proposição com o texto inteiro e a tramitação, reaproveitando o que não mudou."""
    textos = tramites = 0
    for p in props:
        a = antes.get(p["id"]) or {}
        igual = all(a.get(k) == v for k, v in p.items())  # mesma linha que na lista de antes
        rodizio = p["id"] % RODIZIO == hoje.toordinal() % RODIZIO
        if igual and a.get("texto_completo") and not rodizio:
            p["texto_completo"] = a["texto_completo"]
        else:
            det = api(f"/portal/proposicoes/{p['id']}")
            p["texto_completo"] = det.get("texto") or p.get("texto") or ""
            textos += 1
        if igual and a.get("eventos") and not rodizio and not recente(p, hoje):
            p["eventos"] = a["eventos"]
        else:
            ev = api(f"/portal/proposicoes/eventos/{p['id']}")
            p["eventos"] = ev.get("data") if isinstance(ev, dict) else ev
            tramites += 1
    print(f"{len(props)} proposições: {textos} textos e {tramites} tramitações buscados, o resto reaproveitado")

def main(saida):
    vereadores = api("/portal/vereadores/listar")["data"]
    for v in vereadores:
        perfil = api(f"/portal/vereadores/recuperar/{v['id']}")
        v["apelido"] = perfil.get("parlamentar")
        v["email"] = (perfil.get("email") or "").strip()  # contato publicado pela Câmara na ficha oficial
        v["telefone_gabinete"] = (perfil.get("telefone_gabinete") or "").strip()
        v["estatisticas"] = api(f"/portal/vereadores/estatisticas/{v['id']}")
    props = paginado("/portal/proposicoes/listar/100/{pg}/")
    detalhar(props, anteriores(), datetime.date.today())
    projetos = paginado("/portal/projeto/listar/100/{pg}/todos/todos/todos/todos/todos/todos")
    votacoes = []
    for aba in ("proposicoes", "projetos"):
        # sem barras no fim: "/100/1//" passou a devolver 404 (verificado em 22/12/2026)
        for x in paginado("/portal/votacoes/" + aba + "/100/{pg}"):
            x["aba"] = aba
            votacoes.append(x)
    dados = {
        "coletado_em": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "fonte": SITE,
        "vereadores": vereadores,
        "proposicoes": props,
        "votacoes": votacoes,
        "projetos": projetos,
    }
    # checagem mínima: não gravar coleta incompleta
    assert len(vereadores) >= C["min_vereadores"], "menos vereadores que o esperado"
    assert len(props) >= C["min_props"], "poucas proposições: coleta suspeita"
    assert len(projetos) >= C["min_projetos"], "poucos projetos: coleta suspeita"
    with open(saida, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False)
    print(f"ok: {len(vereadores)} vereadores, {len(props)} proposições, {len(projetos)} projetos, {len(votacoes)} votações")

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "data.json")
