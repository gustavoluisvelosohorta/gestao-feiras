import itertools
import re
from contextlib import contextmanager
import unicodedata
import streamlit as st
from supabase import create_client
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

# =====================================================
# CONFIGURAÇÃO GERAL
# =====================================================

st.set_page_config(
    page_title="Gestão de Clientes",
    page_icon="📊",
    layout="wide"
)

# =====================================================
# CONEXÃO COM SUPABASE
# =====================================================

if "supabase" not in st.session_state:
    st.session_state.supabase = create_client(
        st.secrets["supabase"]["url"],
        st.secrets["supabase"]["key"]
    )

supabase = st.session_state.supabase

if "usuario_email" not in st.session_state:
    st.session_state.usuario_email = None


# =====================================================
# FUNÇÕES AUXILIARES
# =====================================================

def buscar_todos_paginado(criar_consulta, tamanho_pagina=1000):
    """Executa uma consulta Supabase em páginas até recuperar todos os registros.

    criar_consulta deve retornar uma nova consulta já configurada (filtros,
    ordenação e seleção). A consulta é recriada em cada página para evitar
    reutilizar um builder já executado.
    """
    registros = []
    inicio = 0
    while True:
        resposta = criar_consulta().range(
            inicio, inicio + tamanho_pagina - 1
        ).execute()
        lote = resposta.data or []
        registros.extend(lote)
        if len(lote) < tamanho_pagina:
            break
        inicio += tamanho_pagina
    return registros

def buscar_clientes():
    return buscar_todos_paginado(lambda: (
        supabase.table("clientes").select("*").order("data_inicio", desc=True)
    ))


def buscar_produtos():
    return buscar_todos_paginado(lambda: (
        supabase.table("produtos").select("*").order("nome")
    ))


def chave_ordenacao_cliente(nome):
    """Chave alfabética sem acentos e sem diferença de maiúsculas."""
    decomposto = unicodedata.normalize("NFKD", nome or "")
    return "".join(
        caractere for caractere in decomposto
        if not unicodedata.combining(caractere)
    ).casefold()


def ordenar_clientes(clientes):
    """Clientes em ordem alfabética previsível, ignorando acentos."""
    return sorted(
        clientes,
        key=lambda cliente: (
            chave_ordenacao_cliente(cliente.get("nome")),
            (cliente.get("nome") or "").casefold(),
            str(cliente.get("id")),
        ),
    )


def seletor_cliente(
    clientes,
    *,
    rotulo,
    chave,
    modo="obrigatorio",
    rotulo_opcao=None,
    valor_inicial=None,
):
    """
    Seletor padrão de um cliente.

    Modos:
    - "obrigatorio": começa vazio, salvo valor_inicial válido informado;
    - "filtro": começa em "Todos os clientes" (None);
    - "opcional": começa em "Sem cliente (despesa geral)" (None);
    - "edicao": começa no valor_inicial, ou vazio se ele não for válido.
    """
    clientes_ordenados = ordenar_clientes(clientes)
    clientes_por_id = {cliente["id"]: cliente for cliente in clientes_ordenados}
    ids = [cliente["id"] for cliente in clientes_ordenados]

    if modo in ("filtro", "opcional"):
        opcoes = [None] + ids
    else:
        opcoes = ids

    # Descarta valor antigo que não existe mais nas opções (inclusive
    # valores de versões anteriores do campo, como nomes em Relatórios).
    if chave in st.session_state and st.session_state[chave] not in opcoes:
        st.session_state.pop(chave, None)

    nomes_repetidos = {
        nome
        for nome in (cliente.get("nome") or "" for cliente in clientes_ordenados)
        if sum(
            1
            for cliente in clientes_ordenados
            if (cliente.get("nome") or "") == nome
        ) > 1
    }

    def formatar(item_id):
        if item_id is None:
            if modo == "filtro":
                return "Todos os clientes"
            return "Sem cliente (despesa geral)"

        cliente = clientes_por_id[item_id]
        nome = cliente.get("nome") or "Cliente sem nome"

        if rotulo_opcao is not None:
            rotulo = rotulo_opcao(item_id)
            if nome in nomes_repetidos:
                complemento = cliente.get("local") or f"cadastro {item_id}"
                if f"· {complemento}" in rotulo:
                    return rotulo
                if " — " in rotulo:
                    inicio, restante = rotulo.split(" — ", 1)
                    return f"{inicio} · {complemento} — {restante}"
                return f"{rotulo} · {complemento}"
            return rotulo

        # Nomes iguais continuam selecionáveis pelo ID; o local ajuda
        # a diferenciar sem mudar o cadastro.
        if nome in nomes_repetidos:
            complemento = cliente.get("local") or f"cadastro {item_id}"
            return f"{nome} · {complemento}"

        return nome

    argumentos = {
        "options": opcoes,
        "format_func": formatar,
        "key": chave,
        "placeholder": "Selecione o cliente",
    }

    # Com valor já guardado na sessão, o Streamlit usa esse valor;
    # passar index junto geraria aviso e poderia sobrescrever a escolha.
    if chave not in st.session_state:
        if modo == "filtro":
            argumentos["index"] = 0
        elif modo == "opcional":
            argumentos["index"] = (
                opcoes.index(valor_inicial) if valor_inicial in ids else 0
            )
        elif valor_inicial in ids:
            argumentos["index"] = ids.index(valor_inicial)
        else:
            argumentos["index"] = None

    return st.selectbox(rotulo, **argumentos)


def rotulo_cliente_unico(cliente, clientes):
    """Nome do cliente, com local quando há outro cliente de mesmo nome."""
    nome = cliente.get("nome") or "Cliente sem nome"
    repetido = sum(
        1 for item in clientes if (item.get("nome") or "") == nome
    ) > 1
    if repetido:
        complemento = cliente.get("local") or f"cadastro {cliente.get('id')}"
        return f"{nome} · {complemento}"
    return nome


def nomes_clientes(clientes):
    """Dicionário {id: rótulo} em ordem alfabética para seletor múltiplo."""
    return {
        cliente["id"]: rotulo_cliente_unico(cliente, clientes)
        for cliente in ordenar_clientes(clientes)
    }


def normalizar_busca(texto):
    """Texto sem acentos e sem diferença entre maiúsculas e minúsculas."""
    decomposto = unicodedata.normalize("NFKD", texto or "")
    return "".join(
        caractere for caractere in decomposto
        if not unicodedata.combining(caractere)
    ).casefold()


def busca_corresponde(termo, *partes):
    """Busca simples ignorando acentos nos dois lados da comparação."""
    termo_normalizado = normalizar_busca((termo or "").strip())
    if not termo_normalizado:
        return True
    texto_busca = " ".join(str(parte or "") for parte in partes)
    return termo_normalizado in normalizar_busca(texto_busca)


def contagem_resultados(
    quantidade,
    singular,
    plural,
    participio_singular="encontrado",
    participio_plural="encontrados",
):
    """Frase de contagem com singular/plural corretos."""
    if quantidade == 1:
        return f"1 {singular} {participio_singular}"
    return f"{quantidade} {plural} {participio_plural}"


def limpar_valores_filtro(valores):
    """Volta as chaves de filtro informadas aos padrões seguros da tela."""
    for chave, valor in valores.items():
        st.session_state[chave] = valor


def botao_limpar_filtros(chave, valores):
    """Botão padrão para desfazer os vários filtros da tela atual."""
    st.button(
        "Limpar filtros",
        icon=":material/filter_alt_off:",
        key=chave,
        on_click=limpar_valores_filtro,
        args=(valores,),
    )


def botao_limpar_busca(chave, chave_busca):
    """Botão das telas em que o único critério é o texto de busca."""
    st.button(
        "Limpar busca",
        icon=":material/search_off:",
        key=chave,
        on_click=limpar_valores_filtro,
        args=({chave_busca: ""},),
    )


def campo_busca(rotulo, chave, placeholder, mostrar_limpar=True):
    """
    Campo de busca padrão das listas.

    A comparação sem acento é feita por busca_corresponde(). Quando
    mostrar_limpar está ativo, um botão ao lado limpa só esta busca;
    nas listas com vários critérios, o botão "Limpar filtros" cumpre
    esse papel para a tela inteira. Nas listas só com busca, o botão
    correspondente é "Limpar busca".
    """
    if not mostrar_limpar:
        return st.text_input(
            rotulo,
            placeholder=placeholder,
            key=chave,
        )

    col_busca, col_limpar = st.columns(
        [5, 1], vertical_alignment="bottom"
    )
    with col_busca:
        busca = st.text_input(
            rotulo,
            placeholder=placeholder,
            key=chave,
        )
    with col_limpar:
        st.button(
            "Limpar",
            icon=":material/search_off:",
            key=f"{chave}_limpar",
            on_click=limpar_valores_filtro,
            args=({chave: ""},),
            disabled=not str(st.session_state.get(chave) or "").strip(),
            width="stretch",
        )
    return busca


@contextmanager
def barra_filtros():
    """Agrupa os filtros de uma tela no mesmo padrão visual."""
    with st.container(border=True):
        st.markdown("**Filtros**")
        yield


def legenda_campos_obrigatorios():
    """Legenda única dos formulários com campos marcados com *."""
    st.caption("\\* Campos obrigatórios")


def texto_campos_faltantes(campos):
    """Frase única nomeando todos os campos que faltam ou estão inválidos."""
    campos = [campo for campo in campos if campo]
    return "Confira os campos obrigatórios: " + ", ".join(campos) + "."


def aviso_campos_faltantes(campos):
    """Mostra o aviso único de campos faltantes/inválidos."""
    campos = [campo for campo in campos if campo]
    if campos:
        st.warning(texto_campos_faltantes(campos))
    return bool(campos)


def navegar_estado(estado):
    """Abre módulo/seção a partir de um estado vazio, sem gravar nada."""
    for chave, valor in estado.items():
        st.session_state[chave] = valor
    st.session_state["versao_menu"] = (
        st.session_state.get("versao_menu", 0) + 1
    )


def estado_vazio(
    mensagem,
    rotulo_acao=None,
    chave=None,
    on_click=None,
    args=(),
    icone=":material/add:",
):
    """Mensagem de lista vazia com a próxima ação, quando fizer sentido."""
    st.info(mensagem)
    if rotulo_acao and chave and on_click:
        st.button(
            rotulo_acao,
            icon=icone,
            key=chave,
            on_click=on_click,
            args=args,
        )


LIMITE_FICHAS_LISTA = 20


def fichas_visiveis(itens, chave, assinatura):
    """Primeiras fichas da lista; busca/filtro novo volta ao limite inicial.

    A contagem e os totais da tela continuam calculados sobre todos os
    itens filtrados. Aqui só muda quantas fichas são desenhadas.
    """
    chave_limite = f"{chave}_limite_fichas"
    chave_assinatura = f"{chave}_assinatura_fichas"
    assinatura = repr(assinatura)
    if st.session_state.get(chave_assinatura) != assinatura:
        st.session_state[chave_assinatura] = assinatura
        st.session_state[chave_limite] = LIMITE_FICHAS_LISTA
    limite = int(
        st.session_state.get(chave_limite) or LIMITE_FICHAS_LISTA
    )
    return list(itens[:limite])


def _aumentar_limite_fichas(chave, total):
    chave_limite = f"{chave}_limite_fichas"
    atual = int(st.session_state.get(chave_limite) or LIMITE_FICHAS_LISTA)
    st.session_state[chave_limite] = min(total, atual + LIMITE_FICHAS_LISTA)


def _diminuir_limite_fichas(chave):
    st.session_state[f"{chave}_limite_fichas"] = LIMITE_FICHAS_LISTA


def botao_mostrar_mais(total, chave):
    """Botões para revelar mais fichas ou voltar ao limite inicial.

    Só muda quantas fichas são desenhadas; busca, filtro, ordem,
    contagem e totais da tela continuam exatamente como estavam.
    """
    if total <= LIMITE_FICHAS_LISTA:
        return
    limite = int(
        st.session_state.get(f"{chave}_limite_fichas")
        or LIMITE_FICHAS_LISTA
    )
    mostradas = min(total, limite)
    st.caption(f"Mostrando {mostradas} de {total} fichas.")
    botoes = []
    if mostradas > LIMITE_FICHAS_LISTA:
        botoes.append(
            (
                "Mostrar menos",
                ":material/expand_less:",
                f"{chave}_mostrar_menos",
                _diminuir_limite_fichas,
                (chave,),
            )
        )
    if mostradas < total:
        botoes.append(
            (
                "Mostrar mais",
                ":material/expand_more:",
                f"{chave}_mostrar_mais",
                _aumentar_limite_fichas,
                (chave, total),
            )
        )
    if len(botoes) == 1:
        rotulo, icone, chave_botao, ao_clicar, argumentos = botoes[0]
        st.button(
            rotulo,
            icon=icone,
            key=chave_botao,
            on_click=ao_clicar,
            args=argumentos,
        )
        return
    for coluna, (rotulo, icone, chave_botao, ao_clicar, argumentos) in zip(
        st.columns(len(botoes)), botoes
    ):
        with coluna:
            st.button(
                rotulo,
                icon=icone,
                key=chave_botao,
                on_click=ao_clicar,
                args=argumentos,
                width="stretch",
            )

def cancelar_formulario(chave_flag=None, chaves=(), prefixos=(), valores=None):
    """Cancela um formulário sem gravar.

    Limpa apenas o estado informado e, quando há uma flag de retorno,
    marca a volta para a lista. A troca de seção é feita no início do
    módulo, antes do widget de seção ser criado.
    """
    for chave in chaves:
        st.session_state.pop(chave, None)

    for prefixo in prefixos:
        for chave in list(st.session_state.keys()):
            if chave.startswith(prefixo):
                st.session_state.pop(chave, None)

    for chave, valor in (valores or {}).items():
        st.session_state[chave] = valor

    if chave_flag:
        st.session_state[chave_flag] = True


def botoes_formulario(
    chave,
    rotulo_salvar,
    *,
    chave_salvar=None,
    chave_cancelar=None,
    rotulo_cancelar="Cancelar",
    processando=False,
    rotulo_processando=None,
    desabilitar_salvar=False,
    desabilitar_cancelar=False,
    on_click_salvar=None,
    args_salvar=(),
    on_click_cancelar=None,
    args_cancelar=(),
    formulario=False,
    icone_salvar=":material/save:",
    icone_cancelar=":material/close:",
):
    """Par padrão Cancelar + ação principal dos formulários.

    Retorna (cancelar, salvar). Quando a ação principal usa callback e
    trava contra clique repetido, o retorno pode ser ignorado e o
    comportamento anterior é preservado.
    """
    criar_botao = st.form_submit_button if formulario else st.button
    col_cancelar, col_salvar = st.columns(2)

    with col_cancelar:
        cancelar = criar_botao(
            rotulo_cancelar,
            icon=icone_cancelar,
            key=chave_cancelar or f"{chave}_cancelar",
            disabled=processando or desabilitar_cancelar,
            on_click=on_click_cancelar,
            args=args_cancelar,
            width="stretch",
        )

    with col_salvar:
        salvar = criar_botao(
            rotulo_processando if processando and rotulo_processando else rotulo_salvar,
            icon=icone_salvar,
            type="primary",
            key=chave_salvar or f"{chave}_salvar",
            disabled=processando or desabilitar_salvar,
            on_click=on_click_salvar,
            args=args_salvar,
            width="stretch",
        )

    return cancelar, salvar


def botao_destrutivo(
    rotulo,
    chave,
    *,
    desabilitado=False,
    on_click=None,
    args=(),
    formulario=False,
    icone=":material/delete:",
    largura="stretch",
):
    """Botão destrutivo vermelho, nunca no azul da ação principal.

    O Streamlit só oferece primary/secondary/tertiary; por isso o
    botão nasce secondary e recebe o vermelho pelo CSS global a partir
    do prefixo de chave gc_destrutivo_.
    """
    if not chave.startswith("gc_destrutivo_"):
        chave = f"gc_destrutivo_{chave}"

    criar_botao = st.form_submit_button if formulario else st.button
    return criar_botao(
        rotulo,
        icon=icone,
        type="secondary",
        key=chave,
        disabled=desabilitado,
        on_click=on_click,
        args=args,
        width=largura,
    )


def confirmacao_exclusao(
    chave,
    titulo,
    texto,
    rotulo_confirmar,
    *,
    rotulo_cancelar="Cancelar",
    texto_confirmacao=None,
    chave_confirmacao=None,
    processando=False,
    rotulo_processando=None,
    desabilitar_confirmar=False,
    on_click_confirmar=None,
    args_confirmar=(),
    on_click_cancelar=None,
    args_cancelar=(),
    formulario=False,
    icone_confirmar=":material/delete:",
):
    """Confirmação padrão de exclusão/cancelamento.

    Mostra título, consequência, caixa Confirmo... quando informada e
    os botões Cancelar + Sim, ... em vermelho. Retorna
    (cancelar, confirmar). A caixa de confirmação continua sendo uma
    trava: sem marcar, o botão destrutivo fica desabilitado.
    """
    if titulo:
        st.markdown(f"**{titulo}**")
    if texto:
        st.warning(texto)

    confirmado = True
    if texto_confirmacao:
        confirmado = st.checkbox(
            texto_confirmacao,
            key=chave_confirmacao or f"{chave}_confirmacao",
        )

    col_cancelar, col_confirmar = st.columns(2)
    criar_botao = st.form_submit_button if formulario else st.button

    with col_cancelar:
        cancelar = criar_botao(
            rotulo_cancelar,
            icon=":material/close:",
            key=f"{chave}_cancelar",
            disabled=processando,
            on_click=on_click_cancelar,
            args=args_cancelar,
            width="stretch",
        )

    with col_confirmar:
        confirmar = botao_destrutivo(
            rotulo_processando if processando and rotulo_processando else rotulo_confirmar,
            f"{chave}_confirmar",
            desabilitado=(
                processando or desabilitar_confirmar or not confirmado
            ),
            on_click=on_click_confirmar,
            args=args_confirmar,
            formulario=formulario,
            icone=icone_confirmar,
        )

    return cancelar, confirmar


# =====================================================
# COMPONENTES VISUAIS
# =====================================================

# Reinicia a cada execução da página e garante uma chave única por cartão.
_contador_cartoes = itertools.count()


def cartao():
    """Contêiner com borda, no padrão visual de cartão do sistema."""
    return st.container(border=True, key=f"gc_card_{next(_contador_cartoes)}")


CORES_SELO = {
    "sucesso": ("green", ":material/check_circle:"),
    "neutro": ("gray", ":material/remove_circle:"),
    "aviso": ("orange", ":material/schedule:"),
    "erro": ("red", ":material/error:")
}


def selo(texto, tipo, destino=None):
    """Selo de situação (ícone, texto e cor)."""
    cor, icone = CORES_SELO[tipo]
    (destino or st).badge(texto, icon=icone, color=cor)


def abrir_secao(estado):
    """Abre uma seção já com o registro selecionado (usado nos menus)."""
    for chave, valor in estado.items():
        st.session_state[chave] = valor

    # Troca a identidade dos menus, para que o menu aberto se feche.
    st.session_state["versao_menu"] = (
        st.session_state.get("versao_menu", 0) + 1
    )


def menu_acoes(chave, acoes):
    """Menu de três pontos com atalhos para funções que já existem na tela."""
    versao = st.session_state.get("versao_menu", 0)

    with st.popover("⋯ Ações", help="Ações", key=f"menu_{chave}_{versao}"):
        for indice, (rotulo, icone, estado) in enumerate(acoes):
            st.button(
                rotulo,
                icon=icone,
                key=f"acao_{chave}_{indice}",
                on_click=abrir_secao,
                args=(estado,),
                width="stretch"
            )


def formatar_data(valor):
    if not valor:
        return "Não informada"
    return date.fromisoformat(valor).strftime("%d/%m/%Y")


def formatar_moeda(valor):
    return (
        f"R$ {float(valor or 0):,.2f}"
        .replace(",", "X")
        .replace(".", ",")
        .replace("X", ".")
    )


# =====================================================
# FUSO HORÁRIO (BRASÍLIA)
# =====================================================

try:
    FUSO_BRASIL = ZoneInfo("America/Sao_Paulo")
except Exception:
    # Alternativa caso o servidor não possua o banco de fusos (tzdata).
    # O Brasil não adota horário de verão atualmente.
    FUSO_BRASIL = timezone(timedelta(hours=-3), "America/Sao_Paulo")


def agora_brasil():
    return datetime.now(FUSO_BRASIL)


def converter_para_brasilia(valor):
    """
    Converte um valor vindo do banco (texto ISO ou datetime) para o
    horário de Brasília. Valores sem informação de fuso são tratados
    como horário de Brasília.
    """
    if valor is None or valor == "":
        return None

    if isinstance(valor, datetime):
        momento = valor
    else:
        texto = str(valor).strip().replace("Z", "+00:00")
        # Normaliza a fração de segundos para 6 dígitos.
        texto = re.sub(
            r"(\.\d+)",
            lambda m: (m.group(1) + "000000")[:7],
            texto,
            count=1
        )
        momento = datetime.fromisoformat(texto)

    if momento.tzinfo is None:
        return momento.replace(tzinfo=FUSO_BRASIL)

    return momento.astimezone(FUSO_BRASIL)


def formatar_data_hora_brasilia(valor, padrao="Não informada"):
    if not valor:
        return padrao

    try:
        return converter_para_brasilia(valor).strftime("%d/%m/%Y às %H:%M")
    except Exception:
        return str(valor)


def formatar_data_movimentacao(valor, padrao="Data não informada"):
    """
    Data (dd/mm/aaaa) de uma movimentação de estoque.
    Registros antigos foram gravados à meia-noite sem fuso (interpretada
    como UTC pelo banco): para eles a data é exibida como está, sem
    conversão, para não recuar um dia. Registros novos são gravados ao
    meio-dia de Brasília e convertidos normalmente.
    """
    if not valor:
        return padrao

    try:
        momento = converter_para_brasilia(valor)
        bruto = datetime.fromisoformat(
            str(valor).strip().replace("Z", "+00:00")
        ) if not isinstance(valor, datetime) else valor

        if bruto.hour == 0 and bruto.minute == 0 and bruto.second == 0:
            return bruto.strftime("%d/%m/%Y")

        return momento.strftime("%d/%m/%Y")
    except Exception:
        return str(valor)


# =====================================================
# LOGIN
# =====================================================

def tela_login():
    st.markdown(ESTILO_GLOBAL, unsafe_allow_html=True)
    aplicar_cores_do_tema()

    _, centro, _ = st.columns([1, 1.3, 1])
    with centro:
        formulario_login()


def formulario_login():
    st.title("Gestão de Clientes")
    st.caption("Gestão simples, organizada e integrada.")

    with cartao():
        st.subheader("Acesso ao sistema")

        with st.form("form_login"):
            email = st.text_input(
                "E-mail *",
                placeholder="Ex.: nome@dominio.com"
            )
            senha = st.text_input(
                "Senha *",
                type="password",
                placeholder="Digite sua senha"
            )
            legenda_campos_obrigatorios()
            entrar = st.form_submit_button(
                "Entrar",
                icon=":material/login:",
                type="primary",
                width="stretch"
            )

        if entrar:
            faltantes = []
            if not email:
                faltantes.append("e-mail")
            if not senha:
                faltantes.append("senha")
            if aviso_campos_faltantes(faltantes):
                pass
            else:
                try:
                    resposta = supabase.auth.sign_in_with_password({
                        "email": email,
                        "password": senha
                    })
                    st.session_state.usuario_email = resposta.user.email
                    st.rerun()
                except Exception:
                    st.error(
                        "Não foi possível entrar. Confira o e-mail e a senha."
                    )


# =====================================================
# FUNÇÕES DE DUPLICAÇÃO
# =====================================================

# Dois pedidos de duplicação do mesmo registro dentro deste intervalo são
# tratados como clique repetido.
JANELA_DUPLICACAO_SEGUNDOS = 8


def gerar_nome_copia(nome, nomes_existentes):
    """
    Gera "Nome - cópia"; se já existir, "Nome - cópia 2", "Nome - cópia 3"...
    Ao duplicar uma cópia, parte do nome original (sem acumular sufixos).
    """
    base = re.sub(
        r"\s+-\s+cópia(\s+\d+)?\s*$",
        "",
        (nome or "").strip(),
        flags=re.IGNORECASE
    )

    usados = {(n or "").strip().casefold() for n in nomes_existentes}

    candidato = f"{base} - cópia"
    numero = 2

    while candidato.casefold() in usados:
        candidato = f"{base} - cópia {numero}"
        numero += 1

    return candidato


def solicitar_duplicacao_produto():
    solicitar_acao_financeira(
        "trava_duplicar_produto",
        "duplicacao_produto_solicitada",
        {"origem_id": st.session_state.get("duplicar_produto_id")}
    )


def solicitar_duplicacao_cliente():
    solicitar_acao_financeira(
        "trava_duplicar_cliente",
        "duplicacao_cliente_solicitada",
        {
            "origem_id": st.session_state.get("duplicar_cliente_id"),
            "copiar": bool(
                st.session_state.get("duplicar_cliente_copiar", True)
            )
        }
    )


def voltar_para_lista(chave_flag):
    st.session_state[chave_flag] = True


def duplicar_produto(origem_id):
    """
    Cria uma cópia independente do produto: ID novo (gerado pelo banco),
    nome com " - cópia", código em branco (para respeitar a unicidade),
    descrição e situação preservadas. O original não é alterado.
    Retorna (nivel, texto, detalhe, novo_id).
    """
    assinatura = ("produto", str(origem_id))

    if assinatura_recente(
        "assinatura_duplicacao_produto",
        assinatura,
        JANELA_DUPLICACAO_SEGUNDOS
    ):
        return (
            "aviso",
            "Este produto acabou de ser duplicado. Aguarde alguns "
            "segundos antes de duplicar novamente.",
            None,
            None
        )

    try:
        origem = (
            supabase.table("produtos")
            .select("*")
            .eq("id", origem_id)
            .execute()
            .data
        )

        if not origem:
            return (
                "erro",
                "Produto não encontrado. Atualize a página e tente novamente.",
                None,
                None
            )

        origem = origem[0]
        nomes = [p.get("nome") or "" for p in buscar_produtos()]

    except Exception as erro:
        return (
            "erro",
            "Não foi possível carregar os dados do produto.",
            str(erro),
            None
        )

    nome_novo = gerar_nome_copia(origem["nome"], nomes)

    try:
        resposta = (
            supabase.table("produtos")
            .insert({
                "codigo": None,
                "nome": nome_novo,
                "descricao": origem.get("descricao"),
                "ativo": origem.get("ativo", True)
            })
            .execute()
        )

        novo_id = resposta.data[0]["id"]

    except Exception as erro:
        return (
            "erro",
            "Não foi possível duplicar o produto.",
            str(erro),
            None
        )

    guardar_assinatura("assinatura_duplicacao_produto", assinatura)

    return (
        "ok",
        f"Produto duplicado com sucesso! Você está editando "
        f"\"{nome_novo}\". Informe o novo código (se usar) e ajuste "
        "o nome e os demais dados.",
        None,
        novo_id
    )


def duplicar_cliente(origem_id, copiar_associacoes):
    """
    Cria uma cópia do cadastro do cliente (nome com " - cópia", local e
    observações preservados, início hoje e término em branco) e, se
    solicitado, copia os produtos associados com valores e quantidades
    planejadas. Vendas, estoque, acertos e despesas NÃO são copiados.
    Se algo falhar, a cópia é desfeita (rollback).
    Retorna (nivel, texto, detalhe, novo_id).
    """
    assinatura = ("cliente", str(origem_id))

    if assinatura_recente(
        "assinatura_duplicacao_cliente",
        assinatura,
        JANELA_DUPLICACAO_SEGUNDOS
    ):
        return (
            "aviso",
            "Este cliente acabou de ser duplicado. Aguarde alguns "
            "segundos antes de duplicar novamente.",
            None,
            None
        )

    try:
        origem = (
            supabase.table("clientes")
            .select("*")
            .eq("id", origem_id)
            .execute()
            .data
        )

        if not origem:
            return (
                "erro",
                "Cliente não encontrado. Atualize a página e tente novamente.",
                None,
                None
            )

        origem = origem[0]
        nomes = [f.get("nome") or "" for f in buscar_clientes()]

        associacoes = []

        if copiar_associacoes:
            associacoes = buscar_todos_paginado(lambda: (
                supabase.table("produtos_cliente").select("*").eq("cliente_id", origem_id)
            ))

    except Exception as erro:
        return (
            "erro",
            "Não foi possível carregar os dados do cliente.",
            str(erro),
            None
        )

    nome_novo = gerar_nome_copia(origem["nome"], nomes)
    novo_id = None

    try:
        resposta = (
            supabase.table("clientes")
            .insert({
                "nome": nome_novo,
                "local": origem.get("local"),
                "data_inicio": agora_brasil().date().isoformat(),
                "data_fim": None,
                "observacoes": origem.get("observacoes")
            })
            .execute()
        )

        novo_id = resposta.data[0]["id"]

        if associacoes:
            (
                supabase.table("produtos_cliente")
                .insert([
                    {
                        "cliente_id": novo_id,
                        "produto_id": a["produto_id"],
                        "valor_base_unitario": a["valor_base_unitario"],
                        "percentual_acrescimo": a.get("percentual_acrescimo"),
                        "preco_venda_publico": a["preco_venda_publico"],
                        "quantidade_levada": a.get("quantidade_levada") or 0,
                        "observacoes": a.get("observacoes")
                    }
                    for a in associacoes
                ])
                .execute()
            )

    except Exception as erro:
        if novo_id is not None:
            # Rollback: remove as associações e o cliente recém-criados.
            try:
                excluir_registro("produtos_cliente", "cliente_id", novo_id)
                excluir_registro("clientes", "id", novo_id)
            except Exception:
                return (
                    "erro",
                    "A duplicação falhou e não foi possível desfazê-la por "
                    f"completo. Confira o cliente \"{nome_novo}\" "
                    f"(identificador: {novo_id}) na lista de clientes.",
                    str(erro),
                    None
                )

        return (
            "erro",
            "Não foi possível duplicar o cliente. "
            "Nenhuma alteração foi mantida.",
            str(erro),
            None
        )

    guardar_assinatura("assinatura_duplicacao_cliente", assinatura)

    if copiar_associacoes:
        parte_produtos = (
            f"{len(associacoes)} produto(s) associado(s) copiado(s). "
        )
    else:
        parte_produtos = "Os produtos associados não foram copiados. "

    return (
        "ok",
        "Cliente duplicado com sucesso! "
        + parte_produtos
        + f"Você está editando \"{nome_novo}\". Atenção: o estoque do "
        "novo cliente começa zerado. Registre as entradas no módulo "
        "Estoque antes de vender.",
        None,
        novo_id
    )


# =====================================================
# MÓDULO CLIENTES
# =====================================================

def modulo_clientes():


    if st.session_state.get("limpar_nova_cliente", False):
        for chave in [
            "nova_nome", "nova_local", "nova_inicio",
            "nova_fim", "nova_informar_fim", "nova_observacoes"
        ]:
            st.session_state.pop(chave, None)
        st.session_state.limpar_nova_cliente = False

    if st.session_state.get("ir_lista_clientes", False):
        st.session_state["secao_clientes"] = "Lista de clientes"
        st.session_state.ir_lista_clientes = False

    pedido_duplicacao = st.session_state.pop(
        "duplicacao_cliente_solicitada", None
    )

    if pedido_duplicacao:
        try:
            with st.spinner("Duplicando o cliente... aguarde."):
                nivel, texto, detalhe, novo_id = duplicar_cliente(
                    pedido_duplicacao["origem_id"],
                    pedido_duplicacao["copiar"]
                )
        finally:
            st.session_state.pop("trava_duplicar_cliente", None)

        if nivel == "ok":
            st.session_state.mensagem_clientes = texto
            st.session_state.abrir_edicao_cliente = novo_id
        else:
            st.session_state.aviso_duplicacao_cliente = (
                nivel, texto, detalhe
            )

        st.rerun()

    novo_cliente_id = st.session_state.pop("abrir_edicao_cliente", None)

    if novo_cliente_id:
        st.session_state["secao_clientes"] = "Editar cliente"
        st.session_state["editar_cliente_id"] = novo_cliente_id

    mensagem = st.session_state.pop("mensagem_clientes", None)

    st.title("Clientes")
    st.caption(
        "Cadastre e acompanhe pessoas, empresas, restaurantes, "
        "eventos e outros clientes."
    )

    if mensagem:
        st.success(mensagem)

    try:
        clientes = buscar_clientes()
    except Exception as erro:
        st.error(f"Não foi possível carregar os clientes: {erro}")
        return

    hoje = date.today()
    total_clientes = len(clientes)
    clientes_futuras = sum(
        1 for cliente in clientes
        if date.fromisoformat(cliente["data_inicio"]) >= hoje
    )

    col1, col2 = st.columns(2)
    col1.metric("Total de clientes cadastrados", total_clientes)
    col2.metric("Clientes com início futuro", clientes_futuras)

    st.divider()

    secao = st.radio(
        "Área de trabalho",
        ["Lista de clientes", "Novo cliente", "Editar cliente", "Duplicar cliente"],
        horizontal=True,
        key="secao_clientes",
        label_visibility="collapsed"
    )

    st.divider()

    if secao == "Novo cliente":
        st.subheader("Cadastrar novo cliente")

        nome = st.text_input(
            "Nome do cliente *",
            placeholder="Ex.: Mano Down - TJ Raja",
            key="nova_nome"
        )

        local = st.text_input(
            "Local (opcional)",
            placeholder="Ex.: Tribunal de Justiça - Raja Gabaglia",
            key="nova_local"
        )

        col_inicio, col_fim, col_opcao = st.columns([1, 1, 1.2])

        with col_inicio:
            data_inicio = st.date_input(
                "Data de início *",
                value=date.today(),
                format="DD/MM/YYYY",
                key="nova_inicio"
            )

        with col_opcao:
            informar_fim = st.checkbox(
                "Informar data de término",
                key="nova_informar_fim"
            )

        with col_fim:
            data_fim_input = st.date_input(
                "Data de término (opcional)",
                value=data_inicio,
                format="DD/MM/YYYY",
                key="nova_fim",
                disabled=not informar_fim
            )
            data_fim = data_fim_input if informar_fim else None

        observacoes = st.text_area(
            "Observações (opcional)",
            placeholder=(
                "Endereço completo, referências de localização "
                "ou outras informações..."
            ),
            key="nova_observacoes"
        )

        legenda_campos_obrigatorios()

        _, salvar_cliente = botoes_formulario(
            "novo_cliente",
            "Salvar cliente",
            on_click_cancelar=cancelar_formulario,
            args_cancelar=(
                "ir_lista_clientes",
                (),
                (),
                {"limpar_nova_cliente": True},
            ),
        )

        if salvar_cliente:
            faltantes = []
            if not nome.strip():
                faltantes.append("nome do cliente")
            if data_fim and data_fim < data_inicio:
                faltantes.append(
                    "data de término igual ou posterior à data de início"
                )
            if aviso_campos_faltantes(faltantes):
                pass
            else:
                dados = {
                    "nome": nome.strip(),
                    "local": local.strip() or None,
                    "data_inicio": data_inicio.isoformat(),
                    "data_fim": data_fim.isoformat() if data_fim else None,
                    "observacoes": observacoes.strip() or None
                }

                try:
                    supabase.table("clientes").insert(dados).execute()
                    st.session_state.mensagem_clientes = (
                        "Cliente cadastrado com sucesso!"
                    )
                    st.session_state.limpar_nova_cliente = True
                    st.session_state.ir_lista_clientes = True
                    st.rerun()
                except Exception as erro:
                    st.error(f"Erro ao cadastrar o cliente: {erro}")

    elif secao == "Lista de clientes":
        st.subheader("Clientes cadastrados")

        if not clientes:
            estado_vazio(
                "Nenhum cliente cadastrado até o momento.",
                "Cadastrar cliente",
                "clientes_vazio_cadastrar",
                navegar_estado,
                ({"secao_clientes": "Novo cliente"},),
                icone=":material/person_add:",
            )
        else:
            busca = campo_busca(
                "Buscar cliente",
                chave="clientes_busca",
                placeholder="Digite o nome ou local...",
                mostrar_limpar=False,
            )
            botao_limpar_busca(
                "clientes_limpar_busca",
                "clientes_busca",
            )

            clientes_filtradas = [
                cliente for cliente in clientes
                if busca_corresponde(
                    busca,
                    cliente.get("nome"),
                    cliente.get("local"),
                    cliente.get("observacoes"),
                )
            ]

            st.caption(contagem_resultados(
                len(clientes_filtradas), "cliente", "clientes"
            ))

            if not clientes_filtradas:
                estado_vazio(
                    f"Nenhum resultado para “{busca}”.",
                    "Limpar busca",
                    "clientes_vazio_limpar",
                    limpar_valores_filtro,
                    ({"clientes_busca": ""},),
                    icone=":material/search_off:",
                )

            for cliente in fichas_visiveis(
                clientes_filtradas,
                "clientes_lista",
                (busca, tuple(f["id"] for f in clientes_filtradas)),
            ):
                with cartao():
                    col_nome, col_menu = st.columns([8, 1])
                    col_nome.markdown(f"**{cliente['nome']}**")
                    with col_menu:
                        menu_acoes(f"cliente_{cliente['id']}", [
                            ("Editar", ":material/edit:", {
                                "secao_clientes": "Editar cliente",
                                "editar_cliente_id": cliente["id"]
                            }),
                            ("Duplicar", ":material/content_copy:", {
                                "secao_clientes": "Duplicar cliente",
                                "duplicar_cliente_id": cliente["id"]
                            })
                        ])
                    col_local, col_inicio, col_fim = st.columns(3)

                    col_local.caption("Local")
                    col_local.write(cliente.get("local") or "Não informado")

                    col_inicio.caption("Início")
                    col_inicio.write(formatar_data(cliente["data_inicio"]))

                    col_fim.caption("Término")
                    col_fim.write(formatar_data(cliente.get("data_fim")))

                    if cliente.get("observacoes"):
                        st.caption(cliente["observacoes"])

            botao_mostrar_mais(len(clientes_filtradas), "clientes_lista")

    elif secao == "Editar cliente":
        st.subheader("Editar informações do cliente")

        if not clientes:
            st.info("Cadastre um cliente para habilitar a edição.")
        else:
            cliente_por_id = {cliente["id"]: cliente for cliente in clientes}

            if st.session_state.get("editar_cliente_id") not in cliente_por_id:
                st.session_state.pop("editar_cliente_id", None)

            cliente_id = seletor_cliente(
                clientes,
                rotulo="Cliente *",
                chave="editar_cliente_id",
                modo="edicao",
            )

            if cliente_id is None:
                st.info("Selecione o cliente que deseja editar.")
                return

            cliente = cliente_por_id[cliente_id]
            chave = str(cliente_id)

            nome_editado = st.text_input(
                "Nome do cliente *",
                value=cliente["nome"],
                key=f"editar_nome_{chave}"
            )

            local_editado = st.text_input(
                "Local (opcional)",
                value=cliente.get("local") or "",
                placeholder="Ex.: Rua, número, bairro e cidade",
                key=f"editar_local_{chave}"
            )

            col_inicio, col_fim, col_opcao = st.columns([1, 1, 1.2])

            with col_inicio:
                inicio_editado = st.date_input(
                    "Data de início *",
                    value=date.fromisoformat(cliente["data_inicio"]),
                    format="DD/MM/YYYY",
                    key=f"editar_inicio_{chave}"
                )

            with col_opcao:
                possui_fim = st.checkbox(
                    "Informar data de término",
                    value=bool(cliente.get("data_fim")),
                    key=f"editar_possui_fim_{chave}"
                )

            with col_fim:
                fim_existente = cliente.get("data_fim")

                fim_input = st.date_input(
                    "Data de término (opcional)",
                    value=(
                        date.fromisoformat(fim_existente)
                        if fim_existente
                        else date.fromisoformat(cliente["data_inicio"])
                    ),
                    format="DD/MM/YYYY",
                    key=f"editar_fim_{chave}",
                    disabled=not possui_fim
                )

                fim_editado = fim_input if possui_fim else None

            observacoes_editadas = st.text_area(
                "Observações (opcional)",
                value=cliente.get("observacoes") or "",
                placeholder="Endereço completo, referências ou outras informações...",
                key=f"editar_observacoes_{chave}"
            )

            legenda_campos_obrigatorios()

            _, salvar_alteracoes_cliente = botoes_formulario(
                "editar_cliente",
                "Salvar alterações",
                on_click_cancelar=cancelar_formulario,
                args_cancelar=(
                    "ir_lista_clientes",
                    (
                        "editar_cliente_id",
                        f"editar_nome_{chave}",
                        f"editar_local_{chave}",
                        f"editar_inicio_{chave}",
                        f"editar_possui_fim_{chave}",
                        f"editar_fim_{chave}",
                        f"editar_observacoes_{chave}",
                    ),
                ),
            )

            if salvar_alteracoes_cliente:
                faltantes = []
                if not nome_editado.strip():
                    faltantes.append("nome do cliente")
                if fim_editado and fim_editado < inicio_editado:
                    faltantes.append(
                        "data de término igual ou posterior à data de início"
                    )
                if aviso_campos_faltantes(faltantes):
                    pass
                else:
                    dados_atualizados = {
                        "nome": nome_editado.strip(),
                        "local": local_editado.strip() or None,
                        "data_inicio": inicio_editado.isoformat(),
                        "data_fim": (
                            fim_editado.isoformat() if fim_editado else None
                        ),
                        "observacoes": observacoes_editadas.strip() or None
                    }

                    try:
                        (
                            supabase.table("clientes")
                            .update(dados_atualizados)
                            .eq("id", cliente_id)
                            .execute()
                        )

                        st.session_state.mensagem_clientes = (
                            "Alterações salvas com sucesso!"
                        )
                        st.session_state.ir_lista_clientes = True
                        st.rerun()

                    except Exception as erro:
                        st.error(f"Erro ao atualizar o cliente: {erro}")

    elif secao == "Duplicar cliente":
        st.subheader("Duplicar cliente")

        exibir_aviso_financeiro("aviso_duplicacao_cliente")

        if not clientes:
            st.info("Cadastre um cliente para poder duplicá-lo.")
        else:
            cliente_por_id = {cliente["id"]: cliente for cliente in clientes}

            if st.session_state.get("duplicar_cliente_id") not in cliente_por_id:
                st.session_state.pop("duplicar_cliente_id", None)

            origem_id = seletor_cliente(
                clientes,
                rotulo="Cliente a duplicar *",
                chave="duplicar_cliente_id",
                modo="edicao",
            )

            if origem_id is None:
                st.info("Selecione o cliente que deseja duplicar.")
                return

            try:
                total_associacoes = contar_registros(
                    "produtos_cliente", "cliente_id", origem_id
                )
            except Exception:
                total_associacoes = None

            st.info(
                f"Você está duplicando: **{cliente_por_id[origem_id]['nome']}**"
            )

            st.checkbox(
                "Copiar também os produtos associados",
                value=True,
                key="duplicar_cliente_copiar"
            )

            if total_associacoes is None:
                st.caption("Não foi possível contar os produtos associados.")
            elif total_associacoes == 0:
                st.caption("Este cliente ainda não possui produtos associados.")
            else:
                st.caption(
                    f"Este cliente tem {total_associacoes} produto(s) "
                    "associado(s). Serão copiados valores-base, percentuais, "
                    "preços, quantidades planejadas e observações."
                )

            st.warning(
                "**Atenção ao estoque:** o novo cliente começará com o "
                "estoque zerado. Será necessário registrar as entradas no "
                "módulo Estoque antes de realizar vendas."
            )

            st.caption(
                "O novo cliente será criado como \"nome - cópia\", com data "
                "de início de hoje e término em branco; ajuste na edição. "
                "Vendas, movimentações de estoque, acertos e despesas não "
                "são copiados."
            )

            legenda_campos_obrigatorios()

            duplicando = trava_ativa("trava_duplicar_cliente")

            botoes_formulario(
                "duplicar_cliente",
                "Duplicar cliente",
                chave_salvar="botao_duplicar_cliente",
                chave_cancelar="cancelar_duplicar_cliente",
                processando=duplicando,
                rotulo_processando="Duplicando...",
                icone_salvar=":material/content_copy:",
                on_click_salvar=solicitar_duplicacao_cliente,
                on_click_cancelar=voltar_para_lista,
                args_cancelar=("ir_lista_clientes",),
            )


