# TEAjuda — recomendação explicável de intervenções (protótipo do TCC)

## Objetivo

Demonstrar uma alternativa mais simples e explicável ao uso de uma rede neural:

**Prontuário → Formulário de classificação → Grafo de habilidades → Motor de regras → Tratamentos ordenados**

O protótipo não pretende realizar diagnóstico nem substituir avaliação profissional.

## Executar

```bash
pip install -r requirements.txt
python -m streamlit run app.py
```

Depois abra o endereço indicado pelo Streamlit no navegador.

## Estrutura conceitual

### Entrada
Para cada habilidade do domínio de autocuidado ou motor, o avaliador informa:

- Independente = 0
- Realiza com auxílio = 1
- Não realiza = 2

Todas as habilidades começam sem seleção. Quando uma pergunta permanece sem
preenchimento, ela é considerada uma habilidade que não foi trabalhada e não
contribui para a pontuação do grafo.

O formulário contém **30 habilidades**, derivadas do IPO e divididas
igualmente entre os três tratamentos específicos (10 para cada):

| Domínio | Tratamento que trabalha | Habilidades |
|---|---|---|
| Autocuidado | Treino de habilidades de autocuidado | 10 |
| Motor grosso | Treino de habilidades motoras grossas | 10 |
| Motor fino | Treino de habilidades motoras finas | 10 |
| **Total** | | **30** |

No código, motor grosso e motor fino pertencem ao mesmo domínio `motor` (20
habilidades). A separação entre os dois é feita pelo tratamento que trabalha
cada habilidade.

| Código | Autocuidado | Código | Motor grosso | Código | Motor fino |
|---|---|---|---|---|---|
| AC01 | Alimentação | MO01 | Locomoção geral | MO06 | Preensão |
| AC02 | Escovação | MO02 | Subir e descer escadas | MO07 | Encaixe de pinos e argolas |
| AC03 | Fio dental | MO16 | Saltos | MO08 | Empilhar peças |
| AC04 | Cuidado com o corpo | MO17 | Brinquedos de parque | MO09 | Enfiagem de contas |
| AC05 | Cuidado com o cabelo | MO18 | Triciclo, bicicleta e patinete | MO10 | Dobrar papel |
| AC06 | Cuidado com o rosto | MO03 | Equilíbrio estático | MO11 | Montagem de quebra-cabeças |
| AC07 | Cuidado com as mãos | MO04 | Equilíbrio dinâmico | MO12 | Preensão e controle de lápis |
| AC08 | Vestuário | MO05 | Arremessar e rolar bola | MO13 | Escrita, cópia de letras e desenho |
| AC09 | Manuseio de ajustes | MO19 | Receber e quicar bola | MO14 | Uso de tesoura |
| AC10 | Tarefas de banheiro | MO20 | Chutar e rebater bola | MO15 | Manipulação de fechos, trincos e maçanetas |

Os códigos são os usados na importação de formulários e em
`base_conhecimento/*.csv`. Os códigos do motor grosso não são sequenciais
porque MO16 a MO20 foram criados na ampliação descrita abaixo. A lista
está em `motor_regras.py` (`SKILL_CATALOG`), e os itens do IPO de cada
habilidade, em `base_conhecimento/habilidades_ipo.csv`. Das 30 habilidades,
29 têm itens do IPO. *Fio dental* não tem item correspondente.

O motor grosso tinha 5 habilidades. Com tão poucas, uma única dificuldade já
indicava o tratamento, o que quase não acontecia nos outros dois. Por isso ele
foi ampliado para 10, usando apenas itens da área motora do IPO: a antiga
"Locomoção específica" foi dividida em Escadas, Saltos e Brinquedos de parque; a
antiga habilidade de bolas foi dividida em três; e Triciclo, bicicleta e
patinete foi criada com itens do IPO que ainda não estavam mapeados (M-87, M-107,
M-131, M-132, M-135). Outros itens motores grossos que não estavam mapeados
também entraram nas novas habilidades (M-60, M-88, M-100, M-101, M-115, M-128,
M-133, M-136, M-138, M-140). Com isso, o formulário passou de 25 para 30
habilidades.

### Importação de formulários

No menu lateral, em **Ferramentas de teste**, é possível importar um CSV ou TXT
com as colunas `habilidade_id,resposta` ou `acompanhado_id,habilidade_id,resposta`.
Arquivos antigos que usam a coluna `paciente_id` continuam sendo aceitos.

- `habilidade_id`: um dos 30 códigos da tabela acima.
- `resposta`: 0 = em branco, 1 = Independente, 2 = Realiza com auxílio,
  3 = Não realiza.
- Cada acompanhado precisa ter as **30 habilidades**, sem repetição. Se faltar
  alguma, o arquivo não é aplicado e o sistema lista os códigos ausentes.

O botão "Baixar modelo CSV vazio" gera o arquivo já com os 30 códigos.

### Grafo

Existem três tipos principais de relação:

1. **habilidade → tratamento**
   - indica que determinado tratamento trabalha aquela habilidade.

2. **habilidade → habilidade**
   - relações derivadas do *Inventário Portage Operacionalizado* (IPO), de três tipos:
     **pré-requisito** (a origem é necessária para o destino), **composição** (a origem é
     parte do destino) e **facilitação** (a origem favorece o destino). Causalidade ainda
     não é modelada.
   - ficam em `base_conhecimento/relacoes_habilidades.csv`, com os itens do IPO e a
     justificativa de cada uma, e podem ser editadas no Excel (separador `;`). O mapeamento
     das 30 habilidades para os itens do IPO está em `base_conhecimento/habilidades_ipo.csv`.
   - hoje são **28 relações**: 18 de pré-requisito, 2 de composição e 8 de facilitação.
     Elas envolvem 22 das 30 habilidades. As outras 8 ainda não têm nenhuma relação e
     pontuam só de forma direta: Cuidado com o corpo, Cuidado com o rosto, Cuidado com
     as mãos, Brinquedos de parque, Triciclo, bicicleta e patinete, Arremessar e rolar
     bola, Receber e quicar bola e Chutar e rebater bola.

