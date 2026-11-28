"""
Teste de injeção de falhas (mutação) sobre o grafo de conhecimento do TEAjuda.

Cada mutação altera uma cópia do grafo gerado (saida/grafo_conhecimento.ttl)
para introduzir um erro conhecido. O teste verifica se o erro é detectado:
  - pela validação SHACL (shapes.ttl), ou
  - pela conferência SPARQL x motor de regras (para erros que a SHACL não cobre),
  - pela verificação da base (motor_regras.validate_knowledge_base) para erros na base.

Uso (na pasta "grafo de conhecimento", depois de rodar o gerador):
    python teste_injecao_falhas.py
"""
import copy
import sys
from decimal import Decimal
from pathlib import Path

from pyshacl import validate
from rdflib import Graph, Literal, RDF, URIRef, XSD

PASTA = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent
sys.path.insert(0, str(PASTA))
sys.path.insert(0, str(PASTA.parent))
import gerar_grafo_conhecimento as ger  # noqa: E402
import motor_regras as motor  # noqa: E402

TCC, INST = ger.TCC, ger.INST
BASE = Graph().parse(PASTA / "saida" / "grafo_conhecimento.ttl", format="turtle")
SHAPES = Graph().parse(PASTA / "shapes.ttl", format="turtle")


def shacl(g):
    conforme, rg, _ = validate(g, shacl_graph=SHAPES, inference="rdfs", allow_warnings=True)
    msgs = {str(o) for o in rg.objects(None, URIRef("http://www.w3.org/ns/shacl#resultMessage"))}
    return conforme, msgs


def set1(g, s, p, o):
    g.remove((s, p, None))
    g.add((s, p, o))


def dec(x):
    return Literal(Decimal(str(x)), datatype=XSD.decimal)


# ------------------------------------------------------------------ mutações
def m_remove_inc(g):
    g.remove((INST.inc_P005_PR01, None, None))
    g.remove((None, None, INST.inc_P005_PR01))


def m_inc_facilitacao(g):
    # P001: inventa uma inconsistência sobre uma relação de facilitação (FA02)
    i = INST.inc_P001_FA02
    g.add((i, RDF.type, TCC.Inconsistencia))
    g.add((i, TCC.inconsistenciaDe, INST.pessoa_P001))
    g.add((i, TCC.avaliacaoOrigem, INST.aval_P001_MO03))
    g.add((i, TCC.avaliacaoDestino, INST.aval_P001_AC08))
    g.add((i, TCC.violaRelacao, INST.rel_FA02))
    g.add((i, TCC.severidade, Literal("Alta")))


def m_severidade(g):
    atual = str(g.value(INST.inc_P005_PR01, TCC.severidade))
    set1(g, INST.inc_P005_PR01, TCC.severidade,
         Literal("Moderada" if atual == "Alta" else "Alta"))


def m_idade_invertida(g):
    # PR15: Equilíbrio estático -> Locomoção geral; origem passa a surgir depois
    origem = g.value(INST.rel_PR15, TCC.origem)
    set1(g, origem, TCC.idadeInicialIPO, Literal(5, datatype=XSD.integer))


def m_dois_tipos(g):
    g.add((INST.rel_PR01, RDF.type, TCC.Facilitacao))


def m_item_ipo(g):
    h = g.value(INST.rel_PR01, TCC.origem)
    g.add((h, TCC.itemIPO, Literal("M32 0-1")))


def m_par_duplicado(g):
    r = INST.rel_DUP
    for p, o in g.predicate_objects(INST.rel_FA01):
        g.add((r, p, o))


def m_auto_relacao(g):
    set1(g, INST.rel_FA01, TCC.destino, g.value(INST.rel_FA01, TCC.origem))


def m_peso_fora(g):
    set1(g, INST.rel_PR01, TCC.pesoIndireto, dec("1.5"))


def m_nivel_enum(g):
    set1(g, INST.aval_P001_AC01, TCC.nivel, Literal("Médio"))


def m_dois_prontuarios(g):
    pr = INST.prontuario_extra
    g.add((pr, RDF.type, TCC.Prontuario))
    g.add((pr, TCC.identificador, Literal("PR-EXTRA")))
    g.add((pr, TCC.registra, INST.pessoa_P001))