# =====================================================
# MÓDULO PRODUTOS
# =====================================================

def modulo_produtos():

    if st.session_state.get("limpar_novo_produto", False):
        for chave in [
            "novo_produto_codigo", "novo_produto_nome",
            "novo_produto_descricao", "novo_produto_ativo"
        ]:
            st.session_state.pop(chave, None)

        st.session_state.limpar_novo_produto = False

    if st.session_state.get("ir_lista_produtos", False):
        st.session_state["secao_produtos"] = "Lista de produtos"
        st.session_state.ir_lista_produtos = False

    pedido_duplicacao = st.session_state.pop(
        "duplicacao_produto_solicitada", None
    )

    if pedido_duplicacao:
        try:
            with st.spinner("Duplicando o produto... aguarde."):
                nivel, texto, detalhe, novo_id = duplicar_produto(
                    pedido_duplicacao["origem_id"]
                )
        finally:
            st.session_state.pop("trava_duplicar_produto", None)

        if nivel == "ok":
            st.session_state.mensagem_produtos = texto
            st.session_state.abrir_edicao_produto = novo_id
        else:
            st.session_state.aviso_duplicacao_produto = (
                nivel, texto, detalhe
            )

        st.rerun()

    novo_produto_id = st.session_state.pop("abrir_edicao_produto", None)

    if novo_produto_id:
        st.session_state["secao_produtos"] = "Editar produto"
        st.session_state["editar_produto_id"] = novo_produto_id

    mensagem = st.session_state.pop("mensagem_produtos", None)

    st.title("Produtos")
    st.caption(
        "Cadastre e organize os produtos comercializados para seus clientes."
    )

    if mensagem:
        st.success(mensagem)

    try:
        produtos = buscar_produtos()
    except Exception as erro:
        st.error(f"Não foi possível carregar os produtos: {erro}")
        return

    total_produtos = len(produtos)
    produtos_ativos = sum(1 for p in produtos if p.get("ativo", True))
    produtos_inativos = total_produtos - produtos_ativos

    col1, col2, col3 = st.columns(3)
    col1.metric("Total de produtos", total_produtos)
    col2.metric("Produtos ativos", produtos_ativos)
    col3.metric("Produtos inativos", produtos_inativos)

    st.divider()

    secao = st.radio(
        "Área de trabalho",
        ["Lista de produtos", "Novo produto", "Editar produto", "Duplicar produto"],
        horizontal=True,
        key="secao_produtos",
        label_visibility="collapsed"
    )

    st.divider()

    if secao == "Novo produto":
        st.subheader("Cadastrar novo produto")

        with st.form("form_novo_produto"):
            codigo = st.text_input(
                "Código (opcional)",
                placeholder="Ex.: ST001",
                key="novo_produto_codigo"
            )

            nome = st.text_input(
                "Nome do produto *",
                placeholder="Ex.: Painel Descoberta",
                key="novo_produto_nome"
            )

            descricao = st.text_area(
                "Descrição (opcional)",
                placeholder="Descreva brevemente o produto...",
                key="novo_produto_descricao"
            )

            ativo = st.checkbox(
                "Produto ativo",
                value=True,
                key="novo_produto_ativo"
            )

            legenda_campos_obrigatorios()

            _, salvar_produto = botoes_formulario(
                "novo_produto",
                "Salvar produto",
                formulario=True,
                on_click_cancelar=cancelar_formulario,
                args_cancelar=(
                    "ir_lista_produtos",
                    (),
                    (),
                    {"limpar_novo_produto": True},
                ),
            )

        if salvar_produto:
            if aviso_campos_faltantes(
                [] if nome.strip() else ["nome do produto"]
            ):
                pass
            else:
                dados = {
                    "codigo": codigo.strip() or None,
                    "nome": nome.strip(),
                    "descricao": descricao.strip() or None,
                    "ativo": ativo
                }

                try:
                    supabase.table("produtos").insert(dados).execute()
                    st.session_state.mensagem_produtos = (
                        "Produto cadastrado com sucesso!"
                    )
                    st.session_state.limpar_novo_produto = True
                    st.session_state.ir_lista_produtos = True
                    st.rerun()
                except Exception as erro:
                    st.error(
                        "Não foi possível cadastrar o produto. "
                        "Verifique se o código já está sendo utilizado."
                    )
                    st.caption(str(erro))

    elif secao == "Lista de produtos":
        st.subheader("Produtos cadastrados")

        if not produtos:
            estado_vazio(
                "Nenhum produto cadastrado até o momento.",
                "Cadastrar produto",
                "produtos_vazio_cadastrar",
                navegar_estado,
                ({"secao_produtos": "Novo produto"},),
            )
        else:
            busca = campo_busca(
                "Buscar produto",
                chave="produtos_busca",
                placeholder="Digite o nome, código ou descrição...",
                mostrar_limpar=False,
            )
            botao_limpar_busca(
                "produtos_limpar_busca",
                "produtos_busca",
            )

            produtos_filtrados = [
                produto for produto in produtos
                if busca_corresponde(
                    busca,
                    produto.get("nome"),
                    produto.get("codigo"),
                    produto.get("descricao"),
                )
            ]

            st.caption(contagem_resultados(
                len(produtos_filtrados), "produto", "produtos"
            ))

            if not produtos_filtrados:
                estado_vazio(
                    f"Nenhum resultado para “{busca}”.",
                    "Limpar busca",
                    "produtos_vazio_limpar",
                    limpar_valores_filtro,
                    ({"produtos_busca": ""},),
                    icone=":material/search_off:",
                )

            for produto in fichas_visiveis(
                produtos_filtrados,
                "produtos_lista",
                (busca, tuple(p["id"] for p in produtos_filtrados)),
            ):
                with cartao():
                    col_info, col_status, col_menu = st.columns([6, 2, 1])

                    with col_info:
                        st.markdown(f"**{produto['nome']}**")

                        if produto.get("codigo"):
                            st.caption(f"Código: {produto['codigo']}")

                        if produto.get("descricao"):
                            st.write(produto["descricao"])

                    with col_status:
                        if produto.get("ativo", True):
                            selo("Ativo", "sucesso")
                        else:
                            selo("Inativo", "neutro")

                    with col_menu:
                        menu_acoes(f"produto_{produto['id']}", [
                            ("Editar", ":material/edit:", {
                                "secao_produtos": "Editar produto",
                                "editar_produto_id": produto["id"]
                            }),
                            ("Duplicar", ":material/content_copy:", {
                                "secao_produtos": "Duplicar produto",
                                "duplicar_produto_id": produto["id"]
                            })
                        ])

            botao_mostrar_mais(len(produtos_filtrados), "produtos_lista")

    elif secao == "Editar produto":
        st.subheader("Editar informações do produto")

        if not produtos:
            st.info("Cadastre um produto para habilitar a edição.")
        else:
            produto_por_id = {
                produto["id"]: produto for produto in produtos
            }

            if st.session_state.get("editar_produto_id") not in produto_por_id:
                st.session_state.pop("editar_produto_id", None)

            produto_id = st.selectbox(
                "Selecione o produto *",
                options=list(produto_por_id.keys()),
                format_func=lambda item_id: (
                    produto_por_id[item_id]["nome"] +
                    (
                        f" ({produto_por_id[item_id]['codigo']})"
                        if produto_por_id[item_id].get("codigo")
                        else ""
                    )
                ),
                key="editar_produto_id"
            )

            produto = produto_por_id[produto_id]
            chave = str(produto_id)

            with st.form(f"form_editar_produto_{chave}"):
                codigo_editado = st.text_input(
                    "Código (opcional)",
                    value=produto.get("codigo") or "",
                    placeholder="Ex.: ST001",
                    key=f"editar_produto_codigo_{chave}"
                )

                nome_editado = st.text_input(
                    "Nome do produto *",
                    value=produto["nome"],
                    key=f"editar_produto_nome_{chave}"
                )

                descricao_editada = st.text_area(
                    "Descrição (opcional)",
                    value=produto.get("descricao") or "",
                    placeholder="Descreva brevemente o produto...",
                    key=f"editar_produto_descricao_{chave}"
                )

                ativo_editado = st.checkbox(
                    "Produto ativo",
                    value=produto.get("ativo", True),
                    key=f"editar_produto_ativo_{chave}"
                )

                legenda_campos_obrigatorios()

                _, salvar_alteracoes_produto = botoes_formulario(
                    "editar_produto",
                    "Salvar alterações",
                    formulario=True,
                    on_click_cancelar=cancelar_formulario,
                    args_cancelar=(
                        "ir_lista_produtos",
                        (
                            "editar_produto_id",
                            f"editar_produto_codigo_{chave}",
                            f"editar_produto_nome_{chave}",
                            f"editar_produto_descricao_{chave}",
                            f"editar_produto_ativo_{chave}",
                        ),
                    ),
                )

            if salvar_alteracoes_produto:
                if aviso_campos_faltantes(
                    [] if nome_editado.strip() else ["nome do produto"]
                ):
                    pass
                else:
                    dados_atualizados = {
                        "codigo": codigo_editado.strip() or None,
                        "nome": nome_editado.strip(),
                        "descricao": descricao_editada.strip() or None,
                        "ativo": ativo_editado
                    }

                    try:
                        (
                            supabase.table("produtos")
                            .update(dados_atualizados)
                            .eq("id", produto_id)
                            .execute()
                        )

                        st.session_state.mensagem_produtos = (
                            "Alterações do produto salvas com sucesso!"
                        )
                        st.session_state.ir_lista_produtos = True
                        st.rerun()

                    except Exception as erro:
                        st.error(
                            "Não foi possível atualizar o produto. "
                            "Verifique se o código já está sendo utilizado."
                        )
                        st.caption(str(erro))

    elif secao == "Duplicar produto":
        st.subheader("Duplicar produto")

        exibir_aviso_financeiro("aviso_duplicacao_produto")

        if not produtos:
            st.info("Cadastre um produto para poder duplicá-lo.")
        else:
            produto_por_id = {
                produto["id"]: produto for produto in produtos
            }

            if st.session_state.get("duplicar_produto_id") not in produto_por_id:
                st.session_state.pop("duplicar_produto_id", None)

            origem_id = st.selectbox(
                "Produto a duplicar *",
                options=list(produto_por_id.keys()),
                format_func=lambda item_id: (
                    produto_por_id[item_id]["nome"] +
                    (
                        f" ({produto_por_id[item_id]['codigo']})"
                        if produto_por_id[item_id].get("codigo")
                        else ""
                    )
                ),
                key="duplicar_produto_id"
            )

            st.info(
                f"Você está duplicando: **{produto_por_id[origem_id]['nome']}**"
            )

            st.caption(
                "A cópia será criada como \"nome - cópia\", com a mesma "
                "descrição e a mesma situação (ativo ou inativo). O código "
                "ficará em branco para evitar conflito, e o produto original "
                "não será alterado. Depois de duplicar, a cópia abre na tela "
                "de edição."
            )

            legenda_campos_obrigatorios()

            duplicando = trava_ativa("trava_duplicar_produto")

            botoes_formulario(
                "duplicar_produto",
                "Duplicar produto",
                chave_salvar="botao_duplicar_produto",
                chave_cancelar="cancelar_duplicar_produto",
                processando=duplicando,
                rotulo_processando="Duplicando...",
                icone_salvar=":material/content_copy:",
                on_click_salvar=solicitar_duplicacao_produto,
                on_click_cancelar=voltar_para_lista,
                args_cancelar=("ir_lista_produtos",),
            )


# =====================================================
# MÓDULO PRODUTOS POR CLIENTE
# =====================================================

def modulo_produtos_cliente():

    if st.session_state.get("limpar_nova_associacao", False):
        for chave in [
            "pf_nova_cliente", "pf_novo_produto", "pf_valor_base",
            "pf_percentual", "pf_preco_publico", "pf_quantidade",
            "pf_observacoes"
        ]:
            st.session_state.pop(chave, None)

        st.session_state.limpar_nova_associacao = False

    if st.session_state.get("ir_lista_associacoes", False):
        st.session_state["secao_produtos_cliente"] = "Lista de associações"
        st.session_state.ir_lista_associacoes = False

    mensagem = st.session_state.pop("mensagem_produtos_cliente", None)

    st.title("Produtos por cliente")
    st.caption(
        "Defina os produtos, preços e quantidades destinados a cada cliente."
    )

    if mensagem:
        st.success(mensagem)

    try:
        clientes = buscar_clientes()
        produtos = buscar_produtos()

        associacoes = buscar_todos_paginado(lambda: (
            supabase.table("produtos_cliente").select("*")
        ))

    except Exception as erro:
        st.error(f"Não foi possível carregar os dados: {erro}")
        return

    clientes_por_id = {f["id"]: f for f in clientes}
    produtos_por_id = {p["id"]: p for p in produtos}
    associacoes_por_id = {a["id"]: a for a in associacoes}

    clientes_ordenadas = ordenar_clientes(clientes)

    col1, col2 = st.columns(2)
    col1.metric("Associações cadastradas", len(associacoes))

    col2.metric(
        "Clientes com produtos",
        len(set(a["cliente_id"] for a in associacoes))
    )

    st.divider()

    secao = st.radio(
        "Área de trabalho",
        [
            "Lista de associações",
            "Nova associação",
            "Editar associação"
        ],
        horizontal=True,
        key="secao_produtos_cliente",
        label_visibility="collapsed"
    )

    st.divider()

    if secao == "Nova associação":
        st.subheader("Associar produto a um cliente")

        if not clientes:
            st.info("Cadastre um cliente antes de associar produtos.")
            return

        produtos_ativos = [
            p for p in produtos if p.get("ativo", True)
        ]

        if not produtos_ativos:
            st.info("Cadastre ou ative um produto antes de continuar.")
            return

        cliente_id = seletor_cliente(
            clientes,
            rotulo="Cliente *",
            chave="pf_nova_cliente",
            modo="obrigatorio",
        )

        if cliente_id is None:
            st.info(
                "Selecione o cliente para ver os produtos disponíveis "
                "e continuar a associação."
            )
            botoes_formulario(
                "nova_associacao",
                "Salvar associação",
                desabilitar_salvar=True,
                on_click_cancelar=cancelar_formulario,
                args_cancelar=(
                    "ir_lista_associacoes",
                    (),
                    (),
                    {"limpar_nova_associacao": True},
                ),
            )
            return

        produtos_disponiveis = [
            p for p in produtos_ativos
            if not any(
                a["cliente_id"] == cliente_id
                and a["produto_id"] == p["id"]
                for a in associacoes
            )
        ]

        if not produtos_disponiveis:
            st.info(
                "Todos os produtos ativos já estão associados a este cliente."
            )
            botoes_formulario(
                "nova_associacao",
                "Salvar associação",
                desabilitar_salvar=True,
                on_click_cancelar=cancelar_formulario,
                args_cancelar=(
                    "ir_lista_associacoes",
                    (),
                    (),
                    {"limpar_nova_associacao": True},
                ),
            )
            return

        produto_id = st.selectbox(
            "Selecione o produto *",
            options=[p["id"] for p in produtos_disponiveis],
            format_func=lambda item_id: (
                produtos_por_id[item_id]["nome"] +
                (
                    f" ({produtos_por_id[item_id]['codigo']})"
                    if produtos_por_id[item_id].get("codigo")
                    else ""
                )
            ),
            key="pf_novo_produto"
        )

        st.divider()
        st.markdown("**Valores e quantidade**")

        col_base, col_percentual = st.columns(2)

        with col_base:
            valor_base = st.number_input(
                "Valor-base unitário (R$) *",
                min_value=0.0,
                value=None,
                placeholder="Ex.: 20,00",
                step=0.50,
                format="%.2f",
                key="pf_valor_base"
            )

        with col_percentual:
            percentual = st.number_input(
                "Percentual de acréscimo (%) (opcional)",
                min_value=0.0,
                value=None,
                placeholder="Ex.: 15,00",
                step=1.0,
                format="%.2f",
                key="pf_percentual"
            )

        col_preco, col_quantidade = st.columns(2)

        with col_preco:
            preco_publico = st.number_input(
                "Preço de venda ao público (R$) *",
                min_value=0.0,
                value=None,
                placeholder="Ex.: 23,00",
                step=0.50,
                format="%.2f",
                key="pf_preco_publico"
            )

        with col_quantidade:
            quantidade = st.number_input(
                "Quantidade levada (opcional)",
                min_value=0,
                value=None,
                placeholder="Ex.: 10",
                step=1,
                key="pf_quantidade"
            )

        observacoes = st.text_area(
            "Observações (opcional)",
            placeholder=(
                "Informações específicas deste produto para este cliente..."
            ),
            key="pf_observacoes"
        )

        st.caption(
            "Valor-base é o valor de referência que fica para você. "
            "Preço ao público é o valor cobrado na venda. O percentual "
            "é o acréscimo sobre o valor-base, quando houver."
        )
        legenda_campos_obrigatorios()
        st.caption(
            "A quantidade levada fica registrada como informação inicial. "
            "O saldo real será controlado no módulo Estoque."
        )

        _, salvar_associacao = botoes_formulario(
            "nova_associacao",
            "Salvar associação",
            on_click_cancelar=cancelar_formulario,
            args_cancelar=(
                "ir_lista_associacoes",
                (),
                (),
                {"limpar_nova_associacao": True},
            ),
        )

        if salvar_associacao:
            faltantes = []
            if valor_base is None or valor_base <= 0:
                faltantes.append("valor-base maior que zero")
            if preco_publico is None or preco_publico <= 0:
                faltantes.append("preço de venda ao público maior que zero")
            if aviso_campos_faltantes(faltantes):
                pass
            else:
                dados = {
                    "cliente_id": cliente_id,
                    "produto_id": produto_id,
                    "valor_base_unitario": valor_base,
                    "percentual_acrescimo": percentual,
                    "preco_venda_publico": preco_publico,
                    "quantidade_levada": int(quantidade or 0),
                    "observacoes": observacoes.strip() or None
                }

                try:
                    (
                        supabase.table("produtos_cliente")
                        .insert(dados)
                        .execute()
                    )

                    st.session_state.mensagem_produtos_cliente = (
                        "Produto associado ao cliente com sucesso!"
                    )
                    st.session_state.limpar_nova_associacao = True
                    st.session_state.ir_lista_associacoes = True
                    st.rerun()

                except Exception as erro:
                    st.error(
                        "Não foi possível salvar a associação. "
                        "Verifique se o produto já está associado a este cliente."
                    )
                    st.caption(str(erro))

    elif secao == "Lista de associações":
        st.subheader("Produtos associados aos clientes")

        if not associacoes:
            estado_vazio(
                "Ainda não existem produtos associados aos clientes.",
                "Nova associação",
                "associacoes_vazio_nova",
                navegar_estado,
                ({"secao_produtos_cliente": "Nova associação"},),
            )
            return

        with barra_filtros():
            col_cliente, col_busca = st.columns(2)
            with col_cliente:
                cliente_filtro = seletor_cliente(
                    clientes,
                    rotulo="Cliente",
                    chave="pf_filtro_cliente",
                    modo="filtro",
                )
            with col_busca:
                busca = campo_busca(
                    "Buscar produto",
                    chave="pf_busca_produto",
                    placeholder="Digite o nome ou código do produto...",
                    mostrar_limpar=False,
                )
            botao_limpar_filtros(
                "pf_limpar_filtros",
                {"pf_filtro_cliente": None, "pf_busca_produto": ""},
            )

        associacoes_filtradas = [
            a for a in associacoes
            if (
                cliente_filtro is None
                or a["cliente_id"] == cliente_filtro
            )
            and busca_corresponde(
                busca,
                produtos_por_id.get(a["produto_id"], {}).get("nome"),
                produtos_por_id.get(a["produto_id"], {}).get("codigo"),
            )
        ]

        st.caption(contagem_resultados(
            len(associacoes_filtradas),
            "associação",
            "associações",
            "encontrada",
            "encontradas",
        ))

        if not associacoes_filtradas:
            estado_vazio(
                "Nenhum resultado para os filtros selecionados.",
                "Limpar filtros",
                "associacoes_vazio_limpar",
                limpar_valores_filtro,
                ({"pf_filtro_cliente": None, "pf_busca_produto": ""},),
                icone=":material/filter_alt_off:",
            )

        for associacao in fichas_visiveis(
            associacoes_filtradas,
            "associacoes_lista",
            (
                cliente_filtro,
                busca,
                tuple(a["id"] for a in associacoes_filtradas),
            ),
        ):
            produto = produtos_por_id.get(
                associacao["produto_id"], {}
            )
            cliente = clientes_por_id.get(
                associacao["cliente_id"], {}
            )

            with cartao():
                col_nome, col_menu = st.columns([8, 1])
                col_nome.markdown(
                    f"**{produto.get('nome', 'Produto não encontrado')}**"
                )
                col_nome.caption(
                    f"Cliente: {cliente.get('nome', 'Não encontrado')}"
                )
                with col_menu:
                    menu_acoes(f"associacao_{associacao['id']}", [
                        ("Editar", ":material/edit:", {
                            "secao_produtos_cliente": "Editar associação",
                            "editar_associacao_id": associacao["id"]
                        }),
                        ("Excluir associação", ":material/delete:", {
                            "confirmar_exclusao_associacao_id": associacao["id"]
                        })
                    ])

                col_base, col_percentual, col_preco, col_qtd = st.columns(4)

                col_base.caption("Valor-base")
                col_base.write(
                    formatar_moeda(associacao["valor_base_unitario"])
                )

                col_percentual.caption("Acréscimo")
                percentual_lista = associacao.get("percentual_acrescimo")

                col_percentual.write(
                    f"{float(percentual_lista):.2f}%".replace(".", ",")
                    if percentual_lista is not None
                    else "Não informado"
                )

                col_preco.caption("Preço público")
                col_preco.write(
                    formatar_moeda(associacao["preco_venda_publico"])
                )

                col_qtd.caption("Quantidade levada")
                col_qtd.write(associacao["quantidade_levada"])

                if associacao.get("observacoes"):
                    st.caption(associacao["observacoes"])

                associacao_id_lista = associacao["id"]
                chave_exclusao = str(associacao_id_lista)
                pedido_exclusao = st.session_state.get(
                    "confirmar_exclusao_associacao_id"
                )

                if pedido_exclusao == associacao_id_lista:
                    cancelar_exclusao, confirmar_exclusao = confirmacao_exclusao(
                        f"excluir_associacao_{chave_exclusao}",
                        "Excluir associação?",
                        (
                            f"Confirma a exclusão de **{produto.get('nome', 'este produto')}** "
                            f"da associação com **{cliente.get('nome', 'este cliente')}**? "
                            "O produto continuará cadastrado no sistema. "
                            "Esta exclusão não tem volta."
                        ),
                        "Sim, excluir associação",
                    )

                    if cancelar_exclusao:
                        st.session_state.pop(
                            "confirmar_exclusao_associacao_id", None
                        )
                        st.rerun()

                    if confirmar_exclusao:
                        try:
                            itens_vinculados = contar_registros(
                                "itens_venda",
                                "produto_cliente_id",
                                associacao_id_lista
                            )

                            if itens_vinculados:
                                st.error(
                                    "Esta associação já aparece em "
                                    f"{itens_vinculados} item(ns) de venda. "
                                    "A exclusão foi bloqueada para preservar "
                                    "o histórico."
                                )
                            else:
                                excluir_registro(
                                    "produtos_cliente",
                                    "id",
                                    associacao_id_lista
                                )
                                st.session_state.pop(
                                    "confirmar_exclusao_associacao_id", None
                                )
                                st.session_state.mensagem_produtos_cliente = (
                                    "Associação excluída com sucesso. "
                                    "O produto permanece no cadastro geral."
                                )
                                st.rerun()

                        except Exception as erro:
                            st.error(
                                "Não foi possível excluir a associação."
                            )
                            st.caption(str(erro))

        botao_mostrar_mais(
            len(associacoes_filtradas), "associacoes_lista"
        )

    elif secao == "Editar associação":
        st.subheader("Editar produto associado ao cliente")

        if not associacoes:
            st.info("Não existem associações disponíveis para edição.")
            return

        if st.session_state.get("editar_associacao_id") not in associacoes_por_id:
            st.session_state.pop("editar_associacao_id", None)

        associacao_id = st.selectbox(
            "Selecione a associação *",
            key="editar_associacao_id",
            options=list(associacoes_por_id.keys()),
            format_func=lambda item_id: (
                produtos_por_id.get(
                    associacoes_por_id[item_id]["produto_id"], {}
                ).get("nome", "Produto") +
                " — " +
                clientes_por_id.get(
                    associacoes_por_id[item_id]["cliente_id"], {}
                ).get("nome", "Cliente")
            )
        )

        associacao = associacoes_por_id[associacao_id]
        chave = str(associacao_id)

        produto = produtos_por_id.get(
            associacao["produto_id"], {}
        )
        cliente = clientes_por_id.get(
            associacao["cliente_id"], {}
        )

        st.info(
            f"Produto: **{produto.get('nome', '')}**  \n"
            f"Cliente: **{cliente.get('nome', '')}**"
        )

        valor_base_editado = st.number_input(
            "Valor-base unitário (R$) *",
            min_value=0.0,
            value=float(associacao["valor_base_unitario"]),
            placeholder="Ex.: 20,00",
            step=0.50,
            format="%.2f",
            key=f"pf_editar_base_{chave}"
        )

        percentual_editado = st.number_input(
            "Percentual de acréscimo (%) (opcional)",
            min_value=0.0,
            value=float(associacao.get("percentual_acrescimo") or 0),
            placeholder="Ex.: 15,00",
            step=1.0,
            format="%.2f",
            key=f"pf_editar_percentual_{chave}"
        )

        preco_editado = st.number_input(
            "Preço de venda ao público (R$) *",
            min_value=0.0,
            value=float(associacao["preco_venda_publico"]),
            placeholder="Ex.: 23,00",
            step=0.50,
            format="%.2f",
            key=f"pf_editar_preco_{chave}"
        )

        quantidade_editada = st.number_input(
            "Quantidade levada (opcional)",
            min_value=0,
            value=int(associacao["quantidade_levada"]),
            placeholder="Ex.: 10",
            step=1,
            key=f"pf_editar_quantidade_{chave}"
        )

        observacoes_editadas = st.text_area(
            "Observações (opcional)",
            value=associacao.get("observacoes") or "",
            placeholder="Informações específicas deste produto para este cliente...",
            key=f"pf_editar_observacoes_{chave}"
        )

        st.caption(
            "Valor-base é o valor de referência que fica para você. "
            "Preço ao público é o valor cobrado na venda. O percentual "
            "é o acréscimo sobre o valor-base, quando houver."
        )
        legenda_campos_obrigatorios()
        st.caption(
            "A alteração desta quantidade não movimenta o estoque. "
            "O saldo real será controlado no módulo Estoque."
        )

        _, salvar_alteracoes_associacao = botoes_formulario(
            "editar_associacao",
            "Salvar alterações",
            on_click_cancelar=cancelar_formulario,
            args_cancelar=(
                "ir_lista_associacoes",
                (
                    "editar_associacao_id",
                    f"pf_editar_base_{chave}",
                    f"pf_editar_percentual_{chave}",
                    f"pf_editar_preco_{chave}",
                    f"pf_editar_quantidade_{chave}",
                    f"pf_editar_observacoes_{chave}",
                ),
            ),
        )

        if salvar_alteracoes_associacao:
            faltantes = []
            if valor_base_editado <= 0:
                faltantes.append("valor-base maior que zero")
            if preco_editado <= 0:
                faltantes.append("preço de venda ao público maior que zero")
            if aviso_campos_faltantes(faltantes):
                pass
            else:
                dados_atualizados = {
                    "valor_base_unitario": valor_base_editado,
                    "percentual_acrescimo": percentual_editado,
                    "preco_venda_publico": preco_editado,
                    "quantidade_levada": int(quantidade_editada),
                    "observacoes": observacoes_editadas.strip() or None
                }

                try:
                    (
                        supabase.table("produtos_cliente")
                        .update(dados_atualizados)
                        .eq("id", associacao_id)
                        .execute()
                    )

                    st.session_state.mensagem_produtos_cliente = (
                        "Alterações salvas com sucesso!"
                    )
                    st.session_state.ir_lista_associacoes = True
                    st.rerun()

                except Exception as erro:
                    st.error(
                        "Não foi possível atualizar a associação. "
                        "Confira os dados e tente novamente."
                    )
                    st.caption(str(erro))


# =====================================================
# FUNÇÕES DE ESTOQUE
# =====================================================

def buscar_movimentacoes_estoque():
    return buscar_todos_paginado(lambda: (
        supabase.table("movimentacoes_estoque").select("*").order(
            "data_movimentacao", desc=True
        )
    ))


def calcular_saldo_estoque(
    movimentacoes,
    produto_id,
    local,
    cliente_id=None
):
    saldo = 0

    for movimento in movimentacoes:
        if movimento["produto_id"] != produto_id:
            continue

        if local == "CENTRAL":
            if movimento["destino"] == "CENTRAL":
                saldo += int(movimento["quantidade"])

            if movimento["origem"] == "CENTRAL":
                saldo -= int(movimento["quantidade"])

        elif local == "CLIENTE":
            if movimento.get("cliente_id") != cliente_id:
                continue

            if movimento["destino"] == "CLIENTE":
                saldo += int(movimento["quantidade"])

            if movimento["origem"] == "CLIENTE":
                saldo -= int(movimento["quantidade"])

    return saldo


def nome_tipo_movimentacao(tipo):
    nomes = {
        "ENTRADA": "Entrada no estoque central",
        "ENVIO_CLIENTE": "Envio para cliente",
        "RETORNO_CLIENTE": "Retorno ao estoque central",
        "VENDA": "Venda",
        "PERDA": "Perda",
        "OUTRA_SAIDA": "Outra saída",
        "AJUSTE_ENTRADA": "Ajuste de entrada",
        "AJUSTE_SAIDA": "Ajuste de saída",
        "ESTORNO_VENDA": "Estorno de venda"
    }

    return nomes.get(tipo, tipo)


# =====================================================
# MÓDULO ESTOQUE
# =====================================================

