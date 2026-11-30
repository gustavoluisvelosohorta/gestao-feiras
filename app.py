import streamlit as st
from supabase import create_client
from datetime import date, datetime, time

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

def buscar_feiras():
    resposta = (
        supabase.table("feiras")
        .select("*")
        .order("data_inicio", desc=True)
        .execute()
    )
    return resposta.data


def buscar_produtos():
    resposta = (
        supabase.table("produtos")
        .select("*")
        .order("nome")
        .execute()
    )
    return resposta.data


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
# LOGIN
# =====================================================

def tela_login():
    st.title("Gestão de Clientes")
    st.caption("Gestão simples, organizada e integrada.")
    st.divider()

    with st.container(border=True):
        st.subheader("Acesso ao sistema")

        with st.form("form_login"):
            email = st.text_input("E-mail")
            senha = st.text_input("Senha", type="password")
            entrar = st.form_submit_button(
                "Entrar",
                use_container_width=True
            )

        if entrar:
            if not email or not senha:
                st.warning("Informe o e-mail e a senha.")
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
# MÓDULO CLIENTES
# =====================================================

def modulo_feiras():

    secoes_antigas = {
        "Lista de feiras": "Lista de clientes",
        "Nova feira": "Novo cliente",
        "Editar feira": "Editar cliente"
    }

    secao_atual = st.session_state.get("secao_feiras")
    if secao_atual in secoes_antigas:
        st.session_state["secao_feiras"] = secoes_antigas[secao_atual]

    if st.session_state.get("limpar_nova_feira", False):
        for chave in [
            "nova_nome", "nova_local", "nova_inicio",
            "nova_fim", "nova_informar_fim", "nova_observacoes"
        ]:
            st.session_state.pop(chave, None)
        st.session_state.limpar_nova_feira = False

    if st.session_state.get("ir_lista_feiras", False):
        st.session_state["secao_feiras"] = "Lista de clientes"
        st.session_state.ir_lista_feiras = False

    mensagem = st.session_state.pop("mensagem_feiras", None)

    st.title("Clientes")
    st.caption(
        "Cadastre e acompanhe pessoas, empresas, restaurantes, "
        "eventos e outros clientes."
    )

    if mensagem:
        st.success(mensagem)

    try:
        feiras = buscar_feiras()
    except Exception as erro:
        st.error(f"Não foi possível carregar os clientes: {erro}")
        return

    hoje = date.today()
    total_feiras = len(feiras)
    feiras_futuras = sum(
        1 for feira in feiras
        if date.fromisoformat(feira["data_inicio"]) >= hoje
    )

    col1, col2 = st.columns(2)
    col1.metric("Total de clientes cadastrados", total_feiras)
    col2.metric("Clientes com início futuro", feiras_futuras)

    st.divider()

    secao = st.radio(
        "Área de trabalho",
        ["Lista de clientes", "Novo cliente", "Editar cliente"],
        horizontal=True,
        key="secao_feiras",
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
            "Local",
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
                "Data de término",
                value=data_inicio,
                format="DD/MM/YYYY",
                key="nova_fim",
                disabled=not informar_fim
            )
            data_fim = data_fim_input if informar_fim else None

        observacoes = st.text_area(
            "Observações",
            placeholder=(
                "Endereço completo, referências de localização "
                "ou outras informações..."
            ),
            key="nova_observacoes"
        )

        st.caption("* Campos obrigatórios")

        if st.button(
            "Salvar cliente",
            type="primary",
            use_container_width=True
        ):
            if not nome.strip():
                st.warning("Informe o nome do cliente.")
            elif data_fim and data_fim < data_inicio:
                st.warning(
                    "A data de término não pode ser anterior à data de início."
                )
            else:
                dados = {
                    "nome": nome.strip(),
                    "local": local.strip() or None,
                    "data_inicio": data_inicio.isoformat(),
                    "data_fim": data_fim.isoformat() if data_fim else None,
                    "observacoes": observacoes.strip() or None
                }

                try:
                    supabase.table("feiras").insert(dados).execute()
                    st.session_state.mensagem_feiras = (
                        "Cliente cadastrado com sucesso!"
                    )
                    st.session_state.limpar_nova_feira = True
                    st.session_state.ir_lista_feiras = True
                    st.rerun()
                except Exception as erro:
                    st.error(f"Erro ao cadastrar o cliente: {erro}")

    elif secao == "Lista de clientes":
        st.subheader("Clientes cadastrados")

        if not feiras:
            st.info("Nenhum cliente cadastrado até o momento.")
        else:
            busca = st.text_input(
                "Buscar cliente",
                placeholder="Digite o nome ou local..."
            )

            feiras_filtradas = [
                feira for feira in feiras
                if busca.lower() in (
                    (feira.get("nome") or "") + " " +
                    (feira.get("local") or "") + " " +
                    (feira.get("observacoes") or "")
                ).lower()
            ]

            st.caption(
                f"{len(feiras_filtradas)} cliente(s) encontrado(s)"
            )

            for feira in feiras_filtradas:
                with st.container(border=True):
                    st.markdown(f"**{feira['nome']}**")
                    col_local, col_inicio, col_fim = st.columns(3)

                    col_local.caption("Local")
                    col_local.write(feira.get("local") or "Não informado")

                    col_inicio.caption("Início")
                    col_inicio.write(formatar_data(feira["data_inicio"]))

                    col_fim.caption("Término")
                    col_fim.write(formatar_data(feira.get("data_fim")))

                    if feira.get("observacoes"):
                        st.caption(feira["observacoes"])

    elif secao == "Editar cliente":
        st.subheader("Editar informações do cliente")

        if not feiras:
            st.info("Cadastre um cliente para habilitar a edição.")
        else:
            feira_por_id = {feira["id"]: feira for feira in feiras}

            feira_id = st.selectbox(
                "Selecione o cliente",
                options=list(feira_por_id.keys()),
                format_func=lambda item_id: feira_por_id[item_id]["nome"]
            )

            feira = feira_por_id[feira_id]
            chave = str(feira_id)

            nome_editado = st.text_input(
                "Nome do cliente *",
                value=feira["nome"],
                key=f"editar_nome_{chave}"
            )

            local_editado = st.text_input(
                "Local",
                value=feira.get("local") or "",
                key=f"editar_local_{chave}"
            )

            col_inicio, col_fim, col_opcao = st.columns([1, 1, 1.2])

            with col_inicio:
                inicio_editado = st.date_input(
                    "Data de início *",
                    value=date.fromisoformat(feira["data_inicio"]),
                    format="DD/MM/YYYY",
                    key=f"editar_inicio_{chave}"
                )

            with col_opcao:
                possui_fim = st.checkbox(
                    "Informar data de término",
                    value=bool(feira.get("data_fim")),
                    key=f"editar_possui_fim_{chave}"
                )

            with col_fim:
                fim_existente = feira.get("data_fim")

                fim_input = st.date_input(
                    "Data de término",
                    value=(
                        date.fromisoformat(fim_existente)
                        if fim_existente
                        else date.fromisoformat(feira["data_inicio"])
                    ),
                    format="DD/MM/YYYY",
                    key=f"editar_fim_{chave}",
                    disabled=not possui_fim
                )

                fim_editado = fim_input if possui_fim else None

            observacoes_editadas = st.text_area(
                "Observações",
                value=feira.get("observacoes") or "",
                key=f"editar_observacoes_{chave}"
            )

            st.caption("* Campos obrigatórios")

            if st.button(
                "Salvar alterações",
                type="primary",
                use_container_width=True
            ):
                if not nome_editado.strip():
                    st.warning("Informe o nome do cliente.")
                elif fim_editado and fim_editado < inicio_editado:
                    st.warning(
                        "A data de término não pode ser anterior à data de início."
                    )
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
                            supabase.table("feiras")
                            .update(dados_atualizados)
                            .eq("id", feira_id)
                            .execute()
                        )

                        st.session_state.mensagem_feiras = (
                            "Alterações salvas com sucesso!"
                        )
                        st.session_state.ir_lista_feiras = True
                        st.rerun()

                    except Exception as erro:
                        st.error(f"Erro ao atualizar o cliente: {erro}")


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
        ["Lista de produtos", "Novo produto", "Editar produto"],
        horizontal=True,
        key="secao_produtos",
        label_visibility="collapsed"
    )

    st.divider()

    if secao == "Novo produto":
        st.subheader("Cadastrar novo produto")

        codigo = st.text_input(
            "Código",
            placeholder="Ex.: ST001",
            key="novo_produto_codigo"
        )

        nome = st.text_input(
            "Nome do produto *",
            placeholder="Ex.: Painel Descoberta",
            key="novo_produto_nome"
        )

        descricao = st.text_area(
            "Descrição",
            placeholder="Descreva brevemente o produto...",
            key="novo_produto_descricao"
        )

        ativo = st.checkbox(
            "Produto ativo",
            value=True,
            key="novo_produto_ativo"
        )

        st.caption("* Campos obrigatórios")

        if st.button(
            "Salvar produto",
            type="primary",
            use_container_width=True
        ):
            if not nome.strip():
                st.warning("Informe o nome do produto.")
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
                except Exception:
                    st.error(
                        "Não foi possível cadastrar o produto. "
                        "Verifique se o código já está sendo utilizado."
                    )

    elif secao == "Lista de produtos":
        st.subheader("Produtos cadastrados")

        if not produtos:
            st.info("Nenhum produto cadastrado até o momento.")
        else:
            busca = st.text_input(
                "Buscar produto",
                placeholder="Digite o nome, código ou descrição..."
            )

            produtos_filtrados = [
                produto for produto in produtos
                if busca.lower() in (
                    (produto.get("nome") or "") + " " +
                    (produto.get("codigo") or "") + " " +
                    (produto.get("descricao") or "")
                ).lower()
            ]

            st.caption(
                f"{len(produtos_filtrados)} produto(s) encontrado(s)"
            )

            for produto in produtos_filtrados:
                with st.container(border=True):
                    col_info, col_status = st.columns([4, 1])

                    with col_info:
                        st.markdown(f"**{produto['nome']}**")

                        if produto.get("codigo"):
                            st.caption(f"Código: {produto['codigo']}")

                        if produto.get("descricao"):
                            st.write(produto["descricao"])

                    with col_status:
                        if produto.get("ativo", True):
                            st.success("Ativo")
                        else:
                            st.caption("Inativo")

    elif secao == "Editar produto":
        st.subheader("Editar informações do produto")

        if not produtos:
            st.info("Cadastre um produto para habilitar a edição.")
        else:
            produto_por_id = {
                produto["id"]: produto for produto in produtos
            }

            produto_id = st.selectbox(
                "Selecione o produto",
                options=list(produto_por_id.keys()),
                format_func=lambda item_id: (
                    produto_por_id[item_id]["nome"] +
                    (
                        f" ({produto_por_id[item_id]['codigo']})"
                        if produto_por_id[item_id].get("codigo")
                        else ""
                    )
                )
            )

            produto = produto_por_id[produto_id]
            chave = str(produto_id)

            codigo_editado = st.text_input(
                "Código",
                value=produto.get("codigo") or "",
                key=f"editar_produto_codigo_{chave}"
            )

            nome_editado = st.text_input(
                "Nome do produto *",
                value=produto["nome"],
                key=f"editar_produto_nome_{chave}"
            )

            descricao_editada = st.text_area(
                "Descrição",
                value=produto.get("descricao") or "",
                key=f"editar_produto_descricao_{chave}"
            )

            ativo_editado = st.checkbox(
                "Produto ativo",
                value=produto.get("ativo", True),
                key=f"editar_produto_ativo_{chave}"
            )

            st.caption("* Campos obrigatórios")

            if st.button(
                "Salvar alterações",
                type="primary",
                use_container_width=True
            ):
                if not nome_editado.strip():
                    st.warning("Informe o nome do produto.")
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

                    except Exception:
                        st.error(
                            "Não foi possível atualizar o produto. "
                            "Verifique se o código já está sendo utilizado."
                        )