def m_abaixo_limiar(g):
    # recomendação específica com pontuação abaixo de 15%
    rec = next(r for r in g.subjects(RDF.type, TCC.Recomendacao)
               if str(r).startswith(str(INST.rec_P005)) and
               g.value(r, TCC.recomenda) != INST[ger.ID_TRAT[motor.INTEGRADA]]
               and float(g.value(r, TCC.pontuacao)) < 0.9)
    set1(g, rec, TCC.pontuacao, dec("0.10"))


def m_integrada_sem_req(g):
    # remove uma das recomendações específicas que sustentam a integrada de P005
    integ = INST[ger.ID_TRAT[motor.INTEGRADA]]
    alvo = next(r for r in g.subjects(TCC.destinadaA, INST.pessoa_P005)
                if g.value(r, TCC.recomenda) != integ)
    g.remove((alvo, None, None))


def m_outra_pessoa(g):
    g.add((INST.rec_P001_1, TCC.baseadaEm, INST.aval_P002_AC01))


def m_sem_dificuldade(g):
    # P001: baseia a recomendação em uma avaliação "Alto"
    alto = next(a for a in g.subjects(TCC.pertenceA, INST.pessoa_P001)
                if str(g.value(a, TCC.nivel)) == "Alto")
    g.add((INST.rec_P001_1, TCC.baseadaEm, alto))


def m_pontuacao_maior_1(g):
    set1(g, INST.rec_P001_1, TCC.pontuacao, dec("1.2"))


def m_conhecimento_sem_esp(g):
    k = next(g.subjects(RDF.type, TCC.ConhecimentoSimples))
    g.remove((None, TCC.aplica, k))


def m_composto_um_req(g):
    k = next(g.subjects(RDF.type, TCC.ConhecimentoComposto))
    reqs = list(g.objects(k, TCC.requer))
    for r in reqs[1:]:
        g.remove((k, TCC.requer, r))


def m_hab_dois_dominios(g):
    h = g.value(INST.rel_PR01, TCC.origem)  # Preensão (motora)
    g.add((h, RDF.type, TCC.HabilidadeAutocuidado))


def m_avaliacao_alterada(g):
    # muda uma resposta no grafo sem refazer recomendação: só a conferência
    # SPARQL x motor deve acusar (a SHACL não recalcula pontuações)
    a = INST.aval_P001_AC01
    novo = "Alto" if str(g.value(a, TCC.nivel)) != "Alto" else "Baixo"
    set1(g, a, TCC.nivel, Literal(novo))


def m_peso_alterado(g):
    set1(g, INST.rel_CO01, TCC.pesoIndireto, dec("0.25"))


MUTACOES_GRAFO = [
    ("Inconsistência registrada é apagada (P005, PR01)", m_remove_inc),
    ("Inconsistência inventada sobre uma facilitação (P001, FA02)", m_inc_facilitacao),
    ("Severidade de inconsistência trocada (P005, PR01)", m_severidade),
    ("Pré-requisito com idade de início posterior à do destino (PR15)", m_idade_invertida),
    ("Relação com dois tipos (PR01 também facilitação)", m_dois_tipos),
    ("Item do IPO fora do formato", m_item_ipo),
    ("Duas relações para o mesmo par de habilidades (cópia de FA01)", m_par_duplicado),
    ("Relação de uma habilidade com ela mesma (FA01)", m_auto_relacao),
    ("Peso indireto maior que 1 (PR01)", m_peso_fora),
    ("Nível de desempenho fora do tipo enumerado", m_nivel_enum),
    ("Pessoa com dois prontuários (P001)", m_dois_prontuarios),
    ("Recomendação específica com pontuação abaixo do limiar (P005)", m_abaixo_limiar),
    ("Intervenção integrada sem áreas específicas suficientes (P005)", m_integrada_sem_req),
    ("Recomendação baseada em avaliação de outra pessoa", m_outra_pessoa),
    ("Recomendação baseada em avaliação sem dificuldade", m_sem_dificuldade),
    ("Pontuação maior que 100%", m_pontuacao_maior_1),
    ("Conhecimento sem especialista", m_conhecimento_sem_esp),
    ("Conhecimento composto com um só conhecimento requerido", m_composto_um_req),
    ("Habilidade nos dois domínios (Preensão)", m_hab_dois_dominios),
    ("Resposta alterada no grafo sem recalcular a recomendação (P001, AC01)", m_avaliacao_alterada),
    ("Peso indireto alterado (CO01: 0,5 para 0,25)", m_peso_alterado),
]