def modulo_estoque():

    if st.session_state.get("limpar_movimentacao_estoque", False):
        for chave in [
            "estoque_operacao",
            "estoque_produto",
            "estoque_cliente_envio",
            "estoque_cliente_retorno",
            "estoque_cliente_saida",
            "estoque_cliente_ajuste_entrada",
            "estoque_cliente_ajuste_saida",
            "estoque_quantidade",
            "estoque_data",
            "estoque_observacoes"
        ]:
            st.session_state.pop(chave, None)

        st.session_state["secao_estoque"] = "Saldos de estoque"
        st.session_state.limpar_movimentacao_estoque = False

    mensagem = st.session_state.pop("mensagem_estoque", None)

    st.title("Estoque")
    st.caption(
        "Controle as entradas, os envios para clientes, os retornos "
        "e as demais movimentações dos produtos."
    )

    if mensagem:
        st.success(mensagem)

    try:
        produtos = buscar_produtos()
        clientes = buscar_clientes()
        movimentacoes = buscar_movimentacoes_estoque()

    except Exception as erro:
        st.error(f"Não foi possível carregar os dados do estoque: {erro}")
        return

    produtos_por_id = {p["id"]: p for p in produtos}
    clientes_por_id = {f["id"]: f for f in clientes}

    produtos_ativos = [
        p for p in produtos if p.get("ativo", True)
    ]

    # Reserva o topo da tela para os indicadores. Eles são preenchidos
    # mais abaixo, depois da escolha da visualização e do cliente.
    area_indicadores = st.container()

    st.divider()

    secao = st.radio(
        "Área de trabalho",
        [
            "Saldos de estoque",
            "Nova movimentação",
            "Histórico de movimentações"
        ],
        horizontal=True,
        key="secao_estoque",
        label_visibility="collapsed"
    )

    st.divider()

    if secao == "Saldos de estoque":

        visualizacao_saldos = st.radio(
            "Visualização dos saldos",
            ["Estoque central", "Estoque por cliente"],
            horizontal=True,
            key="visualizacao_saldos_estoque",
            label_visibility="collapsed"
        )

        st.divider()

        if visualizacao_saldos == "Estoque central":
            produtos_com_saldo = 0
            unidades_central = 0

            for produto in produtos:
                saldo = calcular_saldo_estoque(
                    movimentacoes,
                    produto["id"],
                    "CENTRAL"
                )

                if saldo > 0:
                    produtos_com_saldo += 1

                unidades_central += saldo

            with area_indicadores:
                col1, col2, col3 = st.columns(3)
                col1.metric("Produtos cadastrados", len(produtos))
                col2.metric("Produtos com saldo central", produtos_com_saldo)
                col3.metric("Unidades no estoque central", unidades_central)

            st.subheader("Estoque central")

            busca = campo_busca(
                "Buscar produto",
                chave="estoque_central_busca",
                placeholder="Digite o nome ou código do produto...",
                mostrar_limpar=False,
            )
            botao_limpar_busca(
                "estoque_central_limpar_busca",
                "estoque_central_busca",
            )

            produtos_filtrados = [
                p for p in produtos
                if busca_corresponde(busca, p.get("nome"), p.get("codigo"))
            ]

            st.caption(contagem_resultados(
                len(produtos_filtrados), "produto", "produtos"
            ))

            if not produtos_filtrados:
                if not produtos:
                    estado_vazio(
                        "Nenhum produto cadastrado até o momento.",
                        "Cadastrar produto",
                        "estoque_central_vazio_cadastrar",
                        navegar_estado,
                        ({
                            "nav_grupo": "Cadastros e produtos",
                            "nav_modulo_Cadastros e produtos": "Produtos",
                            "destino_atalho": {
                                "secao_produtos": "Novo produto"
                            },
                        },),
                    )
                else:
                    estado_vazio(
                        f"Nenhum resultado para “{busca}”.",
                        "Limpar busca",
                        "estoque_central_vazio_limpar",
                        limpar_valores_filtro,
                        ({"estoque_central_busca": ""},),
                        icone=":material/search_off:",
                    )
            else:
                for produto in fichas_visiveis(
                    produtos_filtrados,
                    "estoque_central_lista",
                    (busca, tuple(p["id"] for p in produtos_filtrados)),
                ):
                    saldo = calcular_saldo_estoque(
                        movimentacoes,
                        produto["id"],
                        "CENTRAL"
                    )

                    with cartao():
                        col_nome, col_saldo, col_status = st.columns(
                            [4, 2, 2], vertical_alignment="center"
                        )
                        col_nome.markdown(f"**{produto['nome']}**")
                        col_saldo.caption("Saldo no estoque central")
                        col_saldo.write(f"**{saldo}** unidade(s)")

                        if saldo > 0:
                            selo("Com estoque", "sucesso", col_status)
                        elif saldo == 0:
                            selo("Sem estoque", "neutro", col_status)
                        else:
                            selo("Saldo negativo — verificar", "erro", col_status)

                botao_mostrar_mais(
                    len(produtos_filtrados), "estoque_central_lista"
                )

        else:
            st.subheader("Estoque por cliente")

            if not clientes:
                estado_vazio(
                    "Cadastre um cliente para consultar os saldos.",
                    "Cadastrar cliente",
                    "estoque_cliente_vazio_cadastrar",
                    navegar_estado,
                    ({
                        "nav_grupo": "Cadastros e produtos",
                        "nav_modulo_Cadastros e produtos": "Clientes",
                        "destino_atalho": {
                            "secao_clientes": "Novo cliente"
                        },
                    },),
                    icone=":material/person_add:",
                )
            else:
                with barra_filtros():
                    col_cliente, col_busca = st.columns(2)
                    with col_cliente:
                        cliente_consulta_id = seletor_cliente(
                            clientes,
                            rotulo="Cliente",
                            chave="estoque_cliente_consulta",
                            modo="obrigatorio",
                        )
                    with col_busca:
                        busca_estoque_cliente = campo_busca(
                            "Buscar produto",
                            chave="estoque_cliente_busca",
                            placeholder="Digite o nome ou código do produto...",
                            mostrar_limpar=False,
                        )
                    botao_limpar_filtros(
                        "estoque_cliente_limpar_filtros",
                        {
                            "estoque_cliente_consulta": None,
                            "estoque_cliente_busca": "",
                        },
                    )

                if cliente_consulta_id is None:
                    st.info(
                        "Selecione o cliente para consultar os saldos dele."
                    )
                else:

                    nome_cliente_estoque = clientes_por_id[
                        cliente_consulta_id
                    ]["nome"]

                    produtos_com_saldo_cliente = 0
                    unidades_cliente = 0

                    for produto in produtos:
                        saldo = calcular_saldo_estoque(
                            movimentacoes,
                            produto["id"],
                            "CLIENTE",
                            cliente_consulta_id
                        )

                        if saldo > 0:
                            produtos_com_saldo_cliente += 1

                        unidades_cliente += saldo

                    with area_indicadores:
                        st.subheader(f"Estoque de {nome_cliente_estoque}")

                        col1, col2 = st.columns(2)
                        col1.metric(
                            "Produtos com saldo",
                            produtos_com_saldo_cliente
                        )
                        col2.metric(
                            "Unidades no estoque deste cliente",
                            unidades_cliente
                        )

                    st.divider()

                    produtos_com_movimento = [
                        p for p in produtos
                        if any(
                            m.get("produto_id") == p["id"]
                            and m.get("cliente_id") == cliente_consulta_id
                            for m in movimentacoes
                        )
                        and busca_corresponde(
                            busca_estoque_cliente,
                            p.get("nome"),
                            p.get("codigo"),
                        )
                    ]

                    st.caption(contagem_resultados(
                        len(produtos_com_movimento), "produto", "produtos"
                    ))

                    if not produtos_com_movimento:
                        if str(busca_estoque_cliente or "").strip():
                            estado_vazio(
                                "Nenhum produto encontrado para a busca "
                                "neste cliente.",
                                "Limpar busca",
                                "estoque_cliente_vazio_limpar",
                                limpar_valores_filtro,
                                ({"estoque_cliente_busca": ""},),
                                icone=":material/search_off:",
                            )
                        else:
                            estado_vazio(
                                "Ainda não existem movimentações de estoque "
                                "para este cliente.",
                                "Nova movimentação",
                                "estoque_cliente_vazio_movimentar",
                                navegar_estado,
                                ({"secao_estoque": "Nova movimentação"},),
                                icone=":material/swap_horiz:",
                            )
                    else:
                        for produto in fichas_visiveis(
                            produtos_com_movimento,
                            "estoque_cliente_lista",
                            (
                                cliente_consulta_id,
                                busca_estoque_cliente,
                                tuple(
                                    p["id"]
                                    for p in produtos_com_movimento
                                ),
                            ),
                        ):
                            saldo = calcular_saldo_estoque(
                                movimentacoes,
                                produto["id"],
                                "CLIENTE",
                                cliente_consulta_id
                            )

                            with cartao():
                                col_nome, col_saldo, col_status = st.columns(
                                    [4, 2, 2], vertical_alignment="center"
                                )
                                col_nome.markdown(f"**{produto['nome']}**")
                                col_saldo.caption("Saldo disponível no cliente")
                                col_saldo.write(f"**{saldo}** unidade(s)")

                                if saldo > 0:
                                    selo("Com estoque", "sucesso", col_status)
                                elif saldo == 0:
                                    selo("Sem estoque", "neutro", col_status)
                                else:
                                    selo("Saldo negativo — verificar", "erro", col_status)

                        botao_mostrar_mais(
                            len(produtos_com_movimento),
                            "estoque_cliente_lista",
                        )

    elif secao == "Nova movimentação":
        st.subheader("Nova movimentação")

        if not produtos_ativos:
            st.info(
                "Cadastre ou ative um produto antes de movimentar o estoque."
            )
            return

        operacao = st.selectbox(
            "Tipo de operação *",
            [
                "Entrada no estoque central",
                "Enviar produtos para um cliente",
                "Retornar produtos ao estoque central",
                "Registrar perda ou outra saída",
                "Ajuste de entrada",
                "Ajuste de saída"
            ],
            key="estoque_operacao"
        )

        orientacoes_operacao = {
            "Entrada no estoque central": (
                "Registra produtos recebidos de fornecedores ou adquiridos "
                "para compor o estoque central."
            ),
            "Enviar produtos para um cliente": (
                "Transfere produtos do estoque central para o estoque de "
                "um cliente. A quantidade informada será retirada do saldo "
                "central e adicionada ao saldo do cliente."
            ),
            "Retornar produtos ao estoque central": (
                "Registra a devolução de produtos de um cliente para o "
                "estoque central. A quantidade será retirada do saldo "
                "do cliente e adicionada ao central."
            ),
            "Registrar perda ou outra saída": (
                "Registra produtos retirados do estoque por perda, avaria, "
                "consumo ou outro motivo. Informe de qual local os produtos "
                "serão retirados."
            ),
            "Ajuste de entrada": (
                "Acrescenta unidades ao saldo do estoque central ou de "
                "um cliente. Use para corrigir uma contagem ou registrar "
                "uma entrada excepcional."
            ),
            "Ajuste de saída": (
                "Reduz unidades do saldo do estoque central ou de um cliente. "
                "Use para corrigir uma contagem ou registrar uma saída "
                "excepcional."
            )
        }

        st.info(orientacoes_operacao[operacao])

        produto_id = st.selectbox(
            "Produto *",
            options=[p["id"] for p in produtos_ativos],
            format_func=lambda item_id: produtos_por_id[item_id]["nome"],
            key="estoque_produto"
        )

        cliente_id = None
        tipo = None
        origem = None
        destino = None

        if operacao == "Entrada no estoque central":
            tipo = "ENTRADA"
            origem = "EXTERNO"
            destino = "CENTRAL"

        elif operacao == "Enviar produtos para um cliente":
            tipo = "ENVIO_CLIENTE"
            origem = "CENTRAL"
            destino = "CLIENTE"

            if not clientes:
                st.warning(
                    "Cadastre um cliente antes de registrar um envio."
                )
                return

            cliente_id = seletor_cliente(
                clientes,
                rotulo="Cliente de destino *",
                chave="estoque_cliente_envio",
                modo="obrigatorio",
            )

            saldo_disponivel = calcular_saldo_estoque(
                movimentacoes,
                produto_id,
                "CENTRAL"
            )

            st.caption(
                f"Saldo atual no estoque central: "
                f"{saldo_disponivel} unidade(s)"
            )

        elif operacao == "Retornar produtos ao estoque central":
            tipo = "RETORNO_CLIENTE"
            origem = "CLIENTE"
            destino = "CENTRAL"

            if not clientes:
                st.warning(
                    "Cadastre um cliente antes de registrar um retorno."
                )
                return

            cliente_id = seletor_cliente(
                clientes,
                rotulo="Cliente de origem *",
                chave="estoque_cliente_retorno",
                modo="obrigatorio",
            )

            if cliente_id is None:
                st.caption(
                    "Selecione o cliente para ver o saldo disponível."
                )
            else:
                saldo_disponivel = calcular_saldo_estoque(
                    movimentacoes,
                    produto_id,
                    "CLIENTE",
                    cliente_id
                )

                st.caption(
                    f"Saldo atual deste produto no cliente: "
                    f"{saldo_disponivel} unidade(s)"
                )

        elif operacao == "Registrar perda ou outra saída":
            tipo_saida = st.selectbox(
                "Motivo da saída *",
                ["Perda", "Outra saída"]
            )

            tipo = (
                "PERDA" if tipo_saida == "Perda"
                else "OUTRA_SAIDA"
            )

            local_saida = st.radio(
                "Local de origem *",
                ["Estoque central", "Estoque de um cliente"],
                horizontal=True
            )

            if local_saida == "Estoque central":
                origem = "CENTRAL"
                destino = "EXTERNO"
            else:
                origem = "CLIENTE"
                destino = "EXTERNO"

                if not clientes:
                    st.warning(
                        "Cadastre um cliente antes de registrar a saída."
                    )
                    return

                cliente_id = seletor_cliente(
                    clientes,
                    rotulo="Cliente de origem *",
                    chave="estoque_cliente_saida",
                    modo="obrigatorio",
                )

            if origem == "CLIENTE" and cliente_id is None:
                st.caption(
                    "Selecione o cliente para ver o saldo disponível."
                )
            else:
                saldo_disponivel = calcular_saldo_estoque(
                    movimentacoes,
                    produto_id,
                    "CENTRAL" if origem == "CENTRAL" else "CLIENTE",
                    cliente_id
                )

                st.caption(
                    f"Saldo disponível na origem: "
                    f"{saldo_disponivel} unidade(s)"
                )

        elif operacao == "Ajuste de entrada":
            tipo = "AJUSTE_ENTRADA"
            origem = "EXTERNO"

            local_ajuste = st.radio(
                "Local que receberá o ajuste *",
                ["Estoque central", "Estoque de um cliente"],
                horizontal=True
            )

            if local_ajuste == "Estoque central":
                destino = "CENTRAL"
            else:
                destino = "CLIENTE"

                if not clientes:
                    st.warning(
                        "Cadastre um cliente antes de registrar o ajuste."
                    )
                    return

                cliente_id = seletor_cliente(
                    clientes,
                    rotulo="Cliente de destino *",
                    chave="estoque_cliente_ajuste_entrada",
                    modo="obrigatorio",
                )

        elif operacao == "Ajuste de saída":
            tipo = "AJUSTE_SAIDA"
            destino = "EXTERNO"

            local_ajuste = st.radio(
                "Local de origem do ajuste *",
                ["Estoque central", "Estoque de um cliente"],
                horizontal=True
            )

            if local_ajuste == "Estoque central":
                origem = "CENTRAL"
            else:
                origem = "CLIENTE"

                if not clientes:
                    st.warning(
                        "Cadastre um cliente antes de registrar o ajuste."
                    )
                    return

                cliente_id = seletor_cliente(
                    clientes,
                    rotulo="Cliente de origem *",
                    chave="estoque_cliente_ajuste_saida",
                    modo="obrigatorio",
                )

        col_qtd, col_data = st.columns(2)

        with col_qtd:
            quantidade = st.number_input(
                "Quantidade *",
                min_value=1,
                value=None,
                placeholder="Ex.: 10",
                step=1,
                key="estoque_quantidade"
            )

        with col_data:
            data_movimentacao = st.date_input(
                "Data da movimentação *",
                value=agora_brasil().date(),
                format="DD/MM/YYYY",
                key="estoque_data"
            )

        observacoes = st.text_area(
            "Observações (opcional)",
            placeholder=(
                "Informações complementares sobre esta movimentação..."
            ),
            key="estoque_observacoes"
        )

        legenda_campos_obrigatorios()
        st.caption(
            "As vendas e os estornos de vendas são registrados "
            "automaticamente pelo sistema. Não é necessário lançá-los "
            "manualmente aqui."
        )

        _, salvar_movimentacao = botoes_formulario(
            "nova_movimentacao",
            "Salvar movimentação",
            chave_salvar="botao_salvar_movimentacao",
            on_click_cancelar=cancelar_formulario,
            args_cancelar=(
                None,
                (),
                (),
                {"limpar_movimentacao_estoque": True},
            ),
        )

        if salvar_movimentacao:
            faltantes = []
            if (origem == "CLIENTE" or destino == "CLIENTE") and cliente_id is None:
                faltantes.append("cliente")
            if quantidade is None or quantidade <= 0:
                faltantes.append("quantidade maior que zero")
            if aviso_campos_faltantes(faltantes):
                pass
            else:
                dados = {
                    "produto_id": produto_id,
                    "cliente_id": cliente_id,
                    "tipo": tipo,
                    "quantidade": int(quantidade),
                    "data_movimentacao": datetime.combine(
                        data_movimentacao,
                        time(12, 0),
                        tzinfo=FUSO_BRASIL
                    ).isoformat(),
                    "origem": origem,
                    "destino": destino,
                    "observacoes": observacoes.strip() or None
                }

                try:
                    (
                        supabase.table("movimentacoes_estoque")
                        .insert(dados)
                        .execute()
                    )

                    st.session_state.mensagem_estoque = (
                        "Movimentação registrada com sucesso!"
                    )
                    st.session_state.limpar_movimentacao_estoque = True
                    st.rerun()

                except Exception as erro:
                    st.error(
                        "Não foi possível registrar a movimentação. "
                        "Verifique o saldo disponível e os dados informados."
                    )
                    st.caption(str(erro))

    elif secao == "Histórico de movimentações":
        st.subheader("Histórico de movimentações")

        if not movimentacoes:
            estado_vazio(
                "Nenhuma movimentação registrada até o momento.",
                "Nova movimentação",
                "historico_vazio_nova",
                navegar_estado,
                ({"secao_estoque": "Nova movimentação"},),
                icone=":material/swap_horiz:",
            )
            return

        produtos_historico = sorted(
            produtos,
            key=lambda p: (
                normalizar_busca(p.get("nome")),
                normalizar_busca(p.get("codigo")),
                str(p.get("id")),
            ),
        )

        def rotulo_produto_historico(item_id):
            if item_id == "TODOS":
                return "Todos os produtos"
            produto = produtos_por_id[item_id]
            nome = produto.get("nome") or "Produto sem nome"
            codigo = produto.get("codigo")
            repetido = sum(
                1 for p in produtos
                if (p.get("nome") or "") == (produto.get("nome") or "")
            ) > 1
            if codigo:
                return f"{nome} ({codigo})"
            if repetido:
                return f"{nome} · cadastro {item_id}"
            return nome

        with barra_filtros():
            col_periodo, col_produto, col_operacao = st.columns(3)

            with col_produto:
                filtro_produto = st.selectbox(
                    "Produto",
                    options=["TODOS"] + [p["id"] for p in produtos_historico],
                    format_func=rotulo_produto_historico,
                    key="estoque_hist_produto",
                )

            with col_operacao:
                filtro_tipo = st.selectbox(
                    "Operação",
                    options=[
                        "TODAS",
                        "ENTRADA",
                        "ENVIO_CLIENTE",
                        "RETORNO_CLIENTE",
                        "VENDA",
                        "PERDA",
                        "OUTRA_SAIDA",
                        "AJUSTE_ENTRADA",
                        "AJUSTE_SAIDA",
                        "ESTORNO_VENDA"
                    ],
                    format_func=lambda tipo: (
                        "Todas as operações"
                        if tipo == "TODAS"
                        else nome_tipo_movimentacao(tipo)
                    ),
                    key="estoque_hist_operacao",
                )

            # Padrão "Todo o período": o histórico continua mostrando
            # tudo, como antes, até Gustavo Luís escolher um recorte.
            periodo_historico = filtro_periodo(
                "estoque_hist", col_periodo, padrao="Todo o período"
            )
            botao_limpar_filtros(
                "estoque_hist_limpar_filtros",
                {
                    "estoque_hist_periodo": "Todo o período",
                    "estoque_hist_produto": "TODOS",
                    "estoque_hist_operacao": "TODAS",
                },
            )

        if periodo_historico is None:
            return

        inicio_historico, fim_historico = periodo_historico

        movimentacoes_filtradas = [
            m for m in movimentacoes
            if dentro_do_periodo(
                data_para_date(m.get("data_movimentacao")),
                inicio_historico,
                fim_historico,
            )
            and (
                filtro_produto == "TODOS"
                or m["produto_id"] == filtro_produto
            )
            and (
                filtro_tipo == "TODAS"
                or m["tipo"] == filtro_tipo
            )
        ]

        st.caption(contagem_resultados(
            len(movimentacoes_filtradas),
            "movimentação",
            "movimentações",
            "encontrada",
            "encontradas",
        ))

        if not movimentacoes_filtradas:
            estado_vazio(
                "Nenhum resultado para os filtros selecionados.",
                "Limpar filtros",
                "historico_vazio_limpar",
                limpar_valores_filtro,
                ({
                    "estoque_hist_periodo": "Todo o período",
                    "estoque_hist_produto": "TODOS",
                    "estoque_hist_operacao": "TODAS",
                },),
                icone=":material/filter_alt_off:",
            )

        for movimento in fichas_visiveis(
            movimentacoes_filtradas,
            "historico_lista",
            (
                inicio_historico,
                fim_historico,
                filtro_produto,
                filtro_tipo,
                tuple(m["id"] for m in movimentacoes_filtradas),
            ),
        ):
            produto = produtos_por_id.get(
                movimento["produto_id"], {}
            )

            cliente = clientes_por_id.get(
                movimento.get("cliente_id"), {}
            )

            data_texto = formatar_data_movimentacao(
                movimento.get("data_movimentacao")
            )

            with cartao():
                st.markdown(
                    f"**{produto.get('nome', 'Produto não encontrado')}**"
                )

                st.caption(
                    nome_tipo_movimentacao(movimento["tipo"])
                )

                col_qtd, col_data, col_local = st.columns(3)

                col_qtd.caption("Quantidade")
                col_qtd.write(
                    f"{movimento['quantidade']} unidade(s)"
                )

                col_data.caption("Data")
                col_data.write(data_texto)

                col_local.caption("Cliente / Local")

                if movimento.get("cliente_id"):
                    col_local.write(
                        cliente.get("nome", "Cliente não encontrado")
                    )
                else:
                    col_local.write("Estoque central")

                nomes_locais = {
                    "CENTRAL": "Estoque central",
                    "CLIENTE": "Cliente",
                    "EXTERNO": "Externo"
                }

                origem_texto = nomes_locais.get(
                    movimento.get("origem"),
                    movimento.get("origem", "Não informado")
                )

                destino_texto = nomes_locais.get(
                    movimento.get("destino"),
                    movimento.get("destino", "Não informado")
                )

                st.caption(
                    f"Origem: {origem_texto}  |  "
                    f"Destino: {destino_texto}"
                )

                if movimento.get("observacoes"):
                    st.write(movimento["observacoes"])

                # Vendas e estornos são registros automáticos e não podem
                # ser alterados diretamente pelo histórico de estoque.
                # Para saídas manuais, permite corrigir a classificação,
                # quantidade, data e observações sem recriar o lançamento.
                if movimento.get("tipo") in ("PERDA", "OUTRA_SAIDA"):
                    id_movimento = movimento.get("id")
                    chave_edicao = "movimento_estoque_editando"

                    if st.button(
                        "Editar movimentação",
                        icon=":material/edit:",
                        key=f"editar_movimento_estoque_{id_movimento}",
                        width="content"
                    ):
                        st.session_state[chave_edicao] = id_movimento
                        st.rerun()

                    if st.session_state.get(chave_edicao) == id_movimento:
                        st.divider()
                        st.markdown("**Editar movimentação**")

                        try:
                            data_original = date.fromisoformat(
                                str(movimento.get("data_movimentacao"))[:10]
                            )
                        except Exception:
                            data_original = agora_brasil().date()

                        with st.form(f"form_editar_movimento_estoque_{id_movimento}"):
                            tipo_atual = movimento.get("tipo")
                            tipo_editado = st.selectbox(
                                "Classificação da saída *",
                                options=["PERDA", "OUTRA_SAIDA"],
                                index=0 if tipo_atual == "PERDA" else 1,
                                format_func=nome_tipo_movimentacao,
                                key=f"tipo_edicao_mov_{id_movimento}"
                            )

                            col_ed_qtd, col_ed_data = st.columns(2)
                            with col_ed_qtd:
                                quantidade_editada = st.number_input(
                                    "Quantidade *",
                                    min_value=1,
                                    value=int(movimento.get("quantidade") or 1),
                                    step=1,
                                    key=f"qtd_edicao_mov_{id_movimento}"
                                )
                            with col_ed_data:
                                data_editada = st.date_input(
                                    "Data da movimentação *",
                                    value=data_original,
                                    format="DD/MM/YYYY",
                                    key=f"data_edicao_mov_{id_movimento}"
                                )

                            observacoes_editadas = st.text_area(
                                "Observações (opcional)",
                                value=movimento.get("observacoes") or "",
                                placeholder="Descreva o motivo ou detalhe da movimentação...",
                                key=f"obs_edicao_mov_{id_movimento}"
                            )

                            legenda_campos_obrigatorios()

                            cancelar_edicao, salvar_edicao = botoes_formulario(
                                f"editar_movimento_{id_movimento}",
                                "Salvar alterações",
                                formulario=True,
                            )

                        if cancelar_edicao:
                            st.session_state.pop(chave_edicao, None)
                            st.rerun()

                        if salvar_edicao:
                            try:
                                quantidade_antiga = int(
                                    movimento.get("quantidade") or 0
                                )
                                quantidade_nova = int(quantidade_editada)
                                origem_movimento = movimento.get("origem")
                                cliente_movimento = movimento.get("cliente_id")
                                produto_movimento = movimento.get("produto_id")

                                # A edição de quantidade não pode deixar
                                # negativo o saldo atual do local de origem.
                                local_saldo = (
                                    "CENTRAL" if origem_movimento == "CENTRAL"
                                    else "CLIENTE"
                                )
                                saldo_atual = calcular_saldo_estoque(
                                    movimentacoes,
                                    produto_movimento,
                                    local_saldo,
                                    cliente_movimento
                                )
                                saldo_apos_edicao = (
                                    saldo_atual + quantidade_antiga - quantidade_nova
                                )

                                if quantidade_nova <= 0:
                                    st.warning("Informe uma quantidade maior que zero.")
                                elif saldo_apos_edicao < 0:
                                    st.error(
                                        "A quantidade não pode ser aumentada para esse valor, "
                                        "pois deixaria o saldo atual do local de origem negativo. "
                                        f"Saldo disponível para esta saída: "
                                        f"{saldo_atual + quantidade_antiga} unidade(s)."
                                    )
                                else:
                                    dados_atualizados = {
                                        "tipo": tipo_editado,
                                        "quantidade": quantidade_nova,
                                        "data_movimentacao": datetime.combine(
                                            data_editada,
                                            time(12, 0),
                                            tzinfo=FUSO_BRASIL
                                        ).isoformat(),
                                        "observacoes": observacoes_editadas.strip() or None
                                    }

                                    (
                                        supabase.table("movimentacoes_estoque")
                                        .update(dados_atualizados)
                                        .eq("id", id_movimento)
                                        .execute()
                                    )

                                    st.session_state.pop(chave_edicao, None)
                                    st.session_state.mensagem_estoque = (
                                        "Movimentação atualizada com sucesso!"
                                    )
                                    st.rerun()

                            except Exception as erro:
                                st.error(
                                    "Não foi possível atualizar a movimentação. "
                                    "Confira os dados e tente novamente."
                                )
                                st.caption(str(erro))

                elif movimento.get("tipo") in ("VENDA", "ESTORNO_VENDA"):
                    st.caption(
                        "Registro automático: alterações devem ser feitas "
                        "na venda correspondente."
                    )

        botao_mostrar_mais(
            len(movimentacoes_filtradas), "historico_lista"
        )


# =====================================================
# FUNÇÕES DE VENDAS
# =====================================================

def buscar_vendas():
    return buscar_todos_paginado(lambda: (
        supabase.table("vendas").select("*").order("data_venda", desc=True)
    ))


def buscar_itens_venda():
    return buscar_todos_paginado(lambda: supabase.table("itens_venda").select("*"))


def nome_tipo_registro(tipo):
    return {
        "INDIVIDUAL": "Venda individual",
        "CONSOLIDADO": "Venda consolidada"
    }.get(tipo, tipo)


def nome_canal_venda(canal):
    return {
        "MANO_DOWN": "Mano Down",
        "DIRETA": "Venda direta"
    }.get(canal, canal)


def calcular_totais_venda(itens, canal):
    total_praticado = sum(
        float(item.get("preco_praticado_unitario") or 0)
        * int(item.get("quantidade") or 0)
        for item in itens
    )

    if canal == "MANO_DOWN":
        valor_receber = sum(
            float(item.get("valor_base_unitario") or 0)
            * int(item.get("quantidade") or 0)
            for item in itens
        )
    else:
        valor_receber = total_praticado

    return total_praticado, valor_receber


# Tempo máximo (em segundos) que uma trava de processamento é respeitada.
# Evita que uma interrupção inesperada deixe o botão bloqueado para sempre.
TEMPO_MAXIMO_TRAVA_SEGUNDOS = 120


def trava_ativa(chave):
    inicio = st.session_state.get(chave)

    if inicio is None:
        return False

    if (agora_brasil() - inicio).total_seconds() > TEMPO_MAXIMO_TRAVA_SEGUNDOS:
        st.session_state.pop(chave, None)
        return False

    return True


def acionar_trava(chave):
    """Tenta assumir a trava. Retorna False se já houver processamento."""
    if trava_ativa(chave):
        return False

    st.session_state[chave] = agora_brasil()
    return True


def solicitar_salvamento_venda():
    # Executado antes do reprocessamento da página: o botão já será
    # exibido desabilitado e um segundo clique é ignorado.
    if acionar_trava("trava_salvar_venda"):
        st.session_state["salvar_venda_solicitado"] = True


def solicitar_cancelamento(venda_id):
    # Guarda o que foi preenchido no formulário no momento do envio. Assim o
    # pedido é processado mesmo que a venda deixe de exibir o formulário
    # (por exemplo, se foi cancelada em outra aba).
    if acionar_trava("trava_cancelar_venda"):
        st.session_state["cancelamento_solicitado"] = {
            "venda_id": venda_id,
            "motivo": st.session_state.get(
                f"motivo_cancelamento_{venda_id}", ""
            ),
            "confirmado": bool(
                st.session_state.get(
                    f"confirmacao_cancelamento_{venda_id}", False
                )
            )
        }


def registrar_venda(
    cliente_id,
    canal,
    tipo_registro,
    data_hora_venda,
    forma_pagamento,
    observacoes,
    itens_rascunho,
    associacoes_por_id,
    produtos_por_id
):
    """
    Valida o estoque e grava a venda e seus itens, com rollback da venda
    caso o registro dos itens falhe.

    Não usa comandos de tela de propósito: assim o processo não pode ser
    interrompido pelo Streamlit entre a gravação e a limpeza do rascunho.

    Retorna (nivel, texto, detalhe), com nivel "ok", "aviso" ou "erro".
    """
    if not itens_rascunho:
        return (
            "aviso",
            texto_campos_faltantes(
                ["produtos da venda (adicione pelo menos um)"]
            ),
            None,
        )

    # --- Validação do saldo atualizado do estoque ---
    try:
        movimentacoes_atualizadas = buscar_movimentacoes_estoque()
        problemas_estoque = []

        for item_rascunho in itens_rascunho:
            associacao_item = associacoes_por_id.get(
                item_rascunho["produto_cliente_id"]
            )
            if not associacao_item:
                problemas_estoque.append(
                    "Uma associação de produto não foi encontrada."
                )
                continue

            saldo_atual = calcular_saldo_estoque(
                movimentacoes_atualizadas,
                associacao_item["produto_id"],
                "CLIENTE",
                cliente_id
            )
            if int(item_rascunho["quantidade"]) > saldo_atual:
                nome_item = produtos_por_id.get(
                    associacao_item["produto_id"], {}
                ).get("nome", "Produto")
                problemas_estoque.append(
                    f"{nome_item}: solicitado {item_rascunho['quantidade']}, "
                    f"disponível {saldo_atual}."
                )

        if problemas_estoque:
            return (
                "erro",
                "Estoque insuficiente para registrar a venda. "
                + " ".join(problemas_estoque),
                None
            )

    except Exception as erro:
        return (
            "erro",
            f"Não foi possível confirmar o saldo atualizado do estoque: {erro}",
            None
        )

    dados_venda = {
        "cliente_id": cliente_id,
        "canal": canal,
        "tipo_registro": tipo_registro,
        # Data e hora com fuso explícito (ex.: 2026-12-01T22:54:00-03:00).
        "data_venda": data_hora_venda.isoformat(),
        "forma_pagamento": forma_pagamento,
        "observacoes": observacoes.strip() or None,
        "status": "ATIVA"
    }

    try:
        resposta_venda = (
            supabase.table("vendas")
            .insert(dados_venda)
            .execute()
        )

        venda_criada = resposta_venda.data[0]
        venda_id = venda_criada["id"]

        dados_itens = []

        for item in itens_rascunho:
            dados_itens.append({
                "venda_id": venda_id,
                "produto_cliente_id": item["produto_cliente_id"],
                "cliente_id": cliente_id,
                "quantidade": item["quantidade"],
                "valor_base_unitario": item["valor_base_unitario"],
                "preco_publico_unitario": item["preco_publico_unitario"],
                "preco_praticado_unitario": item["preco_praticado_unitario"]
            })

        try:
            (
                supabase.table("itens_venda")
                .insert(dados_itens)
                .execute()
            )

        except Exception:
            # Rollback: remove a venda criada sem itens.
            try:
                (
                    supabase.table("vendas")
                    .delete()
                    .eq("id", venda_id)
                    .execute()
                )
            except Exception:
                return (
                    "erro",
                    "A venda foi criada, mas houve uma falha "
                    "ao registrar seus itens. "
                    f"Identificador da venda: {venda_id}",
                    None
                )

            raise

    except Exception as erro:
        return (
            "erro",
            "Não foi possível registrar a venda. "
            "Verifique os dados e o saldo disponível no estoque.",
            str(erro)
        )

    # Sucesso: esvazia o rascunho imediatamente, o que também impede
    # que um clique repetido registre a mesma venda novamente.
    st.session_state.venda_itens_rascunho = []
    # A próxima venda começa sem cliente, por segurança.
    st.session_state.venda_cliente_anterior = None
    st.session_state.pop("venda_cliente_preservado", None)

    return (
        "ok",
        "Venda registrada com sucesso! "
        "O estoque do cliente foi atualizado automaticamente.",
        None
    )


def processar_cancelamento_venda(venda_id, motivo, confirmado):
    """
    Valida o formulário, confere a situação atual da venda e chama a RPC
    cancelar_venda (sem alterações na sua implementação).

    Retorna (nivel, texto), com nivel "ok", "aviso" ou "erro".
    """
    faltantes = []
    if not (motivo or "").strip():
        faltantes.append("motivo do cancelamento")
    if not confirmado:
        faltantes.append("confirmação do cancelamento")
    if faltantes:
        return "aviso", texto_campos_faltantes(faltantes)

    # Verifica a situação atual diretamente no banco.
    try:
        venda_atual = (
            supabase.table("vendas")
            .select("id, status")
            .eq("id", venda_id)
            .execute()
            .data
        )
    except Exception as erro:
        return "erro", f"Não foi possível verificar a situação da venda: {erro}"

    if not venda_atual:
        return "erro", "Venda não encontrada. Atualize a página e tente novamente."

    status_atual = venda_atual[0].get("status")

    if status_atual != "ATIVA":
        if status_atual == "CANCELADA":
            return "aviso", "Esta venda já foi cancelada. Nenhuma alteração foi feita."
        return (
            "aviso",
            f"Esta venda não está ativa (situação: {status_atual}). "
            "Nenhuma alteração foi feita."
        )

    try:
        supabase.rpc(
            "cancelar_venda",
            {
                "p_venda_id": venda_id,
                "p_motivo_cancelamento": motivo.strip()
            }
        ).execute()

    except Exception as erro:
        return "erro", f"Não foi possível cancelar a venda: {erro}"

    return (
        "ok",
        "Venda cancelada com sucesso. "
        "O estoque foi atualizado pelo Supabase."
    )

# =====================================================
# MÓDULO VENDAS
# =====================================================

def ajustar_item_venda(associacao, cliente_id, passo, saldo):
    """Botões − e + da nova venda."""
    for item in st.session_state.venda_itens_rascunho:
        if item["produto_cliente_id"] == associacao["id"]:
            item["quantidade"] = max(1, min(saldo, item["quantidade"] + passo))
            return

    if passo > 0 and saldo > 0:
        preco = float(associacao["preco_venda_publico"])
        st.session_state.venda_itens_rascunho.append({
            "produto_cliente_id": associacao["id"],
            "cliente_id": cliente_id,
            "quantidade": 1,
            "valor_base_unitario": float(associacao["valor_base_unitario"]),
            "preco_publico_unitario": preco,
            "preco_praticado_unitario": preco
        })


def digitar_item_venda(associacao_id, chave, campo, saldo):
    """Quantidade ou preço digitados no item."""
    valor = st.session_state.get(chave)

    if valor is None or valor < 0:
        st.session_state["aviso_item_venda"] = "Informe um valor válido."
        return

    if campo == "quantidade":
        if valor < 1:
            st.session_state["aviso_item_venda"] = (
                "Informe uma quantidade maior que zero."
            )
            return

        if valor > saldo:
            st.session_state["aviso_item_venda"] = (
                "Quantidade indisponível. O saldo atual deste produto "
                f"é de {saldo} unidade(s)."
            )
            return

        valor = int(valor)
    else:
        valor = float(valor)

    for item in st.session_state.venda_itens_rascunho:
        if item["produto_cliente_id"] == associacao_id:
            item[campo] = valor


