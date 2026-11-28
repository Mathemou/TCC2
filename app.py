import streamlit as st
import networkx as nx
import random
import csv
import io
from pathlib import Path
from collections import defaultdict

VERSAO_PROTOTIPO = "1.0.1"

st.set_page_config(page_title="TEAjuda", layout="wide")

# Dados e regras estão em motor_regras.py (lê base_conhecimento/*.csv).
# O mesmo módulo é usado pelo gerador do grafo de conhecimento.
import avaliacao_sus as sus
from motor_regras import (
    INTEGRADA,
    LIMIAR_INTEGRADA,
    LIMIAR_MINIMO,
    MIN_TRATAMENTOS_INTEGRADA,
    RELATION_TYPES,
    RELATIONS,
    rules_text,
    SKILL_CATALOG,
    SKILL_IPO,
    SKILLS,
    STATUS_WEIGHT,
    TREATMENTS,
    calculate_recommendations,
    calculate_skill_contributions,
    classify_case,
    detect_inconsistencies,
    display_name,
)

IMPORT_CODE_TO_STATUS = {
    0: None,
    1: "Independente",
    2: "Realiza com auxílio",
    3: "Não realiza",
}
STATUS_TO_IMPORT_CODE = {
    status: code for code, status in IMPORT_CODE_TO_STATUS.items()
}

# Vídeo tutorial exibido antes do formulário.
# Quando o vídeo estiver pronto, use UMA das opções:
#   - salve o arquivo em midia/tutorial.mp4 (detectado automaticamente); ou
#   - preencha VIDEO_TUTORIAL_URL com um link (YouTube, Vimeo, Drive público...).
VIDEO_TUTORIAL_URL = "https://www.youtube.com/watch?v=1ppp2gLxHUA"
VIDEO_TUTORIAL_ARQUIVO = Path(__file__).resolve().parent / "midia" / "tutorial.mp4"


QUESTION_NUMBER = {skill: i + 1 for i, skill in enumerate(SKILLS)}


def questao(skill):
    """Rótulo da habilidade com o número da pergunta no formulário."""
    return f"Q{QUESTION_NUMBER[skill]} {skill}"


def show_inconsistencies(answers):
    """R7: mostra as inconsistências agrupadas pela habilidade de origem."""
    inconsistencies = detect_inconsistencies(answers)
    if not inconsistencies:
        st.success("Nenhuma inconsistência encontrada entre as respostas.")
        return inconsistencies

    groups = defaultdict(list)
    for item in inconsistencies:
        key = (item["severity"], item["origem"], item["status_origem"],
               item["relation"]["tipo"])
        groups[key].append(item)

    for (severity, origem, status, tipo), items in sorted(
            groups.items(), key=lambda g: (g[0][0] != "Alta", g[0][1])):
        destinos = ", ".join(questao(i["destino"]) for i in items)
        relacao = "pré-requisito" if tipo == "PreRequisito" else "parte"
        texto = (f"{questao(origem)} está como \"{status}\", mas é {relacao} de "
                 f"{destinos}, marcada(s) como \"Independente\".")
        alerta = st.error if severity == "Alta" else st.warning
        alerta(f"Inconsistência {severity.lower()}: {texto}")
        with st.expander("Fundamentação no IPO"):
            for item in items:
                rel = item["relation"]
                st.markdown(
                    f"- {rel['id']}: {rel['origem']} "
                    f"({rel['itens_origem'] or 'sem item no IPO'}) "
                    f"{RELATION_TYPES[rel['tipo']]['verbo']} {rel['destino']} "
                    f"({rel['itens_destino'] or 'sem item no IPO'}).  \n"
                    f"  {rel['justificativa']}  \n  _{rel['status']}_"
                )
    return inconsistencies


def parse_imported_form(file_bytes):
    errors = []
    try:
        text = file_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = file_bytes.decode("latin-1")
        except UnicodeDecodeError:
            return {"forms": {}, "errors": ["O arquivo não está em UTF-8 ou Latin-1."]}

    try:
        sample = text[:4096]
        delimiter = csv.Sniffer().sniff(sample, delimiters=",;").delimiter
    except csv.Error:
        delimiter = ","

    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    fieldnames = [field.strip().lower() for field in (reader.fieldnames or [])]
    required_fields = {"habilidade_id", "resposta"}
    if not required_fields.issubset(fieldnames):
        return {
            "forms": {},
            "errors": [
                "O arquivo deve conter as colunas 'habilidade_id' e 'resposta'."
            ],
        }

    field_map = {
        original: normalized
        for original, normalized in zip(reader.fieldnames, fieldnames)
    }
    # "acompanhado_id" é o nome atual; "paciente_id" ainda é aceito em
    # arquivos antigos.
    id_field = next((f for f in ("acompanhado_id", "paciente_id")
                     if f in fieldnames), None)
    forms = defaultdict(dict)
    row_numbers = defaultdict(dict)

    for line_number, raw_row in enumerate(reader, start=2):
        row = {
            field_map[key]: (value.strip() if value is not None else "")
            for key, value in raw_row.items()
            if key is not None
        }
        skill_id = row.get("habilidade_id", "").upper()
        patient_id = row.get(id_field, "geral") if id_field else "geral"
        response_text = row.get("resposta", "")

        if skill_id not in SKILL_CATALOG:
            errors.append(
                f"Linha {line_number}: habilidade_id inválido '{skill_id}'."
            )
            continue
        if not response_text.isdigit() or int(response_text) not in IMPORT_CODE_TO_STATUS:
            errors.append(
                f"Linha {line_number}: resposta deve ser um código entre 0 e 3."
            )
            continue
        if not patient_id:
            errors.append(f"Linha {line_number}: acompanhado_id não pode ser vazio.")
            continue
        if skill_id in forms[patient_id]:
            errors.append(
                f"Linha {line_number}: habilidade {skill_id} duplicada para o acompanhado '{patient_id}'."
            )
            continue

        forms[patient_id][skill_id] = IMPORT_CODE_TO_STATUS[int(response_text)]
        row_numbers[patient_id][skill_id] = line_number

    expected_ids = set(SKILL_CATALOG)
    for patient_id, answers in forms.items():
        missing_ids = expected_ids - set(answers)
        if missing_ids:
            errors.append(
                f"Acompanhado '{patient_id}': habilidades ausentes: "
                f"{', '.join(sorted(missing_ids))}."
            )

    return {"forms": dict(forms), "errors": errors}