3. **resposta → peso**
   - a resposta do formulário transforma a classificação em uma evidência quantitativa.

### Motor de regras

O sistema soma os pesos das dificuldades relacionadas a cada tratamento.

Exemplo:

- Escovação = "Não realiza" → peso 2
- Treino de habilidades de autocuidado trabalha Escovação
- tratamento recebe +2

Uma relação indireta pode receber peso parcial:

- Preensão = "Realiza com auxílio" → peso 1
- Preensão é pré-requisito de Escovação
- tratamento recebe +0,5 se trabalha Escovação (0,25 se a relação for de facilitação)

A soma é **normalizada** pela pontuação máxima que o tratamento poderia atingir, considerando
só as habilidades avaliadas. Assim, tratamentos que cobrem muitas habilidades não ficam em
vantagem só por serem maiores.

- Um tratamento abaixo de **15%** não é indicado. Se nenhum for indicado, o resultado é
  "sem indicação suficiente".
- A **intervenção integrada** não pontua por habilidade. Ela é indicada quando pelo menos
  **2 tratamentos específicos atingem 30%**, ou seja, quando a dificuldade está distribuída
  entre domínios. Nesse caso aparece em 1º lugar.

Os três limiares (15%, 30% e 2 tratamentos) são os **valores padrão**. Na aba
**Resultado**, o bloco "Limiares de indicação" permite ajustá-los durante a sessão,
com uma explicação curta de cada um e um botão para restaurar os padrões. Os
valores ajustados valem também para as abas Explicação e Grafo, mas não alteram a
base de conhecimento nem o gerador do grafo, que sempre usa os padrões.

### Inconsistências

O sistema avisa quando as respostas se contradizem segundo as relações. Por exemplo, Escovação
"Independente" com o pré-requisito Preensão "Não realiza" gera um alerta **alto**. Se o
pré-requisito estiver "com auxílio", o alerta é **moderado**. Vale o mesmo para composição,
com o todo "Independente" e a parte com dificuldade. Facilitação não gera alerta.

As inconsistências aparecem na aba Resultado e no grafo do acompanhado, com a fundamentação no IPO.
**São apenas alertas: não alteram a pontuação nem a recomendação.**

Os dados e as regras ficam em `motor_regras.py`, incluindo os limiares no topo do arquivo.
Esse módulo é usado pelo `app.py` e pelo gerador do grafo de conhecimento
(`grafo de conhecimento/`), então os dois sempre produzem o mesmo resultado.

## O que deve ser validado no TCC

Os nomes e pesos deste protótipo são apenas ilustrativos. Para a versão acadêmica, recomenda-se levantar com profissionais:

- quais habilidades entram no formulário (hoje 30, 10 por tratamento) e se a
  divisão do motor grosso em 10 habilidades é adequada;
- como cada habilidade deve ser classificada;
- quais tratamentos trabalham cada habilidade;
- as relações entre habilidades e o tipo de cada uma (`base_conhecimento/relacoes_habilidades.csv`),
  inclusive se as 8 habilidades sem nenhuma relação devem ganhar alguma;
- a numeração dos itens do IPO na edição do Manual usada no TCC;
- quais regras determinam prioridade;
- como lidar com empate;
- quais resultados devem ser considerados "sem indicação suficiente".

Uma etapa particularmente importante é validar as regras com especialistas e registrar o racional de cada regra.

## Avaliação de usabilidade (SUS)

A aba **5. Avaliação** aplica a *System Usability Scale* (Brooke, 1996), na versão
brasileira de Lourenço, Carmona e Lopes (2022, *Aquichan* 22(2), e2228). São 10
afirmações respondidas de 1 (discordo totalmente) a 5 (concordo totalmente).

- Pontuação: itens ímpares valem `resposta − 1`, itens pares valem `5 − resposta`;
  a soma × 2,5 dá um valor de 0 a 100. A média de referência é 68.
- Classificação pela escala de adjetivos de Bangor, Kortum e Miller (2009) e
  aceitabilidade (Bangor, Kortum e Miller, 2008).
- As respostas são gravadas em `avaliacoes/respostas_sus.csv` (separador `;`) e
  podem ser baixadas na própria aba, junto com média, desvio padrão, mediana,
  média por item e alfa de Cronbach (a partir de 3 avaliações).
- O cálculo fica em `avaliacao_sus.py`.
- Depois da SUS há três perguntas complementares sobre o formulário, que **não
  entram na pontuação SUS**: (A) se a quantidade de perguntas é adequada (de
  "muito poucas" a "excessivas"); (B) se as habilidades cobrem de forma
  satisfatória o desempenho em autocuidado e motricidade (escala de 1 a 5); e
  (C) sugestões de habilidades a incluir, dividir ou agrupar (texto livre). O
  resumo aparece nos resultados consolidados e as respostas vão no CSV e no
  e-mail.
- **Cópia por e-mail (opcional):** copie `.streamlit/secrets.toml.exemplo` para
  `.streamlit/secrets.toml` e preencha a seção `[email]` com uma senha de app do
  Gmail. A cada avaliação, chega um e-mail com as respostas e, em anexo, o CSV com
  todas as avaliações. Sem esse arquivo, o envio fica desligado; uma falha no envio
  não impede que a avaliação seja salva.