def modulo_vendas():

    if "venda_itens_rascunho" not in st.session_state:
        st.session_state.venda_itens_rascunho = []

    # Mensagem de confirmação da inclusão de um produto.
    mensagem_item = st.session_state.pop(
        "mensagem_item_venda",
        None
    )

    if st.session_state.get("limpar_venda", False):
        st.session_state.venda_itens_rascunho = []

        for chave in [
            "venda_cliente",
            "venda_cliente_anterior",
            "venda_cliente_preservado",
            "venda_observacoes",
            "venda_data",
            "venda_hora",
            "venda_forma_pagamento",
            "venda_busca"
        ]:
            st.session_state.pop(chave, None)

        st.session_state.limpar_venda = False

    if st.session_state.get("ir_lista_vendas", False):
        st.session_state["secao_vendas"] = "Lista de vendas"
        st.session_state.ir_lista_vendas = False

    mensagem = st.session_state.pop("mensagem_vendas", None)

    st.title("Vendas")
    st.caption(
        "Registre vendas individuais ou consolidadas e acompanhe "
        "os valores e as movimentações de estoque."
    )

    if mensagem:
        st.success(mensagem)

    try:
        clientes = buscar_clientes()
        produtos = buscar_produtos()

        associacoes = buscar_todos_paginado(lambda: (
            supabase.table("produtos_cliente").select("*")
        ))

        vendas = buscar_vendas()
        itens_venda = buscar_itens_venda()
        movimentacoes_estoque = buscar_movimentacoes_estoque()

    except Exception as erro:
        st.error(f"Não foi possível carregar os dados: {erro}")
        return

    clientes_por_id = {f["id"]: f for f in clientes}
    produtos_por_id = {p["id"]: p for p in produtos}
    associacoes_por_id = {a["id"]: a for a in associacoes}

    itens_por_venda = {}

    for item in itens_venda:
        venda_id = item["venda_id"]
        itens_por_venda.setdefault(venda_id, []).append(item)

    # Reserva o topo da tela para os indicadores. Eles são preenchidos
    # mais abaixo, depois que o filtro de cliente já foi lido.
    area_indicadores = st.container()

    def exibir_indicadores(vendas_do_escopo):
        vendas_ativas = sum(
            1 for venda in vendas_do_escopo
            if venda.get("status") == "ATIVA"
        )

        vendas_canceladas = sum(
            1 for venda in vendas_do_escopo
            if venda.get("status") == "CANCELADA"
        )

        with area_indicadores:
            col1, col2, col3 = st.columns(3)
            col1.metric("Vendas registradas", len(vendas_do_escopo))
            col2.metric("Vendas ativas", vendas_ativas)
            col3.metric("Vendas canceladas", vendas_canceladas)

    st.divider()

    secao = st.radio(
        "Área de trabalho",
        ["Lista de vendas", "Nova venda"],
        horizontal=True,
        key="secao_vendas",
        label_visibility="collapsed"
    )

    st.divider()

    # -------------------------------------------------
    # NOVA VENDA
    # -------------------------------------------------

    if secao == "Nova venda":
        # Nesta área não há filtro de cliente: totais gerais.
        exibir_indicadores(vendas)

        st.subheader("Nova venda")

        if not clientes:
            st.info("Cadastre um cliente antes de registrar vendas.")
            return

        tipo_registro = st.radio(
            "Modalidade do registro *",
            ["INDIVIDUAL", "CONSOLIDADO"],
            format_func=nome_tipo_registro,
            horizontal=True,
            key="venda_tipo_registro"
        )

        if tipo_registro == "INDIVIDUAL":
            st.caption(
                "Individual: uma compra específica, podendo ter vários "
                "produtos na mesma venda."
            )
        else:
            st.caption(
                "Consolidado: várias vendas agrupadas. Informe os totais "
                "de cada produto para uma mesma forma de pagamento."
            )

        st.divider()

        col_cliente, col_canal = st.columns(2)

        # Não restaurar cliente de venda anterior: começar sem cliente
        # evita lançar no cliente errado por pré-seleção silenciosa.
        st.session_state.pop("venda_cliente_preservado", None)

        with col_cliente:
            cliente_id = seletor_cliente(
                clientes,
                rotulo="Cliente *",
                chave="venda_cliente",
                modo="obrigatorio",
            )

        with col_canal:
            canal = st.radio(
                "Canal da venda *",
                options=["MANO_DOWN", "DIRETA"],
                format_func=nome_canal_venda,
                horizontal=True,
                key="venda_canal"
            )

        # Ao trocar o cliente, limpa os itens do rascunho.
        cliente_anterior = st.session_state.get(
            "venda_cliente_anterior"
        )

        if cliente_anterior != cliente_id:
            st.session_state.venda_itens_rascunho = []
            st.session_state.venda_cliente_anterior = cliente_id

        # Sugere a data e o horário atuais de Brasília. O valor é definido
        # uma única vez no estado da sessão para não mudar a cada reprocessamento.
        agora = agora_brasil()

        if "venda_data" not in st.session_state:
            st.session_state["venda_data"] = agora.date()

        if "venda_hora" not in st.session_state:
            st.session_state["venda_hora"] = agora.time().replace(
                second=0,
                microsecond=0
            )

        col_data, col_hora = st.columns(2)

        with col_data:
            data_venda = st.date_input(
                "Data da venda *",
                format="DD/MM/YYYY",
                key="venda_data"
            )

        with col_hora:
            hora_venda = st.time_input(
                "Horário (Brasília) *",
                key="venda_hora"
            )

        forma_pagamento = st.radio(
            "Forma de pagamento *",
            [
                "Pix",
                "Dinheiro",
                "Cartão de débito",
                "Cartão de crédito",
                "Transferência bancária"
            ],
            horizontal=True,
            key="venda_forma_pagamento"
        )

        st.divider()
        st.markdown("**Produtos da venda**")

        if cliente_id is None:
            st.info(
                "Selecione o cliente para ver os produtos disponíveis "
                "e continuar a venda."
            )

            observacoes = st.text_area(
                "Observações (opcional)",
                placeholder="Informações complementares sobre a venda...",
                key="venda_observacoes"
            )

            legenda_campos_obrigatorios()

            _, salvar_venda_sem_cliente = botoes_formulario(
                "nova_venda",
                "Salvar venda",
                chave_salvar="botao_salvar_venda",
                on_click_cancelar=cancelar_formulario,
                args_cancelar=(
                    "ir_lista_vendas",
                    ("venda_tipo_registro", "venda_canal"),
                    (),
                    {"limpar_venda": True},
                ),
            )

            if salvar_venda_sem_cliente:
                aviso_campos_faltantes(["cliente"])

            return

        # Consulta diretamente as associações do cliente selecionado.
        # Isso evita depender de uma filtragem local de uma lista geral e
        # impede que uma falha na consulta seja apresentada como ausência
        # de associações.
        try:
            todas_associacoes_cliente = buscar_todos_paginado(lambda: (
                supabase.table("produtos_cliente")
                .select("*")
                .eq("cliente_id", str(cliente_id))
            ))
        except Exception as erro:
            st.error(
                "Não foi possível verificar os produtos associados "
                "a este cliente."
            )
            st.caption(str(erro))
            return

        if not todas_associacoes_cliente:
            st.info("Este cliente ainda não possui produtos associados.")
            return

        associacoes_ativas = [
            a for a in todas_associacoes_cliente
            if produtos_por_id.get(a["produto_id"], {}).get("ativo", True)
        ]

        if not associacoes_ativas:
            st.info(
                "As associações existem, mas não há produtos ativos "
                "disponíveis para venda neste cliente."
            )
            return

        saldos_por_associacao = {
            a["id"]: calcular_saldo_estoque(
                movimentacoes_estoque,
                a["produto_id"],
                "CLIENTE",
                cliente_id
            )
            for a in associacoes_ativas
        }

        associacoes_cliente = [
            a for a in associacoes_ativas
            if saldos_por_associacao[a["id"]] > 0
        ]

        if not associacoes_cliente:
            st.info(
                "Os produtos associados estão sem estoque disponível "
                "neste cliente. Registre uma movimentação de envio "
                "antes de realizar a venda."
            )
            return

        produtos_venda = sorted(
            associacoes_cliente,
            key=lambda a: produtos_por_id[a["produto_id"]]["nome"].casefold()
        )

        if len(produtos_venda) > 6:
            busca_venda = campo_busca(
                "Buscar produto",
                chave="venda_busca",
                placeholder="Digite o nome ou código do produto...",
            )
            produtos_venda = [
                a for a in produtos_venda
                if busca_corresponde(
                    busca_venda,
                    produtos_por_id[a["produto_id"]].get("nome"),
                    produtos_por_id[a["produto_id"]].get("codigo"),
                )
            ]

            if not produtos_venda:
                st.info("Nenhum produto encontrado com esse nome.")

        st.caption("Toque em + para incluir o produto na venda.")

        itens_por_associacao = {
            item["produto_cliente_id"]: item
            for item in st.session_state.venda_itens_rascunho
        }

        with st.container(key="gc_grade_produtos_venda"):
            colunas_produtos = st.columns(2)

        for posicao, associacao in enumerate(produtos_venda):
            associacao_id = associacao["id"]
            saldo_disponivel = int(saldos_por_associacao[associacao_id])
            preco_publico = float(associacao["preco_venda_publico"])
            item = itens_por_associacao.get(associacao_id)
            quantidade_atual = item["quantidade"] if item else 0

            with colunas_produtos[posicao % 2]:
                with cartao():
                    st.markdown(
                        f"**{produtos_por_id[associacao['produto_id']]['nome']}**"
                    )
                    st.caption(
                        f"{formatar_moeda(preco_publico)} · "
                        f"{saldo_disponivel} em estoque"
                    )

                    # Linha que não se empilha em telas estreitas.
                    with st.container(
                        horizontal=True, vertical_alignment="center"
                    ):
                        st.button(
                            "−",
                            key=f"menos_{associacao_id}",
                            help="Diminuir (use Remover para tirar o item)",
                            disabled=quantidade_atual <= 1,
                            on_click=ajustar_item_venda,
                            args=(associacao, cliente_id, -1, saldo_disponivel)
                        )
                        st.markdown(f"**{quantidade_atual}**", width="content")
                        st.button(
                            "+",
                            key=f"mais_{associacao_id}",
                            type="primary",
                            help="Adicionar uma unidade",
                            disabled=quantidade_atual >= saldo_disponivel,
                            on_click=ajustar_item_venda,
                            args=(associacao, cliente_id, 1, saldo_disponivel)
                        )

        # -------------------------------------------------
        # ITENS ADICIONADOS
        # -------------------------------------------------

        if mensagem_item:
            st.success(mensagem_item)

        aviso_item = st.session_state.pop("aviso_item_venda", None)

        if aviso_item:
            st.warning(aviso_item)

        if st.session_state.venda_itens_rascunho:
            st.markdown("#### Itens adicionados")

            total_praticado = 0.0
            total_receber = 0.0
            unidades = 0

            for item in st.session_state.venda_itens_rascunho:
                associacao_id = item["produto_cliente_id"]
                associacao = associacoes_por_id.get(associacao_id, {})
                produto = produtos_por_id.get(
                    associacao.get("produto_id"), {}
                )
                nome_produto = produto.get("nome", "Produto não encontrado")
                saldo_item = int(saldos_por_associacao.get(associacao_id, 0))

                subtotal = (
                    item["quantidade"] * item["preco_praticado_unitario"]
                )

                if canal == "MANO_DOWN":
                    valor_item_receber = (
                        item["quantidade"] * item["valor_base_unitario"]
                    )
                else:
                    valor_item_receber = subtotal

                total_praticado += subtotal
                total_receber += valor_item_receber
                unidades += item["quantidade"]

                chave_qtd = f"item_qtd_{associacao_id}"
                chave_preco = f"item_preco_{associacao_id}"
                # O rascunho é a referência; os campos apenas o refletem.
                st.session_state[chave_qtd] = int(item["quantidade"])
                st.session_state[chave_preco] = float(
                    item["preco_praticado_unitario"]
                )

                with cartao():
                    col_nome, col_subtotal = st.columns([3, 1])
                    col_nome.markdown(f"**{nome_produto}**")
                    col_subtotal.markdown(f"**{formatar_moeda(subtotal)}**")

                    col_qtd, col_preco = st.columns(2)

                    with col_qtd:
                        st.number_input(
                            "Quantidade *",
                            min_value=1,
                            step=1,
                            key=chave_qtd,
                            on_change=digitar_item_venda,
                            args=(associacao_id, chave_qtd,
                                  "quantidade", saldo_item)
                        )

                    with col_preco:
                        st.number_input(
                            "Preço praticado por unidade (R$) *",
                            min_value=0.0,
                            step=0.50,
                            format="%.2f",
                            key=chave_preco,
                            on_change=digitar_item_venda,
                            args=(associacao_id, chave_preco,
                                  "preco_praticado_unitario", saldo_item)
                        )

                    chave_remocao = f"confirmar_remocao_item_{associacao_id}"

                    if st.session_state.get(chave_remocao, False):
                        cancelar_remocao, confirmar_remocao = confirmacao_exclusao(
                            f"remover_item_{associacao_id}",
                            "Remover item?",
                            (
                                f"Confirma a remoção de **{nome_produto}** "
                                "desta venda? O item sai do rascunho e "
                                "nenhuma venda é gravada ainda."
                            ),
                            "Sim, remover item",
                        )

                        if cancelar_remocao:
                            st.session_state.pop(chave_remocao, None)
                            st.rerun()

                        if confirmar_remocao:
                            st.session_state.venda_itens_rascunho.remove(item)
                            st.session_state.pop(chave_remocao, None)
                            st.session_state.mensagem_item_venda = (
                                "Produto removido da venda."
                            )
                            st.rerun()
                    else:
                        if st.button(
                            "Remover",
                            icon=":material/delete:",
                            key=f"remover_item_venda_{associacao_id}"
                        ):
                            st.session_state[chave_remocao] = True
                            st.rerun()

            col_total, col_receber = st.columns(2)

            col_total.metric(
                "Total pelos preços praticados",
                formatar_moeda(total_praticado)
            )

            col_receber.metric(
                "Valor a receber",
                formatar_moeda(total_receber)
            )

            st.caption(f"{unidades} unidade(s) nesta venda.")

            if canal == "MANO_DOWN":
                st.caption(
                    "No canal Mano Down, o valor a receber considera "
                    "os valores-base dos produtos. A diferença entre "
                    "o preço praticado e o valor-base corresponde "
                    "ao acréscimo do Mano Down."
                )

        observacoes = st.text_area(
            "Observações (opcional)",
            placeholder="Informações complementares sobre a venda...",
            key="venda_observacoes"
        )

        legenda_campos_obrigatorios()

        aviso_salvar = st.session_state.pop("aviso_salvar_venda", None)

        if aviso_salvar:
            nivel_aviso, texto_aviso, detalhe_aviso = aviso_salvar
            exibir_aviso = st.warning if nivel_aviso == "aviso" else st.error
            exibir_aviso(texto_aviso)

            if detalhe_aviso:
                st.caption(detalhe_aviso)

        salvando_venda = trava_ativa("trava_salvar_venda")

        botoes_formulario(
            "nova_venda",
            "Salvar venda",
            chave_salvar="botao_salvar_venda",
            processando=salvando_venda,
            rotulo_processando="Processando venda...",
            on_click_salvar=solicitar_salvamento_venda,
            on_click_cancelar=cancelar_formulario,
            args_cancelar=(
                "ir_lista_vendas",
                ("venda_tipo_registro", "venda_canal"),
                (),
                {"limpar_venda": True},
            ),
        )

        if st.session_state.pop("salvar_venda_solicitado", False):
            data_hora_venda = datetime.combine(
                data_venda,
                hora_venda,
                tzinfo=FUSO_BRASIL
            )

            try:
                with st.spinner(
                    "Registrando a venda... aguarde, não clique novamente."
                ):
                    nivel, texto, detalhe = registrar_venda(
                        cliente_id=cliente_id,
                        canal=canal,
                        tipo_registro=tipo_registro,
                        data_hora_venda=data_hora_venda,
                        forma_pagamento=forma_pagamento,
                        observacoes=observacoes,
                        itens_rascunho=list(
                            st.session_state.venda_itens_rascunho
                        ),
                        associacoes_por_id=associacoes_por_id,
                        produtos_por_id=produtos_por_id
                    )
            finally:
                st.session_state.pop("trava_salvar_venda", None)

            if nivel == "ok":
                st.session_state.limpar_venda = True
                st.session_state.mensagem_vendas = texto
            else:
                st.session_state.aviso_salvar_venda = (
                    nivel, texto, detalhe
                )

            # Reprocessa a página para reabilitar o botão e exibir o resultado.
            st.rerun()

    # -------------------------------------------------
    # LISTA DE VENDAS
    # -------------------------------------------------

    elif secao == "Lista de vendas":
        st.subheader("Vendas registradas")

        if not vendas:
            exibir_indicadores(vendas)
            estado_vazio(
                "Nenhuma venda registrada até o momento.",
                "Nova venda",
                "vendas_vazio_nova",
                navegar_estado,
                ({"secao_vendas": "Nova venda"},),
                icone=":material/add_shopping_cart:",
            )
            return

        with barra_filtros():
            col_periodo, col_cliente, col_situacao = st.columns(3)

            with col_cliente:
                filtro_cliente = seletor_cliente(
                    clientes,
                    rotulo="Cliente",
                    chave="vendas_filtro_cliente",
                    modo="filtro",
                )

            with col_situacao:
                filtro_status = st.selectbox(
                    "Situação",
                    options=["TODAS", "ATIVA", "CANCELADA"],
                    format_func=lambda valor: {
                        "TODAS": "Todas as situações",
                        "ATIVA": "Ativas",
                        "CANCELADA": "Canceladas"
                    }[valor],
                    key="vendas_filtro_situacao",
                )

            # Padrão "Todo o período": a lista continua mostrando tudo,
            # como antes, até Gustavo Luís escolher um recorte.
            periodo_vendas = filtro_periodo(
                "vendas", col_periodo, padrao="Todo o período"
            )
            botao_limpar_filtros(
                "vendas_limpar_filtros",
                {
                    "vendas_periodo": "Todo o período",
                    "vendas_filtro_cliente": None,
                    "vendas_filtro_situacao": "TODAS",
                },
            )

        if periodo_vendas is None:
            return

        inicio_vendas, fim_vendas = periodo_vendas

        vendas_do_cliente = [
            venda for venda in vendas
            if filtro_cliente is None
            or venda["cliente_id"] == filtro_cliente
        ]

        # Os indicadores acompanham apenas o filtro de cliente, como
        # antes. Período e situação filtram a lista abaixo.
        exibir_indicadores(vendas_do_cliente)

        vendas_filtradas = [
            venda for venda in vendas_do_cliente
            if (
                filtro_status == "TODAS"
                or venda.get("status") == filtro_status
            )
            and dentro_do_periodo(
                venda_para_data(venda), inicio_vendas, fim_vendas
            )
        ]

        st.caption(contagem_resultados(
            len(vendas_filtradas),
            "venda",
            "vendas",
            "encontrada",
            "encontradas",
        ))

        if not vendas_filtradas:
            estado_vazio(
                "Nenhum resultado para os filtros selecionados.",
                "Limpar filtros",
                "vendas_vazio_limpar",
                limpar_valores_filtro,
                ({
                    "vendas_periodo": "Todo o período",
                    "vendas_filtro_cliente": None,
                    "vendas_filtro_situacao": "TODAS",
                },),
                icone=":material/filter_alt_off:",
            )

        for venda in fichas_visiveis(
            vendas_filtradas,
            "vendas_lista",
            (
                inicio_vendas,
                fim_vendas,
                filtro_cliente,
                filtro_status,
                tuple(v["id"] for v in vendas_filtradas),
            ),
        ):
            venda_id = venda["id"]

            cliente = clientes_por_id.get(
                venda["cliente_id"],
                {}
            )

            itens = itens_por_venda.get(venda_id, [])

            total_praticado, valor_receber = calcular_totais_venda(
                itens,
                venda["canal"]
            )

            data_texto = formatar_data_hora_brasilia(
                venda.get("data_venda")
            )

            with cartao():
                col_titulo, col_status = st.columns([4, 1])

                with col_titulo:
                    st.markdown(
                        f"**{nome_tipo_registro(venda['tipo_registro'])}**"
                    )
                    st.caption(
                        f"{cliente.get('nome', 'Cliente não encontrado')} "
                        f"• {data_texto}"
                    )

                with col_status:
                    if venda.get("status") == "ATIVA":
                        selo("Ativa", "sucesso")
                    else:
                        selo("Cancelada", "erro")

                col_canal, col_pagamento, col_itens = st.columns(3)

                col_canal.caption("Canal")
                col_canal.write(nome_canal_venda(venda["canal"]))

                col_pagamento.caption("Pagamento")
                col_pagamento.write(
                    venda.get("forma_pagamento") or "Não informada"
                )

                col_itens.caption("Produtos")
                col_itens.write(f"{len(itens)} item(ns)")

                col_total, col_receber = st.columns(2)

                col_total.metric(
                    "Total pelos preços praticados",
                    formatar_moeda(total_praticado)
                )

                col_receber.metric(
                    "Valor a receber",
                    formatar_moeda(valor_receber)
                )

                with st.expander("Detalhes da venda"):
                    if itens:
                        for item in itens:
                            associacao = associacoes_por_id.get(
                                item["produto_cliente_id"],
                                {}
                            )

                            produto = produtos_por_id.get(
                                associacao.get("produto_id"),
                                {}
                            )

                            nome_produto = produto.get(
                                "nome",
                                "Produto não encontrado"
                            )

                            subtotal = (
                                int(item["quantidade"])
                                * float(item["preco_praticado_unitario"])
                            )

                            st.write(
                                f"**{nome_produto}** — "
                                f"{item['quantidade']} unidade(s) × "
                                f"{formatar_moeda(item['preco_praticado_unitario'])} "
                                f"= {formatar_moeda(subtotal)}"
                            )
                    else:
                        st.info(
                            "Esta venda não possui itens registrados."
                        )

                    if venda.get("observacoes"):
                        st.caption(venda["observacoes"])

                    if venda.get("status") == "CANCELADA":
                        st.error(
                            "Motivo do cancelamento: "
                            + (
                                venda.get("motivo_cancelamento")
                                or "Não informado"
                            )
                        )

                        if venda.get("data_cancelamento"):
                            st.caption(
                                "Data do cancelamento: "
                                + formatar_data_hora_brasilia(
                                    venda["data_cancelamento"]
                                )
                            )

                pedido_cancelamento = st.session_state.get(
                    "cancelamento_solicitado"
                )

                if (
                    pedido_cancelamento
                    and pedido_cancelamento["venda_id"] == venda_id
                ):
                    st.session_state.pop("cancelamento_solicitado", None)

                    try:
                        with st.spinner(
                            "Cancelando a venda e restaurando o "
                            "estoque... aguarde."
                        ):
                            nivel, texto = processar_cancelamento_venda(
                                venda_id,
                                pedido_cancelamento["motivo"],
                                pedido_cancelamento["confirmado"]
                            )
                    finally:
                        st.session_state.pop("trava_cancelar_venda", None)

                    if nivel == "ok":
                        st.session_state.mensagem_vendas = texto
                    else:
                        st.session_state[
                            f"aviso_cancelamento_{venda_id}"
                        ] = (nivel, texto)

                    # Reprocessa a página para reabilitar o botão e
                    # atualizar a situação da venda.
                    st.rerun()

                aviso_cancelamento = st.session_state.pop(
                    f"aviso_cancelamento_{venda_id}", None
                )

                if aviso_cancelamento:
                    nivel_aviso, texto_aviso = aviso_cancelamento
                    exibir_aviso = (
                        st.warning if nivel_aviso == "aviso" else st.error
                    )
                    exibir_aviso(texto_aviso)

                if venda.get("status") == "ATIVA":
                    cancelando = trava_ativa("trava_cancelar_venda")

                    with st.expander(
                        "Cancelar venda?",
                        expanded=bool(aviso_cancelamento)
                    ):
                        with st.form(f"form_cancelamento_{venda_id}"):
                            st.warning(
                                "A venda será cancelada e o estoque dos "
                                "itens será restaurado. O registro fica "
                                "no histórico como cancelado."
                            )

                            motivo = st.text_area(
                                "Motivo do cancelamento *",
                                key=f"motivo_cancelamento_{venda_id}",
                                placeholder="Informe o motivo..."
                            )

                            confirmacao_exclusao(
                                f"cancelar_venda_{venda_id}",
                                None,
                                None,
                                "Sim, cancelar venda",
                                texto_confirmacao=(
                                    "Confirmo o cancelamento desta venda e "
                                    "a restauração do estoque."
                                ),
                                chave_confirmacao=(
                                    f"confirmacao_cancelamento_{venda_id}"
                                ),
                                processando=cancelando,
                                rotulo_processando=(
                                    "Processando cancelamento..."
                                ),
                                on_click_confirmar=solicitar_cancelamento,
                                args_confirmar=(venda_id,),
                                on_click_cancelar=cancelar_formulario,
                                args_cancelar=(
                                    None,
                                    (
                                        f"motivo_cancelamento_{venda_id}",
                                        f"confirmacao_cancelamento_{venda_id}",
                                    ),
                                ),
                                formulario=True,
                                icone_confirmar=":material/cancel:",
                            )

        botao_mostrar_mais(len(vendas_filtradas), "vendas_lista")


# =====================================================
# FUNÇÕES DO FINANCEIRO
# =====================================================

CATEGORIAS_DESPESA = [
    "TRANSPORTE",
    "ALIMENTACAO",
    "TAXA_PARTICIPACAO",
    "EMBALAGENS",
    "MATERIAIS",
    "OUTRA"
]

# Padrão oficial de períodos de todo o sistema (mesma ordem em todas as telas).
OPCOES_PERIODO = [
    "Este mês",
    "Mês anterior",
    "Últimos 30 dias",
    "Últimos 3 meses",
    "Todo o período",
    "Personalizado"
]

# Janela (em segundos) em que um registro idêntico é tratado como repetição.
JANELA_DUPLICIDADE_SEGUNDOS = 60


def nome_categoria_despesa(categoria):
    return {
        "TRANSPORTE": "Transporte",
        "ALIMENTACAO": "Alimentação",
        "TAXA_PARTICIPACAO": "Taxa de participação",
        "EMBALAGENS": "Embalagens",
        "MATERIAIS": "Materiais",
        "OUTRA": "Outra"
    }.get(categoria, categoria or "Sem categoria")


def buscar_acertos_md():
    return buscar_todos_paginado(lambda: (
        supabase.table("acertos_md").select("*").order(
            "data_recebimento", desc=True
        )
    ))


def buscar_alocacoes_md():
    return buscar_todos_paginado(lambda: (
        supabase.table("acertos_md_clientes").select("*")
    ))


def buscar_despesas():
    return buscar_todos_paginado(lambda: (
        supabase.table("despesas").select("*").order("data_despesa", desc=True)
    ))


def centavos(valor):
    """Converte um valor monetário em centavos inteiros (evita erros de float)."""
    return int(round(float(valor or 0) * 100))


def moeda(valor):
    """Formata em reais, com o sinal de menos antes do símbolo."""
    valor = float(valor or 0)

    if valor < 0:
        return "-" + formatar_moeda(abs(valor))

    return formatar_moeda(valor)


def data_para_date(valor):
    """Lê uma data do banco (date ou timestamp) e devolve um date."""
    if not valor:
        return None

    try:
        return date.fromisoformat(str(valor)[:10])
    except Exception:
        return None


def formatar_data_curta(valor):
    dia = data_para_date(valor)
    return dia.strftime("%d/%m/%Y") if dia else "Não informada"


def venda_para_data(venda):
    """Data da venda no horário de Brasília."""
    try:
        momento = converter_para_brasilia(venda.get("data_venda"))
        return momento.date() if momento else None
    except Exception:
        return None


def dentro_do_periodo(dia, inicio, fim):
    if inicio is None and fim is None:
        return True

    if dia is None:
        return False

    if inicio is not None and dia < inicio:
        return False

    if fim is not None and dia > fim:
        return False

    return True


def subtrair_meses(dia, meses):
    """Volta N meses, ajustando para o último dia quando o mês é mais curto."""
    indice = dia.year * 12 + (dia.month - 1) - meses
    ano, mes = divmod(indice, 12)
    mes += 1
    proximo = (date(ano, mes, 1) + timedelta(days=32)).replace(day=1)
    ultimo_dia = (proximo - timedelta(days=1)).day
    return date(ano, mes, min(dia.day, ultimo_dia))


def calcular_intervalo_periodo(opcao, hoje):
    """
    Datas inicial e final (ambas incluídas) de cada opção predefinida.
    "Todo o período" não tem limites: (None, None).
    """
    if opcao == "Este mês":
        return hoje.replace(day=1), hoje

    if opcao == "Mês anterior":
        ultimo = hoje.replace(day=1) - timedelta(days=1)
        return ultimo.replace(day=1), ultimo

    if opcao == "Últimos 30 dias":
        return hoje - timedelta(days=29), hoje

    if opcao == "Últimos 3 meses":
        # Janela móvel: ex.: em 12/12, vai de 13/09 a 12/12.
        return subtrair_meses(hoje + timedelta(days=1), 3), hoje

    return None, None


def filtro_periodo(prefixo, coluna, padrao="Este mês"):
    """
    Seletor de período padrão do sistema.

    O seletor é desenhado em `coluna`; os campos do período personalizado e
    o resumo do intervalo aparecem logo abaixo da linha de filtros. Cada
    tela usa um `prefixo` próprio, então as seleções são independentes.
    Chame depois de preencher os demais filtros da mesma linha.

    Retorna (inicio, fim), ou None se o intervalo informado for inválido.
    """
    hoje = agora_brasil().date()

    with coluna:
        opcao = st.selectbox(
            "Período",
            OPCOES_PERIODO,
            index=OPCOES_PERIODO.index(padrao),
            key=f"{prefixo}_periodo"
        )

    if opcao == "Personalizado":
        chave_de = f"{prefixo}_de"
        chave_ate = f"{prefixo}_ate"

        if chave_de not in st.session_state:
            st.session_state[chave_de] = hoje.replace(day=1)

        if chave_ate not in st.session_state:
            st.session_state[chave_ate] = hoje

        col_de, col_ate = st.columns(2)

        with col_de:
            inicio = st.date_input(
                "Data inicial",
                format="DD/MM/YYYY",
                key=chave_de
            )

        with col_ate:
            fim = st.date_input(
                "Data final",
                format="DD/MM/YYYY",
                key=chave_ate
            )

        if inicio > fim:
            st.warning("A data inicial não pode ser posterior à data final.")
            return None

    else:
        inicio, fim = calcular_intervalo_periodo(opcao, hoje)

    if inicio is None:
        st.caption("Período: todo o histórico disponível")
    else:
        st.caption(
            f"Período: {inicio.strftime('%d/%m/%Y')} "
            f"a {fim.strftime('%d/%m/%Y')}"
        )

    return inicio, fim


def carregar_dados_financeiros():
    clientes = buscar_clientes()
    vendas = buscar_vendas()
    itens = buscar_itens_venda()
    acertos = buscar_acertos_md()
    alocacoes = buscar_alocacoes_md()
    despesas = buscar_despesas()

    itens_por_venda = {}

    for item in itens:
        itens_por_venda.setdefault(item["venda_id"], []).append(item)

    return {
        "clientes": clientes,
        "clientes_por_id": {f["id"]: f for f in clientes},
        "vendas": vendas,
        "itens_por_venda": itens_por_venda,
        "acertos": acertos,
        "acertos_por_id": {a["id"]: a for a in acertos},
        "alocacoes": alocacoes,
        "despesas": despesas
    }


def diferencas_depositos(acertos, alocacoes):
    """
    Compara cada depósito com a soma dos valores dos clientes. Retorna, em
    centavos, (depositado a mais, não pago).
    """
    por_acerto = {}

    for alocacao in alocacoes:
        por_acerto[alocacao["acerto_id"]] = (
            por_acerto.get(alocacao["acerto_id"], 0)
            + centavos(alocacao["valor_alocado"])
        )

    a_mais_c = 0
    nao_pago_c = 0

    for acerto in acertos:
        sobra_c = (
            centavos(acerto.get("valor_total_recebido"))
            - por_acerto.get(acerto["id"], 0)
        )
        a_mais_c += max(sobra_c, 0)
        nao_pago_c += max(-sobra_c, 0)

    return a_mais_c, nao_pago_c


def calcular_contas_receber(dados):
    """
    Valores devidos pelo Mano Down por cliente (acumulado, sem filtro de
    período). Considera apenas vendas ativas do canal Mano Down e os
    valores alocados nos acertos.
    """
    contas = {}

    def conta(cliente_id):
        return contas.setdefault(cliente_id, {
            "cliente_id": cliente_id,
            "devido_c": 0,
            "praticado_c": 0,
            "recebido_c": 0,
            "vendas": [],
            "acertos": []
        })

    for venda in dados["vendas"]:
        if venda.get("status") != "ATIVA":
            continue

        if venda.get("canal") != "MANO_DOWN":
            continue

        itens = dados["itens_por_venda"].get(venda["id"], [])
        praticado, a_receber = calcular_totais_venda(itens, "MANO_DOWN")

        item_conta = conta(venda["cliente_id"])
        item_conta["devido_c"] += centavos(a_receber)
        item_conta["praticado_c"] += centavos(praticado)
        item_conta["vendas"].append({
            "data": venda.get("data_venda"),
            "tipo_registro": venda.get("tipo_registro"),
            "itens": len(itens),
            "a_receber": centavos(a_receber) / 100,
            "praticado": centavos(praticado) / 100
        })

    for alocacao in dados["alocacoes"]:
        acerto = dados["acertos_por_id"].get(alocacao["acerto_id"], {})

        item_conta = conta(alocacao["cliente_id"])
        item_conta["recebido_c"] += centavos(alocacao["valor_alocado"])
        sobra_c = 0

        if acerto:
            a_mais_c, nao_pago_c = diferencas_depositos(
                [acerto], dados["alocacoes"]
            )
            sobra_c = a_mais_c - nao_pago_c

        item_conta["acertos"].append({
            "diferenca": sobra_c / 100,
            "data": acerto.get("data_recebimento"),
            "valor": centavos(alocacao["valor_alocado"]) / 100,
            "referencia": acerto.get("referencia")
        })

    for item_conta in contas.values():
        pendente_c = item_conta["devido_c"] - item_conta["recebido_c"]

        item_conta["devido"] = item_conta["devido_c"] / 100
        item_conta["praticado"] = item_conta["praticado_c"] / 100
        item_conta["recebido"] = item_conta["recebido_c"] / 100
        item_conta["pendente"] = pendente_c / 100

        if pendente_c > 0:
            item_conta["situacao"] = "PENDENTE"
        elif pendente_c == 0:
            item_conta["situacao"] = "QUITADO"
        else:
            item_conta["situacao"] = "A_MAIOR"

        item_conta["vendas"].sort(
            key=lambda v: str(v["data"] or ""),
            reverse=True
        )
        item_conta["acertos"].sort(
            key=lambda a: str(a["data"] or ""),
            reverse=True
        )

    return contas


def calcular_visao_geral(dados, inicio, fim, cliente_ids):
    """
    Indicadores financeiros. Vendas respeitam o período pela data da venda,
    acertos pela data do recebimento e despesas pela data da despesa.
    O saldo a receber do Mano Down é sempre o saldo atual (acumulado).

    cliente_ids: lista de IDs de clientes; None ou lista vazia = todos.
    Com clientes selecionados, ficam de fora as despesas sem cliente e as
    diferenças de depósito.
    """
    selecionados = set(cliente_ids) if cliente_ids else None
    faturamento_c = 0
    diretas_c = 0
    md_praticado_c = 0

    for venda in dados["vendas"]:
        if venda.get("status") != "ATIVA":
            continue

        if selecionados and venda["cliente_id"] not in selecionados:
            continue

        if not dentro_do_periodo(venda_para_data(venda), inicio, fim):
            continue

        itens = dados["itens_por_venda"].get(venda["id"], [])
        praticado, _ = calcular_totais_venda(itens, venda.get("canal"))

        faturamento_c += centavos(praticado)

        if venda.get("canal") == "MANO_DOWN":
            md_praticado_c += centavos(praticado)
        else:
            diretas_c += centavos(praticado)

    recebido_md_c = 0
    alocado_por_acerto_c = {}

    for alocacao in dados["alocacoes"]:
        acerto = dados["acertos_por_id"].get(alocacao["acerto_id"])

        if not acerto:
            continue

        if selecionados and alocacao["cliente_id"] not in selecionados:
            continue

        dia = data_para_date(acerto.get("data_recebimento"))

        if not dentro_do_periodo(dia, inicio, fim):
            continue

        valor_c = centavos(alocacao["valor_alocado"])
        recebido_md_c += valor_c
        alocado_por_acerto_c[alocacao["acerto_id"]] = (
            alocado_por_acerto_c.get(alocacao["acerto_id"], 0) + valor_c
        )

    # Sem filtro de cliente, vale o dinheiro que realmente entrou: os valores
    # dos clientes, mais o depositado a mais, menos o que não foi pago.
    nao_alocado_c = 0
    nao_pago_c = 0

    if not selecionados:
        nao_alocado_c, nao_pago_c = diferencas_depositos(
            [
                acerto for acerto in dados["acertos"]
                if dentro_do_periodo(
                    data_para_date(acerto.get("data_recebimento")), inicio, fim
                )
            ],
            dados["alocacoes"]
        )
        recebido_md_c += nao_alocado_c - nao_pago_c

    despesas_c = 0

    for despesa in dados["despesas"]:
        if selecionados and despesa.get("cliente_id") not in selecionados:
            continue

        if not dentro_do_periodo(
            data_para_date(despesa.get("data_despesa")), inicio, fim
        ):
            continue

        despesas_c += centavos(despesa.get("valor"))

    contas = calcular_contas_receber(dados)

    if selecionados:
        contas_consideradas = [
            conta for cliente_id, conta in contas.items()
            if cliente_id in selecionados
        ]
    else:
        contas_consideradas = list(contas.values())

    devido_total_c = sum(c["devido_c"] for c in contas_consideradas)
    recebido_total_c = sum(c["recebido_c"] for c in contas_consideradas)

    recebido_c = diretas_c + recebido_md_c

    return {
        "faturamento": faturamento_c / 100,
        "recebido_diretas": diretas_c / 100,
        "recebido_md": recebido_md_c / 100,
        "recebido": recebido_c / 100,
        "md_praticado": md_praticado_c / 100,
        "devido_md": devido_total_c / 100,
        "recebido_md_total": recebido_total_c / 100,
        "pendente_md": (devido_total_c - recebido_total_c) / 100,
        "despesas": despesas_c / 100,
        "resultado": (recebido_c - despesas_c) / 100,
        "nao_alocado": nao_alocado_c / 100,
        "nao_pago": nao_pago_c / 100
    }


def assinatura_recente(
    chave_estado,
    assinatura,
    janela=JANELA_DUPLICIDADE_SEGUNDOS
):
    """Indica se um registro idêntico foi salvo há instantes (clique repetido)."""
    registro = st.session_state.get(chave_estado)

    if not registro:
        return False

    assinatura_salva, momento = registro

    if assinatura_salva != assinatura:
        return False

    return (agora_brasil() - momento).total_seconds() <= janela


def guardar_assinatura(chave_estado, assinatura):
    st.session_state[chave_estado] = (assinatura, agora_brasil())


def solicitar_registro_acerto():
    if acionar_trava("trava_salvar_acerto"):
        st.session_state["salvar_acerto_solicitado"] = True


def solicitar_registro_despesa():
    if acionar_trava("trava_salvar_despesa"):
        st.session_state["salvar_despesa_solicitada"] = True


def conferir_diferenca_deposito(total_c, soma_c, chave):
    """
    Mostra o depósito diferente da soma dos clientes e pede confirmação. Os
    valores dos clientes não mudam. Retorna True se confirmada.
    """
    a_mais = total_c > soma_c

    col_clientes, col_deposito, col_diferenca = st.columns(3)
    col_clientes.metric("Valor dos clientes", moeda(soma_c / 100))
    col_deposito.metric("Valor depositado", moeda(total_c / 100))
    col_diferenca.metric(
        "Depositado a mais" if a_mais else "Não pago",
        moeda(abs(total_c - soma_c) / 100)
    )

    if a_mais:
        texto = (
            "Confirmo que o depósito veio com valor a mais. A diferença fica "
            "registrada sem ser atribuída a nenhum cliente."
        )
    else:
        texto = (
            "Confirmo que o depósito veio com valor a menos e que a diferença "
            "não será paga depois. Os clientes ficam quitados pelos valores "
            "reais."
        )

    return st.checkbox(texto, key=f"{chave}_{'mais' if a_mais else 'menos'}")


def registrar_acerto(
    data_recebimento,
    valor_total,
    alocacoes,
    referencia,
    observacoes,
    tem_divergencia,
    confirmou_divergencia,
    confirmou_diferenca_deposito=False
):
    """
    Valida e grava um acerto do Mano Down e as alocações por cliente.
    Se as alocações falharem, remove o acerto recém-criado (rollback).

    Não usa comandos de tela, para não ser interrompida no meio da gravação.
    Retorna (nivel, texto, detalhe).
    """
    faltantes = []
    if valor_total is None or centavos(valor_total) <= 0:
        faltantes.append("valor total recebido maior que zero")
    if not alocacoes:
        faltantes.append("cliente")
    elif any(v is None or centavos(v) <= 0 for v in alocacoes.values()):
        faltantes.append("valor de cada cliente maior que zero")
    if faltantes:
        return "aviso", texto_campos_faltantes(faltantes), None

    total_c = centavos(valor_total)
    alocado_c = sum(centavos(v) for v in alocacoes.values())

    nao_pago_c = max(alocado_c - total_c, 0)

    if alocado_c != total_c and not confirmou_diferenca_deposito:
        return (
            "aviso",
            f"O depósito ({moeda(total_c / 100)}) é diferente da soma dos "
            f"clientes ({moeda(alocado_c / 100)}). Marque a confirmação da "
            "diferença para continuar.",
            None
        )

    if tem_divergencia and not confirmou_divergencia:
        return (
            "aviso",
            "O valor informado difere do saldo pendente. "
            "Marque a confirmação para registrar o acerto.",
            None
        )

    assinatura = (
        data_recebimento.isoformat(),
        total_c,
        tuple(sorted((str(f), centavos(v)) for f, v in alocacoes.items())),
        (referencia or "").strip()
    )

    if assinatura_recente("assinatura_acerto", assinatura):
        return (
            "aviso",
            "Este acerto acabou de ser registrado. "
            "Confira a lista antes de lançá-lo novamente.",
            None
        )

    campos = {
        "data_recebimento": data_recebimento.isoformat(),
        "valor_total_recebido": total_c / 100,
        "referencia": (referencia or "").strip() or None,
        "observacoes": (observacoes or "").strip() or None
    }

    if nao_pago_c:
        campos["diferenca_nao_paga"] = nao_pago_c / 100

    try:
        resposta = supabase.table("acertos_md").insert(campos).execute()

        acerto_id = resposta.data[0]["id"]

        try:
            (
                supabase.table("acertos_md_clientes")
                .insert([
                    {
                        "acerto_id": acerto_id,
                        "cliente_id": cliente_id,
                        "valor_alocado": centavos(valor) / 100
                    }
                    for cliente_id, valor in alocacoes.items()
                ])
                .execute()
            )

        except Exception:
            try:
                (
                    supabase.table("acertos_md")
                    .delete()
                    .eq("id", acerto_id)
                    .execute()
                )
            except Exception:
                return (
                    "erro",
                    "O acerto foi criado, mas houve uma falha ao associá-lo "
                    f"aos clientes. Identificador do acerto: {acerto_id}",
                    None
                )

            raise

    except Exception as erro:
        return (
            "erro",
            "Não foi possível registrar o acerto. "
            "Confira os valores e tente novamente.",
            str(erro)
        )

    guardar_assinatura("assinatura_acerto", assinatura)

    return "ok", "Acerto registrado com sucesso!", None


