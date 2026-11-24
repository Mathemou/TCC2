"""
Avaliação de usabilidade do protótipo com a System Usability Scale (SUS).

Instrumento: Brooke, J. (1996). SUS: a "quick and dirty" usability scale.
Versão em português do Brasil: Lourenço, D. F.; Carmona, E. V.; Lopes, M. H. B. M.
(2022). Tradução e adaptação transcultural da System Usability Scale para o
português do Brasil. Aquichan, 22(2), e2228. doi:10.5294/aqui.2022.22.2.8

Cálculo (Brooke, 1996)
----------------------
- Cada item é respondido de 1 (discordo totalmente) a 5 (concordo totalmente).
- Itens ímpares (positivos): contribuição = resposta - 1.
- Itens pares (negativos):   contribuição = 5 - resposta.
- Pontuação SUS = soma das contribuições × 2,5  (de 0 a 100).

Interpretação
-------------
- Média de referência: 68 (Sauro, 2011).
- Escala de adjetivos e aceitabilidade: Bangor, Kortum e Miller (2008, 2009).
"""

from __future__ import annotations

import csv
import io
import statistics
from datetime import datetime
from pathlib import Path

ARQUIVO_RESPOSTAS = Path(__file__).resolve().parent / "avaliacoes" / "respostas_sus.csv"

ITENS_SUS = [
    "Eu acho que gostaria de usar esse sistema frequentemente.",
    "Eu achei esse sistema desnecessariamente complexo.",
    "Eu achei esse sistema fácil de usar.",
    "Eu achei que precisaria de ajuda de uma pessoa técnica para ser capaz de usar esse sistema.",
    "Eu achei que as várias funções desse sistema foram bem integradas.",
    "Eu acho que o sistema apresenta muita inconsistência.",
    "Eu imagino que a maioria das pessoas pode aprender a usar esse sistema rapidamente.",
    "Eu achei esse sistema muito pesado para usar.",
    "Eu me senti muito seguro usando o sistema.",
    "Eu precisei aprender muitas coisas antes que pudesse utilizar esse sistema.",
]

ESCALA = {
    1: "Discordo totalmente",
    2: "Discordo",
    3: "Neutro",
    4: "Concordo",
    5: "Concordo totalmente",
}

PERFIS = [
    "Terapeuta ocupacional",
    "Fisioterapeuta",
    "Fonoaudiólogo(a)",
    "Psicólogo(a)",
    "Outro profissional de saúde",
    "Professor(a) / orientador(a)",
    "Estudante",
    "Outro",
]

# Faixas da escala de adjetivos (Bangor, Kortum e Miller, 2009).
FAIXAS_ADJETIVO = [
    (25.0, "Pior imaginável"),
    (39.0, "Ruim"),
    (52.0, "OK"),
    (73.0, "Bom"),
    (85.0, "Excelente"),
    (100.0, "Melhor imaginável"),
]

# Perguntas complementares sobre o formulário (NÃO fazem parte da SUS e não
# entram na pontuação).
ESCALA_QUANTIDADE = {
    1: "Muito poucas",
    2: "Poucas",
    3: "Adequada",
    4: "Muitas",
    5: "Excessivas",
}
PERGUNTA_QUANTIDADE = "O que você achou da quantidade de perguntas do formulário?"
PERGUNTA_COBERTURA = ("As habilidades do formulário cobrem de forma satisfatória "
                      "o desempenho do acompanhado em autocuidado e motricidade.")
PERGUNTA_SUGESTAO = ("Alguma habilidade está faltando, deveria ser dividida em "
                     "partes menores ou poderia ser agrupada com outra?")

CAMPOS = (["data_hora", "participante", "perfil"]
          + [f"q{i}" for i in range(1, 11)]
          + ["pontuacao_sus", "comentario",
             "quantidade_perguntas", "cobertura_habilidades",
             "sugestao_habilidades"])


def calcular_sus(respostas: list[int]) -> float:
    """Recebe as 10 respostas (1 a 5), na ordem dos itens, e devolve 0 a 100."""
    if len(respostas) != 10 or any(r not in ESCALA for r in respostas):
        raise ValueError("A SUS exige 10 respostas entre 1 e 5.")
    return sum(contribuicoes(respostas)) * 2.5


def contribuicoes(respostas: list[int]) -> list[int]:
    """Contribuição de cada item (0 a 4), já invertendo os itens pares."""
    return [(r - 1) if i % 2 == 0 else (5 - r) for i, r in enumerate(respostas)]