# =====================================================
# MÓDULO PRODUTOS POR CLIENTE
# =====================================================

def modulo_produtos_feira():

    if st.session_state.get("limpar_nova_associacao", False):
        for chave in [
            "pf_nova_feira", "pf_novo_produto", "pf_valor_base",
            "pf_percentual", "pf_preco_publico", "pf_quantidade",
            "pf_observacoes"
        ]:
            st.session_state.pop(chave, None)

        st.session_state.limpar_nova_associacao = False

    if st.session_state.get("ir_lista_associacoes", False):
        st.session_state["secao_produtos_feira"] = "Lista de associações"
        st.session_state.ir_lista_associacoes = False

    mensagem = st.session_state.pop("mensagem_produtos_feira", None)

    st.title("Produtos por cliente")
    st.caption(
        "Defina os produtos, preços e quantidades destinados a cada cliente."
    )

    if mensagem:
        st.success(mensagem)

    try:
        feiras = buscar_feiras()
        produtos = buscar_produtos()

        associacoes = (
            supabase.table("produtos_feira")
            .select("*")
            .execute()
            .data
        )

    except Exception as erro:
        st.error(f"Não foi possível carregar os dados: {erro}")
        return

    feiras_por_id = {f["id"]: f for f in feiras}
    produtos_por_id = {p["id"]: p for p in produtos}
    associacoes_por_id = {a["id"]: a for a in associacoes}

    feiras_ordenadas = sorted(
        feiras,
        key=lambda f: f["data_inicio"],
        reverse=True
    )

    col1, col2 = st.columns(2)
    col1.metric("Associações cadastradas", len(associacoes))

    col2.metric(
        "Clientes com produtos",
        len(set(a["feira_id"] for a in associacoes))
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
        key="secao_produtos_feira",
        label_visibility="collapsed"
    )

    st.divider()

    if secao == "Nova associação":
        st.subheader("Associar produto a um cliente")

        if not feiras:
            st.info("Cadastre um cliente antes de associar produtos.")
            return

        produtos_ativos = [
            p for p in produtos if p.get("ativo", True)
        ]

        if not produtos_ativos:
            st.info("Cadastre ou ative um produto antes de continuar.")
            return

        feira_id = st.selectbox(
            "Selecione o cliente *",
            options=[f["id"] for f in feiras_ordenadas],
            format_func=lambda item_id: feiras_por_id[item_id]["nome"],
            key="pf_nova_feira"
        )

        produtos_disponiveis = [
            p for p in produtos_ativos
            if not any(
                a["feira_id"] == feira_id
                and a["produto_id"] == p["id"]
                for a in associacoes
            )
        ]

        if not produtos_disponiveis:
            st.info(
                "Todos os produtos ativos já estão associados a este cliente."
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
                "Percentual de acréscimo (%)",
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
                "Quantidade levada",
                min_value=0,
                value=None,
                placeholder="Ex.: 10",
                step=1,
                key="pf_quantidade"
            )

        observacoes = st.text_area(
            "Observações",
            placeholder=(
                "Informações específicas deste produto para este cliente..."
            ),
            key="pf_observacoes"
        )

        st.caption("* Campos obrigatórios")
        st.caption(
            "A quantidade levada fica registrada como informação inicial. "
            "O saldo real será controlado no módulo Estoque."
        )

        if st.button(
            "Salvar associação",
            type="primary",
            use_container_width=True
        ):
            if valor_base is None or valor_base <= 0:
                st.warning("Informe um valor-base maior que zero.")
            elif preco_publico is None or preco_publico <= 0:
                st.warning("Informe um preço de venda maior que zero.")
            else:
                dados = {
                    "feira_id": feira_id,
                    "produto_id": produto_id,
                    "valor_base_unitario": valor_base,
                    "percentual_acrescimo": percentual,
                    "preco_venda_publico": preco_publico,
                    "quantidade_levada": int(quantidade or 0),
                    "observacoes": observacoes.strip() or None
                }

                try:
                    (
                        supabase.table("produtos_feira")
                        .insert(dados)
                        .execute()
                    )

                    st.session_state.mensagem_produtos_feira = (
                        "Produto associado ao cliente com sucesso!"
                    )
                    st.session_state.limpar_nova_associacao = True
                    st.session_state.ir_lista_associacoes = True
                    st.rerun()

                except Exception:
                    st.error(
                        "Não foi possível salvar a associação. "
                        "Verifique se o produto já está associado a este cliente."
                    )

    elif secao == "Lista de associações":
        st.subheader("Produtos associados aos clientes")

        if not associacoes:
            st.info("Ainda não existem produtos associados aos clientes.")
            return

        opcoes_feiras = ["TODAS"] + [
            f["id"] for f in feiras_ordenadas
        ]

        feira_filtro = st.selectbox(
            "Filtrar por cliente",
            options=opcoes_feiras,
            format_func=lambda item_id: (
                "Todos os clientes"
                if item_id == "TODAS"
                else feiras_por_id[item_id]["nome"]
            )
        )

        associacoes_filtradas = [
            a for a in associacoes
            if feira_filtro == "TODAS"
            or a["feira_id"] == feira_filtro
        ]

        busca = st.text_input(
            "Buscar produto",
            placeholder="Digite o nome do produto..."
        )

        if busca.strip():
            associacoes_filtradas = [
                a for a in associacoes_filtradas
                if busca.lower() in (
                    produtos_por_id.get(
                        a["produto_id"], {}
                    ).get("nome", "")
                ).lower()
            ]

        st.caption(
            f"{len(associacoes_filtradas)} associação(ões) encontrada(s)"
        )

        for associacao in associacoes_filtradas:
            produto = produtos_por_id.get(
                associacao["produto_id"], {}
            )
            feira = feiras_por_id.get(
                associacao["feira_id"], {}
            )

            with st.container(border=True):
                st.markdown(
                    f"**{produto.get('nome', 'Produto não encontrado')}**"
                )
                st.caption(
                    f"Cliente: {feira.get('nome', 'Não encontrado')}"
                )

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

    elif secao == "Editar associação":
        st.subheader("Editar produto associado ao cliente")

        if not associacoes:
            st.info("Não existem associações disponíveis para edição.")
            return

        associacao_id = st.selectbox(
            "Selecione a associação",
            options=list(associacoes_por_id.keys()),
            format_func=lambda item_id: (
                produtos_por_id.get(
                    associacoes_por_id[item_id]["produto_id"], {}
                ).get("nome", "Produto") +
                " — " +
                feiras_por_id.get(
                    associacoes_por_id[item_id]["feira_id"], {}
                ).get("nome", "Cliente")
            )
        )

        associacao = associacoes_por_id[associacao_id]
        chave = str(associacao_id)

        produto = produtos_por_id.get(
            associacao["produto_id"], {}
        )
        feira = feiras_por_id.get(
            associacao["feira_id"], {}
        )

        st.info(
            f"Produto: **{produto.get('nome', '')}**  \n"
            f"Cliente: **{feira.get('nome', '')}**"
        )

        valor_base_editado = st.number_input(
            "Valor-base unitário (R$) *",
            min_value=0.0,
            value=float(associacao["valor_base_unitario"]),
            step=0.50,
            format="%.2f",
            key=f"pf_editar_base_{chave}"
        )

        percentual_editado = st.number_input(
            "Percentual de acréscimo (%)",
            min_value=0.0,
            value=float(associacao.get("percentual_acrescimo") or 0),
            step=1.0,
            format="%.2f",
            key=f"pf_editar_percentual_{chave}"
        )

        preco_editado = st.number_input(
            "Preço de venda ao público (R$) *",
            min_value=0.0,
            value=float(associacao["preco_venda_publico"]),
            step=0.50,
            format="%.2f",
            key=f"pf_editar_preco_{chave}"
        )

        quantidade_editada = st.number_input(
            "Quantidade levada",
            min_value=0,
            value=int(associacao["quantidade_levada"]),
            step=1,
            key=f"pf_editar_quantidade_{chave}"
        )

        observacoes_editadas = st.text_area(
            "Observações",
            value=associacao.get("observacoes") or "",
            key=f"pf_editar_observacoes_{chave}"
        )

        st.caption("* Campos obrigatórios")
        st.caption(
            "A alteração desta quantidade não movimenta o estoque. "
            "O saldo real será controlado no módulo Estoque."
        )

        if st.button(
            "Salvar alterações",
            type="primary",
            use_container_width=True
        ):
            if valor_base_editado <= 0:
                st.warning("Informe um valor-base maior que zero.")
            elif preco_editado <= 0:
                st.warning("Informe um preço de venda maior que zero.")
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
                        supabase.table("produtos_feira")
                        .update(dados_atualizados)
                        .eq("id", associacao_id)
                        .execute()
                    )

                    st.session_state.mensagem_produtos_feira = (
                        "Alterações salvas com sucesso!"
                    )
                    st.session_state.ir_lista_associacoes = True
                    st.rerun()

                except Exception:
                    st.error(
                        "Não foi possível atualizar a associação. "
                        "Confira os dados e tente novamente."
                    )