def registrar_despesa(
    cliente_id,
    descricao,
    categoria,
    valor,
    data_despesa,
    observacoes
):
    """Valida e grava uma despesa. Retorna (nivel, texto, detalhe)."""
    faltantes = []
    if not (descricao or "").strip():
        faltantes.append("descrição da despesa")
    if categoria not in CATEGORIAS_DESPESA:
        faltantes.append("categoria da despesa")
    if valor is None or centavos(valor) <= 0:
        faltantes.append("valor maior que zero")
    if faltantes:
        return "aviso", texto_campos_faltantes(faltantes), None

    assinatura = (
        str(cliente_id),
        descricao.strip(),
        categoria,
        centavos(valor),
        data_despesa.isoformat()
    )

    if assinatura_recente("assinatura_despesa", assinatura):
        return (
            "aviso",
            "Esta despesa acabou de ser registrada. "
            "Confira a lista antes de lançá-la novamente.",
            None
        )

    try:
        (
            supabase.table("despesas")
            .insert({
                "cliente_id": cliente_id,
                "descricao": descricao.strip(),
                "categoria": categoria,
                "valor": centavos(valor) / 100,
                "data_despesa": data_despesa.isoformat(),
                "observacoes": (observacoes or "").strip() or None
            })
            .execute()
        )

    except Exception as erro:
        return (
            "erro",
            "Não foi possível registrar a despesa. "
            "Confira os dados e tente novamente.",
            str(erro)
        )

    guardar_assinatura("assinatura_despesa", assinatura)

    return "ok", "Despesa registrada com sucesso!", None


def limpar_chaves_estado(prefixo):
    for chave in list(st.session_state.keys()):
        if chave.startswith(prefixo):
            st.session_state.pop(chave, None)


def valores_iguais(a, b):
    if a is None or b is None:
        return a is None and b is None

    if isinstance(a, (int, float)) or isinstance(b, (int, float)):
        return centavos(a) == centavos(b)

    return str(a)[:len(str(b))] == str(b)


def atualizar_registro(tabela, registro_id, campos):
    """Atualiza um registro e confirma que a alteração foi realmente aplicada."""
    resposta = (
        supabase.table(tabela)
        .update(campos)
        .eq("id", registro_id)
        .execute()
    )

    if resposta.data:
        return

    atual = (
        supabase.table(tabela)
        .select("*")
        .eq("id", registro_id)
        .execute()
        .data
    )

    if not atual:
        raise Exception("Registro não encontrado.")

    if all(valores_iguais(atual[0].get(c), v) for c, v in campos.items()):
        return

    raise Exception(
        "A alteração não foi aplicada. Verifique as permissões (RLS) "
        "da tabela no Supabase."
    )


def excluir_registro(tabela, coluna, valor):
    """Exclui registros e confirma que eles realmente deixaram de existir."""
    supabase.table(tabela).delete().eq(coluna, valor).execute()

    restantes = (
        supabase.table(tabela).select("id").eq(coluna, valor).limit(1).execute().data
    )

    if restantes:
        raise Exception(
            "A exclusão não foi aplicada. Verifique as permissões (RLS) "
            "da tabela no Supabase."
        )


def solicitar_acao_financeira(chave_trava, chave_pedido, pedido=True):
    # Executado antes do reprocessamento da página: o botão já será
    # exibido desabilitado e um segundo clique é ignorado.
    if acionar_trava(chave_trava):
        st.session_state[chave_pedido] = pedido


def solicitar_exclusao_acerto(acerto_id):
    solicitar_acao_financeira(
        "trava_excluir_acerto",
        "exclusao_acerto_solicitada",
        {
            "id": acerto_id,
            "confirmado": bool(
                st.session_state.get(
                    f"confirmar_exclusao_acerto_{acerto_id}", False
                )
            )
        }
    )


def solicitar_exclusao_despesa(despesa_id):
    solicitar_acao_financeira(
        "trava_excluir_despesa",
        "exclusao_despesa_solicitada",
        {
            "id": despesa_id,
            "confirmado": bool(
                st.session_state.get(
                    f"confirmar_exclusao_despesa_{despesa_id}", False
                )
            )
        }
    )


def aplicar_estado_acerto(acerto_id, campos_acerto, alocacoes_novas):
    """
    Leva um acerto e as suas alocações ao estado desejado, na ordem que
    respeita os gatilhos do banco (a soma das alocações nunca ultrapassa o
    valor total do acerto):
    1) remove clientes, 2) reduz valores, 3) atualiza o acerto,
    4) aumenta valores, 5) inclui novos clientes.
    """
    atuais = buscar_todos_paginado(lambda: (
        supabase.table("acertos_md_clientes").select("*").eq("acerto_id", acerto_id)
    ))
    atuais_por_cliente = {a["cliente_id"]: a for a in atuais}

    remover = [
        a for cliente_id, a in atuais_por_cliente.items()
        if cliente_id not in alocacoes_novas
    ]
    reduzir = []
    aumentar = []
    inserir = []

    for cliente_id, valor in alocacoes_novas.items():
        if cliente_id not in atuais_por_cliente:
            inserir.append((cliente_id, valor))
            continue

        atual = atuais_por_cliente[cliente_id]

        if centavos(valor) < centavos(atual["valor_alocado"]):
            reduzir.append((atual, valor))
        elif centavos(valor) > centavos(atual["valor_alocado"]):
            aumentar.append((atual, valor))

    for atual in remover:
        excluir_registro("acertos_md_clientes", "id", atual["id"])

    for atual, valor in reduzir:
        atualizar_registro(
            "acertos_md_clientes",
            atual["id"],
            {"valor_alocado": centavos(valor) / 100}
        )

    atualizar_registro("acertos_md", acerto_id, campos_acerto)

    for atual, valor in aumentar:
        atualizar_registro(
            "acertos_md_clientes",
            atual["id"],
            {"valor_alocado": centavos(valor) / 100}
        )

    for cliente_id, valor in inserir:
        (
            supabase.table("acertos_md_clientes")
            .insert({
                "acerto_id": acerto_id,
                "cliente_id": cliente_id,
                "valor_alocado": centavos(valor) / 100
            })
            .execute()
        )


def editar_acerto(
    acerto_id,
    data_recebimento,
    valor_total,
    alocacoes,
    referencia,
    observacoes,
    confirmou_diferenca_deposito=False
):
    """
    Edita um acerto e suas alocações. Se algo falhar no meio do caminho,
    tenta devolver o acerto ao estado original.
    Retorna (nivel, texto, detalhe).
    """
    faltantes = []
    if valor_total is None or centavos(valor_total) <= 0:
        faltantes.append("valor total recebido maior que zero")
    if not alocacoes:
        faltantes.append("cliente")
    elif any(v is None or centavos(v) <= 0 for v in alocacoes.values()):
        faltantes.append("valor de cada cliente maior que zero")
    if faltantes:
        return "aviso", texto_campos_faltantes(faltantes), None

    total_c = centavos(valor_total)
    alocado_c = sum(centavos(v) for v in alocacoes.values())

    nao_pago_c = max(alocado_c - total_c, 0)

    if alocado_c != total_c and not confirmou_diferenca_deposito:
        return (
            "aviso",
            f"O depósito ({moeda(total_c / 100)}) é diferente da soma dos "
            f"clientes ({moeda(alocado_c / 100)}). Marque a confirmação da "
            "diferença para continuar.",
            None
        )

    try:
        originais = (
            supabase.table("acertos_md")
            .select("*")
            .eq("id", acerto_id)
            .execute()
            .data
        )

        if not originais:
            return (
                "erro",
                "Acerto não encontrado. Atualize a página e tente novamente.",
                None
            )

        original = originais[0]

        alocacoes_originais = buscar_todos_paginado(lambda: (
            supabase.table("acertos_md_clientes")
            .select("*")
            .eq("acerto_id", acerto_id)
        ))

    except Exception as erro:
        return (
            "erro",
            "Não foi possível carregar o acerto para edição.",
            str(erro)
        )

    campos_novos = {
        "data_recebimento": data_recebimento.isoformat(),
        "valor_total_recebido": total_c / 100,
        "referencia": (referencia or "").strip() or None,
        "observacoes": (observacoes or "").strip() or None
    }

    campos_originais = {
        campo: original.get(campo)
        for campo in (
            "data_recebimento",
            "valor_total_recebido",
            "referencia",
            "observacoes"
        )
    }

    if nao_pago_c or "diferenca_nao_paga" in original:
        campos_novos["diferenca_nao_paga"] = nao_pago_c / 100

    if "diferenca_nao_paga" in original:
        campos_originais["diferenca_nao_paga"] = original["diferenca_nao_paga"]

    try:
        aplicar_estado_acerto(acerto_id, campos_novos, alocacoes)

    except Exception as erro:
        try:
            aplicar_estado_acerto(
                acerto_id,
                campos_originais,
                {
                    a["cliente_id"]: a["valor_alocado"]
                    for a in alocacoes_originais
                }
            )
        except Exception:
            return (
                "erro",
                "A edição falhou e não foi possível restaurar o acerto "
                "automaticamente. Confira este acerto na lista antes de "
                "continuar.",
                str(erro)
            )

        return (
            "erro",
            "Não foi possível salvar as alterações do acerto. "
            "Ele foi mantido como estava.",
            str(erro)
        )

    return "ok", "Alterações do acerto salvas com sucesso!", None


def excluir_acerto(acerto_id, confirmado):
    """Exclui um acerto e suas alocações. Retorna (nivel, texto, detalhe)."""
    if not confirmado:
        return (
            "aviso",
            "Marque a confirmação para excluir o acerto.",
            None
        )

    try:
        existentes = (
            supabase.table("acertos_md")
            .select("id")
            .eq("id", acerto_id)
            .execute()
            .data
        )

        if not existentes:
            return (
                "aviso",
                "Este acerto já não existe. Nenhuma alteração foi feita.",
                None
            )

        alocacoes_originais = buscar_todos_paginado(lambda: (
            supabase.table("acertos_md_clientes")
            .select("*")
            .eq("acerto_id", acerto_id)
        ))

    except Exception as erro:
        return (
            "erro",
            "Não foi possível carregar o acerto.",
            str(erro)
        )

    try:
        excluir_registro("acertos_md_clientes", "acerto_id", acerto_id)
        excluir_registro("acertos_md", "id", acerto_id)

    except Exception as erro:
        try:
            ainda_existe = (
                supabase.table("acertos_md")
                .select("id")
                .eq("id", acerto_id)
                .execute()
                .data
            )

            if ainda_existe:
                atuais = {
                    a["cliente_id"]
                    for a in buscar_todos_paginado(lambda: (
                        supabase.table("acertos_md_clientes")
                        .select("*")
                        .eq("acerto_id", acerto_id)
                    ))
                }

                for alocacao in alocacoes_originais:
                    if alocacao["cliente_id"] not in atuais:
                        (
                            supabase.table("acertos_md_clientes")
                            .insert({
                                "acerto_id": acerto_id,
                                "cliente_id": alocacao["cliente_id"],
                                "valor_alocado": alocacao["valor_alocado"],
                                "observacoes": alocacao.get("observacoes")
                            })
                            .execute()
                        )
        except Exception:
            return (
                "erro",
                "A exclusão falhou e as associações do acerto podem não ter "
                "sido restauradas. Confira este acerto na lista.",
                str(erro)
            )

        return (
            "erro",
            "Não foi possível excluir o acerto. Ele foi mantido como estava.",
            str(erro)
        )

    return "ok", "Acerto excluído com sucesso.", None


def editar_despesa(
    despesa_id,
    cliente_id,
    descricao,
    categoria,
    valor,
    data_despesa,
    observacoes
):
    """Valida e salva as alterações de uma despesa."""
    faltantes = []
    if not (descricao or "").strip():
        faltantes.append("descrição da despesa")
    if categoria not in CATEGORIAS_DESPESA:
        faltantes.append("categoria da despesa")
    if valor is None or centavos(valor) <= 0:
        faltantes.append("valor maior que zero")
    if faltantes:
        return "aviso", texto_campos_faltantes(faltantes), None

    try:
        existentes = (
            supabase.table("despesas")
            .select("id")
            .eq("id", despesa_id)
            .execute()
            .data
        )

        if not existentes:
            return (
                "erro",
                "Despesa não encontrada. Atualize a página e tente novamente.",
                None
            )

        atualizar_registro(
            "despesas",
            despesa_id,
            {
                "cliente_id": cliente_id,
                "descricao": descricao.strip(),
                "categoria": categoria,
                "valor": centavos(valor) / 100,
                "data_despesa": data_despesa.isoformat(),
                "observacoes": (observacoes or "").strip() or None
            }
        )

    except Exception as erro:
        return (
            "erro",
            "Não foi possível salvar as alterações da despesa.",
            str(erro)
        )

    return "ok", "Alterações da despesa salvas com sucesso!", None


def excluir_despesa(despesa_id, confirmado):
    """Exclui uma despesa. Retorna (nivel, texto, detalhe)."""
    if not confirmado:
        return (
            "aviso",
            "Marque a confirmação para excluir a despesa.",
            None
        )

    try:
        existentes = (
            supabase.table("despesas")
            .select("id")
            .eq("id", despesa_id)
            .execute()
            .data
        )

        if not existentes:
            return (
                "aviso",
                "Esta despesa já não existe. Nenhuma alteração foi feita.",
                None
            )

        excluir_registro("despesas", "id", despesa_id)

    except Exception as erro:
        return (
            "erro",
            "Não foi possível excluir a despesa.",
            str(erro)
        )

    return "ok", "Despesa excluída com sucesso.", None


def exibir_aviso_financeiro(chave):
    """Mostra (e consome) um aviso guardado no estado da sessão."""
    aviso = st.session_state.pop(chave, None)

    if not aviso:
        return

    nivel_aviso, texto_aviso, detalhe_aviso = aviso
    exibir = st.warning if nivel_aviso == "aviso" else st.error
    exibir(texto_aviso)

    if detalhe_aviso:
        st.caption(detalhe_aviso)


# A partir desta quantidade de clientes, a lista ganha busca e rolagem.
LIMITE_LISTA_SIMPLES = 8


def escapar_markdown(texto):
    """Mostra o nome exatamente como foi cadastrado nos rótulos."""
    return re.sub(r"([\\`*_\[\]<>~$:])", r"\\\1", texto or "")


def alternar_cliente(chave_selecao, item_id, chave_caixa):
    """Inclui ou retira da seleção o cliente marcado ou desmarcado."""
    selecionados = [
        i for i in st.session_state.get(chave_selecao, []) if i != item_id
    ]

    if st.session_state[chave_caixa]:
        selecionados.append(item_id)

    st.session_state[chave_selecao] = selecionados


def limpar_selecao_clientes(chave_selecao, chave_busca):
    st.session_state[chave_selecao] = []
    st.session_state[chave_busca] = ""


def seletor_clientes(
    prefixo, nomes, rotulo, instrucao, resumo_vazio, texto_vazio
):
    """
    Seletor compacto de vários clientes: um botão que abre a lista com
    caixas de seleção. `nomes` é um dicionário {id: nome}, já na ordem de
    exibição. A seleção (lista de IDs) fica em "{prefixo}_clientes".
    """
    chave_selecao = f"{prefixo}_clientes"
    chave_busca = f"{prefixo}_busca"

    # Ordem alfabética ignorando acentos, mesmo se quem chamou montou
    # o dicionário em outra ordem. O valor pendente, quando aparece no
    # rótulo do acerto, é só informação e não entra na ordenação.
    nomes = dict(sorted(
        nomes.items(),
        key=lambda item: (
            chave_ordenacao_cliente(str(item[1]).split(" — pendente ")[0]),
            str(item[1]).casefold(),
            str(item[0]),
        ),
    ))

    # Descarta da seleção clientes que deixaram de existir.
    selecionados = [
        i for i in st.session_state.get(chave_selecao, []) if i in nomes
    ]
    st.session_state[chave_selecao] = selecionados

    total = len(selecionados)

    if total == 0:
        resumo = resumo_vazio
    elif total == 1:
        nome_resumo = str(nomes[selecionados[0]]).split(" — pendente ")[0]
        resumo = (
            nome_resumo
            if len(nome_resumo) <= 42
            else nome_resumo[:41].rstrip() + "…"
        )
    else:
        resumo = f"{total} selecionados"

    with st.container(gap="xxsmall"):
        st.markdown(f":small[{rotulo}]")

        with st.popover(
            f"Selecionar clientes · {resumo}",
            icon=":material/checklist:",
            width="stretch",
            key=f"{prefixo}_popover"
        ):
            st.markdown(f"**{instrucao}**")

            if total == 0:
                st.caption(texto_vazio)
            else:
                st.caption(
                    f"{total} de {len(nomes)} "
                    f"{'cliente selecionado' if total == 1 else 'clientes selecionados'}."
                )

            st.button(
                "Limpar seleção",
                icon=":material/filter_alt_off:",
                key=f"{prefixo}_limpar",
                on_click=limpar_selecao_clientes,
                args=(chave_selecao, chave_busca),
                disabled=total == 0
            )

            lista_longa = len(nomes) > LIMITE_LISTA_SIMPLES
            busca = ""

            if lista_longa:
                busca = st.text_input(
                    "Pesquisar cliente",
                    placeholder="Digite parte do nome e pressione Enter",
                    key=chave_busca
                )

            termo = normalizar_busca(busca.strip())
            visiveis = [i for i in nomes if termo in normalizar_busca(nomes[i])]

            with st.container(height=260 if lista_longa else "content"):
                if not visiveis:
                    st.caption("Nenhum cliente encontrado.")

                for item_id in visiveis:
                    chave_caixa = f"{prefixo}_cli_{item_id}"
                    st.session_state[chave_caixa] = item_id in selecionados
                    st.checkbox(
                        escapar_markdown(nomes[item_id]),
                        key=chave_caixa,
                        on_change=alternar_cliente,
                        args=(chave_selecao, item_id, chave_caixa)
                    )


    return list(selecionados)


def filtros_financeiros(prefixo, clientes, com_categoria=False):
    """
    Exibe os filtros de período, cliente e (opcionalmente) categoria.
    Retorna um dicionário ou None se o período personalizado for inválido.
    """
    with barra_filtros():
        colunas = st.columns(3 if com_categoria else 2)

        with colunas[1]:
            cliente_id = seletor_cliente(
                clientes,
                rotulo="Cliente",
                chave=f"{prefixo}_cliente",
                modo="filtro",
            )

        categoria = None

        if com_categoria:
            with colunas[2]:
                categoria = st.selectbox(
                    "Categoria",
                    options=[None] + CATEGORIAS_DESPESA,
                    format_func=lambda item: (
                        "Todas as categorias"
                        if item is None
                        else nome_categoria_despesa(item)
                    ),
                    key=f"{prefixo}_categoria"
                )

        periodo = filtro_periodo(
            prefixo, colunas[0], padrao="Todo o período"
        )

        valores_limpar = {
            f"{prefixo}_periodo": "Todo o período",
            f"{prefixo}_cliente": None,
        }
        if com_categoria:
            valores_limpar[f"{prefixo}_categoria"] = None
        botao_limpar_filtros(f"{prefixo}_limpar_filtros", valores_limpar)

    if periodo is None:
        return None

    inicio, fim = periodo

    return {
        "inicio": inicio,
        "fim": fim,
        "cliente_id": cliente_id,
        "categoria": categoria
    }


# =====================================================
# MÓDULO FINANCEIRO
# =====================================================

def filtros_visao_geral(clientes):
    """
    Filtros de período e de clientes (seleção múltipla) da Visão geral.
    Retorna (inicio, fim, cliente_ids), com cliente_ids = None para todos os
    clientes, ou None se o período personalizado for inválido.
    """
    clientes_ordenadas = ordenar_clientes(clientes)

    with barra_filtros():
        colunas = st.columns(2)

        with colunas[1]:
            selecionados = seletor_clientes(
                "fin_vg",
                nomes_clientes(clientes_ordenadas),
                rotulo="Clientes",
                instrucao=(
                    "Marque ou desmarque os clientes que deseja incluir "
                    "na visão financeira."
                ),
                resumo_vazio="todos incluídos",
                texto_vazio=(
                    "Todos os clientes estão incluídos. Marque apenas "
                    "se quiser filtrar."
                )
            )

        periodo = filtro_periodo(
            "fin_vg", colunas[0], padrao="Todo o período"
        )
        botao_limpar_filtros(
            "fin_vg_limpar_filtros",
            {
                "fin_vg_periodo": "Todo o período",
                "fin_vg_clientes": [],
                "fin_vg_busca": "",
            },
        )

    if periodo is None:
        return None

    inicio, fim = periodo

    # Marcar todos equivale a "Todos os clientes" (inclui despesas gerais).
    if not selecionados or len(selecionados) == len(clientes_ordenadas):
        selecionados = None

    return inicio, fim, selecionados


def area_visao_geral(dados):
    filtros = filtros_visao_geral(dados["clientes"])

    if filtros is None:
        return

    inicio, fim, cliente_ids = filtros

    resumo = calcular_visao_geral(dados, inicio, fim, cliente_ids)

    st.divider()
    st.caption(
        "Faturamento é o total vendido. Valores recebidos é o dinheiro "
        "que já entrou."
    )

    col1, col2, col3 = st.columns(3)

    col1.metric("Faturamento bruto", moeda(resumo["faturamento"]))
    col1.caption(
        "Vendas válidas pelos preços praticados "
        "(inclui o acréscimo do Mano Down)."
    )

    col2.metric("Faturamento Mano Down", moeda(resumo["md_praticado"]))
    col2.caption(
        "Total das vendas pelo Mano Down, pelo preço praticado "
        "(não é o valor a receber)."
    )

    col3.metric("Faturamento direto", moeda(resumo["recebido_diretas"]))
    col3.caption("Total das vendas diretas.")

    col1, col2, col3 = st.columns(3)

    col1.metric("Valores recebidos", moeda(resumo["recebido"]))
    col1.caption(
        f"Vendas diretas {moeda(resumo['recebido_diretas'])} + "
        f"Mano Down {moeda(resumo['recebido_md'])}."
    )

    col2.metric(
        "A receber do Mano Down",
        moeda(resumo["pendente_md"])
    )
    col2.caption(
        "Saldo atual, sem filtro de período: "
        f"devido {moeda(resumo['devido_md'])} − "
        f"acertado {moeda(resumo['recebido_md_total'])}."
    )

    col3.metric("Total de despesas", moeda(resumo["despesas"]))

    if cliente_ids:
        col3.caption(
            "Somente dos clientes selecionados; despesas sem cliente "
            "vinculado ficam de fora."
        )

    col1, _, _ = st.columns(3)

    col1.metric(
        "Resultado financeiro",
        moeda(resumo["resultado"])
    )
    col1.caption("Valores recebidos menos despesas.")

    if resumo["nao_alocado"] > 0:
        st.info(
            f"{moeda(resumo['nao_alocado'])} depositados a mais pelo Mano "
            "Down. Entram em Valores recebidos, sem ser atribuídos a nenhum "
            "cliente."
        )

    if resumo["nao_pago"] > 0:
        st.info(
            f"{moeda(resumo['nao_pago'])} não foram pagos pelo Mano Down e "
            "estão registrados nos acertos. Não contam em Valores recebidos."
        )

    with st.expander("Como os valores são calculados"):
        st.markdown(
            "- **Faturamento bruto:** vendas ativas, pelos preços praticados "
            "nos itens. Vendas canceladas ficam de fora.\n"
            "- **Faturamento Mano Down e direto:** o faturamento bruto "
            "separado por canal de venda; os dois somados dão o bruto.\n"
            "- **Valores recebidos:** vendas diretas (recebidas na hora) mais "
            "os depósitos do Mano Down. O acerto não é uma nova venda e não "
            "aumenta o faturamento.\n"
            "- **Diferenças de depósito:** valores a mais ou não pagos não "
            "alteram os clientes. Com clientes selecionados, os recebimentos "
            "consideram os valores de cada cliente.\n"
            "- **A receber do Mano Down:** soma dos valores-base das vendas "
            "pelo Mano Down, menos o que já foi acertado.\n"
            "- **Resultado financeiro:** valores recebidos menos despesas."
        )


def area_contas_receber(dados):
    contas = calcular_contas_receber(dados)

    if not contas:
        estado_vazio(
            "Ainda não existem vendas pelo Mano Down.",
            "Nova venda",
            "contas_receber_vazio_nova_venda",
            navegar_estado,
            ({
                "nav_grupo": "Vendas e estoque",
                "nav_modulo_Vendas e estoque": "Vendas",
                "destino_atalho": {"secao_vendas": "Nova venda"},
            },),
            icone=":material/add_shopping_cart:",
        )
        return

    def nome_cliente(cliente_id):
        cliente = dados["clientes_por_id"].get(cliente_id, {})
        return cliente.get("nome") or "Cliente não encontrado"

    with barra_filtros():
        col_clientes, col_situacao = st.columns(2)

        with col_clientes:
            selecionados = seletor_clientes(
                "fin_cr",
                {
                    i: rotulo_cliente_unico(
                        dados["clientes_por_id"].get(
                            i, {"id": i, "nome": nome_cliente(i)}
                        ),
                        dados["clientes"],
                    )
                    for i in sorted(
                        contas,
                        key=lambda i: chave_ordenacao_cliente(
                            nome_cliente(i)
                        ),
                    )
                },
                rotulo="Clientes",
                instrucao=(
                    "Marque ou desmarque os clientes que deseja ver "
                    "em contas a receber."
                ),
                resumo_vazio="todos incluídos",
                texto_vazio=(
                    "Todos os clientes estão incluídos. Marque apenas "
                    "se quiser filtrar."
                )
            )

        with col_situacao:
            filtro_situacao = st.selectbox(
                "Situação",
                ["TODOS", "PENDENTE", "QUITADO"],
                format_func=lambda valor: {
                    "TODOS": "Todos os clientes",
                    "PENDENTE": "Com saldo pendente",
                    "QUITADO": "Quitados"
                }[valor],
                key="fin_cr_situacao"
            )

        botao_limpar_filtros(
            "fin_cr_limpar_filtros",
            {
                "fin_cr_clientes": [],
                "fin_cr_busca": "",
                "fin_cr_situacao": "TODOS",
            },
        )

    # Os totais e a lista consideram somente os clientes marcados.
    if selecionados:
        contas = {i: contas[i] for i in selecionados}

    total_devido = sum(c["devido_c"] for c in contas.values()) / 100
    total_recebido = sum(c["recebido_c"] for c in contas.values()) / 100

    col1, col2, col3 = st.columns(3)
    col1.metric("Total devido", moeda(total_devido))
    col2.metric("Já recebido", moeda(total_recebido))
    col3.metric("Saldo pendente", moeda(total_devido - total_recebido))

    a_mais_c, nao_pago_c = diferencas_depositos(
        dados["acertos"], dados["alocacoes"]
    )

    if a_mais_c or nao_pago_c:
        st.caption(
            "Diferenças registradas em todos os depósitos (não alteram os "
            f"clientes): a mais {moeda(a_mais_c / 100)} · não pago "
            f"{moeda(nao_pago_c / 100)}."
        )

    st.divider()

    ordem = {"PENDENTE": 0, "A_MAIOR": 1, "QUITADO": 2}

    lista = sorted(
        contas.values(),
        key=lambda c: (
            ordem[c["situacao"]],
            chave_ordenacao_cliente(
                dados["clientes_por_id"].get(c["cliente_id"], {}).get("nome")
            )
        )
    )

    if filtro_situacao == "PENDENTE":
        lista = [c for c in lista if c["situacao"] == "PENDENTE"]
    elif filtro_situacao == "QUITADO":
        lista = [c for c in lista if c["situacao"] == "QUITADO"]

    st.caption(contagem_resultados(len(lista), "cliente", "clientes"))

    if not lista:
        estado_vazio(
            "Nenhum resultado para os filtros selecionados.",
            "Limpar filtros",
            "contas_receber_vazio_limpar",
            limpar_valores_filtro,
            ({
                "fin_cr_clientes": [],
                "fin_cr_busca": "",
                "fin_cr_situacao": "TODOS",
            },),
            icone=":material/filter_alt_off:",
        )

    for conta in fichas_visiveis(
        lista,
        "contas_receber_lista",
        (
            tuple(selecionados or []),
            filtro_situacao,
            tuple(c["cliente_id"] for c in lista),
        ),
    ):
        cliente = dados["clientes_por_id"].get(conta["cliente_id"], {})

        with cartao():
            col_nome, col_status = st.columns([4, 1])

            with col_nome:
                st.markdown(
                    f"**{cliente.get('nome', 'Cliente não encontrado')}**"
                )

            with col_status:
                if conta["situacao"] == "PENDENTE":
                    selo("Pendente", "aviso")
                elif conta["situacao"] == "QUITADO":
                    selo("Quitado", "sucesso")
                else:
                    selo("Verificar", "erro")

            col_devido, col_recebido, col_pendente = st.columns(3)

            col_devido.caption("Total das vendas (valor-base)")
            col_devido.write(moeda(conta["devido"]))

            col_recebido.caption("Valor já recebido")
            col_recebido.write(moeda(conta["recebido"]))

            col_pendente.caption("Saldo pendente")
            col_pendente.write(moeda(conta["pendente"]))

            if conta["situacao"] == "A_MAIOR":
                st.caption(
                    "O valor recebido é maior que o devido. Confira se há "
                    "vendas canceladas ou acertos lançados em duplicidade."
                )

            with st.expander("Ver vendas e acertos"):
                st.markdown("**Vendas pelo Mano Down**")

                if conta["vendas"]:
                    for venda in conta["vendas"]:
                        st.write(
                            f"{formatar_data_hora_brasilia(venda['data'])} • "
                            f"{nome_tipo_registro(venda['tipo_registro'])} • "
                            f"{venda['itens']} item(ns) • "
                            f"a receber {moeda(venda['a_receber'])} "
                            f"(preço praticado {moeda(venda['praticado'])})"
                        )
                else:
                    st.caption("Nenhuma venda ativa pelo Mano Down.")

                st.markdown("**Acertos recebidos**")

                if conta["acertos"]:
                    for acerto in conta["acertos"]:
                        referencia = (
                            f" • {acerto['referencia']}"
                            if acerto["referencia"]
                            else ""
                        )
                        diferenca = (
                            " • depósito com diferença de "
                            f"{moeda(acerto['diferenca'])}"
                            if acerto["diferenca"]
                            else ""
                        )
                        st.write(
                            f"{formatar_data_curta(acerto['data'])} • "
                            f"{moeda(acerto['valor'])}{referencia}{diferenca}"
                        )
                else:
                    st.caption("Nenhum acerto registrado para este cliente.")

    botao_mostrar_mais(len(lista), "contas_receber_lista")