def adjetivo(pontuacao: float) -> str:
    for limite, rotulo in FAIXAS_ADJETIVO:
        if pontuacao <= limite:
            return rotulo
    return FAIXAS_ADJETIVO[-1][1]


def aceitabilidade(pontuacao: float) -> str:
    """Bangor, Kortum e Miller (2008)."""
    if pontuacao < 50:
        return "Não aceitável"
    if pontuacao <= 70:
        return "Marginal"
    return "Aceitável"


def _migrar_cabecalho() -> None:
    """Reescreve o CSV com as colunas atuais, se ele tiver sido criado com
    uma versão anterior (as colunas novas ficam em branco nas linhas antigas)."""
    if not ARQUIVO_RESPOSTAS.exists():
        return
    with open(ARQUIVO_RESPOSTAS, encoding="utf-8-sig", newline="") as f:
        leitor = csv.DictReader(f, delimiter=";")
        if leitor.fieldnames == CAMPOS:
            return
        linhas = list(leitor)
    with open(ARQUIVO_RESPOSTAS, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CAMPOS, delimiter=";",
                                restval="", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(linhas)


def salvar_resposta(participante: str, perfil: str, respostas: list[int],
                    comentario: str = "", quantidade: int | None = None,
                    cobertura: int | None = None, sugestao: str = "") -> dict:
    registro = {
        "data_hora": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "participante": participante.strip(),
        "perfil": perfil,
        **{f"q{i}": r for i, r in enumerate(respostas, start=1)},
        "pontuacao_sus": calcular_sus(respostas),
        "comentario": comentario.strip().replace("\n", " "),
        "quantidade_perguntas": quantidade if quantidade is not None else "",
        "cobertura_habilidades": cobertura if cobertura is not None else "",
        "sugestao_habilidades": sugestao.strip().replace("\n", " "),
    }
    ARQUIVO_RESPOSTAS.parent.mkdir(parents=True, exist_ok=True)
    _migrar_cabecalho()
    novo = not ARQUIVO_RESPOSTAS.exists()
    with open(ARQUIVO_RESPOSTAS, "a", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CAMPOS, delimiter=";")
        if novo:
            writer.writeheader()
        writer.writerow(registro)
    return registro


def carregar_respostas() -> list[dict]:
    if not ARQUIVO_RESPOSTAS.exists():
        return []
    with open(ARQUIVO_RESPOSTAS, encoding="utf-8-sig", newline="") as f:
        linhas = list(csv.DictReader(f, delimiter=";"))
    for linha in linhas:
        for i in range(1, 11):
            linha[f"q{i}"] = int(linha[f"q{i}"])
        linha["pontuacao_sus"] = float(linha["pontuacao_sus"])
        for campo in ("quantidade_perguntas", "cobertura_habilidades"):
            valor = (linha.get(campo) or "").strip()
            linha[campo] = int(valor) if valor.isdigit() else None
        linha.setdefault("sugestao_habilidades", "")
        linha["sugestao_habilidades"] = linha["sugestao_habilidades"] or ""
    return linhas


def resumo_formulario(linhas: list[dict]) -> dict:
    """Resumo das perguntas complementares sobre o formulário."""
    quantidades = [l["quantidade_perguntas"] for l in linhas
                   if l.get("quantidade_perguntas")]
    coberturas = [l["cobertura_habilidades"] for l in linhas
                  if l.get("cobertura_habilidades")]
    return {
        "n_quantidade": len(quantidades),
        "distribuicao_quantidade": {rotulo: quantidades.count(v)
                                    for v, rotulo in ESCALA_QUANTIDADE.items()},
        "n_cobertura": len(coberturas),
        "media_cobertura": statistics.mean(coberturas) if coberturas else None,
        "concordam_cobertura": sum(1 for c in coberturas if c >= 4),
        "distribuicao_cobertura": {f"{v} – {rotulo}": coberturas.count(v)
                                   for v, rotulo in ESCALA.items()},
        "sugestoes": [(l["perfil"], l["sugestao_habilidades"]) for l in linhas
                      if l.get("sugestao_habilidades")],
    }


def exportar_csv(linhas: list[dict]) -> bytes:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CAMPOS, delimiter=";")
    writer.writeheader()
    writer.writerows(linhas)
    return buffer.getvalue().encode("utf-8-sig")