def sparql_diverge(g):
    """Compara a conferência SPARQL com as recomendações e inconsistências
    gravadas no grafo (e não com o motor, para que só o grafo seja usado)."""
    calc = ger.conferir_por_sparql(g)
    gravadas = {}
    for rec in g.subjects(RDF.type, TCC.Recomendacao):
        pid = str(g.value(rec, TCC.destinadaA)).split("_")[-1]
        t = str(g.value(rec, TCC.recomenda)).split("#")[-1]
        gravadas[(pid, t)] = float(g.value(rec, TCC.pontuacao))
    div = 0
    for (pid, t), (score, ind) in calc.items():
        if ind != ((pid, t) in gravadas):
            div += 1
        elif ind and abs(score - gravadas[(pid, t)]) > 1e-3:
            div += 1
    inc_calc = {(str(r.pessoa), str(r.rel), str(r.sev))
                for r in g.query(ger.SPARQL_INCONSISTENCIAS)}
    inc_grav = {(str(g.value(i, TCC.inconsistenciaDe)), str(g.value(i, TCC.violaRelacao)),
                 str(g.value(i, TCC.severidade)))
                for i in g.subjects(RDF.type, TCC.Inconsistencia)}
    return div + len(inc_calc ^ inc_grav)


# ------------------------------------------------- mutações na base (CSV)
def base_mutada(f):
    rels = copy.deepcopy(motor.RELATIONS)
    f(rels)
    original = motor.RELATIONS
    motor.RELATIONS = rels
    try:
        return motor.validate_knowledge_base()
    finally:
        motor.RELATIONS = original


def b_ciclo(rels):
    # Locomoção geral -> Equilíbrio estático fecha ciclo com PR15
    rels.append({**rels[0], "id": "PRX", "tipo": "PreRequisito",
                 "origem": "Locomoção geral", "destino": "Equilíbrio estático"})


def b_id_repetido(rels):
    rels.append({**rels[1], "id": rels[0]["id"], "origem": "Saltos",
                 "destino": "Brinquedos de parque"})


def b_par_repetido(rels):
    rels.append({**rels[0], "id": "PRX"})


def b_auto(rels):
    rels.append({**rels[0], "id": "PRX", "destino": rels[0]["origem"]})


def b_idade(rels):
    # Escrita (destino de PR07) como pré-requisito de Preensão
    rels.append({**rels[0], "id": "PRX", "tipo": "PreRequisito",
                 "origem": "Escrita, cópia de letras e desenho", "destino": "Preensão"})


MUTACOES_BASE = [
    ("Ciclo de pré-requisitos (Locomoção geral → Equilíbrio estático)", b_ciclo),
    ("Identificador de relação repetido", b_id_repetido),
    ("Par de habilidades repetido", b_par_repetido),
    ("Relação de uma habilidade com ela mesma", b_auto),
    ("Pré-requisito com idade de início posterior à do destino", b_idade),
]


def main():
    ok_base, _ = shacl(BASE)
    print(f"Grafo original: SHACL conforme = {ok_base}; "
          f"divergências SPARQL = {sparql_diverge(BASE)}; "
          f"problemas na base = {len(motor.validate_knowledge_base())}\n")
    print("== Mutações no grafo ==")
    detect = 0
    linhas = []
    for nome, f in MUTACOES_GRAFO:
        g = Graph()
        for t in BASE:
            g.add(t)
        f(g)
        conforme, msgs = shacl(g)
        div = sparql_diverge(g)
        por = []
        if not conforme:
            por.append("SHACL")
        if div:
            por.append("SPARQL")
        detect += bool(por)
        linhas.append((nome, "+".join(por) or "NÃO DETECTADA", sorted(msgs)[:2]))
        print(f"- {nome}: {'+'.join(por) or 'NÃO DETECTADA'}")
        for m in sorted(msgs)[:2]:
            print(f"      {m}")
    print(f"\nDetectadas: {detect}/{len(MUTACOES_GRAFO)}\n")
    print("== Mutações na base de conhecimento (validate_knowledge_base) ==")
    db = 0
    for nome, f in MUTACOES_BASE:
        probs = base_mutada(f)
        db += bool(probs)
        print(f"- {nome}: {'detectada' if probs else 'NÃO DETECTADA'}"
              + (f"  ({probs[0]})" if probs else ""))
    print(f"\nDetectadas: {db}/{len(MUTACOES_BASE)}")


if __name__ == "__main__":
    main()
