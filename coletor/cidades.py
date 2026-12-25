"""Configuração de cada município acompanhado pelo Radar.
A cidade é escolhida pela variável de ambiente CIDADE (padrão: Morada Nova de Minas).
Morada Nova continua com os dados em dados/ e a página na raiz do site;
as outras ficam em dados/<slug>/ e _site/<slug>/."""
import os

CIDADES = {
    "morada-nova-de-minas": {
        "nome": "Morada Nova de Minas",
        "ibge": "3143500",
        "camara": "https://camaramoradanova.mg.gov.br",
        "cdn": 2433,
        "desde": None,  # coleta completa (histórico já existente)
        "intro": "Município da região central de Minas Gerais, às margens da represa de Três Marias.",
        "telefones_id": "1330857165",
        "balsas": "https://www.moradanova.mg.gov.br/detalhe-da-materia/info/atencao-confira-aqui-os-horarios-de-travessia-das-balsas-atualizados/46834",
        "tilapia": True,
        "pagamentos": True,
        "guia": "https://radarmnm.ironguia.com/",
        "vereadores": 9, "min_vereadores": 9, "min_props": 100, "min_projetos": 50,
    },
    "abaete": {
        "nome": "Abaeté",
        "ibge": "3100203",
        "camara": "https://camaraabaete.mg.gov.br",
        "cdn": 1979,
        "desde": 2025,  # só a legislatura atual, para não sobrecarregar o servidor da Câmara
        "intro": "Município da região central de Minas Gerais, vizinho à represa de Três Marias.",
        "tilapia": False,
        "vereadores": 9, "min_vereadores": 9, "min_props": 20, "min_projetos": 5,
    },
    "tres-marias": {
        "nome": "Três Marias",
        "ibge": "3169356",
        "camara": "https://cmtresmarias.mg.gov.br",
        "cdn": 2047,
        "desde": 2025,
        "intro": "Município da região central de Minas Gerais, onde fica a usina e a barragem da represa de Três Marias.",
        "tilapia": True,
        "vereadores": 11, "min_vereadores": 11, "min_props": 20, "min_projetos": 5,
    },
    "paineiras": {
        "nome": "Paineiras",
        "ibge": "3146404",
        "camara": "https://paineiras.cam.mg.gov.br",
        "coletor": "upfiles",
        "desde": 2025,
        "vereadores": 9, "min_vereadores": 9,
        "intro": "Município da região central de Minas Gerais, na região da represa de Três Marias.",
        "tilapia": True,
    },
    "biquinhas": {
        "nome": "Biquinhas",
        "ibge": "3107000",
        "camara": "https://camarabiquinhas.mg.gov.br",
        "sem_camara": "O site da Câmara de Biquinhas bloqueia o acesso automático, então o Radar não consegue ler propostas, votos e atas. Por enquanto, esta página mostra só as contas e os números da cidade.",
        "intro": "Município da região central de Minas Gerais, na região da represa de Três Marias.",
        "tilapia": True,
    },
    "brumadinho": {
        "nome": "Brumadinho",
        "ibge": "3109006",
        "camara": "https://www.cmbrumadinho.mg.gov.br",
        "sem_camara": "O site da Câmara de Brumadinho recusa o acesso de fora do Brasil, e o robô do Radar roda fora do país. Por enquanto, esta página mostra só as contas e os números da cidade.",
        "intro": "Município da Região Metropolitana de Belo Horizonte, no vale do rio Paraopeba.",
        "tilapia": False,
        "grupo": "brumadinho",
    },
    "luz": {
        "nome": "Luz",
        "ibge": "3138807",
        "camara": "https://sapl.luz.mg.leg.br",
        "coletor": "sapl",
        "desde": 2025,
        "intro": "Município do Centro-Oeste de Minas Gerais, no vale do rio São Francisco.",
        "tilapia": False,
        "grupo": "luz",
        "sapl_data_da_sessao": True,  # o voto costuma ser digitado no dia seguinte: vale a data da sessão
        "vereadores": 9, "min_vereadores": 9, "min_props": 20, "min_projetos": 5,
    },
    "chapada-gaucha": {
        "nome": "Chapada Gaúcha",
        "ibge": "3116159",
        "camara": "https://sapl.chapadagaucha.mg.leg.br",
        "coletor": "sapl",
        "desde": 2025,
        "intro": "Município do Norte de Minas Gerais.",
        "tilapia": False,
        "grupo": "chapada-gaucha",
        "vereadores": 9, "min_vereadores": 9, "min_props": 20, "min_projetos": 5,
        # cadastro próprio desta Câmara no SAPL
        "sapl_proposicoes": {"INDIC": "INDICAÇÃO", "MOÇÃO": "MOÇÃO", "REQUE": "REQUERIMENTO"},
        "sapl_projetos": {"PLORD": "Projeto de Lei", "PLCOM": "Projeto de Lei Complementar", "PRERS": "Projeto de Resolução",
                          "PDLEG": "Projeto de Decreto Legislativo"},
        "sapl_sessoes": (1, 2),
        "sapl_encerra_por_data": True,
        "sapl_presidente_nao_vota": True,
        "sapl_conta_coautores": True,  # proposta assinada por vários conta para cada um
        "sapl_data_da_sessao": True,  # votos são digitados dias depois: vale a data da sessão
        # justificativas lidas em plenário (conferidas na ata) que a Câmara não lançou no SAPL: (sessão, vereador)
        "sapl_justificadas_em_ata": {(114, 4), (122, 17), (134, 7)},
    },
    "mariana": {
        "nome": "Mariana",
        "ibge": "3140001",
        "camara": "https://www.camarademariana.mg.gov.br",
        "coletor": "mariana",  # portal próprio; presença e votos lidos nas atas
        "desde": 2025,
        "intro": "Município da Região dos Inconfidentes, em Minas Gerais, primeira cidade e primeira capital do estado.",
        "tilapia": False,
        "grupo": "mariana",
        "votos_das_atas": True,
        "avisos_fonte": "O site da Câmara publicou, em 11/05, 24/08 e 31/08/2026, atas de outras reuniões, e o arquivo da ata de 09/02/2026 não abre: essas quatro sessões ficam fora da conta. A numeração das propostas tem falhas porque algumas não estão no site da Câmara. Em 5 das 61 sessões com lista de presença no site, a lista não coincide com a ata; aqui vale a ata.",
        "lugares_exatos": True,
        "partes": True,  # milhares de indicações: textos em arquivos separados
        "sapl_conta_coautores": True,
        "suplentes": [("Gilberto Mateus Pereira", "Tikim")],  # assumiu durante a licença de um titular
        "siconfi_completo": True,  # mais de 50 mil habitantes
        "vereadores": 15, "min_vereadores": 15, "min_props": 1000, "min_projetos": 100,
    },
}
PADRAO = "morada-nova-de-minas"
# grupos de comparação (índices de desenvolvimento): código IBGE -> nome
GRUPOS = {
    "represa": {"titulo": "cidades da região da represa de Três Marias", "cidades": {
        "3143500": "Morada Nova de Minas", "3169356": "Três Marias", "3100203": "Abaeté", "3125705": "Felixlândia",
        "3107000": "Biquinhas", "3146404": "Paineiras", "3161700": "São Gonçalo do Abaeté", "3152006": "Pompéu",
        "3115607": "Cedro do Abaeté", "3153707": "Quartel Geral"}},
    "luz": {"titulo": "cidades: Luz e as vizinhas", "cidades": {
        "3138807": "Luz", "3104205": "Arcos", "3105103": "Bambuí", "3107406": "Bom Despacho", "3119807": "Córrego Danta",
        "3123205": "Dores do Indaiá", "3124708": "Estrela do Indaiá", "3130309": "Iguatama", "3135308": "Japaraíba",
        "3137205": "Lagoa da Prata", "3142403": "Moema"}},
    "chapada-gaucha": {"titulo": "cidades: Chapada Gaúcha e as vizinhas de Minas", "cidades": {
        "3116159": "Chapada Gaúcha", "3104502": "Arinos", "3126208": "Formoso", "3135209": "Januária",
        "3150570": "Pintópolis", "3161106": "São Francisco", "3170529": "Urucuia"}},
    "mariana": {"titulo": "cidades: Mariana, as vizinhas e Itabirito", "cidades": {
        "3140001": "Mariana", "3100401": "Acaiaca", "3102308": "Alvinópolis", "3105707": "Barra Longa", "3115359": "Catas Altas", "3121704": "Diogo de Vasconcelos", "3131901": "Itabirito", "3146107": "Ouro Preto", "3150802": "Piranga", "3157203": "Santa Bárbara"}},
    "brumadinho": {"titulo": "cidades: Brumadinho e as vizinhas (sem a capital)", "cidades": {
        "3109006": "Brumadinho", "3106408": "Belo Vale", "3108107": "Bonfim", "3129806": "Ibirité", "3130101": "Igarapé",
        "3131901": "Itabirito", "3133709": "Itatiaiuçu", "3140159": "Mário Campos", "3142304": "Moeda", "3144805": "Nova Lima",
        "3155306": "Rio Manso", "3162922": "São Joaquim de Bicas", "3165537": "Sarzedo"}},
}
# ordem e selo no menu de cidades
MENU = [("morada-nova-de-minas", "completo"), ("abaete", "sem votos nominais"), ("tres-marias", "completo"),
        ("paineiras", "sem votos nominais"), ("biquinhas", "só contas"), ("brumadinho", "só contas"), ("luz", "completo"),
        ("chapada-gaucha", "completo"), ("mariana", "votos pelas atas")]

def slug():
    return os.environ.get("CIDADE") or PADRAO

def atual():
    s = slug()
    if s not in CIDADES:
        raise SystemExit(f"cidade desconhecida: {s}")
    return dict(CIDADES[s], slug=s)

C = atual()