def apply_imported_answers(answers):
    for index, (skill_id, skill) in enumerate(SKILL_CATALOG.items()):
        value = answers[skill_id]
        st.session_state[f"skill_v2_{index}"] = value
        st.session_state["form_answers"][skill] = value
    st.session_state["processed"] = False
    st.session_state["active_tab"] = tab_labels[0]


def create_template_csv():
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["habilidade_id", "resposta"])
    for skill_id in SKILL_CATALOG:
        writer.writerow([skill_id, ""])
    return output.getvalue()


def create_answers_csv(answers):
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["habilidade_id", "resposta"])
    for skill_id, skill in SKILL_CATALOG.items():
        writer.writerow([skill_id, STATUS_TO_IMPORT_CODE[answers.get(skill)]])
    return output.getvalue()


def enviar_avaliacao_por_email(registro):
    """Envia a avaliação SUS por e-mail, se [email] estiver em secrets.toml.

    Retorna "enviado", "erro" ou "desativado". Uma falha no envio nunca impede
    o registro da avaliação, que já foi salva em CSV.
    """
    try:
        config = dict(st.secrets["email"])
    except Exception:
        return "desativado"
    try:
        sus.enviar_email(registro, config,
                         anexo_csv=sus.exportar_csv(sus.carregar_respostas()))
        return "enviado"
    except Exception as erro:
        print(f"[SUS] Falha ao enviar e-mail: {erro}")
        return "erro"


def show_results():
    st.session_state["active_tab"] = "2. Resultado"


def save_form_answer(skill, widget_key):
    st.session_state["form_answers"][skill] = st.session_state[widget_key]


def apply_form_preset(value, domain=None):
    for i, skill in enumerate(SKILLS):
        if domain is None or SKILLS[skill] == domain:
            st.session_state[f"skill_v2_{i}"] = value
            st.session_state["form_answers"][skill] = value
    st.session_state["processed"] = False
    st.session_state["active_tab"] = tab_labels[0]


# ---------------------------------------------------------------------
# Limiares de indicação (R5/R6), ajustáveis na aba Resultado.
# Guardados em "param_*" para sobreviver à troca de abas; os widgets usam
# chaves "w_*" (o Streamlit apaga o estado de widgets que não são exibidos).
# ---------------------------------------------------------------------
PARAM_DEFAULTS = {
    "param_limiar_minimo": round(LIMIAR_MINIMO * 100),
    "param_limiar_integrada": round(LIMIAR_INTEGRADA * 100),
    "param_min_tratamentos": MIN_TRATAMENTOS_INTEGRADA,
}
N_TRATAMENTOS_INTEGRADA = max(
    len(d.get("combines", [])) for d in TREATMENTS.values()
)
for _chave, _valor in PARAM_DEFAULTS.items():
    st.session_state.setdefault(_chave, _valor)


def current_params():
    """Limiares em uso, no formato aceito por calculate_recommendations."""
    return {
        "limiar_minimo": st.session_state["param_limiar_minimo"] / 100,
        "limiar_integrada": st.session_state["param_limiar_integrada"] / 100,
        "min_tratamentos_integrada": st.session_state["param_min_tratamentos"],
    }


def params_are_default():
    return all(st.session_state[k] == v for k, v in PARAM_DEFAULTS.items())


def save_param(param_key, widget_key):
    st.session_state[param_key] = st.session_state[widget_key]


def reset_params():
    for chave, valor in PARAM_DEFAULTS.items():
        st.session_state[chave] = valor
        st.session_state["w_" + chave.removeprefix("param_")] = valor