def area_acertos(dados):
    if st.session_state.pop("limpar_edicao_acerto", False):
        limpar_chaves_estado("editar_acerto_")
        limpar_chaves_estado("confirmar_exclusao_acerto_")

    pedido_exclusao = st.session_state.pop("exclusao_acerto_solicitada", None)

    if pedido_exclusao:
        try:
            with st.spinner("Excluindo o acerto... aguarde."):
                nivel, texto, detalhe = excluir_acerto(
                    pedido_exclusao["id"],
                    pedido_exclusao["confirmado"]
                )
        finally:
            st.session_state.pop("trava_excluir_acerto", None)

        if nivel == "ok":
            st.session_state.mensagem_financeiro = texto
            st.session_state.limpar_edicao_acerto = True
            st.session_state.ir_lista_acertos = True
        else:
            st.session_state.aviso_edicao_acerto = (nivel, texto, detalhe)

        st.rerun()

    if st.session_state.get("limpar_novo_acerto", False):
        for chave in list(st.session_state.keys()):
            if chave.startswith("acerto_aloc_"):
                st.session_state.pop(chave, None)

        for chave in [
            "acerto_data", "acerto_varios", "acerto_cliente",
            "acerto_clientes", "acerto_busca", "acerto_valor",
            "acerto_referencia",
            "acerto_observacoes", "acerto_confirma_diferenca",
            "acerto_confirma_deposito_mais", "acerto_confirma_deposito_menos"
        ]:
            st.session_state.pop(chave, None)

        st.session_state.limpar_novo_acerto = False

    if st.session_state.get("ir_lista_acertos", False):
        st.session_state["secao_acertos"] = "Lista de acertos"
        st.session_state.ir_lista_acertos = False

    secao = st.radio(
        "Acertos",
        ["Lista de acertos", "Novo acerto", "Editar acerto"],
        horizontal=True,
        key="secao_acertos",
        label_visibility="collapsed"
    )

    st.divider()

    clientes = dados["clientes"]
    clientes_por_id = dados["clientes_por_id"]

    if secao == "Lista de acertos":
        st.subheader("Acertos recebidos do Mano Down")

        filtros = filtros_financeiros("fin_ac", clientes)

        if filtros is None:
            return

        alocacoes_por_acerto = {}

        for alocacao in dados["alocacoes"]:
            alocacoes_por_acerto.setdefault(
                alocacao["acerto_id"], []
            ).append(alocacao)

        acertos_filtrados = []

        for acerto in dados["acertos"]:
            dia = data_para_date(acerto.get("data_recebimento"))

            if not dentro_do_periodo(dia, filtros["inicio"], filtros["fim"]):
                continue

            aloc_acerto = alocacoes_por_acerto.get(acerto["id"], [])

            if filtros["cliente_id"] and not any(
                a["cliente_id"] == filtros["cliente_id"] for a in aloc_acerto
            ):
                continue

            acertos_filtrados.append(acerto)

        acertos_filtrados.sort(
            key=lambda a: (
                str(a.get("data_recebimento") or ""),
                str(a.get("criado_em") or "")
            ),
            reverse=True
        )

        if filtros["cliente_id"]:
            total_listado_c = sum(
                centavos(a["valor_alocado"])
                for acerto in acertos_filtrados
                for a in alocacoes_por_acerto.get(acerto["id"], [])
                if a["cliente_id"] == filtros["cliente_id"]
            )
            rotulo_total = "Total recebido do cliente"
        else:
            total_listado_c = sum(
                centavos(a.get("valor_total_recebido"))
                for a in acertos_filtrados
            )
            rotulo_total = "Total recebido"

        col1, col2 = st.columns(2)
        col1.metric("Acertos no filtro", len(acertos_filtrados))
        col2.metric(rotulo_total, moeda(total_listado_c / 100))

        st.divider()

        if not acertos_filtrados:
            if not dados["acertos"]:
                estado_vazio(
                    "Nenhum acerto registrado até o momento.",
                    "Novo acerto",
                    "acertos_vazio_novo",
                    navegar_estado,
                    ({"secao_acertos": "Novo acerto"},),
                    icone=":material/handshake:",
                )
            else:
                estado_vazio(
                    "Nenhum resultado para os filtros selecionados.",
                    "Limpar filtros",
                    "acertos_vazio_limpar",
                    limpar_valores_filtro,
                    ({
                        "fin_ac_periodo": "Todo o período",
                        "fin_ac_cliente": None,
                    },),
                    icone=":material/filter_alt_off:",
                )
            return

        for acerto in fichas_visiveis(
            acertos_filtrados,
            "acertos_lista",
            (
                filtros["inicio"],
                filtros["fim"],
                filtros["cliente_id"],
                tuple(a["id"] for a in acertos_filtrados),
            ),
        ):
            aloc_acerto = alocacoes_por_acerto.get(acerto["id"], [])
            alocado_c = sum(centavos(a["valor_alocado"]) for a in aloc_acerto)
            total_c = centavos(acerto.get("valor_total_recebido"))

            with cartao():
                col_valor, col_data, col_ref, col_menu = st.columns([3, 3, 3, 1.6])

                with col_menu:
                    menu_acoes(f"acerto_{acerto['id']}", [
                        ("Editar", ":material/edit:", {
                            "secao_acertos": "Editar acerto",
                            "editar_acerto_id": acerto["id"]
                        })
                    ])

                col_valor.caption("Valor recebido")
                col_valor.write(f"**{moeda(total_c / 100)}**")

                col_data.caption("Data do recebimento")
                col_data.write(
                    formatar_data_curta(acerto.get("data_recebimento"))
                )

                col_ref.caption("Referência")
                col_ref.write(acerto.get("referencia") or "Não informada")

                for alocacao in aloc_acerto:
                    st.caption(
                        "Cliente: "
                        + clientes_por_id.get(
                            alocacao["cliente_id"], {}
                        ).get("nome", "Cliente não encontrado")
                        + " — "
                        + moeda(alocacao["valor_alocado"])
                    )

                if total_c != alocado_c:
                    tipo = (
                        "Depositado a mais" if total_c > alocado_c
                        else "Não pago"
                    )
                    st.caption(
                        f"**{tipo}: {moeda(abs(total_c - alocado_c) / 100)}** "
                        f"(valor dos clientes {moeda(alocado_c / 100)}, "
                        f"valor depositado {moeda(total_c / 100)})."
                    )

                if acerto.get("observacoes"):
                    st.write(acerto["observacoes"])

        botao_mostrar_mais(len(acertos_filtrados), "acertos_lista")

    elif secao == "Novo acerto":
        st.subheader("Novo acerto do Mano Down")

        if not clientes:
            st.info("Cadastre um cliente antes de registrar um acerto.")
            return

        contas = calcular_contas_receber(dados)

        def pendente_do_cliente(cliente_id):
            return contas[cliente_id]["pendente"] if cliente_id in contas else 0.0

        ids_ordenados = [f["id"] for f in ordenar_clientes(clientes)]

        def rotulo_cliente(item_id):
            nome = rotulo_cliente_unico(clientes_por_id[item_id], clientes)
            pendente = pendente_do_cliente(item_id)

            if pendente > 0:
                return f"{nome} — pendente {moeda(pendente)}"

            return nome

        if "acerto_data" not in st.session_state:
            st.session_state["acerto_data"] = agora_brasil().date()

        data_recebimento = st.date_input(
            "Data do recebimento *",
            format="DD/MM/YYYY",
            key="acerto_data"
        )

        varios = st.checkbox(
            "Este depósito cobre mais de um cliente ou veio com diferença",
            key="acerto_varios"
        )

        alocacoes = {}
        conferencia = []
        confirmou_diferenca_deposito = False

        if not varios:
            # A seleção múltipla só vale com a caixa marcada.
            st.session_state.pop("acerto_clientes", None)
            st.session_state.pop("acerto_busca", None)

            cliente_id = seletor_cliente(
                clientes,
                rotulo="Cliente *",
                chave="acerto_cliente",
                modo="obrigatorio",
                rotulo_opcao=rotulo_cliente,
            )

            if cliente_id is None:
                st.info(
                    "Selecione o cliente para ver os valores e "
                    "continuar o acerto."
                )
                valor_total = None
                alocacoes = {}
                conferencia = []
            else:
                conta = contas.get(cliente_id)

                col_devido, col_recebido, col_esperado = st.columns(3)
                col_devido.metric(
                    "Total devido",
                    moeda(conta["devido"] if conta else 0)
                )
                col_recebido.metric(
                    "Já recebido",
                    moeda(conta["recebido"] if conta else 0)
                )
                col_esperado.metric(
                    "Valor esperado",
                    moeda(pendente_do_cliente(cliente_id))
                )

                valor_total = st.number_input(
                    "Valor total recebido (R$) *",
                    min_value=0.0,
                    value=None,
                    placeholder="Ex.: 150,00",
                    step=0.50,
                    format="%.2f",
                    key="acerto_valor"
                )

                alocacoes = {cliente_id: valor_total}
                conferencia = [(cliente_id, valor_total)]

        else:
            clientes_selecionados = seletor_clientes(
                "acerto",
                {i: rotulo_cliente(i) for i in ids_ordenados},
                rotulo="Clientes relacionados ao depósito *",
                instrucao=(
                    "Marque ou desmarque os clientes incluídos neste "
                    "depósito."
                ),
                resumo_vazio="nenhum selecionado",
                texto_vazio="Nenhum cliente marcado ainda."
            )

            valor_total = st.number_input(
                "Valor total recebido (R$) *",
                min_value=0.0,
                value=None,
                placeholder="Ex.: 300,00",
                step=0.50,
                format="%.2f",
                key="acerto_valor"
            )

            for cliente_id in clientes_selecionados:
                valor_cliente = st.number_input(
                    f"Valor referente a {clientes_por_id[cliente_id]['nome']} "
                    "(R$) *",
                    min_value=0.0,
                    value=None,
                    placeholder=(
                        f"Esperado: {moeda(pendente_do_cliente(cliente_id))}"
                    ),
                    step=0.50,
                    format="%.2f",
                    key=f"acerto_aloc_{cliente_id}"
                )

                alocacoes[cliente_id] = valor_cliente
                conferencia.append((cliente_id, valor_cliente))

            if clientes_selecionados:
                soma_c = sum(
                    centavos(v) for v in alocacoes.values() if v is not None
                )
                total_c = centavos(valor_total) if valor_total else 0

                preenchidos = all(v for v in alocacoes.values())

                if preenchidos and total_c and total_c != soma_c:
                    confirmou_diferenca_deposito = conferir_diferenca_deposito(
                        total_c, soma_c, "acerto_confirma_deposito"
                    )
                else:
                    st.caption(
                        f"Soma dos clientes: {moeda(soma_c / 100)} | "
                        f"Diferença para o total recebido: "
                        f"{moeda((total_c - soma_c) / 100)}"
                    )

        divergencias = []

        for cliente_id, valor_informado in conferencia:
            if valor_informado is None:
                continue

            esperado = pendente_do_cliente(cliente_id)
            diferenca_c = centavos(valor_informado) - centavos(esperado)

            if diferenca_c != 0:
                divergencias.append(
                    f"{clientes_por_id[cliente_id]['nome']}: informado "
                    f"{moeda(valor_informado)}, esperado {moeda(esperado)} "
                    f"(diferença de {moeda(diferenca_c / 100)})"
                )

        confirmou_divergencia = False

        if divergencias:
            st.warning(
                "O valor informado não confere com o saldo pendente.  \n"
                + "  \n".join(divergencias)
            )

            confirmou_divergencia = st.checkbox(
                "Confirmo o registro mesmo com diferença em relação "
                "ao saldo pendente.",
                key="acerto_confirma_diferenca"
            )

        referencia = st.text_input(
            "Referência (opcional)",
            placeholder="Ex.: Pix de 01/12, comprovante nº...",
            key="acerto_referencia"
        )

        observacoes = st.text_area(
            "Observações (opcional)",
            placeholder="Informações complementares sobre este acerto...",
            key="acerto_observacoes"
        )

        legenda_campos_obrigatorios()
        st.caption(
            "O acerto representa a entrada do dinheiro e reduz o saldo a "
            "receber. Ele não é uma venda e não aumenta o faturamento."
        )

        aviso_acerto = st.session_state.pop("aviso_acerto", None)

        if aviso_acerto:
            nivel_aviso, texto_aviso, detalhe_aviso = aviso_acerto
            exibir_aviso = st.warning if nivel_aviso == "aviso" else st.error
            exibir_aviso(texto_aviso)

            if detalhe_aviso:
                st.caption(detalhe_aviso)

        salvando_acerto = trava_ativa("trava_salvar_acerto")

        botoes_formulario(
            "novo_acerto",
            "Salvar acerto",
            chave_salvar="botao_salvar_acerto",
            processando=salvando_acerto,
            rotulo_processando="Processando acerto...",
            on_click_salvar=solicitar_registro_acerto,
            on_click_cancelar=cancelar_formulario,
            args_cancelar=(
                "ir_lista_acertos",
                (),
                (),
                {"limpar_novo_acerto": True},
            ),
        )

        if st.session_state.pop("salvar_acerto_solicitado", False):
            try:
                with st.spinner(
                    "Registrando o acerto... aguarde, não clique novamente."
                ):
                    nivel, texto, detalhe = registrar_acerto(
                        data_recebimento=data_recebimento,
                        valor_total=valor_total,
                        alocacoes=alocacoes,
                        referencia=referencia,
                        observacoes=observacoes,
                        tem_divergencia=bool(divergencias),
                        confirmou_divergencia=confirmou_divergencia,
                        confirmou_diferenca_deposito=confirmou_diferenca_deposito
                    )
            finally:
                st.session_state.pop("trava_salvar_acerto", None)

            if nivel == "ok":
                st.session_state.mensagem_financeiro = texto
                st.session_state.limpar_novo_acerto = True
                st.session_state.ir_lista_acertos = True
            else:
                st.session_state.aviso_acerto = (nivel, texto, detalhe)

            st.rerun()

    else:
        st.subheader("Editar acerto")

        exibir_aviso_financeiro("aviso_edicao_acerto")

        if not dados["acertos"]:
            st.info("Não existem acertos para editar.")
            return

        acertos_por_id = dados["acertos_por_id"]
        alocacoes_por_acerto = {}

        for alocacao in dados["alocacoes"]:
            alocacoes_por_acerto.setdefault(
                alocacao["acerto_id"], []
            ).append(alocacao)

        acertos_ordenados = sorted(
            dados["acertos"],
            key=lambda a: (
                str(a.get("data_recebimento") or ""),
                str(a.get("criado_em") or "")
            ),
            reverse=True
        )

        def rotulo_acerto(item_id):
            acerto_item = acertos_por_id[item_id]
            nomes = ", ".join(
                clientes_por_id.get(a["cliente_id"], {}).get("nome", "?")
                for a in alocacoes_por_acerto.get(item_id, [])
            )
            partes = [
                formatar_data_curta(acerto_item.get("data_recebimento")),
                moeda(acerto_item.get("valor_total_recebido"))
            ]

            if acerto_item.get("referencia"):
                partes.append(acerto_item["referencia"])

            if nomes:
                partes.append(nomes)

            return " — ".join(partes)

        acerto_id = st.selectbox(
            "Selecione o acerto *",
            options=[a["id"] for a in acertos_ordenados],
            format_func=rotulo_acerto,
            key="editar_acerto_id"
        )

        acerto = acertos_por_id[acerto_id]
        alocacoes_atuais = alocacoes_por_acerto.get(acerto_id, [])
        chave = str(acerto_id)

        ids_ordenados = [f["id"] for f in ordenar_clientes(clientes)]

        data_editada = st.date_input(
            "Data do recebimento *",
            value=(
                data_para_date(acerto.get("data_recebimento"))
                or agora_brasil().date()
            ),
            format="DD/MM/YYYY",
            key=f"editar_acerto_data_{chave}"
        )

        valor_total_editado = st.number_input(
            "Valor total recebido (R$) *",
            min_value=0.0,
            value=float(acerto.get("valor_total_recebido") or 0),
            placeholder="Ex.: 150,00",
            step=0.50,
            format="%.2f",
            key=f"editar_acerto_valor_{chave}"
        )

        # Prefixo único por acerto: a seleção de um acerto não vaza
        # para outro. Na primeira abertura, carrega os clientes atuais.
        prefixo_edicao_acerto = f"editar_acerto_{chave}"
        chave_selecao_edicao = f"{prefixo_edicao_acerto}_clientes"

        if chave_selecao_edicao not in st.session_state:
            st.session_state[chave_selecao_edicao] = [
                a["cliente_id"] for a in alocacoes_atuais
                if a["cliente_id"] in clientes_por_id
            ]

        clientes_editados = seletor_clientes(
            prefixo_edicao_acerto,
            nomes_clientes(clientes),
            rotulo="Clientes relacionados ao depósito *",
            instrucao=(
                "Marque ou desmarque os clientes incluídos neste depósito."
            ),
            resumo_vazio="nenhum selecionado",
            texto_vazio="Nenhum cliente marcado ainda."
        )

        # Mostra os campos de valor na mesma ordem alfabética da lista.
        clientes_editados = [
            item_id for item_id in ids_ordenados
            if item_id in clientes_editados
        ]

        valores_atuais = {
            a["cliente_id"]: float(a["valor_alocado"])
            for a in alocacoes_atuais
        }

        alocacoes_editadas = {}
        confirmou_diferenca_deposito = False
        tem_diferenca = bool(alocacoes_atuais) and centavos(
            acerto.get("valor_total_recebido")
        ) != sum(centavos(a["valor_alocado"]) for a in alocacoes_atuais)

        if len(clientes_editados) == 1 and not tem_diferenca:
            alocacoes_editadas = {clientes_editados[0]: valor_total_editado}
            st.caption(
                "Com um único cliente, o valor dele é o próprio valor "
                "total recebido."
            )

        else:
            for cliente_id in clientes_editados:
                alocacoes_editadas[cliente_id] = st.number_input(
                    f"Valor referente a {clientes_por_id[cliente_id]['nome']} "
                    "(R$) *",
                    min_value=0.0,
                    value=valores_atuais.get(cliente_id),
                    placeholder="Ex.: 100,00",
                    step=0.50,
                    format="%.2f",
                    key=f"editar_acerto_aloc_{chave}_{cliente_id}"
                )

            if clientes_editados:
                soma_c = sum(
                    centavos(v)
                    for v in alocacoes_editadas.values()
                    if v is not None
                )
                total_c = centavos(valor_total_editado)
                preenchidos = all(v for v in alocacoes_editadas.values())

                if preenchidos and total_c and total_c != soma_c:
                    confirmou_diferenca_deposito = conferir_diferenca_deposito(
                        total_c, soma_c, f"editar_acerto_confirma_{chave}"
                    )
                else:
                    st.caption(
                        f"Soma dos clientes: {moeda(soma_c / 100)} | "
                        f"Diferença para o total recebido: "
                        f"{moeda((total_c - soma_c) / 100)}"
                    )

        referencia_editada = st.text_input(
            "Referência (opcional)",
            value=acerto.get("referencia") or "",
            placeholder="Ex.: Pix de 01/12, comprovante nº...",
            key=f"editar_acerto_referencia_{chave}"
        )

        observacoes_editadas = st.text_area(
            "Observações (opcional)",
            value=acerto.get("observacoes") or "",
            placeholder="Informações complementares sobre este acerto...",
            key=f"editar_acerto_observacoes_{chave}"
        )

        legenda_campos_obrigatorios()
        st.caption(
            "Ao salvar, o saldo a receber dos clientes é recalculado "
            "automaticamente."
        )

        editando = trava_ativa("trava_editar_acerto")

        botoes_formulario(
            "editar_acerto",
            "Salvar alterações",
            chave_salvar="botao_editar_acerto",
            processando=editando,
            rotulo_processando="Processando alterações...",
            on_click_salvar=solicitar_acao_financeira,
            args_salvar=("trava_editar_acerto", "edicao_acerto_solicitada"),
            on_click_cancelar=cancelar_formulario,
            args_cancelar=(
                "ir_lista_acertos",
                (),
                (),
                {"limpar_edicao_acerto": True},
            ),
        )

        if st.session_state.pop("edicao_acerto_solicitada", False):
            try:
                with st.spinner(
                    "Salvando as alterações... aguarde, não clique novamente."
                ):
                    nivel, texto, detalhe = editar_acerto(
                        acerto_id=acerto_id,
                        data_recebimento=data_editada,
                        valor_total=valor_total_editado,
                        alocacoes=alocacoes_editadas,
                        referencia=referencia_editada,
                        observacoes=observacoes_editadas,
                        confirmou_diferenca_deposito=confirmou_diferenca_deposito
                    )
            finally:
                st.session_state.pop("trava_editar_acerto", None)

            if nivel == "ok":
                st.session_state.mensagem_financeiro = texto
                st.session_state.limpar_edicao_acerto = True
                st.session_state.ir_lista_acertos = True
            else:
                st.session_state.aviso_edicao_acerto = (
                    nivel, texto, detalhe
                )

            st.rerun()

        st.divider()

        excluindo = trava_ativa("trava_excluir_acerto")

        with st.expander("Excluir acerto?"):
            with st.form(f"form_exclusao_acerto_{chave}"):
                confirmacao_exclusao(
                    f"excluir_acerto_{chave}",
                    None,
                    (
                        "A exclusão é definitiva e não tem volta. O valor "
                        "deixa de contar como recebido e o saldo a receber "
                        "dos clientes é recalculado."
                    ),
                    "Sim, excluir acerto",
                    texto_confirmacao=(
                        "Confirmo a exclusão definitiva deste acerto."
                    ),
                    chave_confirmacao=f"confirmar_exclusao_acerto_{chave}",
                    processando=excluindo,
                    rotulo_processando="Excluindo...",
                    on_click_confirmar=solicitar_exclusao_acerto,
                    args_confirmar=(acerto_id,),
                    on_click_cancelar=cancelar_formulario,
                    args_cancelar=(
                        None,
                        (f"confirmar_exclusao_acerto_{chave}",),
                    ),
                    formulario=True,
                )


def area_despesas(dados):
    if st.session_state.pop("limpar_edicao_despesa", False):
        limpar_chaves_estado("editar_despesa_")
        limpar_chaves_estado("confirmar_exclusao_despesa_")

    pedido_exclusao = st.session_state.pop(
        "exclusao_despesa_solicitada", None
    )

    if pedido_exclusao:
        try:
            with st.spinner("Excluindo a despesa... aguarde."):
                nivel, texto, detalhe = excluir_despesa(
                    pedido_exclusao["id"],
                    pedido_exclusao["confirmado"]
                )
        finally:
            st.session_state.pop("trava_excluir_despesa", None)

        if nivel == "ok":
            st.session_state.mensagem_financeiro = texto
            st.session_state.limpar_edicao_despesa = True
            st.session_state.ir_lista_despesas = True
        else:
            st.session_state.aviso_edicao_despesa = (nivel, texto, detalhe)

        st.rerun()

    if st.session_state.get("limpar_nova_despesa", False):
        for chave in [
            "despesa_cliente", "despesa_descricao", "despesa_categoria",
            "despesa_valor", "despesa_data", "despesa_observacoes"
        ]:
            st.session_state.pop(chave, None)

        st.session_state.limpar_nova_despesa = False

    if st.session_state.get("ir_lista_despesas", False):
        st.session_state["secao_despesas"] = "Lista de despesas"
        st.session_state.ir_lista_despesas = False

    secao = st.radio(
        "Despesas",
        ["Lista de despesas", "Nova despesa", "Editar despesa"],
        horizontal=True,
        key="secao_despesas",
        label_visibility="collapsed"
    )

    st.divider()

    clientes = dados["clientes"]
    clientes_por_id = dados["clientes_por_id"]

    if secao == "Lista de despesas":
        st.subheader("Despesas registradas")

        filtros = filtros_financeiros(
            "fin_dp",
            clientes,
            com_categoria=True
        )

        if filtros is None:
            return

        despesas_filtradas = [
            d for d in dados["despesas"]
            if dentro_do_periodo(
                data_para_date(d.get("data_despesa")),
                filtros["inicio"],
                filtros["fim"]
            )
            and (
                not filtros["cliente_id"]
                or d.get("cliente_id") == filtros["cliente_id"]
            )
            and (
                not filtros["categoria"]
                or d.get("categoria") == filtros["categoria"]
            )
        ]

        despesas_filtradas.sort(
            key=lambda d: (
                str(d.get("data_despesa") or ""),
                str(d.get("criado_em") or "")
            ),
            reverse=True
        )

        total_c = sum(centavos(d.get("valor")) for d in despesas_filtradas)

        col1, col2 = st.columns(2)
        col1.metric("Total das despesas", moeda(total_c / 100))
        col2.metric("Despesas no filtro", len(despesas_filtradas))

        if despesas_filtradas:
            with st.expander("Total por categoria"):
                for categoria in CATEGORIAS_DESPESA:
                    subtotal_c = sum(
                        centavos(d.get("valor"))
                        for d in despesas_filtradas
                        if d.get("categoria") == categoria
                    )

                    if subtotal_c:
                        st.write(
                            f"{nome_categoria_despesa(categoria)}: "
                            f"{moeda(subtotal_c / 100)}"
                        )

        st.divider()

        if not despesas_filtradas:
            if not dados["despesas"]:
                estado_vazio(
                    "Nenhuma despesa registrada até o momento.",
                    "Nova despesa",
                    "despesas_vazio_nova",
                    navegar_estado,
                    ({"secao_despesas": "Nova despesa"},),
                    icone=":material/receipt_long:",
                )
            else:
                estado_vazio(
                    "Nenhum resultado para os filtros selecionados.",
                    "Limpar filtros",
                    "despesas_vazio_limpar",
                    limpar_valores_filtro,
                    ({
                        "fin_dp_periodo": "Todo o período",
                        "fin_dp_cliente": None,
                        "fin_dp_categoria": None,
                    },),
                    icone=":material/filter_alt_off:",
                )
            return

        for despesa in fichas_visiveis(
            despesas_filtradas,
            "despesas_lista",
            (
                filtros["inicio"],
                filtros["fim"],
                filtros["cliente_id"],
                filtros["categoria"],
                tuple(d["id"] for d in despesas_filtradas),
            ),
        ):
            with cartao():
                col_info, col_valor, col_menu = st.columns([6, 2, 1])

                with col_menu:
                    menu_acoes(f"despesa_{despesa['id']}", [
                        ("Editar", ":material/edit:", {
                            "secao_despesas": "Editar despesa",
                            "editar_despesa_id": despesa["id"]
                        })
                    ])

                with col_info:
                    st.markdown(f"**{despesa.get('descricao') or 'Sem descrição'}**")

                    cliente_texto = (
                        clientes_por_id.get(despesa.get("cliente_id"), {}).get(
                            "nome", "Cliente não encontrado"
                        )
                        if despesa.get("cliente_id")
                        else "Sem cliente"
                    )

                    st.caption(
                        f"{nome_categoria_despesa(despesa.get('categoria'))} • "
                        f"{cliente_texto} • "
                        f"{formatar_data_curta(despesa.get('data_despesa'))}"
                    )

                with col_valor:
                    st.write(f"**{moeda(despesa.get('valor'))}**")

                if despesa.get("observacoes"):
                    st.caption(despesa["observacoes"])

        botao_mostrar_mais(len(despesas_filtradas), "despesas_lista")

    elif secao == "Nova despesa":
        st.subheader("Nova despesa")

        with st.form("form_nova_despesa"):
            if "despesa_data" not in st.session_state:
                st.session_state["despesa_data"] = agora_brasil().date()

            cliente_id = seletor_cliente(
                clientes,
                rotulo="Cliente (opcional)",
                chave="despesa_cliente",
                modo="opcional",
            )

            descricao = st.text_input(
                "Descrição *",
                placeholder="Ex.: Combustível para o cliente",
                key="despesa_descricao"
            )

            col_categoria, col_valor, col_data = st.columns(3)

            with col_categoria:
                categoria = st.selectbox(
                    "Categoria *",
                    options=CATEGORIAS_DESPESA,
                    format_func=nome_categoria_despesa,
                    key="despesa_categoria"
                )

            with col_valor:
                valor = st.number_input(
                    "Valor (R$) *",
                    min_value=0.0,
                    value=None,
                    placeholder="Ex.: 45,90",
                    step=0.50,
                    format="%.2f",
                    key="despesa_valor"
                )

            with col_data:
                data_despesa = st.date_input(
                    "Data da despesa *",
                    format="DD/MM/YYYY",
                    key="despesa_data"
                )

            observacoes = st.text_area(
                "Observações (opcional)",
                placeholder="Informações complementares sobre esta despesa...",
                key="despesa_observacoes"
            )

            legenda_campos_obrigatorios()

            aviso_despesa = st.session_state.pop("aviso_despesa", None)

            if aviso_despesa:
                nivel_aviso, texto_aviso, detalhe_aviso = aviso_despesa
                exibir_aviso = st.warning if nivel_aviso == "aviso" else st.error
                exibir_aviso(texto_aviso)

                if detalhe_aviso:
                    st.caption(detalhe_aviso)

            salvando_despesa = trava_ativa("trava_salvar_despesa")

            botoes_formulario(
                "nova_despesa",
                "Salvar despesa",
                chave_salvar="botao_salvar_despesa",
                formulario=True,
                processando=salvando_despesa,
                rotulo_processando="Processando despesa...",
                on_click_salvar=solicitar_registro_despesa,
                on_click_cancelar=cancelar_formulario,
                args_cancelar=(
                    "ir_lista_despesas",
                    (),
                    (),
                    {"limpar_nova_despesa": True},
                ),
            )

        if st.session_state.pop("salvar_despesa_solicitada", False):
            try:
                with st.spinner(
                    "Registrando a despesa... aguarde, não clique novamente."
                ):
                    nivel, texto, detalhe = registrar_despesa(
                        cliente_id=cliente_id,
                        descricao=descricao,
                        categoria=categoria,
                        valor=valor,
                        data_despesa=data_despesa,
                        observacoes=observacoes
                    )
            finally:
                st.session_state.pop("trava_salvar_despesa", None)

            if nivel == "ok":
                st.session_state.mensagem_financeiro = texto
                st.session_state.limpar_nova_despesa = True
                st.session_state.ir_lista_despesas = True
            else:
                st.session_state.aviso_despesa = (nivel, texto, detalhe)

            st.rerun()

    else:
        st.subheader("Editar despesa")

        exibir_aviso_financeiro("aviso_edicao_despesa")

        if not dados["despesas"]:
            st.info("Não existem despesas para editar.")
            return

        despesas_por_id = {d["id"]: d for d in dados["despesas"]}

        despesas_ordenadas = sorted(
            dados["despesas"],
            key=lambda d: (
                str(d.get("data_despesa") or ""),
                str(d.get("criado_em") or "")
            ),
            reverse=True
        )

        def rotulo_despesa(item_id):
            despesa_item = despesas_por_id[item_id]

            return (
                f"{formatar_data_curta(despesa_item.get('data_despesa'))} — "
                f"{despesa_item.get('descricao') or 'Sem descrição'} — "
                f"{moeda(despesa_item.get('valor'))}"
            )

        despesa_id = st.selectbox(
            "Selecione a despesa *",
            options=[d["id"] for d in despesas_ordenadas],
            format_func=rotulo_despesa,
            key="editar_despesa_id"
        )

        despesa = despesas_por_id[despesa_id]
        chave = str(despesa_id)

        cliente_atual = (
            despesa.get("cliente_id")
            if despesa.get("cliente_id") in clientes_por_id
            else None
        )

        with st.form(f"form_editar_despesa_{chave}"):
            cliente_editada = seletor_cliente(
                clientes,
                rotulo="Cliente (opcional)",
                chave=f"editar_despesa_cliente_{chave}",
                modo="opcional",
                valor_inicial=cliente_atual,
            )

            descricao_editada = st.text_input(
                "Descrição *",
                value=despesa.get("descricao") or "",
                placeholder="Ex.: Combustível para o cliente",
                key=f"editar_despesa_descricao_{chave}"
            )

            col_categoria, col_valor, col_data = st.columns(3)

            with col_categoria:
                categoria_editada = st.selectbox(
                    "Categoria *",
                    options=CATEGORIAS_DESPESA,
                    index=(
                        CATEGORIAS_DESPESA.index(despesa.get("categoria"))
                        if despesa.get("categoria") in CATEGORIAS_DESPESA
                        else 0
                    ),
                    format_func=nome_categoria_despesa,
                    key=f"editar_despesa_categoria_{chave}"
                )

            with col_valor:
                valor_editado = st.number_input(
                    "Valor (R$) *",
                    min_value=0.0,
                    value=float(despesa.get("valor") or 0),
                    step=0.50,
                    format="%.2f",
                    key=f"editar_despesa_valor_{chave}"
                )

            with col_data:
                data_editada = st.date_input(
                    "Data da despesa *",
                    value=(
                        data_para_date(despesa.get("data_despesa"))
                        or agora_brasil().date()
                    ),
                    format="DD/MM/YYYY",
                    key=f"editar_despesa_data_{chave}"
                )

            observacoes_editadas = st.text_area(
                "Observações (opcional)",
                value=despesa.get("observacoes") or "",
                placeholder="Informações complementares sobre esta despesa...",
                key=f"editar_despesa_observacoes_{chave}"
            )

            legenda_campos_obrigatorios()

            editando = trava_ativa("trava_editar_despesa")

            botoes_formulario(
                "editar_despesa",
                "Salvar alterações",
                chave_salvar="botao_editar_despesa",
                formulario=True,
                processando=editando,
                rotulo_processando="Processando alterações...",
                on_click_salvar=solicitar_acao_financeira,
                args_salvar=("trava_editar_despesa", "edicao_despesa_solicitada"),
                on_click_cancelar=cancelar_formulario,
                args_cancelar=(
                    "ir_lista_despesas",
                    (),
                    (),
                    {"limpar_edicao_despesa": True},
                ),
            )

        if st.session_state.pop("edicao_despesa_solicitada", False):
            try:
                with st.spinner(
                    "Salvando as alterações... aguarde, não clique novamente."
                ):
                    nivel, texto, detalhe = editar_despesa(
                        despesa_id=despesa_id,
                        cliente_id=cliente_editada,
                        descricao=descricao_editada,
                        categoria=categoria_editada,
                        valor=valor_editado,
                        data_despesa=data_editada,
                        observacoes=observacoes_editadas
                    )
            finally:
                st.session_state.pop("trava_editar_despesa", None)

            if nivel == "ok":
                st.session_state.mensagem_financeiro = texto
                st.session_state.limpar_edicao_despesa = True
                st.session_state.ir_lista_despesas = True
            else:
                st.session_state.aviso_edicao_despesa = (
                    nivel, texto, detalhe
                )

            st.rerun()

        st.divider()

        excluindo = trava_ativa("trava_excluir_despesa")

        with st.expander("Excluir despesa?"):
            with st.form(f"form_exclusao_despesa_{chave}"):
                confirmacao_exclusao(
                    f"excluir_despesa_{chave}",
                    None,
                    (
                        "A exclusão é definitiva e não tem volta. O valor "
                        "deixa de contar nas despesas e no resultado "
                        "financeiro."
                    ),
                    "Sim, excluir despesa",
                    texto_confirmacao=(
                        "Confirmo a exclusão definitiva desta despesa."
                    ),
                    chave_confirmacao=f"confirmar_exclusao_despesa_{chave}",
                    processando=excluindo,
                    rotulo_processando="Excluindo...",
                    on_click_confirmar=solicitar_exclusao_despesa,
                    args_confirmar=(despesa_id,),
                    on_click_cancelar=cancelar_formulario,
                    args_cancelar=(
                        None,
                        (f"confirmar_exclusao_despesa_{chave}",),
                    ),
                    formulario=True,
                )


def modulo_financeiro():

    mensagem = st.session_state.pop("mensagem_financeiro", None)

    st.title("Financeiro")
    st.caption(
        "Acompanhe o faturamento, os valores recebidos, o saldo a receber "
        "do Mano Down e as despesas."
    )

    if mensagem:
        st.success(mensagem)

    try:
        dados = carregar_dados_financeiros()
    except Exception as erro:
        st.error(f"Não foi possível carregar os dados financeiros: {erro}")
        return

    secao = st.radio(
        "Área de trabalho",
        [
            "Visão geral",
            "Contas a receber",
            "Acertos Mano Down",
            "Despesas"
        ],
        horizontal=True,
        key="secao_financeiro",
        label_visibility="collapsed"
    )

    st.divider()

    if secao == "Visão geral":
        area_visao_geral(dados)

    elif secao == "Contas a receber":
        area_contas_receber(dados)

    elif secao == "Acertos Mano Down":
        area_acertos(dados)

    elif secao == "Despesas":
        area_despesas(dados)


# =====================================================
# VISÃO GERAL
# =====================================================

# Atalhos da Visão geral: (rótulo, grupo, módulo, seções a abrir).
ATALHOS_INICIO = [
    (
        "Nova venda", "Vendas e estoque", "Vendas",
        {"secao_vendas": "Nova venda"}
    ),
    (
        "Nova despesa", "Gestão", "Financeiro",
        {
            "secao_financeiro": "Despesas",
            "secao_despesas": "Nova despesa"
        }
    ),
    (
        "Novo acerto", "Gestão", "Financeiro",
        {
            "secao_financeiro": "Acertos Mano Down",
            "secao_acertos": "Novo acerto"
        }
    ),
    (
        "Movimentar estoque", "Vendas e estoque", "Estoque",
        {"secao_estoque": "Nova movimentação"}
    ),
    (
        "Novo cliente", "Cadastros e produtos", "Clientes",
        {"secao_clientes": "Novo cliente"}
    ),
]


ICONES_ATALHOS = {
    "Nova venda": ":material/add_shopping_cart:",
    "Nova despesa": ":material/receipt_long:",
    "Novo acerto": ":material/handshake:",
    "Movimentar estoque": ":material/swap_horiz:",
    "Novo cliente": ":material/person_add:"
}


def ir_para_tela(grupo, modulo, secoes=None):
    """Navega para um módulo (usado por atalhos); roda antes da página."""
    st.session_state["nav_grupo"] = grupo
    st.session_state[f"nav_modulo_{grupo}"] = modulo

    if secoes:
        st.session_state["destino_atalho"] = dict(secoes)


def agregar_desempenho(dados, inicio, fim, produto_por_associacao):
    """
    Agrupa as vendas ativas do período por dia, por cliente e por produto.
    Valores em centavos (faturamento = preço praticado).
    """
    por_dia = {}
    por_cliente = {}
    por_produto = {}

    for venda in dados["vendas"]:
        if venda.get("status") != "ATIVA":
            continue

        dia = venda_para_data(venda)

        if not dentro_do_periodo(dia, inicio, fim):
            continue

        itens = dados["itens_por_venda"].get(venda["id"], [])
        praticado, _ = calcular_totais_venda(itens, venda.get("canal"))
        total_c = centavos(praticado)

        if dia is not None:
            por_dia[dia] = por_dia.get(dia, 0) + total_c

        cliente = por_cliente.setdefault(
            venda.get("cliente_id"), {"faturamento_c": 0, "vendas": 0}
        )
        cliente["faturamento_c"] += total_c
        cliente["vendas"] += 1

        for item in itens:
            quantidade = int(item.get("quantidade") or 0)
            produto = por_produto.setdefault(
                produto_por_associacao.get(item.get("produto_cliente_id")),
                {"quantidade": 0, "faturamento_c": 0}
            )
            produto["quantidade"] += quantidade
            produto["faturamento_c"] += centavos(
                float(item.get("preco_praticado_unitario") or 0) * quantidade
            )

    return por_dia, por_cliente, por_produto


def serie_faturamento(por_dia, inicio, fim, hoje):
    """
    Série para o gráfico: diária (até 92 dias) ou mensal (períodos longos).
    Dias sem venda aparecem com zero. Retorna lista de (rótulo, valor).
    """
    if not por_dia:
        return []

    primeiro = inicio or min(por_dia)
    ultimo = min(fim or max(por_dia), max(hoje, max(por_dia)))

    if (ultimo - primeiro).days > 92:
        por_mes = {}
        dia = primeiro.replace(day=1)

        while dia <= ultimo:
            por_mes[(dia.year, dia.month)] = 0
            dia = (dia + timedelta(days=32)).replace(day=1)

        for data, valor in por_dia.items():
            por_mes[(data.year, data.month)] = (
                por_mes.get((data.year, data.month), 0) + valor
            )

        return [
            (f"{mes:02d}/{ano}", valor / 100)
            for (ano, mes), valor in sorted(por_mes.items())
        ]

    serie = []
    dia = primeiro

    while dia <= ultimo:
        serie.append((dia.strftime("%d/%m"), por_dia.get(dia, 0) / 100))
        dia += timedelta(days=1)

    return serie


def top_com_outros(itens, limite=5):
    """itens: lista de (nome, valor). Mantém os maiores e soma o resto."""
    ordenados = sorted(itens, key=lambda i: -i[1])
    topo = ordenados[:limite]
    resto = sum(valor for _, valor in ordenados[limite:])

    if resto > 0:
        topo.append(("Outros", resto))

    return topo


def tela_inicio():
    """Dashboard gerencial: apresenta os indicadores sem alterar os cálculos."""
    st.markdown(
        """
        <style>
        .gc-dashboard-intro {
            color: var(--text-color);
            font-size: 0.94rem;
            opacity: 0.76;
            margin-top: -0.55rem;
            margin-bottom: 1.1rem;
        }
        .gc-section-caption {
            color: var(--text-color);
            opacity: 0.68;
            font-size: 0.84rem;
            margin-top: -0.55rem;
            margin-bottom: 0.75rem;
        }
        </style>
        """,
        unsafe_allow_html=True
    )

    st.title("Visão geral")
    st.markdown(
        '<div class="gc-dashboard-intro">Acompanhe o desempenho das vendas, '
        'os recebimentos, o resultado financeiro e a operação.</div>',
        unsafe_allow_html=True
    )

    try:
        dados = carregar_dados_financeiros()
        produtos = buscar_produtos()
        movimentacoes = buscar_movimentacoes_estoque()
        associacoes = buscar_todos_paginado(lambda: (
            supabase.table("produtos_cliente").select("id, produto_id")
        ))
    except Exception:
        st.warning("Não foi possível carregar os indicadores. Tente atualizar a página.")
        return

    contas = calcular_contas_receber(dados)
    produtos_por_id = {p["id"]: p for p in produtos}
    produto_por_associacao = {a["id"]: a["produto_id"] for a in associacoes}

    def nome_cliente(cliente_id):
        return dados["clientes_por_id"].get(cliente_id, {}).get(
            "nome", "Cliente não encontrado"
        )

    # Alertas operacionais
    alertas = []
    produtos_negativos = [
        p["nome"] for p in produtos
        if calcular_saldo_estoque(movimentacoes, p["id"], "CENTRAL") < 0
    ]

    if produtos_negativos:
        alertas.append(
            "Saldo negativo no estoque central: "
            + ", ".join(produtos_negativos)
            + ". Confira as movimentações."
        )

    clientes_a_maior = [
        nome_cliente(c["cliente_id"])
        for c in contas.values()
        if c["situacao"] == "A_MAIOR"
    ]
    if clientes_a_maior:
        alertas.append(
            "Valor recebido do Mano Down maior que o devido em: "
            + ", ".join(clientes_a_maior)
            + ". Confira vendas canceladas ou acertos em duplicidade."
        )

    if alertas:
        st.markdown("#### Atenção necessária")
        for alerta in alertas:
            st.warning(alerta)

    # Ações principais
    st.markdown("#### Acesso rápido")
    colunas_atalhos = st.columns(len(ATALHOS_INICIO))
    for coluna, (rotulo, grupo, modulo, secoes) in zip(
        colunas_atalhos, ATALHOS_INICIO
    ):
        with coluna:
            st.button(
                rotulo,
                key=f"atalho_{rotulo}",
                width="stretch",
                icon=ICONES_ATALHOS.get(rotulo),
                type="primary" if rotulo == "Nova venda" else "secondary",
                on_click=ir_para_tela,
                args=(grupo, modulo, secoes)
            )

    st.divider()

    # Período de análise
    hoje = agora_brasil().date()
    col_periodo, _ = st.columns([1.25, 3])
    periodo = filtro_periodo("inicio", col_periodo)

    if periodo is None:
        return

    inicio, fim = periodo

    resumo = calcular_visao_geral(dados, inicio, fim, None)
    por_dia, por_cliente, por_produto = agregar_desempenho(
        dados, inicio, fim, produto_por_associacao
    )
    vendas_no_periodo = sum(c["vendas"] for c in por_cliente.values())

    # Indicadores principais
    st.markdown("#### Indicadores do período")

    indicadores = [
        ("Faturamento bruto", moeda(resumo["faturamento"]), "Vendas ativas no período"),
        ("Valores recebidos", moeda(resumo["recebido"]), "Vendas diretas + recebimentos do Mano Down"),
        ("A receber do Mano Down", moeda(resumo["pendente_md"]), "Saldo atual acumulado, sem filtro de período"),
        ("Despesas", moeda(resumo["despesas"]), "Despesas registradas no período"),
        ("Resultado financeiro", moeda(resumo["resultado"]), "Recebimentos menos despesas"),
        ("Vendas realizadas", f"{vendas_no_periodo:,}".replace(",", "."), "Quantidade de vendas ativas no período"),
    ]

    for linha in range(2):
        colunas = st.columns(3)
        for coluna, indicador in zip(colunas, indicadores[linha * 3:(linha + 1) * 3]):
            rotulo, valor, apoio = indicador
            with coluna:
                with cartao():
                    st.metric(rotulo, valor)
                    st.caption(apoio)

    # Composição dos recebimentos
    st.markdown("#### Composição dos recebimentos")
    col_direta, col_md, col_pendente = st.columns(3)
    with col_direta:
        with cartao():
            st.caption("Vendas diretas")
            st.subheader(moeda(resumo["recebido_diretas"]))
            st.caption("Recebidas no registro da venda")
    with col_md:
        with cartao():
            st.caption("Recebido do Mano Down")
            st.subheader(moeda(resumo["recebido_md"]))
            st.caption("Acertos do período")
    with col_pendente:
        with cartao():
            st.caption("Valor praticado no Mano Down")
            st.subheader(moeda(resumo["md_praticado"]))
            st.caption("Vendas do canal Mano Down no período")

    st.divider()

    # Gráficos
    st.markdown("#### Desempenho das vendas")
    col_grafico, col_rosca = st.columns([1.55, 1])

    with col_grafico:
        st.markdown("**Faturamento ao longo do período**")
        st.markdown(
            '<div class="gc-section-caption">Evolução das vendas ativas</div>',
            unsafe_allow_html=True
        )
        serie = serie_faturamento(por_dia, inicio, fim, hoje)
        if not serie:
            st.info("Nenhuma venda no período selecionado.")
        else:
            st.vega_lite_chart(
                {
                    "data": {"values": [{"periodo": r, "valor": v} for r, v in serie]},
                    "mark": {"type": "bar", "cornerRadiusEnd": 4, "color": "#4776A8"},
                    "encoding": {
                        "x": {
                            "field": "periodo", "type": "ordinal", "sort": None,
                            "title": None,
                            "axis": {"labelAngle": -35, "labelLimit": 110, "grid": False}
                        },
                        "y": {
                            "field": "valor", "type": "quantitative",
                            "title": "Faturamento (R$)", "axis": {"format": ",.0f", "grid": True}
                        },
                        "tooltip": [
                            {"field": "periodo", "title": "Período"},
                            {"field": "valor", "title": "Faturamento", "format": ",.2f"}
                        ]
                    },
                    "config": {"view": {"stroke": None}, "axis": {"labelFontSize": 11, "titleFontSize": 11}}
                },
                width="stretch"
            )

    with col_rosca:
        st.markdown("**Participação no faturamento**")
        visao_rosca = st.radio(
            "Agrupar por", ["Cliente", "Produto"], horizontal=True,
            key="inicio_rosca", label_visibility="collapsed"
        )
        if visao_rosca == "Cliente":
            base_rosca = [
                (nome_cliente(fid), c["faturamento_c"] / 100)
                for fid, c in por_cliente.items()
            ]
        else:
            base_rosca = [
                (produtos_por_id.get(pid, {}).get("nome", "Produto não encontrado"),
                 p["faturamento_c"] / 100)
                for pid, p in por_produto.items()
            ]
        base_rosca = [(n, v) for n, v in base_rosca if v > 0]
        if not base_rosca:
            st.info("Não há faturamento para distribuir neste período.")
        else:
            st.vega_lite_chart(
                {
                    "data": {"values": [
                        {"nome": n, "valor": v} for n, v in top_com_outros(base_rosca)
                    ]},
                    "mark": {"type": "arc", "innerRadius": 62, "outerRadius": 112},
                    "encoding": {
                        "theta": {"field": "valor", "type": "quantitative"},
                        "color": {
                            "field": "nome", "type": "nominal", "title": None,
                            "legend": {"orient": "bottom", "labelLimit": 150}
                        },
                        "tooltip": [
                            {"field": "nome", "title": "Nome"},
                            {"field": "valor", "title": "Faturamento", "format": ",.2f"}
                        ]
                    },
                    "config": {"view": {"stroke": None}}
                },
                width="stretch"
            )

    st.divider()

    # Rankings
    st.markdown("#### Destaques do período")
    col_clientes, col_produtos = st.columns(2)
    with col_clientes:
        with cartao():
            st.markdown("**Clientes com maior faturamento**")
            melhores = sorted(
                por_cliente.items(), key=lambda item: -item[1]["faturamento_c"]
            )[:5]
            if not melhores:
                st.info("Nenhuma venda no período.")
            else:
                maior = max(c["faturamento_c"] for _, c in melhores) or 1
                for posicao, (fid, c) in enumerate(melhores, start=1):
                    st.write(f"**{posicao}. {nome_cliente(fid)}** — {moeda(c['faturamento_c'] / 100)}")
                    st.progress(c["faturamento_c"] / maior)
                    st.caption(f"{c['vendas']} venda(s)")

    with col_produtos:
        with cartao():
            st.markdown("**Produtos mais vendidos**")
            mais_vendidos = sorted(
                por_produto.items(), key=lambda item: -item[1]["quantidade"]
            )[:5]
            if not mais_vendidos:
                st.info("Nenhuma venda no período.")
            else:
                maior_qtd = max(p["quantidade"] for _, p in mais_vendidos) or 1
                for posicao, (pid, p) in enumerate(mais_vendidos, start=1):
                    nome = produtos_por_id.get(pid, {}).get("nome", "Produto não encontrado")
                    st.write(f"**{posicao}. {nome}** — {p['quantidade']} unidade(s)")
                    st.progress(p["quantidade"] / maior_qtd)
                    st.caption(f"Faturamento: {moeda(p['faturamento_c'] / 100)}")

    # Pendências e atividade recente
    st.markdown("#### Acompanhamento da operação")
    col_pendentes, col_vendas = st.columns(2)
    with col_pendentes:
        with cartao():
            st.markdown("**Saldos pendentes do Mano Down**")
            pendentes = sorted(
                [c for c in contas.values() if c["situacao"] == "PENDENTE"],
                key=lambda c: -c["pendente"]
            )
            if not pendentes:
                st.success("Nenhum cliente com saldo pendente.")
            else:
                for conta in pendentes[:5]:
                    st.write(f"**{nome_cliente(conta['cliente_id'])}** — {moeda(conta['pendente'])}")
                if len(pendentes) > 5:
                    st.caption(
                        f"+ {len(pendentes) - 5} cliente(s). Consulte Financeiro > Contas a receber."
                    )

    with col_vendas:
        with cartao():
            st.markdown("**Últimas vendas**")
            def momento_da_venda(venda):
                try:
                    return converter_para_brasilia(venda.get("data_venda"))
                except Exception:
                    return None

            ativas = [
                v for v in dados["vendas"]
                if v.get("status") == "ATIVA" and momento_da_venda(v) is not None
            ]
            ativas.sort(key=momento_da_venda, reverse=True)
            if not ativas:
                st.info("Nenhuma venda registrada.")
            else:
                for venda in ativas[:5]:
                    total, _ = calcular_totais_venda(
                        dados["itens_por_venda"].get(venda["id"], []),
                        venda.get("canal")
                    )
                    st.write(f"**{nome_cliente(venda['cliente_id'])}** — {moeda(total)}")
                    st.caption(
                        f"{formatar_data_hora_brasilia(venda['data_venda'])} · "
                        f"{nome_canal_venda(venda.get('canal'))}"
                    )