# =====================================================
# FUNÇÕES DE ESTOQUE
# =====================================================

def buscar_movimentacoes_estoque():
    resposta = (
        supabase.table("movimentacoes_estoque")
        .select("*")
        .order("data_movimentacao", desc=True)
        .execute()
    )
    return resposta.data


def calcular_saldo_estoque(
    movimentacoes,
    produto_id,
    local,
    feira_id=None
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

        elif local == "FEIRA":
            if movimento.get("feira_id") != feira_id:
                continue

            if movimento["destino"] == "FEIRA":
                saldo += int(movimento["quantidade"])

            if movimento["origem"] == "FEIRA":
                saldo -= int(movimento["quantidade"])

    return saldo


def nome_tipo_movimentacao(tipo):
    nomes = {
        "ENTRADA": "Entrada no estoque central",
        "ENVIO_FEIRA": "Envio para cliente",
        "RETORNO_FEIRA": "Retorno ao estoque central",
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
            "estoque_feira_envio",
            "estoque_feira_retorno",
            "estoque_feira_saida",
            "estoque_feira_ajuste_entrada",
            "estoque_feira_ajuste_saida",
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
        feiras = buscar_feiras()
        movimentacoes = buscar_movimentacoes_estoque()

    except Exception as erro:
        st.error(f"Não foi possível carregar os dados do estoque: {erro}")
        return

    produtos_por_id = {p["id"]: p for p in produtos}
    feiras_por_id = {f["id"]: f for f in feiras}

    produtos_ativos = [
        p for p in produtos if p.get("ativo", True)
    ]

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

    col1, col2, col3 = st.columns(3)

    col1.metric("Produtos cadastrados", len(produtos))
    col2.metric("Produtos com saldo central", produtos_com_saldo)
    col3.metric("Unidades no estoque central", unidades_central)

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
            st.subheader("Estoque central")

            busca = st.text_input(
                "Buscar produto",
                placeholder="Digite o nome do produto..."
            )

            produtos_filtrados = [
                p for p in produtos
                if busca.lower() in p["nome"].lower()
            ]

            if not produtos_filtrados:
                st.info("Nenhum produto encontrado.")
            else:
                for produto in produtos_filtrados:
                    saldo = calcular_saldo_estoque(
                        movimentacoes,
                        produto["id"],
                        "CENTRAL"
                    )

                    with st.container(border=True):
                        st.markdown(f"**{produto['nome']}**")

                        col_saldo, col_status = st.columns(2)

                        col_saldo.caption("Saldo no estoque central")
                        col_saldo.write(f"{saldo} unidade(s)")

                        col_status.caption("Situação")

                        if saldo > 0:
                            col_status.success("Com estoque")
                        elif saldo == 0:
                            col_status.info("Sem estoque")
                        else:
                            col_status.error(
                                "Saldo negativo — verificar"
                            )

        else:
            st.subheader("Estoque por cliente")

            if not feiras:
                st.info("Cadastre um cliente para consultar os saldos.")
            else:
                feira_consulta_id = st.selectbox(
                    "Selecione o cliente",
                    options=[f["id"] for f in feiras],
                    format_func=lambda item_id: feiras_por_id[item_id]["nome"],
                    key="estoque_feira_consulta"
                )

                produtos_com_movimento = [
                    p for p in produtos
                    if any(
                        m.get("produto_id") == p["id"]
                        and m.get("feira_id") == feira_consulta_id
                        for m in movimentacoes
                    )
                ]

                if not produtos_com_movimento:
                    st.info(
                        "Ainda não existem movimentações de estoque "
                        "para este cliente."
                    )
                else:
                    for produto in produtos_com_movimento:
                        saldo = calcular_saldo_estoque(
                            movimentacoes,
                            produto["id"],
                            "FEIRA",
                            feira_consulta_id
                        )

                        with st.container(border=True):
                            st.markdown(f"**{produto['nome']}**")
                            st.caption(
                                "Cliente: "
                                + feiras_por_id[feira_consulta_id]["nome"]
                            )

                            col_saldo, col_status = st.columns(2)

                            col_saldo.caption(
                                "Saldo disponível no cliente"
                            )
                            col_saldo.write(f"{saldo} unidade(s)")

                            col_status.caption("Situação")

                            if saldo > 0:
                                col_status.success("Com estoque")
                            elif saldo == 0:
                                col_status.info("Sem estoque")
                            else:
                                col_status.error(
                                    "Saldo negativo — verificar"
                                )

    elif secao == "Nova movimentação":
        st.subheader("Registrar movimentação")

        if not produtos_ativos:
            st.info(
                "Cadastre ou ative um produto antes de movimentar o estoque."
            )
            return

        operacao = st.selectbox(
            "Tipo de operação",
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

        feira_id = None
        tipo = None
        origem = None
        destino = None

        if operacao == "Entrada no estoque central":
            tipo = "ENTRADA"
            origem = "EXTERNO"
            destino = "CENTRAL"

        elif operacao == "Enviar produtos para um cliente":
            tipo = "ENVIO_FEIRA"
            origem = "CENTRAL"
            destino = "FEIRA"

            if not feiras:
                st.warning(
                    "Cadastre um cliente antes de registrar um envio."
                )
                return

            feira_id = st.selectbox(
                "Cliente de destino *",
                options=[f["id"] for f in feiras],
                format_func=lambda item_id: feiras_por_id[item_id]["nome"],
                key="estoque_feira_envio"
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
            tipo = "RETORNO_FEIRA"
            origem = "FEIRA"
            destino = "CENTRAL"

            if not feiras:
                st.warning(
                    "Cadastre um cliente antes de registrar um retorno."
                )
                return

            feira_id = st.selectbox(
                "Cliente de origem *",
                options=[f["id"] for f in feiras],
                format_func=lambda item_id: feiras_por_id[item_id]["nome"],
                key="estoque_feira_retorno"
            )

            saldo_disponivel = calcular_saldo_estoque(
                movimentacoes,
                produto_id,
                "FEIRA",
                feira_id
            )

            st.caption(
                f"Saldo atual deste produto no cliente: "
                f"{saldo_disponivel} unidade(s)"
            )

        elif operacao == "Registrar perda ou outra saída":
            tipo_saida = st.selectbox(
                "Motivo da saída",
                ["Perda", "Outra saída"]
            )

            tipo = (
                "PERDA" if tipo_saida == "Perda"
                else "OUTRA_SAIDA"
            )

            local_saida = st.radio(
                "Local de origem",
                ["Estoque central", "Estoque de um cliente"],
                horizontal=True
            )

            if local_saida == "Estoque central":
                origem = "CENTRAL"
                destino = "EXTERNO"
            else:
                origem = "FEIRA"
                destino = "EXTERNO"

                if not feiras:
                    st.warning(
                        "Cadastre um cliente antes de registrar a saída."
                    )
                    return

                feira_id = st.selectbox(
                    "Cliente de origem *",
                    options=[f["id"] for f in feiras],
                    format_func=lambda item_id: feiras_por_id[item_id]["nome"],
                    key="estoque_feira_saida"
                )

            saldo_disponivel = calcular_saldo_estoque(
                movimentacoes,
                produto_id,
                "CENTRAL" if origem == "CENTRAL" else "FEIRA",
                feira_id
            )

            st.caption(
                f"Saldo disponível na origem: "
                f"{saldo_disponivel} unidade(s)"
            )

        elif operacao == "Ajuste de entrada":
            tipo = "AJUSTE_ENTRADA"
            origem = "EXTERNO"

            local_ajuste = st.radio(
                "Local que receberá o ajuste",
                ["Estoque central", "Estoque de um cliente"],
                horizontal=True
            )

            if local_ajuste == "Estoque central":
                destino = "CENTRAL"
            else:
                destino = "FEIRA"

                if not feiras:
                    st.warning(
                        "Cadastre um cliente antes de registrar o ajuste."
                    )
                    return

                feira_id = st.selectbox(
                    "Cliente que receberá o ajuste *",
                    options=[f["id"] for f in feiras],
                    format_func=lambda item_id: feiras_por_id[item_id]["nome"],
                    key="estoque_feira_ajuste_entrada"
                )

        elif operacao == "Ajuste de saída":
            tipo = "AJUSTE_SAIDA"
            destino = "EXTERNO"

            local_ajuste = st.radio(
                "Local de origem do ajuste",
                ["Estoque central", "Estoque de um cliente"],
                horizontal=True
            )

            if local_ajuste == "Estoque central":
                origem = "CENTRAL"
            else:
                origem = "FEIRA"

                if not feiras:
                    st.warning(
                        "Cadastre um cliente antes de registrar o ajuste."
                    )
                    return

                feira_id = st.selectbox(
                    "Cliente de origem *",
                    options=[f["id"] for f in feiras],
                    format_func=lambda item_id: feiras_por_id[item_id]["nome"],
                    key="estoque_feira_ajuste_saida"
                )

        col_qtd, col_data = st.columns(2)

        with col_qtd:
            quantidade = st.number_input(
                "Quantidade *",
                min_value=1,
                value=1,
                step=1,
                key="estoque_quantidade"
            )

        with col_data:
            data_movimentacao = st.date_input(
                "Data da movimentação",
                value=date.today(),
                format="DD/MM/YYYY",
                key="estoque_data"
            )

        observacoes = st.text_area(
            "Observações",
            placeholder=(
                "Informações complementares sobre esta movimentação..."
            ),
            key="estoque_observacoes"
        )

        st.caption(
            "As vendas e os estornos de vendas são registrados "
            "automaticamente pelo sistema. Não é necessário lançá-los "
            "manualmente aqui."
        )

        if st.button(
            "Registrar movimentação",
            type="primary",
            use_container_width=True
        ):
            if quantidade <= 0:
                st.warning("Informe uma quantidade maior que zero.")
            else:
                dados = {
                    "produto_id": produto_id,
                    "feira_id": feira_id,
                    "tipo": tipo,
                    "quantidade": int(quantidade),
                    "data_movimentacao": datetime.combine(
                        data_movimentacao,
                        time.min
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
            st.info("Nenhuma movimentação registrada até o momento.")
            return

        col_filtro1, col_filtro2 = st.columns(2)

        with col_filtro1:
            filtro_produto = st.selectbox(
                "Filtrar por produto",
                options=["TODOS"] + list(produtos_por_id.keys()),
                format_func=lambda item_id: (
                    "Todos os produtos"
                    if item_id == "TODOS"
                    else produtos_por_id[item_id]["nome"]
                )
            )

        with col_filtro2:
            filtro_tipo = st.selectbox(
                "Filtrar por operação",
                options=[
                    "TODAS",
                    "ENTRADA",
                    "ENVIO_FEIRA",
                    "RETORNO_FEIRA",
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
                )
            )

        movimentacoes_filtradas = movimentacoes

        if filtro_produto != "TODOS":
            movimentacoes_filtradas = [
                m for m in movimentacoes_filtradas
                if m["produto_id"] == filtro_produto
            ]

        if filtro_tipo != "TODAS":
            movimentacoes_filtradas = [
                m for m in movimentacoes_filtradas
                if m["tipo"] == filtro_tipo
            ]

        st.caption(
            f"{len(movimentacoes_filtradas)} movimentação(ões) encontrada(s)"
        )

        for movimento in movimentacoes_filtradas:
            produto = produtos_por_id.get(
                movimento["produto_id"], {}
            )

            feira = feiras_por_id.get(
                movimento.get("feira_id"), {}
            )

            data_texto = "Data não informada"

            if movimento.get("data_movimentacao"):
                try:
                    data_texto = datetime.fromisoformat(
                        movimento["data_movimentacao"].replace(
                            "Z", "+00:00"
                        )
                    ).strftime("%d/%m/%Y")
                except Exception:
                    data_texto = movimento["data_movimentacao"]

            with st.container(border=True):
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

                if movimento.get("feira_id"):
                    col_local.write(
                        feira.get("nome", "Cliente não encontrado")
                    )
                else:
                    col_local.write("Estoque central")

                nomes_locais = {
                    "CENTRAL": "Estoque central",
                    "FEIRA": "Cliente",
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


# =====================================================
# FUNÇÕES DE VENDAS
# =====================================================

def buscar_vendas():
    resposta = (
        supabase.table("vendas")
        .select("*")
        .order("data_venda", desc=True)
        .execute()
    )
    return resposta.data


def buscar_itens_venda():
    resposta = (
        supabase.table("itens_venda")
        .select("*")
        .execute()
    )
    return resposta.data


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

    return total_praticado, valor_receberimport streamlit as st
from supabase import create_client
from datetime import date, datetime, time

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

def buscar_feiras():
    resposta = (
        supabase.table("feiras")
        .select("*")
        .order("data_inicio", desc=True)
        .execute()
    )
    return resposta.data


def buscar_produtos():
    resposta = (
        supabase.table("produtos")
        .select("*")
        .order("nome")
        .execute()
    )
    return resposta.data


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
# LOGIN
# =====================================================

def tela_login():
    st.title("Gestão de Clientes")
    st.caption("Gestão simples, organizada e integrada.")
    st.divider()

    with st.container(border=True):
        st.subheader("Acesso ao sistema")

        with st.form("form_login"):
            email = st.text_input("E-mail")
            senha = st.text_input("Senha", type="password")
            entrar = st.form_submit_button(
                "Entrar",
                use_container_width=True
            )

        if entrar:
            if not email or not senha:
                st.warning("Informe o e-mail e a senha.")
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
# MÓDULO CLIENTES
# =====================================================

def modulo_feiras():

    secoes_antigas = {
        "Lista de feiras": "Lista de clientes",
        "Nova feira": "Novo cliente",
        "Editar feira": "Editar cliente"
    }

    secao_atual = st.session_state.get("secao_feiras")
    if secao_atual in secoes_antigas:
        st.session_state["secao_feiras"] = secoes_antigas[secao_atual]

    if st.session_state.get("limpar_nova_feira", False):
        for chave in [
            "nova_nome", "nova_local", "nova_inicio",
            "nova_fim", "nova_informar_fim", "nova_observacoes"
        ]:
            st.session_state.pop(chave, None)
        st.session_state.limpar_nova_feira = False

    if st.session_state.get("ir_lista_feiras", False):
        st.session_state["secao_feiras"] = "Lista de clientes"
        st.session_state.ir_lista_feiras = False

    mensagem = st.session_state.pop("mensagem_feiras", None)

    st.title("Clientes")
    st.caption(
        "Cadastre e acompanhe pessoas, empresas, restaurantes, "
        "eventos e outros clientes."
    )

    if mensagem:
        st.success(mensagem)

    try:
        feiras = buscar_feiras()
    except Exception as erro:
        st.error(f"Não foi possível carregar os clientes: {erro}")
        return

    hoje = date.today()
    total_feiras = len(feiras)
    feiras_futuras = sum(
        1 for feira in feiras
        if date.fromisoformat(feira["data_inicio"]) >= hoje
    )

    col1, col2 = st.columns(2)
    col1.metric("Total de clientes cadastrados", total_feiras)
    col2.metric("Clientes com início futuro", feiras_futuras)

    st.divider()

    secao = st.radio(
        "Área de trabalho",
        ["Lista de clientes", "Novo cliente", "Editar cliente"],
        horizontal=True,
        key="secao_feiras",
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
            "Local",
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
                "Data de término",
                value=data_inicio,
                format="DD/MM/YYYY",
                key="nova_fim",
                disabled=not informar_fim
            )
            data_fim = data_fim_input if informar_fim else None

        observacoes = st.text_area(
            "Observações",
            placeholder=(
                "Endereço completo, referências de localização "
                "ou outras informações..."
            ),
            key="nova_observacoes"
        )

        st.caption("* Campos obrigatórios")

        if st.button(
            "Salvar cliente",
            type="primary",
            use_container_width=True
        ):
            if not nome.strip():
                st.warning("Informe o nome do cliente.")
            elif data_fim and data_fim < data_inicio:
                st.warning(
                    "A data de término não pode ser anterior à data de início."
                )
            else:
                dados = {
                    "nome": nome.strip(),
                    "local": local.strip() or None,
                    "data_inicio": data_inicio.isoformat(),
                    "data_fim": data_fim.isoformat() if data_fim else None,
                    "observacoes": observacoes.strip() or None
                }

                try:
                    supabase.table("feiras").insert(dados).execute()
                    st.session_state.mensagem_feiras = (
                        "Cliente cadastrado com sucesso!"
                    )
                    st.session_state.limpar_nova_feira = True
                    st.session_state.ir_lista_feiras = True
                    st.rerun()
                except Exception as erro:
                    st.error(f"Erro ao cadastrar o cliente: {erro}")

    elif secao == "Lista de clientes":
        st.subheader("Clientes cadastrados")

        if not feiras:
            st.info("Nenhum cliente cadastrado até o momento.")
        else:
            busca = st.text_input(
                "Buscar cliente",
                placeholder="Digite o nome ou local..."
            )

            feiras_filtradas = [
                feira for feira in feiras
                if busca.lower() in (
                    (feira.get("nome") or "") + " " +
                    (feira.get("local") or "") + " " +
                    (feira.get("observacoes") or "")
                ).lower()
            ]

            st.caption(
                f"{len(feiras_filtradas)} cliente(s) encontrado(s)"
            )

            for feira in feiras_filtradas:
                with st.container(border=True):
                    st.markdown(f"**{feira['nome']}**")
                    col_local, col_inicio, col_fim = st.columns(3)

                    col_local.caption("Local")
                    col_local.write(feira.get("local") or "Não informado")

                    col_inicio.caption("Início")
                    col_inicio.write(formatar_data(feira["data_inicio"]))

                    col_fim.caption("Término")
                    col_fim.write(formatar_data(feira.get("data_fim")))

                    if feira.get("observacoes"):
                        st.caption(feira["observacoes"])

    elif secao == "Editar cliente":
        st.subheader("Editar informações do cliente")

        if not feiras:
            st.info("Cadastre um cliente para habilitar a edição.")
        else:
            feira_por_id = {feira["id"]: feira for feira in feiras}

            feira_id = st.selectbox(
                "Selecione o cliente",
                options=list(feira_por_id.keys()),
                format_func=lambda item_id: feira_por_id[item_id]["nome"]
            )

            feira = feira_por_id[feira_id]
            chave = str(feira_id)

            nome_editado = st.text_input(
                "Nome do cliente *",
                value=feira["nome"],
                key=f"editar_nome_{chave}"
            )

            local_editado = st.text_input(
                "Local",
                value=feira.get("local") or "",
                key=f"editar_local_{chave}"
            )

            col_inicio, col_fim, col_opcao = st.columns([1, 1, 1.2])

            with col_inicio:
                inicio_editado = st.date_input(
                    "Data de início *",
                    value=date.fromisoformat(feira["data_inicio"]),
                    format="DD/MM/YYYY",
                    key=f"editar_inicio_{chave}"
                )

            with col_opcao:
                possui_fim = st.checkbox(
                    "Informar data de término",
                    value=bool(feira.get("data_fim")),
                    key=f"editar_possui_fim_{chave}"
                )

            with col_fim:
                fim_existente = feira.get("data_fim")

                fim_input = st.date_input(
                    "Data de término",
                    value=(
                        date.fromisoformat(fim_existente)
                        if fim_existente
                        else date.fromisoformat(feira["data_inicio"])
                    ),
                    format="DD/MM/YYYY",
                    key=f"editar_fim_{chave}",
                    disabled=not possui_fim
                )

                fim_editado = fim_input if possui_fim else None

            observacoes_editadas = st.text_area(
                "Observações",
                value=feira.get("observacoes") or "",
                key=f"editar_observacoes_{chave}"
            )

            st.caption("* Campos obrigatórios")

            if st.button(
                "Salvar alterações",
                type="primary",
                use_container_width=True
            ):
                if not nome_editado.strip():
                    st.warning("Informe o nome do cliente.")
                elif fim_editado and fim_editado < inicio_editado:
                    st.warning(
                        "A data de término não pode ser anterior à data de início."
                    )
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
                            supabase.table("feiras")
                            .update(dados_atualizados)
                            .eq("id", feira_id)
                            .execute()
                        )

                        st.session_state.mensagem_feiras = (
                            "Alterações salvas com sucesso!"
                        )
                        st.session_state.ir_lista_feiras = True
                        st.rerun()

                    except Exception as erro:
                        st.error(f"Erro ao atualizar o cliente: {erro}")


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
        ["Lista de produtos", "Novo produto", "Editar produto"],
        horizontal=True,
        key="secao_produtos",
        label_visibility="collapsed"
    )

    st.divider()

    if secao == "Novo produto":
        st.subheader("Cadastrar novo produto")

        codigo = st.text_input(
            "Código",
            placeholder="Ex.: ST001",
            key="novo_produto_codigo"
        )

        nome = st.text_input(
            "Nome do produto *",
            placeholder="Ex.: Painel Descoberta",
            key="novo_produto_nome"
        )

        descricao = st.text_area(
            "Descrição",
            placeholder="Descreva brevemente o produto...",
            key="novo_produto_descricao"
        )

        ativo = st.checkbox(
            "Produto ativo",
            value=True,
            key="novo_produto_ativo"
        )

        st.caption("* Campos obrigatórios")

        if st.button(
            "Salvar produto",
            type="primary",
            use_container_width=True
        ):
            if not nome.strip():
                st.warning("Informe o nome do produto.")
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
                except Exception:
                    st.error(
                        "Não foi possível cadastrar o produto. "
                        "Verifique se o código já está sendo utilizado."
                    )

    elif secao == "Lista de produtos":
        st.subheader("Produtos cadastrados")

        if not produtos:
            st.info("Nenhum produto cadastrado até o momento.")
        else:
            busca = st.text_input(
                "Buscar produto",
                placeholder="Digite o nome, código ou descrição..."
            )

            produtos_filtrados = [
                produto for produto in produtos
                if busca.lower() in (
                    (produto.get("nome") or "") + " " +
                    (produto.get("codigo") or "") + " " +
                    (produto.get("descricao") or "")
                ).lower()
            ]

            st.caption(
                f"{len(produtos_filtrados)} produto(s) encontrado(s)"
            )

            for produto in produtos_filtrados:
                with st.container(border=True):
                    col_info, col_status = st.columns([4, 1])

                    with col_info:
                        st.markdown(f"**{produto['nome']}**")

                        if produto.get("codigo"):
                            st.caption(f"Código: {produto['codigo']}")

                        if produto.get("descricao"):
                            st.write(produto["descricao"])

                    with col_status:
                        if produto.get("ativo", True):
                            st.success("Ativo")
                        else:
                            st.caption("Inativo")

    elif secao == "Editar produto":
        st.subheader("Editar informações do produto")

        if not produtos:
            st.info("Cadastre um produto para habilitar a edição.")
        else:
            produto_por_id = {
                produto["id"]: produto for produto in produtos
            }

            produto_id = st.selectbox(
                "Selecione o produto",
                options=list(produto_por_id.keys()),
                format_func=lambda item_id: (
                    produto_por_id[item_id]["nome"] +
                    (
                        f" ({produto_por_id[item_id]['codigo']})"
                        if produto_por_id[item_id].get("codigo")
                        else ""
                    )
                )
            )

            produto = produto_por_id[produto_id]
            chave = str(produto_id)

            codigo_editado = st.text_input(
                "Código",
                value=produto.get("codigo") or "",
                key=f"editar_produto_codigo_{chave}"
            )

            nome_editado = st.text_input(
                "Nome do produto *",
                value=produto["nome"],
                key=f"editar_produto_nome_{chave}"
            )

            descricao_editada = st.text_area(
                "Descrição",
                value=produto.get("descricao") or "",
                key=f"editar_produto_descricao_{chave}"
            )

            ativo_editado = st.checkbox(
                "Produto ativo",
                value=produto.get("ativo", True),
                key=f"editar_produto_ativo_{chave}"
            )

            st.caption("* Campos obrigatórios")

            if st.button(
                "Salvar alterações",
                type="primary",
                use_container_width=True
            ):
                if not nome_editado.strip():
                    st.warning("Informe o nome do produto.")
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

                    except Exception:
                        st.error(
                            "Não foi possível atualizar o produto. "
                            "Verifique se o código já está sendo utilizado."
                        )


# =====================================================
# MÓDULO PRODUTOS POR CLIENTE
# =====================================================

def modulo_produtos_feira():

    if st.session_state.get("limpar_nova_associacao", False):
        for chave in [
            "pf_nova_feira", "pf_novo_produto", "pf_valor_base",
            "pf_percentual", "pf_preco_publico", "pf_quantidade",
            "pf_observacoes"
        ]:
            st.session_state.pop(chave, None)

        st.session_state.limpar_nova_associacao = False

    if st.session_state.get("ir_lista_associacoes", False):
        st.session_state["secao_produtos_feira"] = "Lista de associações"
        st.session_state.ir_lista_associacoes = False

    mensagem = st.session_state.pop("mensagem_produtos_feira", None)

    st.title("Produtos por cliente")
    st.caption(
        "Defina os produtos, preços e quantidades destinados a cada cliente."
    )

    if mensagem:
        st.success(mensagem)

    try:
        feiras = buscar_feiras()
        produtos = buscar_produtos()

        associacoes = (
            supabase.table("produtos_feira")
            .select("*")
            .execute()
            .data
        )

    except Exception as erro:
        st.error(f"Não foi possível carregar os dados: {erro}")
        return

    feiras_por_id = {f["id"]: f for f in feiras}
    produtos_por_id = {p["id"]: p for p in produtos}
    associacoes_por_id = {a["id"]: a for a in associacoes}

    feiras_ordenadas = sorted(
        feiras,
        key=lambda f: f["data_inicio"],
        reverse=True
    )

    col1, col2 = st.columns(2)
    col1.metric("Associações cadastradas", len(associacoes))

    col2.metric(
        "Clientes com produtos",
        len(set(a["feira_id"] for a in associacoes))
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
        key="secao_produtos_feira",
        label_visibility="collapsed"
    )

    st.divider()

    if secao == "Nova associação":
        st.subheader("Associar produto a um cliente")

        if not feiras:
            st.info("Cadastre um cliente antes de associar produtos.")
            return

        produtos_ativos = [
            p for p in produtos if p.get("ativo", True)
        ]

        if not produtos_ativos:
            st.info("Cadastre ou ative um produto antes de continuar.")
            return

        feira_id = st.selectbox(
            "Selecione o cliente *",
            options=[f["id"] for f in feiras_ordenadas],
            format_func=lambda item_id: feiras_por_id[item_id]["nome"],
            key="pf_nova_feira"
        )

        produtos_disponiveis = [
            p for p in produtos_ativos
            if not any(
                a["feira_id"] == feira_id
                and a["produto_id"] == p["id"]
                for a in associacoes
            )
        ]

        if not produtos_disponiveis:
            st.info(
                "Todos os produtos ativos já estão associados a este cliente."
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
                "Percentual de acréscimo (%)",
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
                "Quantidade levada",
                min_value=0,
                value=None,
                placeholder="Ex.: 10",
                step=1,
                key="pf_quantidade"
            )

        observacoes = st.text_area(
            "Observações",
            placeholder=(
                "Informações específicas deste produto para este cliente..."
            ),
            key="pf_observacoes"
        )

        st.caption("* Campos obrigatórios")
        st.caption(
            "A quantidade levada fica registrada como informação inicial. "
            "O saldo real será controlado no módulo Estoque."
        )

        if st.button(
            "Salvar associação",
            type="primary",
            use_container_width=True
        ):
            if valor_base is None or valor_base <= 0:
                st.warning("Informe um valor-base maior que zero.")
            elif preco_publico is None or preco_publico <= 0:
                st.warning("Informe um preço de venda maior que zero.")
            else:
                dados = {
                    "feira_id": feira_id,
                    "produto_id": produto_id,
                    "valor_base_unitario": valor_base,
                    "percentual_acrescimo": percentual,
                    "preco_venda_publico": preco_publico,
                    "quantidade_levada": int(quantidade or 0),
                    "observacoes": observacoes.strip() or None
                }

                try:
                    (
                        supabase.table("produtos_feira")
                        .insert(dados)
                        .execute()
                    )

                    st.session_state.mensagem_produtos_feira = (
                        "Produto associado ao cliente com sucesso!"
                    )
                    st.session_state.limpar_nova_associacao = True
                    st.session_state.ir_lista_associacoes = True
                    st.rerun()

                except Exception:
                    st.error(
                        "Não foi possível salvar a associação. "
                        "Verifique se o produto já está associado a este cliente."
                    )

    elif secao == "Lista de associações":
        st.subheader("Produtos associados aos clientes")

        if not associacoes:
            st.info("Ainda não existem produtos associados aos clientes.")
            return

        opcoes_feiras = ["TODAS"] + [
            f["id"] for f in feiras_ordenadas
        ]

        feira_filtro = st.selectbox(
            "Filtrar por cliente",
            options=opcoes_feiras,
            format_func=lambda item_id: (
                "Todos os clientes"
                if item_id == "TODAS"
                else feiras_por_id[item_id]["nome"]
            )
        )

        associacoes_filtradas = [
            a for a in associacoes
            if feira_filtro == "TODAS"
            or a["feira_id"] == feira_filtro
        ]

        busca = st.text_input(
            "Buscar produto",
            placeholder="Digite o nome do produto..."
        )

        if busca.strip():
            associacoes_filtradas = [
                a for a in associacoes_filtradas
                if busca.lower() in (
                    produtos_por_id.get(
                        a["produto_id"], {}
                    ).get("nome", "")
                ).lower()
            ]

        st.caption(
            f"{len(associacoes_filtradas)} associação(ões) encontrada(s)"
        )

        for associacao in associacoes_filtradas:
            produto = produtos_por_id.get(
                associacao["produto_id"], {}
            )
            feira = feiras_por_id.get(
                associacao["feira_id"], {}
            )

            with st.container(border=True):
                st.markdown(
                    f"**{produto.get('nome', 'Produto não encontrado')}**"
                )
                st.caption(
                    f"Cliente: {feira.get('nome', 'Não encontrado')}"
                )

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

    elif secao == "Editar associação":
        st.subheader("Editar produto associado ao cliente")

        if not associacoes:
            st.info("Não existem associações disponíveis para edição.")
            return

        associacao_id = st.selectbox(
            "Selecione a associação",
            options=list(associacoes_por_id.keys()),
            format_func=lambda item_id: (
                produtos_por_id.get(
                    associacoes_por_id[item_id]["produto_id"], {}
                ).get("nome", "Produto") +
                " — " +
                feiras_por_id.get(
                    associacoes_por_id[item_id]["feira_id"], {}
                ).get("nome", "Cliente")
            )
        )

        associacao = associacoes_por_id[associacao_id]
        chave = str(associacao_id)

        produto = produtos_por_id.get(
            associacao["produto_id"], {}
        )
        feira = feiras_por_id.get(
            associacao["feira_id"], {}
        )

        st.info(
            f"Produto: **{produto.get('nome', '')}**  \n"
            f"Cliente: **{feira.get('nome', '')}**"
        )

        valor_base_editado = st.number_input(
            "Valor-base unitário (R$) *",
            min_value=0.0,
            value=float(associacao["valor_base_unitario"]),
            step=0.50,
            format="%.2f",
            key=f"pf_editar_base_{chave}"
        )

        percentual_editado = st.number_input(
            "Percentual de acréscimo (%)",
            min_value=0.0,
            value=float(associacao.get("percentual_acrescimo") or 0),
            step=1.0,
            format="%.2f",
            key=f"pf_editar_percentual_{chave}"
        )

        preco_editado = st.number_input(
            "Preço de venda ao público (R$) *",
            min_value=0.0,
            value=float(associacao["preco_venda_publico"]),
            step=0.50,
            format="%.2f",
            key=f"pf_editar_preco_{chave}"
        )

        quantidade_editada = st.number_input(
            "Quantidade levada",
            min_value=0,
            value=int(associacao["quantidade_levada"]),
            step=1,
            key=f"pf_editar_quantidade_{chave}"
        )

        observacoes_editadas = st.text_area(
            "Observações",
            value=associacao.get("observacoes") or "",
            key=f"pf_editar_observacoes_{chave}"
        )

        st.caption("* Campos obrigatórios")
        st.caption(
            "A alteração desta quantidade não movimenta o estoque. "
            "O saldo real será controlado no módulo Estoque."
        )

        if st.button(
            "Salvar alterações",
            type="primary",
            use_container_width=True
        ):
            if valor_base_editado <= 0:
                st.warning("Informe um valor-base maior que zero.")
            elif preco_editado <= 0:
                st.warning("Informe um preço de venda maior que zero.")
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
                        supabase.table("produtos_feira")
                        .update(dados_atualizados)
                        .eq("id", associacao_id)
                        .execute()
                    )

                    st.session_state.mensagem_produtos_feira = (
                        "Alterações salvas com sucesso!"
                    )
                    st.session_state.ir_lista_associacoes = True
                    st.rerun()

                except Exception:
                    st.error(
                        "Não foi possível atualizar a associação. "
                        "Confira os dados e tente novamente."
                    )


# =====================================================
# FUNÇÕES DE ESTOQUE
# =====================================================

def buscar_movimentacoes_estoque():
    resposta = (
        supabase.table("movimentacoes_estoque")
        .select("*")
        .order("data_movimentacao", desc=True)
        .execute()
    )
    return resposta.data


def calcular_saldo_estoque(
    movimentacoes,
    produto_id,
    local,
    feira_id=None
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

        elif local == "FEIRA":
            if movimento.get("feira_id") != feira_id:
                continue

            if movimento["destino"] == "FEIRA":
                saldo += int(movimento["quantidade"])

            if movimento["origem"] == "FEIRA":
                saldo -= int(movimento["quantidade"])

    return saldo


def nome_tipo_movimentacao(tipo):
    nomes = {
        "ENTRADA": "Entrada no estoque central",
        "ENVIO_FEIRA": "Envio para cliente",
        "RETORNO_FEIRA": "Retorno ao estoque central",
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
            "estoque_feira_envio",
            "estoque_feira_retorno",
            "estoque_feira_saida",
            "estoque_feira_ajuste_entrada",
            "estoque_feira_ajuste_saida",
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
        feiras = buscar_feiras()
        movimentacoes = buscar_movimentacoes_estoque()

    except Exception as erro:
        st.error(f"Não foi possível carregar os dados do estoque: {erro}")
        return

    produtos_por_id = {p["id"]: p for p in produtos}
    feiras_por_id = {f["id"]: f for f in feiras}

    produtos_ativos = [
        p for p in produtos if p.get("ativo", True)
    ]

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

    col1, col2, col3 = st.columns(3)

    col1.metric("Produtos cadastrados", len(produtos))
    col2.metric("Produtos com saldo central", produtos_com_saldo)
    col3.metric("Unidades no estoque central", unidades_central)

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
            st.subheader("Estoque central")

            busca = st.text_input(
                "Buscar produto",
                placeholder="Digite o nome do produto..."
            )

            produtos_filtrados = [
                p for p in produtos
                if busca.lower() in p["nome"].lower()
            ]

            if not produtos_filtrados:
                st.info("Nenhum produto encontrado.")
            else:
                for produto in produtos_filtrados:
                    saldo = calcular_saldo_estoque(
                        movimentacoes,
                        produto["id"],
                        "CENTRAL"
                    )

                    with st.container(border=True):
                        st.markdown(f"**{produto['nome']}**")

                        col_saldo, col_status = st.columns(2)

                        col_saldo.caption("Saldo no estoque central")
                        col_saldo.write(f"{saldo} unidade(s)")

                        col_status.caption("Situação")

                        if saldo > 0:
                            col_status.success("Com estoque")
                        elif saldo == 0:
                            col_status.info("Sem estoque")
                        else:
                            col_status.error(
                                "Saldo negativo — verificar"
                            )

        else:
            st.subheader("Estoque por cliente")

            if not feiras:
                st.info("Cadastre um cliente para consultar os saldos.")
            else:
                feira_consulta_id = st.selectbox(
                    "Selecione o cliente",
                    options=[f["id"] for f in feiras],
                    format_func=lambda item_id: feiras_por_id[item_id]["nome"],
                    key="estoque_feira_consulta"
                )

                produtos_com_movimento = [
                    p for p in produtos
                    if any(
                        m.get("produto_id") == p["id"]
                        and m.get("feira_id") == feira_consulta_id
                        for m in movimentacoes
                    )
                ]

                if not produtos_com_movimento:
                    st.info(
                        "Ainda não existem movimentações de estoque "
                        "para este cliente."
                    )
                else:
                    for produto in produtos_com_movimento:
                        saldo = calcular_saldo_estoque(
                            movimentacoes,
                            produto["id"],
                            "FEIRA",
                            feira_consulta_id
                        )

                        with st.container(border=True):
                            st.markdown(f"**{produto['nome']}**")
                            st.caption(
                                "Cliente: "
                                + feiras_por_id[feira_consulta_id]["nome"]
                            )

                            col_saldo, col_status = st.columns(2)

                            col_saldo.caption(
                                "Saldo disponível no cliente"
                            )
                            col_saldo.write(f"{saldo} unidade(s)")

                            col_status.caption("Situação")

                            if saldo > 0:
                                col_status.success("Com estoque")
                            elif saldo == 0:
                                col_status.info("Sem estoque")
                            else:
                                col_status.error(
                                    "Saldo negativo — verificar"
                                )

    elif secao == "Nova movimentação":
        st.subheader("Registrar movimentação")

        if not produtos_ativos:
            st.info(
                "Cadastre ou ative um produto antes de movimentar o estoque."
            )
            return

        operacao = st.selectbox(
            "Tipo de operação",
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

        feira_id = None
        tipo = None
        origem = None
        destino = None

        if operacao == "Entrada no estoque central":
            tipo = "ENTRADA"
            origem = "EXTERNO"
            destino = "CENTRAL"

        elif operacao == "Enviar produtos para um cliente":
            tipo = "ENVIO_FEIRA"
            origem = "CENTRAL"
            destino = "FEIRA"

            if not feiras:
                st.warning(
                    "Cadastre um cliente antes de registrar um envio."
                )
                return

            feira_id = st.selectbox(
                "Cliente de destino *",
                options=[f["id"] for f in feiras],
                format_func=lambda item_id: feiras_por_id[item_id]["nome"],
                key="estoque_feira_envio"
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
            tipo = "RETORNO_FEIRA"
            origem = "FEIRA"
            destino = "CENTRAL"

            if not feiras:
                st.warning(
                    "Cadastre um cliente antes de registrar um retorno."
                )
                return

            feira_id = st.selectbox(
                "Cliente de origem *",
                options=[f["id"] for f in feiras],
                format_func=lambda item_id: feiras_por_id[item_id]["nome"],
                key="estoque_feira_retorno"
            )

            saldo_disponivel = calcular_saldo_estoque(
                movimentacoes,
                produto_id,
                "FEIRA",
                feira_id
            )

            st.caption(
                f"Saldo atual deste produto no cliente: "
                f"{saldo_disponivel} unidade(s)"
            )

        elif operacao == "Registrar perda ou outra saída":
            tipo_saida = st.selectbox(
                "Motivo da saída",
                ["Perda", "Outra saída"]
            )

            tipo = (
                "PERDA" if tipo_saida == "Perda"
                else "OUTRA_SAIDA"
            )

            local_saida = st.radio(
                "Local de origem",
                ["Estoque central", "Estoque de um cliente"],
                horizontal=True
            )

            if local_saida == "Estoque central":
                origem = "CENTRAL"
                destino = "EXTERNO"
            else:
                origem = "FEIRA"
                destino = "EXTERNO"

                if not feiras:
                    st.warning(
                        "Cadastre um cliente antes de registrar a saída."
                    )
                    return

                feira_id = st.selectbox(
                    "Cliente de origem *",
                    options=[f["id"] for f in feiras],
                    format_func=lambda item_id: feiras_por_id[item_id]["nome"],
                    key="estoque_feira_saida"
                )

            saldo_disponivel = calcular_saldo_estoque(
                movimentacoes,
                produto_id,
                "CENTRAL" if origem == "CENTRAL" else "FEIRA",
                feira_id
            )

            st.caption(
                f"Saldo disponível na origem: "
                f"{saldo_disponivel} unidade(s)"
            )

        elif operacao == "Ajuste de entrada":
            tipo = "AJUSTE_ENTRADA"
            origem = "EXTERNO"

            local_ajuste = st.radio(
                "Local que receberá o ajuste",
                ["Estoque central", "Estoque de um cliente"],
                horizontal=True
            )

            if local_ajuste == "Estoque central":
                destino = "CENTRAL"
            else:
                destino = "FEIRA"

                if not feiras:
                    st.warning(
                        "Cadastre um cliente antes de registrar o ajuste."
                    )
                    return

                feira_id = st.selectbox(
                    "Cliente que receberá o ajuste *",
                    options=[f["id"] for f in feiras],
                    format_func=lambda item_id: feiras_por_id[item_id]["nome"],
                    key="estoque_feira_ajuste_entrada"
                )

        elif operacao == "Ajuste de saída":
            tipo = "AJUSTE_SAIDA"
            destino = "EXTERNO"

            local_ajuste = st.radio(
                "Local de origem do ajuste",
                ["Estoque central", "Estoque de um cliente"],
                horizontal=True
            )

            if local_ajuste == "Estoque central":
                origem = "CENTRAL"
            else:
                origem = "FEIRA"

                if not feiras:
                    st.warning(
                        "Cadastre um cliente antes de registrar o ajuste."
                    )
                    return

                feira_id = st.selectbox(
                    "Cliente de origem *",
                    options=[f["id"] for f in feiras],
                    format_func=lambda item_id: feiras_por_id[item_id]["nome"],
                    key="estoque_feira_ajuste_saida"
                )

        col_qtd, col_data = st.columns(2)

        with col_qtd:
            quantidade = st.number_input(
                "Quantidade *",
                min_value=1,
                value=1,
                step=1,
                key="estoque_quantidade"
            )

        with col_data:
            data_movimentacao = st.date_input(
                "Data da movimentação",
                value=date.today(),
                format="DD/MM/YYYY",
                key="estoque_data"
            )

        observacoes = st.text_area(
            "Observações",
            placeholder=(
                "Informações complementares sobre esta movimentação..."
            ),
            key="estoque_observacoes"
        )

        st.caption(
            "As vendas e os estornos de vendas são registrados "
            "automaticamente pelo sistema. Não é necessário lançá-los "
            "manualmente aqui."
        )

        if st.button(
            "Registrar movimentação",
            type="primary",
            use_container_width=True
        ):
            if quantidade <= 0:
                st.warning("Informe uma quantidade maior que zero.")
            else:
                dados = {
                    "produto_id": produto_id,
                    "feira_id": feira_id,
                    "tipo": tipo,
                    "quantidade": int(quantidade),
                    "data_movimentacao": datetime.combine(
                        data_movimentacao,
                        time.min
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
            st.info("Nenhuma movimentação registrada até o momento.")
            return

        col_filtro1, col_filtro2 = st.columns(2)

        with col_filtro1:
            filtro_produto = st.selectbox(
                "Filtrar por produto",
                options=["TODOS"] + list(produtos_por_id.keys()),
                format_func=lambda item_id: (
                    "Todos os produtos"
                    if item_id == "TODOS"
                    else produtos_por_id[item_id]["nome"]
                )
            )

        with col_filtro2:
            filtro_tipo = st.selectbox(
                "Filtrar por operação",
                options=[
                    "TODAS",
                    "ENTRADA",
                    "ENVIO_FEIRA",
                    "RETORNO_FEIRA",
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
                )
            )

        movimentacoes_filtradas = movimentacoes

        if filtro_produto != "TODOS":
            movimentacoes_filtradas = [
                m for m in movimentacoes_filtradas
                if m["produto_id"] == filtro_produto
            ]

        if filtro_tipo != "TODAS":
            movimentacoes_filtradas = [
                m for m in movimentacoes_filtradas
                if m["tipo"] == filtro_tipo
            ]

        st.caption(
            f"{len(movimentacoes_filtradas)} movimentação(ões) encontrada(s)"
        )

        for movimento in movimentacoes_filtradas:
            produto = produtos_por_id.get(
                movimento["produto_id"], {}
            )

            feira = feiras_por_id.get(
                movimento.get("feira_id"), {}
            )

            data_texto = "Data não informada"

            if movimento.get("data_movimentacao"):
                try:
                    data_texto = datetime.fromisoformat(
                        movimento["data_movimentacao"].replace(
                            "Z", "+00:00"
                        )
                    ).strftime("%d/%m/%Y")
                except Exception:
                    data_texto = movimento["data_movimentacao"]

            with st.container(border=True):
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

                if movimento.get("feira_id"):
                    col_local.write(
                        feira.get("nome", "Cliente não encontrado")
                    )
                else:
                    col_local.write("Estoque central")

                nomes_locais = {
                    "CENTRAL": "Estoque central",
                    "FEIRA": "Cliente",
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


# =====================================================
# FUNÇÕES DE VENDAS
# =====================================================

def buscar_vendas():
    resposta = (
        supabase.table("vendas")
        .select("*")
        .order("data_venda", desc=True)
        .execute()
    )
    return resposta.data


def buscar_itens_venda():
    resposta = (
        supabase.table("itens_venda")
        .select("*")
        .execute()
    )
    return resposta.data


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