def show_param_controls():
    padrao = params_are_default()
    titulo = ("Limiares de indicação (valores padrão)" if padrao
              else "Limiares de indicação (alterados nesta sessão)")
    with st.expander(titulo, expanded=not padrao):
        st.markdown(
            "Estes valores definem **a partir de qual pontuação** o sistema "
            "indica um tratamento. Os padrões são valores iniciais, ainda em "
            "validação com a equipe. Alterá-los muda o resultado só nesta "
            "sessão; as respostas e a base de conhecimento não são alteradas.\n\n"
            "- **Limiar mínimo de indicação (R6):** pontuação mínima que um "
            "tratamento precisa atingir para ser indicado. Valores maiores "
            "deixam o sistema mais exigente (indica menos); menores, mais "
            "sensível.\n"
            "- **Limiar da intervenção integrada (R5):** pontuação que cada "
            "tratamento específico precisa atingir para contar a favor da "
            "intervenção integrada.\n"
            "- **Mínimo de áreas para a integrada (R5):** quantos "
            "tratamentos específicos precisam atingir o limiar acima para "
            "que a intervenção integrada seja indicada."
        )
        # sincroniza os widgets com os valores guardados
        for chave in PARAM_DEFAULTS:
            st.session_state["w_" + chave.removeprefix("param_")] = st.session_state[chave]
        c1, c2, c3 = st.columns(3)
        c1.slider(
            "Limiar mínimo de indicação (%)", 0, 100, step=1,
            key="w_limiar_minimo", on_change=save_param,
            args=("param_limiar_minimo", "w_limiar_minimo"),
            help=f"Padrão: {PARAM_DEFAULTS['param_limiar_minimo']}%",
        )
        c2.slider(
            "Limiar da intervenção integrada (%)", 0, 100, step=1,
            key="w_limiar_integrada", on_change=save_param,
            args=("param_limiar_integrada", "w_limiar_integrada"),
            help=f"Padrão: {PARAM_DEFAULTS['param_limiar_integrada']}%",
        )
        c3.slider(
            "Mínimo de áreas para a integrada", 1,
            N_TRATAMENTOS_INTEGRADA, step=1,
            key="w_min_tratamentos", on_change=save_param,
            args=("param_min_tratamentos", "w_min_tratamentos"),
            help=f"Padrão: {PARAM_DEFAULTS['param_min_tratamentos']}",
        )
        if (st.session_state["param_limiar_integrada"]
                < st.session_state["param_limiar_minimo"]):
            st.warning(
                "O limiar da intervenção integrada está abaixo do limiar "
                "mínimo: a integrada pode ser indicada combinando tratamentos "
                "que, sozinhos, não seriam indicados."
            )
        st.button("Restaurar valores padrão", on_click=reset_params,
                  disabled=padrao)


st.title("TEAjuda - Detecção de Inconsistências e Recomendação de Intervenções em Avaliações de Habilidades de Pessoas com TEA")
st.caption(f"Versão do protótipo em vigor: **{VERSAO_PROTOTIPO}**")
st.caption(
    "Protótipo do TCC2. A partir da classificação das habilidades do acompanhado, "
    "um conjunto de regras percorre o grafo de habilidades e ordena os "
    "tratamentos. O resultado serve de apoio à equipe e não substitui a "
    "avaliação profissional; as regras ainda estão em validação."
)

tab_labels = ["1. Formulário", "2. Resultado", "3. Explicação", "4. Grafo",
              "5. Avaliação"]
if "active_tab" not in st.session_state:
    st.session_state["active_tab"] = tab_labels[0]
if "form_answers" not in st.session_state:
    st.session_state["form_answers"] = {}

with st.sidebar.expander("Ferramentas de teste"):
    st.caption("Preenche o formulário com uma configuração aleatória.")
    if st.button("Gerar configuração aleatória", use_container_width=True):
        random_options = list(STATUS_WEIGHT) + [None]
        for i, skill in enumerate(SKILLS):
            random_value = random.choice(random_options)
            st.session_state[f"skill_v2_{i}"] = random_value
            st.session_state["form_answers"][skill] = random_value
        st.session_state["processed"] = False
        st.session_state["active_tab"] = tab_labels[0]
        st.success("Configuração gerada.")

    st.caption("Importar formulário preenchido")
    st.download_button(
        "Baixar modelo CSV vazio",
        data=create_template_csv(),
        file_name="modelo_formulario_vazio.csv",
        mime="text/csv",
        use_container_width=True,
    )
    st.download_button(
        "Baixar respostas atuais",
        data=create_answers_csv(st.session_state["form_answers"]),
        file_name="respostas_formulario.csv",
        mime="text/csv",
        use_container_width=True,
        help="Exporta as respostas atuais, usando 0 para habilidades em branco.",
    )
    imported_file = st.file_uploader(
        "Selecione um arquivo CSV ou TXT",
        type=["csv", "txt"],
        help="Use habilidade_id,resposta ou acompanhado_id,habilidade_id,resposta.",
    )
    if imported_file is not None:
        imported_data = parse_imported_form(imported_file.getvalue())
        if imported_data["errors"]:
            st.error("O formulário não foi aplicado porque existem erros:")
            for error in imported_data["errors"]:
                st.write(f"- {error}")
        elif imported_data["forms"]:
            patient_ids = list(imported_data["forms"])
            selected_patient = patient_ids[0]
            if len(patient_ids) > 1:
                selected_patient = st.selectbox(
                    "Selecione o acompanhado",
                    patient_ids,
                    key="import_patient",
                )
            if st.button(
                "Aplicar formulário importado",
                use_container_width=True,
                key="apply_imported_form",
            ):
                apply_imported_answers(imported_data["forms"][selected_patient])
                st.success(
                    f"{len(SKILL_CATALOG)} respostas importadas para o acompanhado "
                    f"'{selected_patient}'. Revise o formulário antes de processar."
                )

    st.caption("Preenchimento rápido por categoria e desempenho")
    preset_options = [
        ("Autocuidado: tudo em branco", None, "autocuidado"),
        ("Autocuidado: tudo independente", "Independente", "autocuidado"),
        ("Autocuidado: tudo com auxílio", "Realiza com auxílio", "autocuidado"),
        ("Autocuidado: nada realiza", "Não realiza", "autocuidado"),
        ("Motor: tudo em branco", None, "motor"),
        ("Motor: tudo independente", "Independente", "motor"),
        ("Motor: tudo com auxílio", "Realiza com auxílio", "motor"),
        ("Motor: nada realiza", "Não realiza", "motor"),
        ("Todas: tudo em branco", None, None),
        ("Todas: tudo independente", "Independente", None),
        ("Todas: tudo com auxílio", "Realiza com auxílio", None),
        ("Todas: nada realiza", "Não realiza", None),
    ]
    for label, value, domain in preset_options:
        if st.button(label, use_container_width=True, key=f"preset_{label}"):
            apply_form_preset(value, domain)
            st.success("Configuração aplicada.")