# =====================================================
# GERENCIAMENTO DE DADOS
# =====================================================

ESCOPO_LIMPEZA_DADOS = {
    "VENDAS": "Vendas e itens (mantém movimentações manuais)",
    "VENDAS_E_ESTOQUE": "Vendas, itens e todo o histórico de estoque",
    "ESTOQUE": "Somente histórico de estoque",
    "FINANCEIRO": "Financeiro (despesas, acertos e alocações)",
    "ASSOCIACOES": "Todas as associações de produtos",
    "CLIENTES_E_ASSOCIACOES": "Clientes e associações",
    "PRODUTOS_E_ASSOCIACOES": "Produtos e associações",
}


ROTULOS_REGISTROS = {
    "clientes": "Clientes",
    "produtos": "Produtos",
    "produtos_cliente": "Associações de produtos",
    "associacoes": "Associações de produtos",
    "vendas": "Vendas",
    "itens_venda": "Itens de venda",
    "itens_vendas": "Itens de venda",
    "movimentacoes": "Movimentações de estoque",
    "movimentacoes_estoque": "Movimentações de estoque",
    "movimentacoes_geradas_por_vendas": "Movimentações geradas por vendas",
    "movimentacoes_de_vendas": "Movimentações geradas por vendas",
    "movimentacoes_manuais": "Movimentações manuais",
    "despesas": "Despesas",
    "acertos": "Acertos do Mano Down",
    "acertos_md": "Acertos do Mano Down",
    "alocacoes": "Alocações de acertos",
    "acertos_md_clientes": "Alocações de acertos",
    "alocacoes_acerto": "Alocações de acertos",
    "alocacoes_de_acerto": "Alocações de acertos",
}

PALAVRAS_ROTULO = {
    "movimentacoes": "movimentações",
    "movimentacao": "movimentação",
    "associacoes": "associações",
    "associacao": "associação",
    "alocacoes": "alocações",
    "alocacao": "alocação",
    "clientes": "clientes",
    "cliente": "cliente",
    "md": "Mano Down",
    "estoque": "estoque",
    "venda": "de venda",
}


def rotulo_registro(nome):
    """
    Converte o nome técnico de um grupo de registros (ex.: itens_venda)
    em texto legível, com apenas a primeira letra maiúscula.
    """
    chave = str(nome or "").strip().lower()

    if chave in ROTULOS_REGISTROS:
        return ROTULOS_REGISTROS[chave]

    palavras = [
        PALAVRAS_ROTULO.get(palavra, palavra)
        for palavra in chave.split("_")
        if palavra
    ]
    texto = " ".join(palavras)

    return texto[:1].upper() + texto[1:] if texto else "Registros"


def contar_registros(tabela, coluna=None, valor=None):
    """Conta registros no Supabase sem depender do limite de linhas retornadas."""
    consulta = supabase.table(tabela).select("id", count="exact", head=True)
    if coluna is not None:
        consulta = consulta.eq(coluna, valor)
    resposta = consulta.execute()
    return int(resposta.count or 0)


def carregar_registros_tabela(tabela, ordenacao=None):
    return buscar_todos_paginado(lambda: (
        supabase.table(tabela).select("*").order(ordenacao)
        if ordenacao else supabase.table(tabela).select("*")
    ))


def exibir_contagens_vinculos(titulo, contagens):
    st.markdown(f"**{titulo}**")
    colunas = st.columns(min(3, max(1, len(contagens))))
    for indice, (rotulo, quantidade) in enumerate(contagens.items()):
        with colunas[indice % len(colunas)]:
            st.metric(rotulo, quantidade)


def exibir_resumo_operacao_dados(resposta):
    """Apresenta o retorno das rotinas administrativas em linguagem amigável."""
    if isinstance(resposta, list) and resposta:
        resposta = resposta[0]

    if not isinstance(resposta, dict):
        st.info("A operação foi enviada, mas o sistema não retornou um resumo detalhado.")
        return

    removidos = resposta.get("removidos", {})
    if not isinstance(removidos, dict):
        removidos = {}

    registros = []
    for nome, quantidade in removidos.items():
        try:
            quantidade = int(quantidade or 0)
        except (TypeError, ValueError):
            continue
        if quantidade > 0:
            registros.append((rotulo_registro(nome), quantidade))

    st.markdown("**Resumo da operação**")
    if registros:
        st.markdown("**Registros removidos**")
        for nome, quantidade in registros:
            st.write(f"• **{nome}:** {quantidade}")
        total = sum(quantidade for _, quantidade in registros)
        st.metric("Total de registros removidos", total)
    else:
        st.info("A operação foi concluída. Nenhum registro precisava ser removido.")


def modulo_gerenciamento_dados():
    st.warning(
        "As operações desta área podem ser irreversíveis. Confira os vínculos "
        "e as quantidades antes de confirmar. A estrutura do aplicativo, as "
        "configurações técnicas e sua conta de acesso não fazem parte do reset geral."
    )

    aba_individual, aba_limpeza, aba_reset = st.tabs([
        "Registros individuais",
        "Limpeza seletiva",
        "Reset geral"
    ])

    with aba_individual:
        st.subheader("Gerenciar um registro")
        st.caption(
            "Registros com histórico vinculado não são apagados isoladamente. "
            "Use a limpeza seletiva quando for necessário remover um conjunto relacionado."
        )

        tipo = st.selectbox(
            "Tipo de registro",
            [
                "Cliente",
                "Produto",
                "Associação de produto",
                "Despesa",
                "Acerto financeiro",
                "Venda",
                "Movimentação de estoque"
            ],
            key="ger_dados_tipo_individual"
        )

        try:
            if tipo == "Cliente":
                registros = buscar_clientes()
                mapa = {r["id"]: r for r in registros}
                if not registros:
                    st.info("Não há clientes cadastrados.")
                else:
                    selecionado = seletor_cliente(
                        registros,
                        rotulo="Cliente",
                        chave="ger_dados_cliente",
                        modo="obrigatorio",
                    )
                    if selecionado is None:
                        st.info(
                            "Selecione o cliente para ver os vínculos dele. "
                            "Nenhuma exclusão será mostrada antes da escolha."
                        )
                    else:
                        registro = mapa[selecionado]
                        contagens = {
                            "Associações": contar_registros("produtos_cliente", "cliente_id", selecionado),
                            "Vendas": contar_registros("vendas", "cliente_id", selecionado),
                            "Itens de venda": contar_registros("itens_venda", "cliente_id", selecionado),
                            "Movimentações": contar_registros("movimentacoes_estoque", "cliente_id", selecionado),
                            "Despesas": contar_registros("despesas", "cliente_id", selecionado),
                            "Alocações de acerto": contar_registros("acertos_md_clientes", "cliente_id", selecionado),
                        }
                        exibir_contagens_vinculos("Registros relacionados", contagens)
                        total_vinculos = sum(contagens.values())
                        if total_vinculos:
                            st.error(
                                "Este cliente possui histórico relacionado. A exclusão individual "
                                "está bloqueada para evitar perda ou inconsistência de dados. "
                                "Use a limpeza seletiva e revise os vínculos antes de prosseguir."
                            )
                        else:
                            st.info("Nenhum vínculo foi encontrado. A exclusão individual está disponível.")
                            _, confirmar_exclusao_cliente = confirmacao_exclusao(
                                "ger_excluir_cliente",
                                "Excluir cliente?",
                                (
                                    f"O cliente ‘{registro.get('nome', '')}’ será "
                                    "excluído definitivamente. Esta exclusão "
                                    "não tem volta."
                                ),
                                "Sim, excluir cliente",
                                texto_confirmacao=(
                                    f"Confirmo a exclusão do cliente "
                                    f"‘{registro.get('nome', '')}’."
                                ),
                                chave_confirmacao="ger_conf_cliente",
                                on_click_cancelar=cancelar_formulario,
                                args_cancelar=(
                                    None,
                                    ("ger_conf_cliente", "ger_dados_cliente"),
                                ),
                            )
                            if confirmar_exclusao_cliente:
                                try:
                                    excluir_registro("clientes", "id", selecionado)
                                    st.success("Cliente excluído com sucesso.")
                                    st.rerun()
                                except Exception as erro:
                                    st.error("Não foi possível excluir o cliente.")
                                    st.caption(str(erro))

            elif tipo == "Produto":
                registros = buscar_produtos()
                mapa = {r["id"]: r for r in registros}
                if not registros:
                    st.info("Não há produtos cadastrados.")
                else:
                    selecionado = st.selectbox(
                        "Produto",
                        list(mapa),
                        format_func=lambda rid: mapa[rid].get("nome", "Sem nome"),
                        key="ger_dados_produto"
                    )
                    registro = mapa[selecionado]
                    contagens = {
                        "Associações": contar_registros("produtos_cliente", "produto_id", selecionado),
                        "Movimentações": contar_registros("movimentacoes_estoque", "produto_id", selecionado),
                    }
                    exibir_contagens_vinculos("Registros relacionados", contagens)
                    if sum(contagens.values()):
                        st.error(
                            "Este produto possui associações ou histórico de estoque. "
                            "A exclusão individual está bloqueada."
                        )
                    else:
                        st.info("Nenhum vínculo foi encontrado. A exclusão individual está disponível.")
                        _, confirmar_exclusao_produto = confirmacao_exclusao(
                            "ger_excluir_produto",
                            "Excluir produto?",
                            (
                                f"O produto ‘{registro.get('nome', '')}’ será "
                                "excluído definitivamente. Esta exclusão "
                                "não tem volta."
                            ),
                            "Sim, excluir produto",
                            texto_confirmacao=(
                                f"Confirmo a exclusão do produto "
                                f"‘{registro.get('nome', '')}’."
                            ),
                            chave_confirmacao="ger_conf_produto",
                            on_click_cancelar=cancelar_formulario,
                            args_cancelar=(None, ("ger_conf_produto",)),
                        )
                        if confirmar_exclusao_produto:
                            try:
                                excluir_registro("produtos", "id", selecionado)
                                st.success("Produto excluído com sucesso.")
                                st.rerun()
                            except Exception as erro:
                                st.error("Não foi possível excluir o produto.")
                                st.caption(str(erro))

            elif tipo == "Associação de produto":
                registros = carregar_registros_tabela("produtos_cliente")
                clientes = {r["id"]: r.get("nome", "Cliente") for r in buscar_clientes()}
                produtos = {r["id"]: r.get("nome", "Produto") for r in buscar_produtos()}
                mapa = {r["id"]: r for r in registros}
                if not registros:
                    st.info("Não há associações cadastradas.")
                else:
                    selecionado = st.selectbox(
                        "Associação",
                        list(mapa),
                        format_func=lambda rid: (
                            f"{produtos.get(mapa[rid].get('produto_id'), 'Produto')} — "
                            f"{clientes.get(mapa[rid].get('cliente_id'), 'Cliente')}"
                        ),
                        key="ger_dados_associacao"
                    )
                    registro = mapa[selecionado]
                    qtd_itens = contar_registros("itens_venda", "produto_cliente_id", selecionado)
                    st.metric("Itens de venda vinculados", qtd_itens)
                    if qtd_itens:
                        st.error(
                            "Esta associação já aparece em itens de venda. "
                            "Não é possível apagá-la isoladamente sem comprometer o histórico."
                        )
                    else:
                        _, confirmar_exclusao_associacao = confirmacao_exclusao(
                            "ger_excluir_associacao",
                            "Excluir associação?",
                            (
                                "A associação será excluída definitivamente. "
                                "O produto e o cliente continuam cadastrados. "
                                "Esta exclusão não tem volta."
                            ),
                            "Sim, excluir associação",
                            texto_confirmacao=(
                                "Confirmo a exclusão desta associação."
                            ),
                            chave_confirmacao="ger_conf_associacao",
                            on_click_cancelar=cancelar_formulario,
                            args_cancelar=(None, ("ger_conf_associacao",)),
                        )
                        if confirmar_exclusao_associacao:
                            try:
                                excluir_registro("produtos_cliente", "id", selecionado)
                                st.success("Associação excluída com sucesso.")
                                st.rerun()
                            except Exception as erro:
                                st.error("Não foi possível excluir a associação.")
                                st.caption(str(erro))

            elif tipo == "Despesa":
                registros = buscar_despesas()
                mapa = {r["id"]: r for r in registros}
                if not registros:
                    st.info("Não há despesas cadastradas.")
                else:
                    selecionado = st.selectbox(
                        "Despesa",
                        list(mapa),
                        format_func=lambda rid: (
                            f"{mapa[rid].get('descricao', 'Despesa')} — "
                            f"{formatar_moeda(mapa[rid].get('valor'))}"
                        ),
                        key="ger_dados_despesa"
                    )
                    registro = mapa[selecionado]
                    st.write(
                        f"Data: {formatar_data(registro.get('data_despesa'))}  ·  "
                        f"Categoria: {nome_categoria_despesa(registro.get('categoria'))}"
                    )
                    _, confirmar_exclusao_despesa = confirmacao_exclusao(
                        "ger_excluir_despesa",
                        "Excluir despesa?",
                        (
                            "A despesa será excluída definitivamente e o "
                            "valor deixa de contar no resultado financeiro. "
                            "Esta exclusão não tem volta."
                        ),
                        "Sim, excluir despesa",
                        texto_confirmacao="Confirmo a exclusão desta despesa.",
                        chave_confirmacao="ger_conf_despesa",
                        on_click_cancelar=cancelar_formulario,
                        args_cancelar=(None, ("ger_conf_despesa",)),
                    )
                    if confirmar_exclusao_despesa:
                        nivel, mensagem, detalhe = excluir_despesa(selecionado, True)
                        if nivel == "ok":
                            st.success(mensagem)
                            st.rerun()
                        else:
                            st.error(mensagem)
                            if detalhe:
                                st.caption(detalhe)

            elif tipo == "Acerto financeiro":
                registros = buscar_acertos_md()
                mapa = {r["id"]: r for r in registros}
                if not registros:
                    st.info("Não há acertos financeiros cadastrados.")
                else:
                    selecionado = st.selectbox(
                        "Acerto",
                        list(mapa),
                        format_func=lambda rid: (
                            f"{mapa[rid].get('referencia') or 'Acerto sem referência'} — "
                            f"{formatar_moeda(mapa[rid].get('valor_total_recebido'))}"
                        ),
                        key="ger_dados_acerto"
                    )
                    qtd_alocacoes = contar_registros("acertos_md_clientes", "acerto_id", selecionado)
                    st.metric("Alocações vinculadas", qtd_alocacoes)
                    _, confirmar_exclusao_acerto = confirmacao_exclusao(
                        "ger_excluir_acerto",
                        "Excluir acerto?",
                        (
                            "O acerto e suas alocações serão excluídos "
                            "definitivamente. O saldo a receber será "
                            "recalculado. Esta exclusão não tem volta."
                        ),
                        "Sim, excluir acerto",
                        texto_confirmacao=(
                            "Confirmo a exclusão do acerto e de suas alocações."
                        ),
                        chave_confirmacao="ger_conf_acerto",
                        on_click_cancelar=cancelar_formulario,
                        args_cancelar=(None, ("ger_conf_acerto",)),
                    )
                    if confirmar_exclusao_acerto:
                        nivel, mensagem, detalhe = excluir_acerto(selecionado, True)
                        if nivel == "ok":
                            st.success(mensagem)
                            st.rerun()
                        else:
                            st.error(mensagem)
                            if detalhe:
                                st.caption(detalhe)

            elif tipo == "Venda":
                registros = buscar_vendas()
                mapa = {r["id"]: r for r in registros}
                clientes = {r["id"]: r.get("nome", "Cliente") for r in buscar_clientes()}
                if not registros:
                    st.info("Não há vendas cadastradas.")
                else:
                    selecionado = st.selectbox(
                        "Venda",
                        list(mapa),
                        format_func=lambda rid: (
                            f"{clientes.get(mapa[rid].get('cliente_id'), 'Cliente')} — "
                            f"{formatar_data_hora_brasilia(mapa[rid].get('data_venda'))} — "
                            f"{mapa[rid].get('status', 'Sem status')}"
                        ),
                        key="ger_dados_venda"
                    )
                    registro = mapa[selecionado]
                    itens = [i for i in buscar_itens_venda() if i.get("venda_id") == selecionado]
                    st.metric("Itens registrados", len(itens))
                    st.info(
                        "Vendas não são apagadas individualmente. Para preservar a "
                        "rastreabilidade e corrigir o estoque, utilize o cancelamento da venda. "
                        "A limpeza em lote de vendas está disponível na aba Limpeza seletiva."
                    )
                    if registro.get("status") == "ATIVA":
                        motivo = st.text_input(
                            "Motivo do cancelamento",
                            placeholder="Ex.: Lançamento realizado por engano",
                            key="ger_dados_motivo_venda"
                        )
                        _, confirmar_cancelamento_venda = confirmacao_exclusao(
                            "ger_cancelar_venda",
                            "Cancelar venda?",
                            (
                                "A venda será cancelada e o estoque será "
                                "estornado. O registro fica no histórico "
                                "como cancelado."
                            ),
                            "Sim, cancelar venda",
                            texto_confirmacao=(
                                "Confirmo o cancelamento desta venda e o "
                                "estorno do estoque."
                            ),
                            chave_confirmacao="ger_conf_cancelar_venda",
                            on_click_cancelar=cancelar_formulario,
                            args_cancelar=(
                                None,
                                (
                                    "ger_conf_cancelar_venda",
                                    "ger_dados_motivo_venda",
                                ),
                            ),
                            icone_confirmar=":material/cancel:",
                        )
                        if confirmar_cancelamento_venda:
                            nivel, mensagem = processar_cancelamento_venda(
                                selecionado, motivo, True
                            )
                            if nivel == "ok":
                                st.success(mensagem)
                                st.rerun()
                            else:
                                st.error(mensagem)
                    else:
                        st.caption("Esta venda não está ativa e não pode ser cancelada novamente.")

            elif tipo == "Movimentação de estoque":
                registros = buscar_movimentacoes_estoque()
                mapa = {r["id"]: r for r in registros}
                if not registros:
                    st.info("Não há movimentações de estoque cadastradas.")
                else:
                    selecionado = st.selectbox(
                        "Movimentação",
                        list(mapa),
                        format_func=lambda rid: (
                            f"{nome_tipo_movimentacao(mapa[rid].get('tipo'))} — "
                            f"{mapa[rid].get('quantidade', 0)} unidade(s) — "
                            f"{formatar_data_movimentacao(mapa[rid].get('data_movimentacao'))}"
                        ),
                        key="ger_dados_movimentacao"
                    )
                    registro = mapa[selecionado]
                    st.info(
                        "Movimentações não são apagadas isoladamente. Para corrigir um "
                        "lançamento, registre uma movimentação de ajuste correspondente. "
                        "Movimentações geradas por vendas são tratadas junto com a venda."
                    )
                    st.caption(
                        f"Tipo: {nome_tipo_movimentacao(registro.get('tipo'))} · "
                        f"Quantidade: {registro.get('quantidade', 0)} · "
                        f"Origem: {registro.get('origem') or 'Não informada'} · "
                        f"Destino: {registro.get('destino') or 'Não informado'}"
                    )

        except Exception as erro:
            st.error("Não foi possível carregar os registros para gerenciamento.")
            st.caption(str(erro))

    with aba_limpeza:
        st.subheader("Limpeza seletiva")
        st.caption(
            "Escolha um conjunto de dados. O Supabase verifica as dependências "
            "e executa a limpeza em uma única transação."
        )
        escopo = st.selectbox(
            "Conjunto de dados",
            list(ESCOPO_LIMPEZA_DADOS),
            format_func=lambda chave: ESCOPO_LIMPEZA_DADOS[chave],
            key="ger_dados_escopo_seletivo"
        )
        try:
            previa = supabase.rpc(
                "gerenciar_dados_previa", {"p_escopo": escopo}
            ).execute().data
            if isinstance(previa, list) and previa:
                previa = previa[0]
            if not isinstance(previa, dict):
                raise Exception("O Supabase não retornou uma prévia válida.")

            st.markdown("**Resumo do que será afetado**")
            excluidos = previa.get("registros", {})
            if excluidos:
                linhas = [f"- **{rotulo_registro(nome)}:** {qtd}" for nome, qtd in excluidos.items()]
                st.markdown("\n".join(linhas))
            if previa.get("bloqueado"):
                st.error(previa.get("motivo") or "Esta limpeza está bloqueada por dependências.")
            else:
                st.warning(
                    "A operação é definitiva. Confira o resumo e confirme somente "
                    "se deseja remover exatamente esses dados."
                )
                st.markdown("**Excluir os dados selecionados?**")
                confirmar = st.checkbox(
                    "Entendi quais registros serão removidos e desejo continuar.",
                    key="ger_conf_limpeza_seletiva"
                )
                frase = st.text_input(
                    "Digite EXCLUIR para confirmar",
                    placeholder="EXCLUIR",
                    key="ger_frase_limpeza_seletiva"
                )
                col_cancelar_limpeza, col_executar_limpeza = st.columns(2)
                with col_cancelar_limpeza:
                    st.button(
                        "Cancelar",
                        icon=":material/close:",
                        key="ger_cancelar_limpeza_seletiva",
                        on_click=cancelar_formulario,
                        args=(
                            None,
                            (
                                "ger_conf_limpeza_seletiva",
                                "ger_frase_limpeza_seletiva",
                            ),
                        ),
                        width="stretch",
                    )
                with col_executar_limpeza:
                    executar_limpeza = botao_destrutivo(
                        "Sim, executar limpeza seletiva",
                        "ger_executar_limpeza_seletiva",
                        desabilitado=not (
                            confirmar and frase.strip() == "EXCLUIR"
                        ),
                    )
                if executar_limpeza:
                    resposta = supabase.rpc(
                        "gerenciar_dados_reset",
                        {"p_escopo": escopo, "p_confirmacao": frase.strip()}
                    ).execute().data
                    st.success("Limpeza concluída. Os registros selecionados foram removidos.")
                    exibir_resumo_operacao_dados(resposta)
        except Exception as erro:
            st.error(
                "Não foi possível carregar a prévia ou executar a limpeza seletiva. "
                "Confira se o SQL de gerenciamento foi instalado no Supabase e se "
                "o usuário autenticado possui as permissões necessárias."
            )
            st.caption(str(erro))

    with aba_reset:
        st.subheader("Reset geral dos dados operacionais")
        selo("Zona de perigo: ação sem volta", "erro")
        st.error(
            "Esta operação apaga todos os clientes, produtos, associações, vendas, "
            "itens de venda, movimentações de estoque, despesas, acertos e alocações. "
            "Não apaga sua conta de acesso nem a estrutura/configuração do aplicativo."
        )
        try:
            previa = supabase.rpc(
                "gerenciar_dados_previa", {"p_escopo": "RESET_GERAL"}
            ).execute().data
            if isinstance(previa, list) and previa:
                previa = previa[0]
            if not isinstance(previa, dict):
                raise Exception("O Supabase não retornou uma prévia válida.")
            st.markdown("**Registros que serão removidos**")
            for nome, quantidade in previa.get("registros", {}).items():
                st.write(f"- **{rotulo_registro(nome)}:** {quantidade}")
            st.warning(
                "Recomendo exportar os dados antes de continuar. O reset não possui "
                "desfazer e não deve ser usado como rotina de correção."
            )
            st.markdown("**Resetar todos os dados operacionais?**")
            confirmar = st.checkbox(
                "Confirmo que desejo apagar todos os dados operacionais listados.",
                key="ger_conf_reset_geral"
            )
            frase = st.text_input(
                "Digite RESETAR TUDO para confirmar",
                placeholder="RESETAR TUDO",
                key="ger_frase_reset_geral"
            )
            col_cancelar_reset, col_executar_reset = st.columns(2)
            with col_cancelar_reset:
                st.button(
                    "Cancelar",
                    icon=":material/close:",
                    key="ger_cancelar_reset_geral",
                    on_click=cancelar_formulario,
                    args=(
                        None,
                        ("ger_conf_reset_geral", "ger_frase_reset_geral"),
                    ),
                    width="stretch",
                )
            with col_executar_reset:
                executar_reset = botao_destrutivo(
                    "Sim, resetar todos os dados operacionais",
                    "ger_executar_reset_geral",
                    desabilitado=not (
                        confirmar and frase.strip() == "RESETAR TUDO"
                    ),
                    icone=":material/delete_forever:",
                )
            if executar_reset:
                resposta = supabase.rpc(
                    "gerenciar_dados_reset",
                    {"p_escopo": "RESET_GERAL", "p_confirmacao": frase.strip()}
                ).execute().data
                st.success("Reset geral concluído. A estrutura e sua conta foram preservadas.")
                exibir_resumo_operacao_dados(resposta)
        except Exception as erro:
            st.error(
                "Não foi possível carregar a prévia ou executar o reset geral. "
                "Confira se o SQL de gerenciamento foi instalado no Supabase e se "
                "o usuário autenticado possui as permissões necessárias."
            )
            st.caption(str(erro))


def modulo_dados_exclusoes():
    st.title("Dados e exclusões")
    st.caption(
        "Exclusões individuais, limpeza seletiva e reset dos dados operacionais."
    )

    secao = st.radio(
        "Área de trabalho",
        ["Dados e exclusões"],
        horizontal=True,
        key="secao_configuracoes",
        label_visibility="collapsed"
    )

    st.divider()

    if secao == "Dados e exclusões":
        modulo_gerenciamento_dados()


# =====================================================
# MÓDULO DE RELATÓRIOS
# =====================================================

AREAS_RELATORIOS = [
    "Visão gerencial",
    "Vendas",
    "Clientes",
    "Produtos",
    "Estoque",
    "Financeiro",
    "Auditoria e controle"
]


def _relatorio_valor(valor):
    return float(valor or 0)


def _relatorio_data(valor, tipo="date"):
    if not valor:
        return None
    try:
        if tipo == "datetime":
            return venda_para_data({"data_venda": valor})
        return data_para_date(valor)
    except Exception:
        return None


def _relatorio_buscar_todos(tabela, coluna_ordenacao=None, descendente=False):
    """Compatibilidade: carrega todo o histórico usando paginação compartilhada."""
    return buscar_todos_paginado(lambda: (
        supabase.table(tabela).select("*").order(
            coluna_ordenacao, desc=descendente
        ) if coluna_ordenacao else supabase.table(tabela).select("*")
    ))

def _relatorio_carregar_dados():
    """Carrega o histórico completo sem alterar registros ou regras de negócio."""
    clientes = _relatorio_buscar_todos("clientes", "data_inicio", True)
    produtos = _relatorio_buscar_todos("produtos", "nome")
    associacoes = _relatorio_buscar_todos("produtos_cliente")
    vendas = _relatorio_buscar_todos("vendas", "data_venda", True)
    itens = _relatorio_buscar_todos("itens_venda")
    acertos = _relatorio_buscar_todos("acertos_md", "data_recebimento", True)
    alocacoes = _relatorio_buscar_todos("acertos_md_clientes")
    despesas = _relatorio_buscar_todos("despesas", "data_despesa", True)
    movimentacoes = _relatorio_buscar_todos(
        "movimentacoes_estoque", "data_movimentacao", True
    )

    itens_por_venda = {}
    for item in itens:
        itens_por_venda.setdefault(item["venda_id"], []).append(item)

    dados = {
        "clientes": clientes,
        "clientes_por_id": {f["id"]: f for f in clientes},
        "produtos": produtos,
        "vendas": vendas,
        "itens_por_venda": itens_por_venda,
        "acertos": acertos,
        "acertos_por_id": {a["id"]: a for a in acertos},
        "alocacoes": alocacoes,
        "despesas": despesas,
        "associacoes": associacoes,
        "movimentacoes": movimentacoes
    }
    dados["produtos_por_id"] = {p["id"]: p for p in produtos}
    dados["associacoes_por_id"] = {a["id"]: a for a in associacoes}
    dados["produto_por_associacao"] = {
        a["id"]: a.get("produto_id") for a in associacoes
    }
    return dados


def _relatorio_data_movimentacao(valor):
    """
    Dia da movimentação, com a mesma regra usada para exibi-la: registros
    antigos (meia-noite) mantêm a data gravada; os demais são convertidos
    para o horário de Brasília.
    """
    if not valor:
        return None
    try:
        momento = converter_para_brasilia(valor)
        bruto = datetime.fromisoformat(
            str(valor).strip().replace("Z", "+00:00")
        ) if not isinstance(valor, datetime) else valor
        if bruto.hour == 0 and bruto.minute == 0 and bruto.second == 0:
            return bruto.date()
        return momento.date()
    except Exception:
        return data_para_date(valor)


def _relatorio_filtrar(dados, inicio, fim, cliente_id, produto_id, canal):
    vendas = []
    itens_por_venda = {}
    vendas_por_id = {v["id"]: v for v in dados["vendas"]}

    for item in dados["itens_por_venda"].values():
        for registro in item:
            itens_por_venda.setdefault(registro["venda_id"], []).append(registro)

    for venda in dados["vendas"]:
        if venda.get("status") != "ATIVA":
            continue
        if cliente_id and venda.get("cliente_id") != cliente_id:
            continue
        if canal != "Todos os canais" and venda.get("canal") != canal:
            continue
        dia = _relatorio_data(venda.get("data_venda"), "datetime")
        if not dentro_do_periodo(dia, inicio, fim):
            continue

        itens = itens_por_venda.get(venda["id"], [])
        if produto_id:
            itens = [
                item for item in itens
                if dados["produto_por_associacao"].get(
                    item.get("produto_cliente_id")
                ) == produto_id
            ]
        if not itens:
            continue
        vendas.append({**venda, "_itens_relatorio": itens})

    despesas = [
        d for d in dados["despesas"]
        if (not cliente_id or d.get("cliente_id") == cliente_id)
        and dentro_do_periodo(
            _relatorio_data(d.get("data_despesa")), inicio, fim
        )
    ]

    acertos = [
        a for a in dados["acertos"]
        if dentro_do_periodo(
            _relatorio_data(a.get("data_recebimento")), inicio, fim
        )
    ]
    acertos_ids = {a["id"] for a in acertos}
    alocacoes = [
        a for a in dados["alocacoes"]
        if a.get("acerto_id") in acertos_ids
        and (not cliente_id or a.get("cliente_id") == cliente_id)
    ]

    movimentos = [
        m for m in dados["movimentacoes"]
        if (not cliente_id or m.get("cliente_id") == cliente_id)
        and (not produto_id or m.get("produto_id") == produto_id)
        and dentro_do_periodo(
            _relatorio_data_movimentacao(m.get("data_movimentacao")), inicio, fim
        )
    ]

    return {
        "vendas": vendas,
        "itens_por_venda": itens_por_venda,
        "despesas": despesas,
        "acertos": acertos,
        "alocacoes": alocacoes,
        "movimentacoes": movimentos,
        "vendas_por_id": vendas_por_id
    }


def _relatorio_resumir(dados, filtrados, cliente_id=None, produto_id=None):
    faturamento = 0.0
    faturamento_md = 0.0
    faturamento_direto = 0.0
    qtd_vendida = 0
    vendas_por_cliente = {}
    vendas_por_produto = {}
    vendas_por_canal = {"MANO_DOWN": 0.0, "DIRETA": 0.0}

    for venda in filtrados["vendas"]:
        itens = venda["_itens_relatorio"]
        total, _ = calcular_totais_venda(itens, venda.get("canal"))
        faturamento += total
        vendas_por_canal[venda.get("canal")] = (
            vendas_por_canal.get(venda.get("canal"), 0.0) + total
        )
        if venda.get("canal") == "MANO_DOWN":
            faturamento_md += total
        else:
            faturamento_direto += total

        cliente = vendas_por_cliente.setdefault(
            venda.get("cliente_id"), {"vendas": 0, "faturamento": 0.0, "quantidade": 0}
        )
        cliente["vendas"] += 1
        cliente["faturamento"] += total

        for item in itens:
            quantidade = int(item.get("quantidade") or 0)
            qtd_vendida += quantidade
            produto_id_item = dados["produto_por_associacao"].get(
                item.get("produto_cliente_id")
            )
            produto = vendas_por_produto.setdefault(
                produto_id_item, {"quantidade": 0, "faturamento": 0.0}
            )
            produto["quantidade"] += quantidade
            produto["faturamento"] += (
                _relatorio_valor(item.get("preco_praticado_unitario"))
                * quantidade
            )
            cliente["quantidade"] += quantidade

    despesas = sum(_relatorio_valor(d.get("valor")) for d in filtrados["despesas"])
    recebido_direto = faturamento_direto
    recebido_md = sum(
        _relatorio_valor(a.get("valor_alocado"))
        for a in filtrados["alocacoes"]
    )

    if not cliente_id:
        a_mais_c, nao_pago_c = diferencas_depositos(
            filtrados["acertos"], filtrados["alocacoes"]
        )
        recebido_md += (a_mais_c - nao_pago_c) / 100

    recebido = recebido_direto + recebido_md

    # Saldo a receber é posição atual acumulada, não apenas o período filtrado.
    contas = calcular_contas_receber(dados)
    contas_consideradas = (
        [contas[cliente_id]] if cliente_id in contas else []
    ) if cliente_id else list(contas.values())
    devido_atual = sum(c["devido_c"] for c in contas_consideradas) / 100
    recebido_atual = sum(c["recebido_c"] for c in contas_consideradas) / 100

    return {
        "faturamento": faturamento,
        "faturamento_md": faturamento_md,
        "faturamento_direto": faturamento_direto,
        "quantidade": qtd_vendida,
        "numero_vendas": len(filtrados["vendas"]),
        "despesas": despesas,
        "recebido_direto": recebido_direto,
        "recebido_md_periodo": recebido_md,
        "recebido_periodo": recebido,
        "resultado_caixa": recebido - despesas,
        "devido_atual": devido_atual,
        "recebido_atual": recebido_atual,
        "pendente_atual": devido_atual - recebido_atual,
        "por_cliente": vendas_por_cliente,
        "por_produto": vendas_por_produto,
        "por_canal": vendas_por_canal
    }


def _relatorio_tabela_clientes(dados, resumo):
    linhas = []
    ordenados = sorted(
        resumo["por_cliente"].items(),
        key=lambda item: item[1]["faturamento"],
        reverse=True
    )
    for cliente_id, valores in ordenados:
        cliente = dados["clientes_por_id"].get(cliente_id, {})
        linhas.append({
            "Cliente": cliente.get("nome", "Não identificado"),
            "Vendas": valores["vendas"],
            "Unidades": valores["quantidade"],
            "Faturamento": formatar_moeda(valores["faturamento"])
        })
    return linhas


def _relatorio_tabela_produtos(dados, resumo):
    linhas = []
    for produto_id, valores in resumo["por_produto"].items():
        produto = dados["produtos_por_id"].get(produto_id, {})
        linhas.append({
            "Produto": produto.get("nome", "Produto não identificado"),
            "Unidades": valores["quantidade"],
            "Faturamento": formatar_moeda(valores["faturamento"])
        })
    return sorted(linhas, key=lambda x: x["Unidades"], reverse=True)


def _relatorio_estoque(dados, filtrados, produto_id=None, cliente_id=None):
    produtos = dados["produtos"]
    movimentos = dados["movimentacoes"]
    resultado = []
    for produto in produtos:
        if produto_id and produto.get("id") != produto_id:
            continue
        central = calcular_saldo_estoque(
            dados["movimentacoes"], produto["id"], "CENTRAL"
        )
        if cliente_id:
            clientes = [
                dados["clientes_por_id"].get(cliente_id, {"nome": "Cliente"})
            ]
        else:
            clientes = dados["clientes"]
        saldo_clientes = sum(
            calcular_saldo_estoque(
                dados["movimentacoes"], produto["id"], "CLIENTE", c["id"]
            ) for c in clientes
        )
        resultado.append({
            "Produto": produto.get("nome", "Não identificado"),
            "Estoque central": central,
            "Estoque em clientes": saldo_clientes,
            "Total registrado": central + saldo_clientes
        })
    return resultado


