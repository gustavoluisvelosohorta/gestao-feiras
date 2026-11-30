import streamlit as st
from supabase import create_client
from datetime import date

# =====================================================
# CONFIGURAÇÃO GERAL
# =====================================================

st.set_page_config(
    page_title="Gestão de Feiras",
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
    return f"R$ {float(valor or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


# =====================================================
# LOGIN
# =====================================================

def tela_login():
    st.title("Gestão de Feiras")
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
# MÓDULO FEIRAS
# =====================================================

def modulo_feiras():

    if st.session_state.get("limpar_nova_feira", False):
        for chave in [
            "nova_nome", "nova_local", "nova_inicio",
            "nova_fim", "nova_informar_fim", "nova_observacoes"
        ]:
            st.session_state.pop(chave, None)
        st.session_state.limpar_nova_feira = False

    if st.session_state.get("ir_lista_feiras", False):
        st.session_state["secao_feiras"] = "Lista de feiras"
        st.session_state.ir_lista_feiras = False

    mensagem = st.session_state.pop("mensagem_feiras", None)

    st.title("Feiras")
    st.caption("Cadastre e acompanhe os eventos e feiras comerciais.")

    if mensagem:
        st.success(mensagem)

    try:
        feiras = buscar_feiras()
    except Exception as erro:
        st.error(f"Não foi possível carregar as feiras: {erro}")
        return

    hoje = date.today()
    total_feiras = len(feiras)
    feiras_futuras = sum(
        1 for feira in feiras
        if date.fromisoformat(feira["data_inicio"]) >= hoje
    )

    col1, col2 = st.columns(2)
    col1.metric("Total de feiras cadastradas", total_feiras)
    col2.metric("Feiras futuras", feiras_futuras)

    st.divider()

    secao = st.radio(
        "Área de trabalho",
        ["Lista de feiras", "Nova feira", "Editar feira"],
        horizontal=True,
        key="secao_feiras",
        label_visibility="collapsed"
    )

    st.divider()

    if secao == "Nova feira":
        st.subheader("Cadastrar nova feira")

        nome = st.text_input(
            "Nome da feira *",
            placeholder="Ex.: Feira Mano Down - TJ Raja",
            key="nova_nome"
        )
        local = st.text_input(
            "Local",
            placeholder="Ex.: Tribunal de Justiça - Raja Gabaglia",
            key="nova_local"
        )

        col_data, col_opcao = st.columns([1, 1])
        with col_data:
            data_inicio = st.date_input(
                "Data de início *",
                value=date.today(),
                format="DD/MM/YYYY",
                key="nova_inicio"
            )

        with col_opcao:
            st.write("")
            informar_fim = st.checkbox(
                "Informar data de término",
                key="nova_informar_fim"
            )
            if informar_fim:
                data_fim = st.date_input(
                    "Data de término",
                    value=data_inicio,
                    format="DD/MM/YYYY",
                    key="nova_fim"
                )
            else:
                data_fim = None

        observacoes = st.text_area(
            "Observações",
            placeholder="Endereço completo, referências de localização ou outras informações...",
            key="nova_observacoes"
        )

        st.caption("* Campos obrigatórios")

        if st.button("Salvar feira", type="primary", use_container_width=True):
            if not nome.strip():
                st.warning("Informe o nome da feira.")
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
                    st.session_state.mensagem_feiras = "Feira cadastrada com sucesso!"
                    st.session_state.limpar_nova_feira = True
                    st.session_state.ir_lista_feiras = True
                    st.rerun()
                except Exception as erro:
                    st.error(f"Erro ao cadastrar a feira: {erro}")

    elif secao == "Lista de feiras":
        st.subheader("Feiras cadastradas")

        if not feiras:
            st.info("Nenhuma feira cadastrada até o momento.")
        else:
            busca = st.text_input(
                "Buscar feira",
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

            st.caption(f"{len(feiras_filtradas)} feira(s) encontrada(s)")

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

    elif secao == "Editar feira":
        st.subheader("Editar informações da feira")

        if not feiras:
            st.info("Cadastre uma feira para habilitar a edição.")
        else:
            feira_por_id = {feira["id"]: feira for feira in feiras}

            feira_id = st.selectbox(
                "Selecione a feira",
                options=list(feira_por_id.keys()),
                format_func=lambda item_id: feira_por_id[item_id]["nome"]
            )
            feira = feira_por_id[feira_id]
            chave = str(feira_id)

            nome_editado = st.text_input(
                "Nome da feira *",
                value=feira["nome"],
                key=f"editar_nome_{chave}"
            )
            local_editado = st.text_input(
                "Local",
                value=feira.get("local") or "",
                key=f"editar_local_{chave}"
            )

            col_data, col_opcao = st.columns([1, 1])
            with col_data:
                inicio_editado = st.date_input(
                    "Data de início *",
                    value=date.fromisoformat(feira["data_inicio"]),
                    format="DD/MM/YYYY",
                    key=f"editar_inicio_{chave}"
                )

            with col_opcao:
                st.write("")
                possui_fim = st.checkbox(
                    "Informar data de término",
                    value=bool(feira.get("data_fim")),
                    key=f"editar_possui_fim_{chave}"
                )
                if possui_fim:
                    fim_existente = feira.get("data_fim")
                    fim_editado = st.date_input(
                        "Data de término",
                        value=(
                            date.fromisoformat(fim_existente)
                            if fim_existente
                            else date.fromisoformat(feira["data_inicio"])
                        ),
                        format="DD/MM/YYYY",
                        key=f"editar_fim_{chave}"
                    )
                else:
                    fim_editado = None

            observacoes_editadas = st.text_area(
                "Observações",
                value=feira.get("observacoes") or "",
                key=f"editar_observacoes_{chave}"
            )

            st.caption("* Campos obrigatórios")

            if st.button("Salvar alterações", type="primary", use_container_width=True):
                if not nome_editado.strip():
                    st.warning("Informe o nome da feira.")
                elif fim_editado and fim_editado < inicio_editado:
                    st.warning(
                        "A data de término não pode ser anterior à data de início."
                    )
                else:
                    dados_atualizados = {
                        "nome": nome_editado.strip(),
                        "local": local_editado.strip() or None,
                        "data_inicio": inicio_editado.isoformat(),
                        "data_fim": fim_editado.isoformat() if fim_editado else None,
                        "observacoes": observacoes_editadas.strip() or None
                    }
                    try:
                        (
                            supabase.table("feiras")
                            .update(dados_atualizados)
                            .eq("id", feira_id)
                            .execute()
                        )
                        st.session_state.mensagem_feiras = "Alterações salvas com sucesso!"
                        st.session_state.ir_lista_feiras = True
                        st.rerun()
                    except Exception as erro:
                        st.error(f"Erro ao atualizar a feira: {erro}")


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
    st.caption("Cadastre e organize os produtos comercializados nas feiras.")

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
        ativo = st.checkbox("Produto ativo", value=True, key="novo_produto_ativo")

        st.caption("* Campos obrigatórios")

        if st.button("Salvar produto", type="primary", use_container_width=True):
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
                    st.session_state.mensagem_produtos = "Produto cadastrado com sucesso!"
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

            st.caption(f"{len(produtos_filtrados)} produto(s) encontrado(s)")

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
            produto_por_id = {produto["id"]: produto for produto in produtos}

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

            if st.button("Salvar alterações", type="primary", use_container_width=True):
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
# MÓDULO PRODUTOS POR FEIRA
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

    st.title("Produtos por feira")
    st.caption("Defina os produtos, preços e quantidades destinados a cada feira.")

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
        "Feiras com produtos",
        len(set(a["feira_id"] for a in associacoes))
    )

    st.divider()

    secao = st.radio(
        "Área de trabalho",
        ["Lista de associações", "Nova associação", "Editar associação"],
        horizontal=True,
        key="secao_produtos_feira",
        label_visibility="collapsed"
    )

    st.divider()

    # -------------------------------------------------
    # NOVA ASSOCIAÇÃO
    # -------------------------------------------------

    if secao == "Nova associação":
        st.subheader("Associar produto a uma feira")

        if not feiras:
            st.info("Cadastre uma feira antes de associar produtos.")
            return

        produtos_ativos = [p for p in produtos if p.get("ativo", True)]
        if not produtos_ativos:
            st.info("Cadastre ou ative um produto antes de continuar.")
            return

        feira_id = st.selectbox(
            "Selecione a feira *",
            options=[f["id"] for f in feiras_ordenadas],
            format_func=lambda item_id: feiras_por_id[item_id]["nome"],
            key="pf_nova_feira"
        )

        produtos_disponiveis = [
            p for p in produtos_ativos
            if not any(
                a["feira_id"] == feira_id and a["produto_id"] == p["id"]
                for a in associacoes
            )
        ]

        if not produtos_disponiveis:
            st.info("Todos os produtos ativos já estão associados a esta feira.")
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
            placeholder="Informações específicas deste produto nesta feira...",
            key="pf_observacoes"
        )

        st.caption("* Campos obrigatórios")
        st.caption(
            "A quantidade levada fica registrada como informação inicial. "
            "O saldo real será controlado no módulo Estoque."
        )

        if st.button("Salvar associação", type="primary", use_container_width=True):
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
                    supabase.table("produtos_feira").insert(dados).execute()
                    st.session_state.mensagem_produtos_feira = (
                        "Produto associado à feira com sucesso!"
                    )
                    st.session_state.limpar_nova_associacao = True
                    st.session_state.ir_lista_associacoes = True
                    st.rerun()
                except Exception as erro:
                    st.error(
                        "Não foi possível salvar a associação. "
                        "Verifique se o produto já está associado a esta feira."
                    )

    # -------------------------------------------------
    # LISTA DE ASSOCIAÇÕES
    # -------------------------------------------------

    elif secao == "Lista de associações":
        st.subheader("Produtos associados às feiras")

        if not associacoes:
            st.info("Ainda não existem produtos associados às feiras.")
            return

        opcoes_feiras = ["TODAS"] + [f["id"] for f in feiras_ordenadas]

        feira_filtro = st.selectbox(
            "Filtrar por feira",
            options=opcoes_feiras,
            format_func=lambda item_id: (
                "Todas as feiras"
                if item_id == "TODAS"
                else feiras_por_id[item_id]["nome"]
            )
        )

        associacoes_filtradas = [
            a for a in associacoes
            if feira_filtro == "TODAS" or a["feira_id"] == feira_filtro
        ]

        busca = st.text_input(
            "Buscar produto",
            placeholder="Digite o nome do produto..."
        )

        if busca.strip():
            associacoes_filtradas = [
                a for a in associacoes_filtradas
                if busca.lower() in (
                    produtos_por_id.get(a["produto_id"], {}).get("nome", "")
                ).lower()
            ]

        st.caption(
            f"{len(associacoes_filtradas)} associação(ões) encontrada(s)"
        )

        for associacao in associacoes_filtradas:
            produto = produtos_por_id.get(associacao["produto_id"], {})
            feira = feiras_por_id.get(associacao["feira_id"], {})

            with st.container(border=True):
                st.markdown(f"**{produto.get('nome', 'Produto não encontrado')}**")
                st.caption(f"Feira: {feira.get('nome', 'Não encontrada')}")

                col_base, col_percentual, col_preco, col_qtd = st.columns(4)
                col_base.caption("Valor-base")
                col_base.write(formatar_moeda(associacao["valor_base_unitario"]))
                col_percentual.caption("Acréscimo")
                percentual_lista = associacao.get("percentual_acrescimo")
                col_percentual.write(
                    f"{float(percentual_lista):.2f}%".replace(".", ",")
                    if percentual_lista is not None
                    else "Não informado"
                )
                col_preco.caption("Preço público")
                col_preco.write(formatar_moeda(associacao["preco_venda_publico"]))
                col_qtd.caption("Quantidade levada")
                col_qtd.write(associacao["quantidade_levada"])

                if associacao.get("observacoes"):
                    st.caption(associacao["observacoes"])

    # -------------------------------------------------
    # EDITAR ASSOCIAÇÃO
    # -------------------------------------------------

    elif secao == "Editar associação":
        st.subheader("Editar produto associado à feira")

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
                ).get("nome", "Feira")
            )
        )

        associacao = associacoes_por_id[associacao_id]
        chave = str(associacao_id)

        produto = produtos_por_id.get(associacao["produto_id"], {})
        feira = feiras_por_id.get(associacao["feira_id"], {})

        st.info(
            f"Produto: **{produto.get('nome', '')}**  \n"
            f"Feira: **{feira.get('nome', '')}**"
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

        if st.button("Salvar alterações", type="primary", use_container_width=True):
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
                except Exception as erro:
                    st.error(
                        "Não foi possível atualizar a associação. "
                        "Confira os dados e tente novamente."
                    )


# =====================================================
# VISÃO GERAL
# =====================================================

def tela_inicio():
    st.title("Visão geral")
    st.write("Bem-vindo ao sistema de gestão de feiras.")
    st.divider()

    try:
        feiras = buscar_feiras()
        st.metric("Feiras cadastradas", len(feiras))
    except Exception:
        st.warning("Não foi possível carregar os indicadores.")

    st.info(
        "Os indicadores de vendas, estoque e financeiro "
        "serão disponibilizados conforme os módulos forem implementados."
    )


# =====================================================
# APLICATIVO PRINCIPAL
# =====================================================

def tela_principal():
    st.sidebar.title("Gestão de Feiras")
    st.sidebar.caption(st.session_state.usuario_email)
    st.sidebar.divider()

    pagina = st.sidebar.radio(
        "Navegação",
        [
            "Visão geral",
            "Feiras",
            "Produtos",
            "Produtos por feira",
            "Vendas",
            "Estoque",
            "Financeiro",
            "Relatórios",
            "Configurações"
        ]
    )

    pagina_anterior = st.session_state.get("pagina_anterior")
    if pagina != pagina_anterior:
        secoes_iniciais = {
            "Feiras": ("secao_feiras", "Lista de feiras"),
            "Produtos": ("secao_produtos", "Lista de produtos"),
            "Produtos por feira": ("secao_produtos_feira", "Lista de associações")
        }
        if pagina in secoes_iniciais:
            chave_secao, valor_inicial = secoes_iniciais[pagina]
            st.session_state[chave_secao] = valor_inicial
        st.session_state["pagina_anterior"] = pagina

    st.sidebar.divider()

    if st.sidebar.button("Sair da conta", use_container_width=True):
        try:
            supabase.auth.sign_out()
        finally:
            st.session_state.usuario_email = None
            st.rerun()

    if pagina == "Visão geral":
        tela_inicio()
    elif pagina == "Feiras":
        modulo_feiras()
    elif pagina == "Produtos":
        modulo_produtos()
    elif pagina == "Produtos por feira":
        modulo_produtos_feira()
    else:
        st.title(pagina)
        st.info("Este módulo será implementado nas próximas etapas.")


# =====================================================
# CONTROLE DE ACESSO
# =====================================================

if st.session_state.usuario_email is None:
    tela_login()
else:
    tela_principal()