active_tab = st.radio(
    "Navegação",
    tab_labels,
    horizontal=True,
    label_visibility="collapsed",
    key="active_tab",
)
active_tab_index = tab_labels.index(active_tab)

if active_tab_index == 0:
    st.subheader("Classificação das habilidades")

    with st.expander("Como usar a plataforma", expanded=True):
        st.markdown(
            """
O TEAjuda sugere intervenções a partir do desempenho do acompanhado em 30
habilidades: 10 de autocuidado, 10 motoras grossas e 10 motoras finas. O uso segue as abas no topo da página:

1. **Formulário.** Para cada habilidade, marque o desempenho registrado no
   prontuário: *Independente*, *Realiza com auxílio* ou *Não realiza*. Se não
   houver registro sobre uma habilidade, deixe-a em branco: ela não entra no
   cálculo. Ao terminar, clique em **Processar classificação**.
2. **Resultado.** Mostra os tratamentos indicados, em ordem de pontuação, e o
   motivo de cada indicação (quais respostas contribuíram). Também aparecem
   alertas de **inconsistência**, quando duas respostas se contradizem (por
   exemplo, Escovação independente com Preensão "não realiza"). Os alertas não
   mudam a recomendação, mas indicam que vale revisar o formulário.
3. **Explicação.** Mostra como o conhecimento está organizado: quais
   habilidades cada tratamento trabalha, as relações entre habilidades
   (pré-requisito, composição e facilitação) e os itens do Inventário Portage
   Operacionalizado que fundamentam cada uma.
4. **Grafo.** Desenha as respostas do acompanhado como um grafo, ligando as
   habilidades aos tratamentos e destacando o que contribuiu para cada
   pontuação.
5. **Avaliação.** Depois de usar o protótipo, responda ao questionário de
   usabilidade (SUS), com 10 afirmações, em cerca de 2 minutos.

No menu lateral, em **Ferramentas de teste**, é possível importar um formulário
já preenchido (CSV), baixar as respostas atuais ou preencher o formulário
rapidamente com configurações prontas.

O resultado é um **apoio à decisão** da equipe e não substitui a avaliação
profissional.
"""
        )

    with st.expander("Como usar a plataforma (vídeo)", expanded=True):
        if VIDEO_TUTORIAL_URL:
            st.video(VIDEO_TUTORIAL_URL)
        elif VIDEO_TUTORIAL_ARQUIVO.exists():
            st.video(str(VIDEO_TUTORIAL_ARQUIVO))
        else:
            st.markdown(
                """
                <div style="aspect-ratio:16/9; max-width:720px; margin:0 auto;
                            border:2px dashed #9aa0a6; border-radius:12px;
                            display:flex; flex-direction:column; align-items:center;
                            justify-content:center; background:rgba(127,127,127,0.08);
                            text-align:center; padding:1rem;">
                    <div style="font-size:3rem; line-height:1;">&#9654;</div>
                    <div style="font-weight:600; margin-top:0.5rem;">
                        Vídeo tutorial em breve
                    </div>
                    <div style="opacity:0.75; font-size:0.9rem; margin-top:0.25rem;">
                        Aqui será explicado como preencher o formulário e
                        interpretar o resultado.
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    with st.expander("Escopo do formulário", expanded=True):
        st.markdown(
            "As habilidades do formulário vêm do Inventário Portage "
            "Operacionalizado (IPO), que reúne 580 comportamentos esperados "
            "entre 0 e 6 anos, organizados por faixa etária em cinco áreas: "
            "socialização, linguagem, cognição, autocuidados e desenvolvimento "
            "motor.\n\n"
            "O protótipo trabalha só com duas dessas áreas, **autocuidados** e "
            "**desenvolvimento motor**. Socialização, linguagem e cognição "
            "ficaram de fora.\n\n"
            "Dentro de cada área, os itens do IPO não são avaliados um a um. "
            "Eles foram agrupados em **habilidades específicas**, que é o "
            "nível usado no formulário. Escovação, por exemplo, reúne os itens "
            "A-36, A-63 e A-84; Uso de tesoura reúne seis itens motores, de "
            "M-82 a M-122. São 10 habilidades de autocuidado e 20 motoras (10 "
            "grossas e 10 finas), 30 no total. A lista de itens de cada habilidade está na aba "
            "Explicação."
        )
        st.code(
            "IPO (5 áreas, 0 a 6 anos)\n"
            "  └─ Autocuidados ............ 10 habilidades específicas\n"
            "  └─ Desenvolvimento motor ... 20 habilidades específicas\n"
            "       ├─ motor grosso ....... 10\n"
            "       └─ motor fino ......... 10\n"
            "  └─ Socialização, linguagem, cognição (fora do escopo)",
            language="text",
        )

    st.write(
        "Para cada habilidade, marque o desempenho registrado no "
        "prontuário¹. Habilidades sem registro podem ficar em branco e não "
        "entram no cálculo."
    )

    answers = {}

    # Inconsistências (R7) calculadas a partir das respostas já marcadas, para
    # avisar o profissional antes de processar.
    respondidas = {k: v for k, v in st.session_state["form_answers"].items()
                   if v is not None}
    form_inconsistencies = detect_inconsistencies(respondidas)
    inconsistencies_by_skill = defaultdict(list)
    for item in form_inconsistencies:
        inconsistencies_by_skill[item["origem"]].append(item)
        inconsistencies_by_skill[item["destino"]].append(item)

    col1, col2 = st.columns(2)

    for i, (skill, domain) in enumerate(SKILLS.items()):
        container = col1 if i % 2 == 0 else col2
        widget_key = f"skill_v2_{i}"
        saved_answer = st.session_state["form_answers"].get(skill)
        answer_index = (
            list(STATUS_WEIGHT).index(saved_answer)
            if saved_answer in STATUS_WEIGHT
            else None
        )
        with container:
            answers[skill] = st.radio(
                f"{i + 1}. {skill} ({domain})",
                list(STATUS_WEIGHT.keys()),
                index=answer_index,
                horizontal=False,
                key=widget_key,
                on_change=save_form_answer,
                args=(skill, widget_key),
            )
            for item in inconsistencies_by_skill.get(skill, []):
                outra = item["destino"] if skill == item["origem"] else item["origem"]
                cor = "red" if item["severity"] == "Alta" else "orange"
                st.caption(
                    f":{cor}[⚠ Inconsistência {item['severity'].lower()} com a "
                    f"questão {QUESTION_NUMBER[outra]} ({outra})]"
                )

    if form_inconsistencies:
        linhas = []
        for item in form_inconsistencies:
            rel = item["relation"]
            papel = ("o pré-requisito" if rel["tipo"] == "PreRequisito"
                     else "a parte")
            linhas.append(
                f"- **{questao(item['destino'])}** está como "
                f"*{item['status_destino']}*, mas {papel} "
                f"**{questao(item['origem'])}** está como "
                f"*{item['status_origem']}* "
                f"(inconsistência {item['severity'].lower()}, {rel['id']})."
            )
        st.warning(
            f"**{len(form_inconsistencies)} inconsistência(s) nas respostas.** "
            "Confira se as questões abaixo estão marcadas corretamente antes de "
            "processar. Se estiverem, é possível seguir: os alertas não mudam a "
            "recomendação.\n\n" + "\n".join(linhas)
        )
    elif respondidas:
        st.success("Nenhuma inconsistência entre as respostas marcadas até agora.")

    if st.button("Processar classificação", type="primary"):
        st.session_state["answers"] = answers
        st.session_state["form_answers"].update(answers)
        st.session_state["processed"] = True
        st.success("Classificação processada.")
        n_inconsistencias = len(detect_inconsistencies(answers))
        if n_inconsistencias:
            st.warning(
                f"Processado com {n_inconsistencias} inconsistência(s), listadas "
                "acima e na aba Resultado."
            )
        st.button("Ir para o resultado", type="tertiary", on_click=show_results)

    st.divider()
    st.caption(
        "¹ Há um trabalho em andamento cujo objetivo é a classificação "
        "automática de registros de prontuário escritos em texto livre. Este "
        "protótipo não faz essa etapa: ele assume que os prontuários já estão "
        "classificados e recebe essa classificação como entrada."
    )

if active_tab_index == 1:
    st.subheader("Resultado")

    if not st.session_state.get("processed"):
        st.warning("Preencha o formulário e clique em 'Processar classificação'.")
    else:
        answers = st.session_state["answers"]
        params = current_params()
        show_param_controls()
        case_class, domain_scores = classify_case(answers)
        results = calculate_recommendations(answers, **params)

        st.markdown("### Classificação do caso")
        st.write(case_class)

        c1, c2 = st.columns(2)
        c1.metric("Pontuação em autocuidado", domain_scores["autocuidado"])
        c2.metric("Pontuação motora", domain_scores["motor"])

        st.markdown("### Inconsistências nas respostas")
        st.caption(
            "Respostas que contradizem relações de pré-requisito ou composição "
            "entre habilidades (regra R7). É só um alerta; a pontuação e a "
            "recomendação não mudam."
        )
        show_inconsistencies(answers)

        indicated = [r for r in results if r["indicated"]]
        not_indicated = [r for r in results if not r["indicated"]]

        def describe_score(result):
            if result["type"] == "integrado":
                if result["indicated"]:
                    return (f"Pontuação: {result['score']:.0%} "
                            f"(R5: {len(result['combined'])} tratamentos com "
                            f"{params['limiar_integrada']:.0%} ou mais)")
                return "Não indicada pela regra R5"
            return (f"Pontuação: {result['score']:.0%} "
                    f"({result['raw']:g} de {result['max']:g} pontos possíveis; "
                    f"{result['evaluated']}/{result['total_skills']} habilidades avaliadas)")

        def show_explanations(result):
            if result["explanations"]:
                with st.expander("Detalhamento da pontuação"):
                    st.markdown("\n".join(f"- {e}" for e in result["explanations"]))

        st.markdown("### Tratamentos indicados")
        if not indicated:
            st.info(
                "Sem indicação suficiente: nenhum tratamento atingiu o "
                f"limiar mínimo de {params['limiar_minimo']:.0%} (regra R6)."
            )
        for idx, result in enumerate(indicated, start=1):
            prioridade = {1: "Alta", 2: "Média"}.get(idx, "Baixa")
            text = (f"**{idx}º {display_name(result)}** (prioridade {prioridade.lower()})  \n"
                    f"{describe_score(result)}")
            if idx == 1:
                st.success(text)
            else:
                st.write(text)
            show_explanations(result)

        if not_indicated:
            st.markdown("### Não indicados")
            for result in not_indicated:
                st.write(f"{display_name(result)}. {describe_score(result)}")
                show_explanations(result)

        st.markdown("### Regras usadas")
        st.code(rules_text(**params), language="text")

if active_tab_index == 2:
    st.subheader("Representação do conhecimento")

    st.write(
        "O grafo liga as habilidades entre si e aos tratamentos. As "
        "habilidades vêm do IPO e os tratamentos, por enquanto, são nomes "
        "provisórios que serão trocados pelos oferecidos na AMAES."
    )

    st.markdown("### Habilidades trabalhadas por tratamento")
    for treatment, data in TREATMENTS.items():
        st.write(f"**{treatment}**")
        if data["type"] == "integrado":
            st.write(
                f"Não pontua por habilidade. É indicada quando pelo menos "
                f"{st.session_state['param_min_tratamentos']} destes "
                f"tratamentos atingem "
                f"{st.session_state['param_limiar_integrada']}%: "
                + ", ".join(data["combines"]) + ". O nome exibido "
                "especifica a combinação indicada, por exemplo "
                "\"Intervenção integrada motora grossa + fina\" ou "
                "\"Intervenção integrada autocuidado + motora fina\"."
            )
        else:
            st.write(", ".join(data["skills"]))

    st.markdown("### Relações entre habilidades")
    st.write(
        "As relações foram tiradas do conteúdo dos itens do IPO e da ordem "
        "das faixas etárias. Estão em "
        "`base_conhecimento/relacoes_habilidades.csv`, que pode ser editado."
    )
    descricoes = {
        "PreRequisito": "a habilidade de origem é condição necessária para a de "
                        "destino. Gera inconsistência e peso indireto 0,5.",
        "Composicao": "a habilidade de origem é parte da de destino. Gera "
                      "inconsistência e peso indireto 0,5.",
        "Facilitacao": "a habilidade de origem favorece a de destino, mas não é "
                       "necessária. Não gera inconsistência; peso indireto 0,25.",
    }
    for tipo, info in RELATION_TYPES.items():
        rels = [r for r in RELATIONS if r["tipo"] == tipo]
        st.markdown(f"**{info['label']}** ({len(rels)}): {descricoes[tipo]}")
        st.dataframe(
            [{
                "ID": r["id"],
                "Origem": r["origem"],
                "Itens IPO (origem)": r["itens_origem"] or "-",
                "Destino": r["destino"],
                "Itens IPO (destino)": r["itens_destino"] or "-",
                "Evidência": r["evidencia"],
                "Justificativa": r["justificativa"],
            } for r in rels],
            hide_index=True,
        )
    st.caption("Relações de causalidade não foram modeladas nesta versão.")

    with st.expander("Itens do IPO associados a cada habilidade do formulário"):
        st.dataframe(
            [{
                "Código": info["codigo"],
                "Habilidade": skill,
                "Itens do IPO (faixa etária)": ", ".join(info["itens"]) or "-",
                "Observação": info["observacao"],
            } for skill, info in SKILL_IPO.items()],
            hide_index=True,
        )
        st.caption("A = Autocuidados, M = Desenvolvimento Motor. A numeração ainda "
                   "precisa ser conferida na edição do Manual usada no TCC.")

if active_tab_index == 3:
    st.subheader("Grafo do formulário do acompanhado")
    st.write(
        "Acompanhado, áreas e habilidades preenchidas no formulário. A cor de "
        "cada habilidade indica o desempenho informado."
    )

    graph_answers = st.session_state.get("form_answers", {})
    graph_params = current_params()
    graph_results = calculate_recommendations(graph_answers, **graph_params)
    top_result = graph_results[0] if graph_results[0]["indicated"] else None
    recommended_treatment = top_result["treatment"] if top_result else None
    recommended_label = display_name(top_result) if top_result else None
    skill_contributions = calculate_skill_contributions(graph_answers,
                                                        **graph_params)
    recommended_contributions = (
        skill_contributions[recommended_treatment] if top_result else {}
    )
    graph = nx.DiGraph()
    graph.add_node("acompanhado", label="Acompanhado", node_type="acompanhado")
    graph.add_node("autocuidado", label="Autocuidado", node_type="categoria")
    graph.add_node("motor", label="Motor", node_type="categoria")
    if top_result:
        graph.add_node(
            recommended_treatment,
            label=recommended_label,
            node_type="intervencao",
        )
    graph.add_edge("acompanhado", "autocuidado")
    graph.add_edge("acompanhado", "motor")

    for skill, domain in SKILLS.items():
        graph.add_node(
            skill,
            label=skill,
            node_type="habilidade",
            status=graph_answers.get(skill),
        )
        graph.add_edge(domain, skill)

        if top_result:
            contribution = recommended_contributions.get(skill, 0)
            graph.add_edge(skill, recommended_treatment, contribution=contribution)

    status_colors = {
        None: "#E5E7EB",
        "Independente": "#BBF7D0",
        "Realiza com auxílio": "#FEF08A",
        "Não realiza": "#FECACA",
    }

    def dot_text(value):
        return str(value).replace("\\", "\\\\").replace('"', '\\"')

    dot_lines = [
        "digraph acompanhado {",
        '  graph [rankdir=LR, bgcolor="white", pad="0.3", nodesep="0.35", ranksep="1.1"];',
        '  node [fontname="Arial", fontsize=11, style="filled", color="#64748B"];',
        '  edge [color="#94A3B8", arrowsize=0.7];',
        '  "acompanhado" [label="Acompanhado", shape=ellipse, fillcolor="#BFDBFE", fontsize=14];',
        '  "autocuidado" [label="Autocuidado", shape=box, fillcolor="#DDD6FE", fontsize=13];',
        '  "motor" [label="Motor", shape=box, fillcolor="#DDD6FE", fontsize=13];',
    ]
    if top_result:
        dot_lines.append(
            f'  "{dot_text(recommended_treatment)}" [label="Intervenção sugerida\\n'
            f'{dot_text(recommended_label)}\\n{top_result["score"]:.0%}", '
            'shape=box, fillcolor="#86EFAC", color="#166534", penwidth=2];'
        )

    for skill, domain in SKILLS.items():
        status = graph_answers.get(skill)
        status_label = status if status is not None else "Em branco"
        dot_lines.append(
            f'  "{dot_text(skill)}" [label="{dot_text(skill)}\\n{dot_text(status_label)}", '
            f'fillcolor="{status_colors.get(status, status_colors[None])}"];'
        )

    for source, target in graph.edges:
        edge_data = graph.edges[source, target]
        contribution = edge_data.get("contribution")
        edge_style = (
            'color="#166534", penwidth=2'
            if contribution is not None and contribution > 0
            else 'color="#CBD5E1", style=dashed'
        )
        edge_label = (
            f', label="contribuição: {contribution:g}"'
            if contribution is not None
            else ""
        )
        dot_lines.append(
            f'  "{dot_text(source)}" -> "{dot_text(target)}" '
            f'[{edge_style}{edge_label}];'
        )

    graph_inconsistencies = detect_inconsistencies(graph_answers)
    for item in graph_inconsistencies:
        color = "#DC2626" if item["severity"] == "Alta" else "#D97706"
        dot_lines.append(
            f'  "{dot_text(item["origem"])}" -> "{dot_text(item["destino"])}" '
            f'[color="{color}", fontcolor="{color}", penwidth=2.5, style=bold, '
            f'constraint=false, label="{item["relation"]["id"]}"];'
        )

    dot_lines.append("}")
    st.graphviz_chart("\n".join(dot_lines), use_container_width=True)

    if top_result:
        st.markdown(
            f"Intervenção sugerida: **{recommended_treatment}** "
            f"(pontuação normalizada de {top_result['score']:.0%})"
        )
    else:
        st.markdown(
            "Sem indicação suficiente: nenhum tratamento atingiu o limiar "
            f"mínimo de {graph_params['limiar_minimo']:.0%}."
        )
    st.caption(
        "Setas verdes: a habilidade contribuiu para a pontuação da "
        "intervenção. Tracejadas: não contribuiu. Vermelhas (alta) e laranja "
        "(moderada), com o código da relação: respostas inconsistentes entre "
        "as duas habilidades."
    )

    st.markdown("**Legenda**")
    legend_columns = st.columns(4)
    for column, (status, color) in zip(legend_columns, status_colors.items()):
        label = status if status is not None else "Em branco"
        column.markdown(
            f'<span style="display:inline-block;width:12px;height:12px;'
            f'background:{color};border:1px solid #64748B;margin-right:6px;">'
            f'</span>{label}',
            unsafe_allow_html=True,
        )

if active_tab_index == 4:
    st.subheader("Avaliação de usabilidade do protótipo (SUS)")
    st.markdown(
        "Esta avaliação usa a **System Usability Scale (SUS)**, um questionário "
        "padronizado de 10 afirmações sobre a facilidade de uso de um sistema. "
        "Leva cerca de 2 minutos. Responda **depois de usar o protótipo** "
        "(preencher o formulário, ver o resultado e a explicação), marcando o "
        "quanto você concorda com cada afirmação. Responda de forma espontânea; "
        "não há resposta certa ou errada."
    )
    st.caption(
        "Versão brasileira: Lourenço, Carmona e Lopes (2022), adaptada de "
        "Brooke (1996). As respostas são anônimas; a identificação é opcional."
    )

    if st.session_state.get("sus_enviado"):
        registro = st.session_state["sus_enviado"]
        nota = registro["pontuacao_sus"]
        st.success("Obrigado! Sua avaliação foi registrada.")
        status_email = st.session_state.get("sus_email")
        if status_email == "erro":
            st.caption("Não foi possível enviar a cópia por e-mail; a avaliação "
                       "ficou salva no servidor.")
        c1, c2, c3 = st.columns(3)
        c1.metric("Sua pontuação SUS", f"{nota:.1f}")
        c2.metric("Classificação", sus.adjetivo(nota))
        c3.metric("Aceitabilidade", sus.aceitabilidade(nota))
        if st.button("Registrar outra avaliação"):
            del st.session_state["sus_enviado"]
            st.rerun()
    else:
        opcoes = list(sus.ESCALA)
        with st.form("form_sus", clear_on_submit=False):
            col_a, col_b = st.columns(2)
            participante = col_a.text_input(
                "Identificação (opcional)",
                placeholder="Ex.: iniciais ou código P01",
            )
            perfil = col_b.selectbox("Perfil", sus.PERFIS, index=None,
                                     placeholder="Selecione")
            st.markdown(
                "**Escala:** 1 = Discordo totalmente · 2 = Discordo · "
                "3 = Neutro · 4 = Concordo · 5 = Concordo totalmente"
            )
            respostas_sus = []
            for i, item in enumerate(sus.ITENS_SUS, start=1):
                respostas_sus.append(st.radio(
                    f"**{i}.** {item}",
                    opcoes,
                    index=None,
                    horizontal=True,
                    format_func=lambda v: f"{v} – {sus.ESCALA[v]}",
                    key=f"sus_q{i}",
                ))

            st.markdown("---")
            st.markdown(
                "#### Sobre o formulário de habilidades\n"
                "Estas perguntas **não fazem parte da SUS** e não entram na "
                "pontuação. Elas ajudam a avaliar se o formulário tem o "
                f"tamanho e o nível de detalhe adequados ({len(SKILLS)} "
                "perguntas hoje)."
            )
            quantidade = st.radio(
                f"**A.** {sus.PERGUNTA_QUANTIDADE}",
                list(sus.ESCALA_QUANTIDADE),
                index=None,
                horizontal=True,
                format_func=lambda v: sus.ESCALA_QUANTIDADE[v],
                key="form_quantidade",
            )
            cobertura = st.radio(
                f"**B.** {sus.PERGUNTA_COBERTURA}",
                opcoes,
                index=None,
                horizontal=True,
                format_func=lambda v: f"{v} – {sus.ESCALA[v]}",
                key="form_cobertura",
            )
            sugestao = st.text_area(
                f"**C.** {sus.PERGUNTA_SUGESTAO} (opcional)",
                placeholder="Ex.: dividir Vestuário em vestir parte de cima e "
                            "parte de baixo; incluir ...",
            )

            st.markdown("---")
            comentario = st.text_area(
                "Comentários ou sugestões gerais (opcional, não entra na pontuação)"
            )
            enviado = st.form_submit_button("Enviar avaliação", type="primary")

        if enviado:
            faltando = [str(i) for i, r in enumerate(respostas_sus, start=1) if r is None]
            if faltando:
                st.error("Responda todas as afirmações. Faltam: "
                         + ", ".join(faltando) + ".")
            elif perfil is None:
                st.error("Selecione o seu perfil.")
            elif quantidade is None or cobertura is None:
                st.error("Responda as perguntas A e B sobre o formulário.")
            else:
                registro = sus.salvar_resposta(
                    participante, perfil, respostas_sus, comentario,
                    quantidade=quantidade, cobertura=cobertura, sugestao=sugestao,
                )
                for chave in ([f"sus_q{i}" for i in range(1, 11)]
                              + ["form_quantidade", "form_cobertura"]):
                    st.session_state.pop(chave, None)
                st.session_state["sus_enviado"] = registro
                st.session_state["sus_email"] = enviar_avaliacao_por_email(registro)
                st.rerun()

    st.divider()
    with st.expander("Resultados consolidados (pesquisador)"):
        linhas = sus.carregar_respostas()
        r = sus.resumo(linhas)
        if not r["n"]:
            st.info("Nenhuma avaliação registrada ainda.")
        else:
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Avaliações", r["n"])
            c2.metric("Média SUS", f"{r['media']:.1f}",
                      delta=f"{r['media'] - 68:+.1f} vs. média de referência (68)")
            c3.metric("Classificação da média", r["adjetivo"])
            c4.metric("Aceitabilidade", r["aceitabilidade"])
            st.write(
                f"Desvio padrão: {r['desvio']:.1f} · Mediana: {r['mediana']:.1f} · "
                f"Mínimo: {r['minimo']:.1f} · Máximo: {r['maximo']:.1f}"
                + (f" · Alfa de Cronbach: {r['alfa']:.2f}" if r["alfa"] is not None
                   else " · Alfa de Cronbach: requer ao menos 3 avaliações")
            )

            st.markdown("**Média de concordância por item** (1 a 5)")
            st.caption("Itens ímpares são positivos (quanto maior, melhor); "
                       "itens pares são negativos (quanto menor, melhor).")
            st.table([
                {"Item": i, "Afirmação": texto,
                 "Sentido": "positivo" if i % 2 else "negativo",
                 "Média": f"{media:.2f}"}
                for i, (texto, media) in enumerate(
                    zip(sus.ITENS_SUS, r["media_itens"]), start=1)
            ])

            st.markdown("**Pontuação por avaliação**")
            st.bar_chart(
                {"Pontuação SUS": [l["pontuacao_sus"] for l in linhas]},
                y_label="SUS (0–100)",
            )
            st.markdown("---")
            st.markdown("**Avaliação do formulário de habilidades** (fora da SUS)")
            rf = sus.resumo_formulario(linhas)
            if not rf["n_quantidade"] and not rf["n_cobertura"]:
                st.info("Nenhuma resposta sobre o formulário ainda.")
            else:
                f1, f2, f3 = st.columns(3)
                adequada = rf["distribuicao_quantidade"]["Adequada"]
                f1.metric("Acham a quantidade adequada",
                          f"{adequada} de {rf['n_quantidade']}")
                if rf["media_cobertura"] is not None:
                    f2.metric("Cobertura (média de 1 a 5)",
                              f"{rf['media_cobertura']:.2f}")
                    f3.metric("Concordam que cobre bem (4 ou 5)",
                              f"{rf['concordam_cobertura']} de {rf['n_cobertura']}")
                g1, g2 = st.columns(2)
                with g1:
                    st.caption(f"A. {sus.PERGUNTA_QUANTIDADE}")
                    st.table([{"Resposta": k, "Avaliações": v}
                              for k, v in rf["distribuicao_quantidade"].items()])
                with g2:
                    st.caption(f"B. {sus.PERGUNTA_COBERTURA}")
                    st.table([{"Resposta": k, "Avaliações": v}
                              for k, v in rf["distribuicao_cobertura"].items()])
                if rf["sugestoes"]:
                    st.caption(f"C. {sus.PERGUNTA_SUGESTAO}")
                    st.markdown("\n".join(f"- *{perfil}:* {texto}"
                                          for perfil, texto in rf["sugestoes"]))
            st.markdown("---")
            st.download_button(
                "Baixar respostas (CSV)",
                data=sus.exportar_csv(linhas),
                file_name="respostas_sus.csv",
                mime="text/csv",
            )
            st.caption(
                "Cálculo (Brooke, 1996): itens ímpares valem resposta − 1; itens "
                "pares valem 5 − resposta; a soma é multiplicada por 2,5. "
                "Classificação: escala de adjetivos de Bangor, Kortum e Miller "
                "(2009); aceitabilidade: Bangor, Kortum e Miller (2008). As "
                "respostas ficam em avaliacoes/respostas_sus.csv."
            )

st.divider()
st.caption("Protótipo do TCC2, em desenvolvimento. Os nomes das intervenções e regras "
           "ainda serão validados com os profissionais da AMAES.")