def _relatorio_auditoria(
    dados, resumo, estoque, cliente_id=None, produto_id=None
):
    alertas = []

    produtos_verificados = [
        p for p in dados["produtos"]
        if not produto_id or p.get("id") == produto_id
    ]
    clientes_verificados = (
        [dados["clientes_por_id"][cliente_id]]
        if cliente_id in dados["clientes_por_id"]
        else []
    ) if cliente_id else dados["clientes"]

    for produto in produtos_verificados:
        saldo_central = calcular_saldo_estoque(
            dados["movimentacoes"], produto["id"], "CENTRAL"
        )
        if saldo_central < 0:
            alertas.append({
                "Verificação": "Estoque central negativo",
                "Registro": produto.get("nome", "Produto não identificado"),
                "Detalhe": f"{saldo_central} unidade(s)"
            })
        for cliente in clientes_verificados:
            saldo_cliente = calcular_saldo_estoque(
                dados["movimentacoes"], produto["id"],
                "CLIENTE", cliente["id"]
            )
            if saldo_cliente < 0:
                alertas.append({
                    "Verificação": "Estoque negativo em cliente",
                    "Registro": (
                        f"{produto.get('nome', 'Produto')} · "
                        f"{cliente.get('nome', 'Cliente')}"
                    ),
                    "Detalhe": f"{saldo_cliente} unidade(s)"
                })

    contas = calcular_contas_receber(dados)
    contas_verificadas = (
        [contas[cliente_id]]
        if cliente_id in contas
        else []
    ) if cliente_id else list(contas.values())
    for conta in contas_verificadas:
        if conta["situacao"] == "A_MAIOR":
            nome = dados["clientes_por_id"].get(
                conta["cliente_id"], {}
            ).get("nome", "Cliente não identificado")
            alertas.append({
                "Verificação": "Recebimentos acima do devido",
                "Registro": nome,
                "Detalhe": formatar_moeda(abs(conta["pendente"]))
            })

    # Depósitos não alocados não podem ser atribuídos a um cliente específico.
    if not cliente_id:
        alocado_por_acerto = {}
        for alocacao in dados["alocacoes"]:
            alocado_por_acerto[alocacao["acerto_id"]] = (
                alocado_por_acerto.get(alocacao["acerto_id"], 0.0)
                + _relatorio_valor(alocacao.get("valor_alocado"))
            )
        for acerto in dados["acertos"]:
            total = _relatorio_valor(acerto.get("valor_total_recebido"))
            restante = total - alocado_por_acerto.get(acerto["id"], 0.0)
            if restante > 0.009:
                alertas.append({
                    "Verificação": "Depósito maior que a soma dos clientes",
                    "Registro": acerto.get("referencia") or "Acerto sem referência",
                    "Detalhe": formatar_moeda(restante)
                })
    return alertas


def _relatorio_montar_pdf(titulo, periodo, filtros, secoes):
    """Gera PDF A4 com reportlab; a dependência é carregada somente ao exportar."""
    from io import BytesIO
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_LEFT, TA_RIGHT
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import (
            SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
            KeepTogether
        )
    except ImportError as erro:
        raise RuntimeError(
            "A biblioteca reportlab não está instalada. Inclua 'reportlab' "
            "no requirements.txt do projeto e publique novamente."
        ) from erro

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        rightMargin=17 * mm, leftMargin=17 * mm,
        topMargin=20 * mm, bottomMargin=18 * mm,
        title=titulo, author="Gestão de Clientes"
    )
    estilos = getSampleStyleSheet()
    estilos.add(ParagraphStyle(
        name="GC_Title", parent=estilos["Title"], fontName="Helvetica-Bold",
        fontSize=20, leading=24, textColor=colors.HexColor("#1F4268"),
        alignment=TA_LEFT, spaceAfter=5 * mm
    ))
    estilos.add(ParagraphStyle(
        name="GC_Section", parent=estilos["Heading2"], fontName="Helvetica-Bold",
        fontSize=12, leading=15, textColor=colors.HexColor("#2F5F91"),
        spaceBefore=5 * mm, spaceAfter=2.5 * mm
    ))
    estilos.add(ParagraphStyle(
        name="GC_Small", parent=estilos["BodyText"], fontSize=8,
        leading=10, textColor=colors.HexColor("#5B6676")
    ))
    elementos = [
        Paragraph("GESTÃO DE CLIENTES", estilos["GC_Small"]),
        Spacer(1, 2 * mm),
        Paragraph(titulo, estilos["GC_Title"]),
        Paragraph(f"Período: {periodo}", estilos["BodyText"]),
        Paragraph(f"Filtros: {filtros}", estilos["GC_Small"]),
        Paragraph(
            f"Gerado em {agora_brasil().strftime('%d/%m/%Y às %H:%M')}",
            estilos["GC_Small"]
        ),
        Spacer(1, 5 * mm)
    ]

    for secao in secoes:
        elementos.append(Paragraph(secao["titulo"], estilos["GC_Section"]))
        if secao.get("texto"):
            elementos.append(Paragraph(secao["texto"], estilos["BodyText"]))
            elementos.append(Spacer(1, 2 * mm))
        linhas = secao.get("linhas") or []
        if linhas:
            cabecalhos = list(linhas[0].keys())
            matriz = [cabecalhos]
            for linha in linhas:
                matriz.append([str(linha.get(c, "")) for c in cabecalhos])
            tabela = Table(matriz, repeatRows=1, hAlign="LEFT")
            tabela.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EAF1F8")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#1F4268")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("LEADING", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#E4E7EC")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F6F7F9")]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4)
            ]))
            elementos.append(tabela)
        else:
            elementos.append(Paragraph("Nenhum registro para os critérios selecionados.", estilos["GC_Small"]))
        elementos.append(Spacer(1, 3 * mm))

    def rodape(canvas, documento):
        canvas.saveState()
        largura, _ = A4
        canvas.setStrokeColor(colors.HexColor("#E4E7EC"))
        canvas.line(17 * mm, 13 * mm, largura - 17 * mm, 13 * mm)
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#5B6676"))
        canvas.drawString(17 * mm, 8 * mm, "Gestão de Clientes")
        canvas.drawRightString(largura - 17 * mm, 8 * mm, f"Página {documento.page}")
        canvas.restoreState()

    doc.build(elementos, onFirstPage=rodape, onLaterPages=rodape)
    return buffer.getvalue()


def modulo_relatorios():
    st.title("Relatórios")
    st.caption(
        "Analise vendas, clientes, produtos, estoque e financeiro. "
        "Use os filtros para explorar os dados e exporte os resultados em PDF."
    )

    try:
        with st.spinner("Carregando dados para análise..."):
            dados = _relatorio_carregar_dados()
    except Exception as erro:
        st.error("Não foi possível carregar os dados dos relatórios.")
        st.caption(str(erro))
        return

    hoje = agora_brasil().date()

    produtos_relatorio = sorted(
        dados["produtos"],
        key=lambda p: (
            normalizar_busca(p.get("nome")),
            normalizar_busca(p.get("codigo")),
            str(p.get("id")),
        ),
    )
    produtos_relatorio_por_id = {
        p["id"]: p for p in produtos_relatorio
    }

    def rotulo_produto_relatorio(item_id):
        if item_id is None:
            return "Todos os produtos"
        produto = produtos_relatorio_por_id[item_id]
        nome = produto.get("nome") or "Produto sem nome"
        codigo = produto.get("codigo")
        repetido = sum(
            1 for p in produtos_relatorio
            if (p.get("nome") or "") == (produto.get("nome") or "")
        ) > 1
        if codigo:
            return f"{nome} ({codigo})"
        if repetido:
            return f"{nome} · cadastro {item_id}"
        return nome

    # Versões anteriores guardavam o nome do produto nesta chave.
    # Produto agora é selecionado pelo ID, para nomes repetidos não
    # se sobrescreverem; valor antigo incompatível é descartado.
    if st.session_state.get("relatorio_produto") not in (
        [None] + [p["id"] for p in produtos_relatorio]
    ):
        st.session_state.pop("relatorio_produto", None)

    with barra_filtros():
        col_periodo, col_cliente, col_produto, col_canal = st.columns(
            [1.15, 1.2, 1.2, 1]
        )
        with col_cliente:
            cliente_id = seletor_cliente(
                dados["clientes"],
                rotulo="Cliente",
                chave="relatorio_cliente",
                modo="filtro",
            )
        with col_produto:
            produto_id = st.selectbox(
                "Produto",
                [None] + [p["id"] for p in produtos_relatorio],
                format_func=rotulo_produto_relatorio,
                key="relatorio_produto",
            )
        with col_canal:
            canal_nome = st.selectbox(
                "Canal", ["Todos os canais", "MANO_DOWN", "DIRETA"],
                format_func=lambda x: {
                    "Todos os canais": "Todos os canais",
                    "MANO_DOWN": "Mano Down",
                    "DIRETA": "Venda direta"
                }.get(x, x), key="relatorio_canal"
            )

        periodo = filtro_periodo("relatorio", col_periodo)
        botao_limpar_filtros(
            "relatorio_limpar_filtros",
            {
                "relatorio_periodo": "Este mês",
                "relatorio_cliente": None,
                "relatorio_produto": None,
                "relatorio_canal": "Todos os canais",
            },
        )

    if periodo is None:
        return

    inicio, fim = periodo

    filtrados = _relatorio_filtrar(
        dados, inicio, fim, cliente_id, produto_id, canal_nome
    )
    resumo = _relatorio_resumir(dados, filtrados, cliente_id, produto_id)
    estoque = _relatorio_estoque(
        dados, filtrados, produto_id=produto_id, cliente_id=cliente_id
    )
    auditoria = _relatorio_auditoria(
        dados, resumo, estoque, cliente_id=cliente_id, produto_id=produto_id
    )
    clientes_linhas = _relatorio_tabela_clientes(dados, resumo)
    produtos_linhas = _relatorio_tabela_produtos(dados, resumo)
    periodo_texto = (
        "Todo o período" if inicio is None
        else f"{inicio.strftime('%d/%m/%Y')} a {fim.strftime('%d/%m/%Y')}"
    )

    st.divider()
    abas = st.radio(
        "Área de análise", AREAS_RELATORIOS,
        horizontal=True, key="secao_relatorios",
        label_visibility="collapsed"
    )

    if abas == "Visão gerencial":
        st.subheader("Resumo do período")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Faturamento", formatar_moeda(resumo["faturamento"]))
        c2.metric("Vendas ativas", resumo["numero_vendas"])
        c3.metric("Unidades vendidas", resumo["quantidade"])
        c4.metric("Resultado de caixa", formatar_moeda(resumo["resultado_caixa"]))
        c1, c2, c3 = st.columns(3)
        c1.metric("Recebimentos no período", formatar_moeda(resumo["recebido_periodo"]))
        c2.metric("Despesas no período", formatar_moeda(resumo["despesas"]))
        c3.metric("Saldo atual a receber · Mano Down", formatar_moeda(resumo["pendente_atual"]))
        st.caption(
            "Faturamento é o total vendido; recebimentos é o dinheiro que "
            "já entrou. O faturamento considera vendas ativas pela data da "
            "venda. Recebimentos e despesas seguem suas respectivas datas. "
            "O saldo a receber do Mano Down é acumulado até o momento atual."
        )
        st.subheader("Composição do faturamento")
        st.dataframe([
            {"Canal": "Mano Down", "Faturamento": formatar_moeda(resumo["faturamento_md"])},
            {"Canal": "Venda direta", "Faturamento": formatar_moeda(resumo["faturamento_direto"])},
        ], hide_index=True, width="stretch")
        if clientes_linhas:
            st.subheader("Clientes em destaque")
            st.dataframe(clientes_linhas[:10], hide_index=True, width="stretch")

    elif abas == "Vendas":
        st.subheader("Desempenho das vendas")
        c1, c2, c3 = st.columns(3)
        c1.metric("Faturamento", formatar_moeda(resumo["faturamento"]))
        c2.metric("Quantidade de vendas", resumo["numero_vendas"])
        c3.metric("Unidades", resumo["quantidade"])
        linhas = []
        for venda in filtrados["vendas"]:
            total, a_receber = calcular_totais_venda(
                venda["_itens_relatorio"], venda.get("canal")
            )
            cliente = dados["clientes_por_id"].get(venda.get("cliente_id"), {})
            linhas.append({
                "Data": formatar_data_hora_brasilia(venda.get("data_venda")),
                "Cliente": cliente.get("nome", "Não identificado"),
                "Canal": nome_canal_venda(venda.get("canal")),
                "Tipo": nome_tipo_registro(venda.get("tipo_registro")),
                "Unidades": sum(int(i.get("quantidade") or 0) for i in venda["_itens_relatorio"]),
                "Faturamento": formatar_moeda(total),
                "Valor-base / receber": formatar_moeda(a_receber)
            })
        if linhas:
            st.dataframe(linhas, hide_index=True, width="stretch")
        else:
            estado_vazio(
                "Não há vendas para os filtros selecionados.",
                "Limpar filtros",
                "relatorio_vendas_vazio_limpar",
                limpar_valores_filtro,
                ({
                        "relatorio_periodo": "Este mês",
                        "relatorio_cliente": None,
                        "relatorio_produto": None,
                        "relatorio_canal": "Todos os canais",
                    },),
                icone=":material/filter_alt_off:",
            )

    elif abas == "Clientes":
        st.subheader("Desempenho por cliente")
        if clientes_linhas:
            st.dataframe(clientes_linhas, hide_index=True, width="stretch")
            nomes_grafico = []
            valores_grafico = []
            nomes_utilizados = set()
            for cliente_id_item, valores in sorted(
                resumo["por_cliente"].items(),
                key=lambda item: item[1]["faturamento"],
                reverse=True
            )[:12]:
                nome = dados["clientes_por_id"].get(
                    cliente_id_item, {}
                ).get("nome", "Cliente não identificado")
                rotulo = nome
                if rotulo in nomes_utilizados:
                    rotulo = f"{nome} · {str(cliente_id_item)[:6]}"
                nomes_utilizados.add(rotulo)
                nomes_grafico.append(rotulo)
                valores_grafico.append(valores["faturamento"])
            st.bar_chart({
                "Cliente": nomes_grafico,
                "Faturamento": valores_grafico
            }, x="Cliente", y="Faturamento")
        else:
            estado_vazio(
                "Não há vendas para os filtros selecionados.",
                "Limpar filtros",
                "relatorio_clientes_vazio_limpar",
                limpar_valores_filtro,
                ({
                        "relatorio_periodo": "Este mês",
                        "relatorio_cliente": None,
                        "relatorio_produto": None,
                        "relatorio_canal": "Todos os canais",
                    },),
                icone=":material/filter_alt_off:",
            )

    elif abas == "Produtos":
        st.subheader("Desempenho por produto")
        if produtos_linhas:
            st.dataframe(produtos_linhas, hide_index=True, width="stretch")
            st.bar_chart({
                "Produto": [linha["Produto"] for linha in produtos_linhas[:12]],
                "Unidades": [linha["Unidades"] for linha in produtos_linhas[:12]]
            }, x="Produto", y="Unidades")
        else:
            estado_vazio(
                "Não há vendas de produtos para os filtros selecionados.",
                "Limpar filtros",
                "relatorio_produtos_vazio_limpar",
                limpar_valores_filtro,
                ({
                        "relatorio_periodo": "Este mês",
                        "relatorio_cliente": None,
                        "relatorio_produto": None,
                        "relatorio_canal": "Todos os canais",
                    },),
                icone=":material/filter_alt_off:",
            )

    elif abas == "Estoque":
        st.subheader("Posição atual do estoque")
        st.caption(
            "Os saldos são calculados pelo histórico completo de movimentações, "
            "independentemente do período selecionado. O período filtra apenas "
            "a tabela de movimentações abaixo."
        )
        st.dataframe(estoque, hide_index=True, width="stretch")
        movimentos_linhas = []
        for m in filtrados["movimentacoes"]:
            produto = dados["produtos_por_id"].get(m.get("produto_id"), {})
            cliente = dados["clientes_por_id"].get(m.get("cliente_id"), {})
            movimentos_linhas.append({
                "Data": formatar_data_movimentacao(m.get("data_movimentacao")),
                "Produto": produto.get("nome", "Não identificado"),
                "Movimentação": nome_tipo_movimentacao(m.get("tipo")),
                "Quantidade": m.get("quantidade", 0),
                "Cliente": cliente.get("nome", "Estoque central"),
                "Origem": m.get("origem", ""),
                "Destino": m.get("destino", "")
            })
        st.subheader("Movimentações no período")
        if movimentos_linhas:
            st.dataframe(
                movimentos_linhas, hide_index=True, width="stretch"
            )
        else:
            estado_vazio(
                "Não há movimentações para os filtros selecionados.",
                "Limpar filtros",
                "relatorio_estoque_vazio_limpar",
                limpar_valores_filtro,
                ({
                        "relatorio_periodo": "Este mês",
                        "relatorio_cliente": None,
                        "relatorio_produto": None,
                        "relatorio_canal": "Todos os canais",
                    },),
                icone=":material/filter_alt_off:",
            )

    elif abas == "Financeiro":
        st.subheader("Movimentação financeira no período")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Faturamento", formatar_moeda(resumo["faturamento"]))
        c2.metric("Recebimentos", formatar_moeda(resumo["recebido_periodo"]))
        c3.metric("Despesas", formatar_moeda(resumo["despesas"]))
        c4.metric("Resultado de caixa", formatar_moeda(resumo["resultado_caixa"]))
        st.subheader("Despesas por categoria")
        despesas_categoria = {}
        for d in filtrados["despesas"]:
            categoria = nome_categoria_despesa(d.get("categoria"))
            despesas_categoria[categoria] = despesas_categoria.get(categoria, 0.0) + _relatorio_valor(d.get("valor"))
        if despesas_categoria:
            st.dataframe([
                {"Categoria": k, "Total": formatar_moeda(v)}
                for k, v in sorted(despesas_categoria.items(), key=lambda x: -x[1])
            ], hide_index=True, width="stretch")
        else:
            estado_vazio(
                "Não há despesas no período selecionado.",
                "Limpar filtros",
                "relatorio_financeiro_vazio_limpar",
                limpar_valores_filtro,
                ({
                        "relatorio_periodo": "Este mês",
                        "relatorio_cliente": None,
                        "relatorio_produto": None,
                        "relatorio_canal": "Todos os canais",
                    },),
                icone=":material/filter_alt_off:",
            )
        st.metric("Saldo atual pendente do Mano Down", formatar_moeda(resumo["pendente_atual"]))
        st.caption(
            "O filtro de produto ou canal restringe o faturamento das vendas. "
            "Recebimentos e despesas são apurados por data e cliente, sem "
            "rateio por produto ou canal."
        )

    elif abas == "Auditoria e controle":
        st.subheader("Verificações de consistência")
        st.caption("As verificações abaixo usam a posição atual e o histórico acumulado.")
        if auditoria:
            st.warning(f"{len(auditoria)} situação(ões) merece(m) conferência.")
            st.dataframe(auditoria, hide_index=True, width="stretch")
        else:
            st.success("Nenhuma das situações verificadas foi identificada.")
        canceladas = [v for v in dados["vendas"] if v.get("status") == "CANCELADA"]
        st.caption(f"Vendas canceladas registradas: {len(canceladas)}")
        if canceladas:
            st.dataframe([
                {
                    "Data": formatar_data_hora_brasilia(v.get("data_venda")),
                    "Cliente": dados["clientes_por_id"].get(v.get("cliente_id"), {}).get("nome", "Não identificado"),
                    "Canal": nome_canal_venda(v.get("canal")),
                    "Observações": v.get("observacoes") or "—"
                } for v in canceladas
            ], hide_index=True, width="stretch")

    # Exportação do relatório gerencial completo com áreas selecionáveis.
    st.divider()
    st.subheader("Exportar relatório em PDF")
    st.caption(
        "Escolha as áreas que deseja incluir. Os filtros aplicados acima "
        "serão considerados na geração do documento."
    )
    incluir_todas = st.checkbox(
        "Incluir todas as áreas", value=True, key="relatorio_pdf_todas"
    )
    areas_pdf = st.multiselect(
        "Áreas do relatório",
        AREAS_RELATORIOS,
        default=AREAS_RELATORIOS if incluir_todas else [],
        disabled=incluir_todas,
        key="relatorio_pdf_areas"
    )
    areas_escolhidas = AREAS_RELATORIOS if incluir_todas else areas_pdf

    if st.button(
        "Gerar PDF",
        icon=":material/picture_as_pdf:",
        type="primary",
        disabled=not areas_escolhidas,
        width="content",
        key="botao_gerar_relatorio_pdf"
    ):
        secoes_pdf = []
        for area in areas_escolhidas:
            if area == "Visão gerencial":
                secoes_pdf.append({
                    "titulo": area,
                    "linhas": [
                        {"Indicador": "Faturamento", "Valor": formatar_moeda(resumo["faturamento"])},
                        {"Indicador": "Vendas ativas", "Valor": resumo["numero_vendas"]},
                        {"Indicador": "Unidades vendidas", "Valor": resumo["quantidade"]},
                        {"Indicador": "Recebimentos no período", "Valor": formatar_moeda(resumo["recebido_periodo"])},
                        {"Indicador": "Despesas no período", "Valor": formatar_moeda(resumo["despesas"])},
                        {"Indicador": "Resultado de caixa", "Valor": formatar_moeda(resumo["resultado_caixa"])},
                        {"Indicador": "Saldo atual a receber Mano Down", "Valor": formatar_moeda(resumo["pendente_atual"])}
                    ]
                })
            elif area == "Vendas":
                secoes_pdf.append({
                    "titulo": area,
                    "linhas": [
                        {
                            "Data": formatar_data_hora_brasilia(v.get("data_venda")),
                            "Cliente": dados["clientes_por_id"].get(v.get("cliente_id"), {}).get("nome", "Não identificado"),
                            "Canal": nome_canal_venda(v.get("canal")),
                            "Unidades": sum(int(i.get("quantidade") or 0) for i in v["_itens_relatorio"]),
                            "Faturamento": formatar_moeda(calcular_totais_venda(v["_itens_relatorio"], v.get("canal"))[0])
                        } for v in filtrados["vendas"]
                    ]
                })
            elif area == "Clientes":
                secoes_pdf.append({"titulo": area, "linhas": clientes_linhas})
            elif area == "Produtos":
                secoes_pdf.append({"titulo": area, "linhas": produtos_linhas})
            elif area == "Estoque":
                secoes_pdf.append({
                    "titulo": area,
                    "texto": "Posição calculada pelo histórico completo de movimentações; o período selecionado restringe apenas o histórico detalhado.",
                    "linhas": estoque
                })
                secoes_pdf.append({
                    "titulo": "Movimentações de estoque no período",
                    "linhas": [
                        {
                            "Data": formatar_data_movimentacao(m.get("data_movimentacao")),
                            "Produto": dados["produtos_por_id"].get(m.get("produto_id"), {}).get("nome", "Não identificado"),
                            "Tipo": nome_tipo_movimentacao(m.get("tipo")),
                            "Quantidade": m.get("quantidade", 0),
                            "Cliente": dados["clientes_por_id"].get(m.get("cliente_id"), {}).get("nome", "Estoque central"),
                            "Origem": m.get("origem", ""),
                            "Destino": m.get("destino", "")
                        } for m in filtrados["movimentacoes"]
                    ]
                })
            elif area == "Financeiro":
                despesas_categoria_pdf = {}
                for despesa in filtrados["despesas"]:
                    categoria = nome_categoria_despesa(despesa.get("categoria"))
                    despesas_categoria_pdf[categoria] = (
                        despesas_categoria_pdf.get(categoria, 0.0)
                        + _relatorio_valor(despesa.get("valor"))
                    )
                secoes_pdf.append({
                    "titulo": area,
                    "linhas": [
                        {"Indicador": "Faturamento", "Valor": formatar_moeda(resumo["faturamento"])},
                        {"Indicador": "Recebimentos no período", "Valor": formatar_moeda(resumo["recebido_periodo"])},
                        {"Indicador": "Despesas", "Valor": formatar_moeda(resumo["despesas"])},
                        {"Indicador": "Resultado de caixa", "Valor": formatar_moeda(resumo["resultado_caixa"])},
                        {"Indicador": "Saldo pendente atual Mano Down", "Valor": formatar_moeda(resumo["pendente_atual"])}
                    ]
                })
                secoes_pdf.append({
                    "titulo": "Despesas por categoria",
                    "linhas": [
                        {"Categoria": categoria, "Total": formatar_moeda(valor)}
                        for categoria, valor in sorted(
                            despesas_categoria_pdf.items(),
                            key=lambda item: item[1], reverse=True
                        )
                    ]
                })
            elif area == "Auditoria e controle":
                secoes_pdf.append({"titulo": area, "linhas": auditoria})

        filtros_texto = f"Cliente: {cliente_nome}; Produto: {produto_nome}; Canal: {canal_nome}"
        try:
            pdf = _relatorio_montar_pdf(
                "Relatório gerencial", periodo_texto, filtros_texto, secoes_pdf
            )
            st.download_button(
                "Baixar relatório PDF",
                icon=":material/download:",
                data=pdf,
                file_name=f"relatorio_gerencial_{hoje.strftime('%Y%m%d')}.pdf",
                mime="application/pdf", type="primary",
                key="download_relatorio_pdf"
            )
        except Exception as erro:
            st.error("Não foi possível gerar o PDF.")
            st.caption(str(erro))



# =====================================================
# APLICATIVO PRINCIPAL
# =====================================================

GRUPOS_NAVEGACAO = {
    "Visão geral": ["Visão geral"],
    "Cadastros e produtos": ["Clientes", "Produtos", "Produtos por cliente"],
    "Vendas e estoque": ["Vendas", "Estoque"],
    "Gestão": ["Financeiro", "Relatórios"],
    "Sistema": ["Dados e exclusões"]
}

ICONES_MODULOS = {
    "Visão geral": ":material/dashboard:",
    "Clientes": ":material/group:",
    "Produtos": ":material/inventory_2:",
    "Produtos por cliente": ":material/sell:",
    "Vendas": ":material/point_of_sale:",
    "Estoque": ":material/warehouse:",
    "Financeiro": ":material/payments:",
    "Relatórios": ":material/bar_chart:",
    "Dados e exclusões": ":material/warning:"
}

# Opções válidas de cada seção interna. Servem para inicializar a
# primeira entrada e para descartar valor antigo/inválido de sessão,
# sem forçar a seção inicial ao trocar de módulo: a última seção de
# cada módulo fica lembrada ("voltar para onde estava").
OPCOES_SECOES = {
    "secao_clientes": [
        "Lista de clientes", "Novo cliente",
        "Editar cliente", "Duplicar cliente",
    ],
    "secao_produtos": [
        "Lista de produtos", "Novo produto",
        "Editar produto", "Duplicar produto",
    ],
    "secao_produtos_cliente": [
        "Lista de associações", "Nova associação", "Editar associação",
    ],
    "secao_vendas": ["Lista de vendas", "Nova venda"],
    "secao_estoque": [
        "Saldos de estoque", "Nova movimentação",
        "Histórico de movimentações",
    ],
    "secao_financeiro": [
        "Visão geral", "Contas a receber", "Acertos Mano Down", "Despesas",
    ],
    "secao_acertos": ["Lista de acertos", "Novo acerto", "Editar acerto"],
    "secao_despesas": [
        "Lista de despesas", "Nova despesa", "Editar despesa",
    ],
    "secao_relatorios": AREAS_RELATORIOS,
    "secao_configuracoes": ["Dados e exclusões"],
}

SECOES_INICIAIS = {
    "Clientes": ("secao_clientes", "Lista de clientes"),
    "Produtos": ("secao_produtos", "Lista de produtos"),
    "Produtos por cliente": (
        "secao_produtos_cliente", "Lista de associações"
    ),
    "Vendas": ("secao_vendas", "Lista de vendas"),
    "Estoque": ("secao_estoque", "Saldos de estoque"),
    "Financeiro": ("secao_financeiro", "Visão geral"),
    "Relatórios": ("secao_relatorios", "Visão gerencial"),
    "Dados e exclusões": ("secao_configuracoes", "Dados e exclusões")
}


ESTILO_GLOBAL = """
<style>
/* Estrutura e tipografia */
[data-testid="stMainBlockContainer"] {
    max-width: 1200px;
    padding-top: 3.5rem;
    padding-bottom: 3rem;
}
[data-testid="stMain"] h1 {
    font-size: 1.75rem;
    font-weight: 700;
    letter-spacing: -0.02em;
    padding-bottom: 0.6rem;
}
[data-testid="stMain"] h2 { font-size: 1.25rem; font-weight: 650; }
[data-testid="stMain"] h3 { font-size: 1.1rem; font-weight: 650; }
[data-testid="stMain"] h4 { font-size: 1rem; font-weight: 650; }

/* Cartões */
[class*="st-key-gc_card_"] {
    border-radius: 12px;
}

/* Indicadores */
[data-testid="stMetric"] {
    border: 1px solid rgba(128, 128, 128, 0.22);
    border-radius: 12px;
    padding: 0.9rem 1.1rem;
}
[data-testid="stMetricLabel"] p { font-size: 0.85rem; font-weight: 500; }
[data-testid="stMetricValue"] {
    font-size: clamp(1.35rem, 2vw, 1.75rem);
    font-weight: 700;
}
[class*="st-key-gc_card_"] [data-testid="stMetric"] {
    border: 0;
    padding: 0;
    background: transparent;
}

/* Botões: área de toque confortável */
[data-testid="stMain"] button[data-testid^="stBaseButton"] {
    min-height: 44px;
    font-weight: 550;
}
[data-testid="stMain"] [class*="st-key-mais_"] button,
[data-testid="stMain"] [class*="st-key-menos_"] button {
    min-width: 48px;
    font-size: 1.25rem;
}

/* Ações destrutivas: vermelho, nunca o azul da ação principal */
[data-testid="stMain"] [class*="st-key-gc_destrutivo_"] button {
    background: #B42318;
    border-color: #B42318;
    color: #FFFFFF;
}
[data-testid="stMain"] [class*="st-key-gc_destrutivo_"] button:hover:not(:disabled) {
    background: #912018;
    border-color: #912018;
    color: #FFFFFF;
}
[data-testid="stMain"] [class*="st-key-gc_destrutivo_"] button:disabled {
    background: #D92D20;
    border-color: #D92D20;
    color: #FFFFFF;
    opacity: 0.45;
}

/* Menu lateral */
section[data-testid="stSidebar"] [class*="st-key-nav_btn_"] button {
    justify-content: flex-start;
    min-height: 44px;
    padding: 0.35rem 0.75rem;
}
section[data-testid="stSidebar"] [class*="st-key-nav_btn_"] button > div {
    justify-content: flex-start;
}

/* Seções de cada módulo como abas */
div[class*="st-key-secao_"] [data-testid="stRadioGroup"] {
    flex-wrap: wrap;
    gap: 0.25rem;
    border-bottom: 1px solid rgba(128, 128, 128, 0.25);
}
div[class*="st-key-secao_"] label[data-testid="stRadioOption"] {
    min-height: 44px;
    align-items: center;
    box-sizing: border-box;
    padding: 0.6rem 0.9rem;
    margin: 0;
    border-bottom: 2px solid transparent;
    cursor: pointer;
}
div[class*="st-key-secao_"] label[data-testid="stRadioOption"] > div > div:first-child,
div[class*="st-key-venda_"] label[data-testid="stRadioOption"] > div > div:first-child {
    display: none;
}
div[class*="st-key-secao_"] label[data-selected="true"] {
    border-bottom-color: #2F5F91;
}
div[class*="st-key-secao_"] label[data-selected="true"] p { font-weight: 650; }

/* Canal, pagamento e modalidade como botões de escolha */
div[class*="st-key-venda_"] [data-testid="stRadioGroup"] {
    flex-wrap: wrap;
    gap: 0.5rem;
}
div[class*="st-key-venda_"] label[data-testid="stRadioOption"] {
    min-height: 44px;
    margin: 0;
    padding: 0.5rem 1rem;
    border: 1px solid rgba(128, 128, 128, 0.35);
    border-radius: 8px;
    align-items: center;
    cursor: pointer;
}
div[class*="st-key-venda_"] label[data-selected="true"] {
    border-color: #2F5F91;
    box-shadow: inset 0 0 0 1px #2F5F91;
    background: rgba(71, 118, 168, 0.12);
}
div[class*="st-key-venda_"] label[data-selected="true"] p { font-weight: 600; }

/* Divisores e espaçamentos */
[data-testid="stMain"] hr { margin: 0.25rem 0; }
section[data-testid="stSidebar"] [data-testid="stVerticalBlock"] { gap: 0.2rem; }
section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] { margin-top: 0.7rem; }
[class*="st-key-atalho_"] button p { white-space: normal; line-height: 1.2; }

[data-testid="stDataFrame"] { border-radius: 10px; overflow: hidden; }

@media (max-width: 768px) {
    /* Indicadores dois a dois, para o conteúdo aparecer antes. */
    [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) > [data-testid="stColumn"] {
        min-width: calc(50% - 0.5rem);
        flex: 1 1 calc(50% - 0.5rem);
    }
    [data-testid="stMetric"] { padding: 0.7rem 0.8rem; }
    /* Nova venda: um cartão de produto por linha no celular. */
    .st-key-gc_grade_produtos_venda [data-testid="stHorizontalBlock"]:has([class*="st-key-gc_card_"]) > [data-testid="stColumn"] {
        min-width: 100%;
        flex: 1 1 100%;
    }
    /* Relatórios: filtros dois a dois no celular. */
    [data-testid="stHorizontalBlock"]:has([class*="st-key-relatorio_cliente"]) > [data-testid="stColumn"] {
        min-width: calc(50% - 0.5rem);
        flex: 1 1 calc(50% - 0.5rem);
    }
    [data-testid="stMetricValue"] { font-size: 1.3rem; }
    [data-testid="stMainBlockContainer"] {
        padding-left: 1rem;
        padding-right: 1rem;
    }
}
</style>
"""

# Fundo branco dos cartões: só com o tema claro do config.toml ativo, para
# nunca deixar texto claro sobre fundo branco em um tema escuro.
ESTILO_CORES_CLARAS = """
<style>
[class*="st-key-gc_card_"], [data-testid="stMetric"], [data-testid="stForm"] {
    background: #FFFFFF;
}
[class*="st-key-gc_card_"] { border-color: #E4E7EC; }
[data-testid="stMetric"] { border-color: #E4E7EC; }
section[data-testid="stSidebar"] [class*="st-key-nav_btn_"] button[data-testid="stBaseButton-primary"] {
    background: #EAF1F8;
    border-color: #EAF1F8;
    color: #1F4268;
}
</style>
"""


def aplicar_cores_do_tema():
    if st.get_option("theme.base") == "light":
        st.markdown(ESTILO_CORES_CLARAS, unsafe_allow_html=True)


def tela_principal():

    st.markdown(ESTILO_GLOBAL, unsafe_allow_html=True)

    # A navegação principal fica na barra lateral, que o próprio
    # Streamlit permite recolher e expandir conforme o espaço disponível.
    aplicar_cores_do_tema()
    st.sidebar.title("Gestão de Clientes")

    # Migra a seleção de sessões abertas antes da renomeação do grupo.
    if st.session_state.get("nav_grupo") == "Cadastros":
        st.session_state["nav_grupo"] = "Cadastros e produtos"
    chave_antiga_modulo = "nav_modulo_Cadastros"
    chave_nova_modulo = "nav_modulo_Cadastros e produtos"
    if chave_antiga_modulo in st.session_state and chave_nova_modulo not in st.session_state:
        st.session_state[chave_nova_modulo] = st.session_state[chave_antiga_modulo]

    # Migra sessões abertas antes de Configurações virar
    # "Dados e exclusões", para a página não cair em módulo inválido.
    if st.session_state.get("nav_modulo_Sistema") == "Configurações":
        st.session_state["nav_modulo_Sistema"] = "Dados e exclusões"
    if st.session_state.get("secao_configuracoes") == "Gerenciamento de dados":
        st.session_state["secao_configuracoes"] = "Dados e exclusões"

    grupo = st.session_state.get("nav_grupo")

    if grupo not in GRUPOS_NAVEGACAO:
        grupo = next(iter(GRUPOS_NAVEGACAO))

    modulos = GRUPOS_NAVEGACAO[grupo]
    pagina = st.session_state.get(f"nav_modulo_{grupo}")

    if pagina not in modulos:
        pagina = modulos[0]

    for nome_grupo, modulos_grupo in GRUPOS_NAVEGACAO.items():
        if nome_grupo != "Visão geral":
            st.sidebar.caption(nome_grupo.upper())

        for modulo in modulos_grupo:
            st.sidebar.button(
                modulo,
                key=f"nav_btn_{modulo}",
                icon=ICONES_MODULOS[modulo],
                type="primary" if modulo == pagina else "tertiary",
                width="stretch",
                on_click=ir_para_tela,
                args=(nome_grupo, modulo)
            )

    st.sidebar.divider()
    st.sidebar.text(st.session_state.usuario_email)
    if st.sidebar.button(
        "Sair da conta",
        icon=":material/logout:",
        width="stretch"
    ):
        try:
            supabase.auth.sign_out()
        finally:
            st.session_state.usuario_email = None
            st.rerun()

    pagina_anterior = st.session_state.get("pagina_anterior")

    if pagina != pagina_anterior:
        # Trocar de módulo mantém a última seção de cada módulo, mas
        # nunca mantém uma confirmação destrutiva armada: caixas
        # "Confirmo...", frases digitadas e confirmações abertas são
        # desarmadas antes de sair da tela.
        for chave in list(st.session_state.keys()):
            if (
                chave.startswith("ger_conf_")
                or chave.startswith("ger_frase_")
                or chave.startswith("confirmar_exclusao_")
                or chave.startswith("confirmacao_cancelamento_")
                or chave.endswith("_confirmacao")
                or chave == "acerto_confirma_diferenca"
            ):
                st.session_state.pop(chave, None)

        st.session_state["pagina_anterior"] = pagina

    # Primeira entrada ou valor antigo/inválido: seção inicial do
    # módulo. Valor válido fica como estava, mesmo trocando de módulo.
    for chave_secao, opcoes_secao in OPCOES_SECOES.items():
        if st.session_state.get(chave_secao) not in opcoes_secao:
            st.session_state[chave_secao] = opcoes_secao[0]

    # Atalhos: abrem uma seção específica do módulo de destino.
    destino = st.session_state.pop("destino_atalho", None)

    if destino:
        for chave, valor in destino.items():
            st.session_state[chave] = valor

    if pagina == "Visão geral":
        tela_inicio()

    elif pagina == "Clientes":
        modulo_clientes()

    elif pagina == "Produtos":
        modulo_produtos()

    elif pagina == "Produtos por cliente":
        modulo_produtos_cliente()

    elif pagina == "Vendas":
        modulo_vendas()

    elif pagina == "Estoque":
        modulo_estoque()

    elif pagina == "Financeiro":
        modulo_financeiro()

    elif pagina == "Relatórios":
        modulo_relatorios()

    elif pagina == "Dados e exclusões":
        modulo_dados_exclusoes()

    else:
        st.title(pagina)
        st.info(
            "Este módulo será implementado nas próximas etapas."
        )


# =====================================================
# CONTROLE DE ACESSO
# =====================================================

if st.session_state.usuario_email is None:
    tela_login()
else:
    tela_principal()