def alfa_cronbach(linhas: list[dict]) -> float | None:
    """Consistência interna das 10 contribuições (precisa de pelo menos 3 respostas)."""
    if len(linhas) < 3:
        return None
    matriz = [contribuicoes([l[f"q{i}"] for i in range(1, 11)]) for l in linhas]
    k = 10
    var_itens = [statistics.variance(col) for col in zip(*matriz)]
    var_total = statistics.variance([sum(l) for l in matriz])
    if var_total == 0:
        return None
    return (k / (k - 1)) * (1 - sum(var_itens) / var_total)


def resumo(linhas: list[dict]) -> dict:
    notas = [l["pontuacao_sus"] for l in linhas]
    if not notas:
        return {"n": 0}
    media = statistics.mean(notas)
    return {
        "n": len(notas),
        "media": media,
        "desvio": statistics.stdev(notas) if len(notas) > 1 else 0.0,
        "mediana": statistics.median(notas),
        "minimo": min(notas),
        "maximo": max(notas),
        "adjetivo": adjetivo(media),
        "aceitabilidade": aceitabilidade(media),
        "alfa": alfa_cronbach(linhas),
        "media_itens": [statistics.mean(l[f"q{i}"] for l in linhas) for i in range(1, 11)],
    }


# ---------------------------------------------------------------------
# Envio por e-mail (opcional)
# ---------------------------------------------------------------------
# Configurado em .streamlit/secrets.toml (fora do git), seção [email]:
#   remetente    = conta Gmail que envia
#   senha_app    = senha de app do Gmail (não é a senha normal da conta)
#   destinatario = quem recebe as avaliações
#   smtp_host    = opcional (padrão smtp.gmail.com)
#   smtp_porta   = opcional (padrão 465)

def montar_email(registro: dict, config: dict, anexo_csv: bytes | None = None):
    from email.message import EmailMessage

    nota = registro["pontuacao_sus"]
    nome = registro["participante"] or "anônimo"
    msg = EmailMessage()
    msg["Subject"] = f"[TEAjuda] Nova avaliação SUS: {nota:.1f} ({nome})"
    msg["From"] = config["remetente"]
    msg["To"] = config.get("destinatario", config["remetente"])

    linhas = [
        "Nova avaliação SUS registrada no protótipo TEAjuda.",
        "",
        f"Data e hora: {registro['data_hora']}",
        f"Participante: {nome}",
        f"Perfil: {registro['perfil']}",
        f"Pontuação SUS: {nota:.1f}",
        f"Classificação: {adjetivo(nota)} · {aceitabilidade(nota)}",
        "",
        "Respostas (1 = discordo totalmente ... 5 = concordo totalmente):",
    ]
    for i, item in enumerate(ITENS_SUS, start=1):
        r = registro[f"q{i}"]
        linhas.append(f"  {i:>2}. [{r}] {item}")
    linhas += ["", f"Comentário: {registro['comentario'] or '(nenhum)'}"]
    quantidade = registro.get("quantidade_perguntas")
    cobertura = registro.get("cobertura_habilidades")
    linhas += [
        "",
        "Sobre o formulário (fora da SUS):",
        f"  Quantidade de perguntas: "
        f"{ESCALA_QUANTIDADE.get(quantidade, '(sem resposta)')}",
        f"  Cobertura das habilidades: "
        + (f"{cobertura} – {ESCALA[cobertura]}" if cobertura in ESCALA
           else "(sem resposta)"),
        f"  Sugestões: {registro.get('sugestao_habilidades') or '(nenhuma)'}",
    ]
    if anexo_csv is not None:
        linhas += ["", "Em anexo: todas as avaliações registradas até agora."]
    msg.set_content("\n".join(linhas))

    if anexo_csv is not None:
        msg.add_attachment(anexo_csv, maintype="text", subtype="csv",
                           filename="respostas_sus.csv")
    return msg


def enviar_email(registro: dict, config: dict, anexo_csv: bytes | None = None) -> None:
    """Envia a avaliação por e-mail. Levanta exceção se falhar."""
    import smtplib
    import ssl

    msg = montar_email(registro, config, anexo_csv)
    host = config.get("smtp_host", "smtp.gmail.com")
    porta = int(config.get("smtp_porta", 465))
    with smtplib.SMTP_SSL(host, porta, context=ssl.create_default_context(),
                          timeout=15) as smtp:
        smtp.login(config["remetente"], config["senha_app"])
        smtp.send_message(msg)
