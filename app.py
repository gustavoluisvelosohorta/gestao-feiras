
import streamlit as st
from supabase import create_client
from datetime import date

# =====================================================
# CONFIGURAÇÃO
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


def formatar_data(valor):
    if not valor:
        return "Não informada"

    return date.fromisoformat(valor).strftime("%d/%m/%Y")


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

    # Limpa o formulário de novo cadastro após salvar
    if st.session_state.get("limpar_nova_feira", False):

        for chave in [
            "nova_nome",
            "nova_local",
            "nova_inicio",
            "nova_fim",
            "nova_informar_fim",
            "nova_observacoes"
        ]:
            st.session_state.pop(chave, None)

        st.session_state.limpar_nova_feira = False

    # Redireciona para a lista após salvar
    if st.session_state.get("ir_lista_feiras", False):

        st.session_state["secao_feiras"] = "Lista de feiras"
        st.session_state.ir_lista_feiras = False

    # Recupera mensagem de confirmação
    mensagem = st.session_state.pop("mensagem_feiras", None)

    st.title("Feiras")
    st.caption(
        "Cadastre e acompanhe os eventos e feiras comerciais."
    )

    if mensagem:
        st.success(mensagem)

    try:
        feiras = buscar_feiras()

    except Exception as erro:
        st.error(f"Não foi possível carregar as feiras: {erro}")
        return

    # Indicadores
    hoje = date.today()

    total_feiras = len(feiras)

    feiras_futuras = sum(
        1 for feira in feiras
        if date.fromisoformat(feira["data_inicio"]) >= hoje
    )

    col1, col2 = st.columns(2)

    with col1:
        st.metric("Total de feiras cadastradas", total_feiras)

    with col2:
        st.metric("Feiras futuras", feiras_futuras)

    st.divider()

    # Navegação do módulo
    secao = st.radio(
        "Área de trabalho",
        [
            "Nova feira",
            "Lista de feiras",
            "Editar feira"
        ],
        horizontal=True,
        key="secao_feiras",
        label_visibility="collapsed"
    )

    st.divider()

    # =================================================
    # NOVA FEIRA
    # =================================================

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

        # Data de início e opção de término lado a lado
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
            placeholder=(
                "Endereço completo, referências de localização "
                "ou outras informações..."
            ),
            key="nova_observacoes"
        )

        st.caption("* Campos obrigatórios")

        if st.button(
            "Salvar feira",
            type="primary",
            use_container_width=True
        ):

            if not nome.strip():

                st.warning("Informe o nome da feira.")

            elif data_fim and data_fim < data_inicio:

                st.warning(
                    "A data de término não pode ser anterior "
                    "à data de início."
                )

            else:

                dados = {
                    "nome": nome.strip(),
                    "local": local.strip() or None,
                    "data_inicio": data_inicio.isoformat(),
                    "data_fim": (
                        data_fim.isoformat()
                        if data_fim else None
                    ),
                    "observacoes": observacoes.strip() or None
                }

                try:

                    supabase.table("feiras").insert(dados).execute()

                    st.session_state.mensagem_feiras = (
                        "Feira cadastrada com sucesso!"
                    )

                    st.session_state.limpar_nova_feira = True
                    st.session_state.ir_lista_feiras = True

                    st.rerun()

                except Exception as erro:
                    st.error(f"Erro ao cadastrar a feira: {erro}")

    # =================================================
    # LISTA DE FEIRAS
    # =================================================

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
                    (feira.get("local") or "")
                ).lower()
            ]

            st.caption(
                f"{len(feiras_filtradas)} feira(s) encontrada(s)"
            )

            for feira in feiras_filtradas:

                with st.container(border=True):

                    st.markdown(f"**{feira['nome']}**")

                    col_local, col_inicio, col_fim = st.columns(3)

                    with col_local:
                        st.caption("Local")
                        st.write(
                            feira.get("local") or "Não informado"
                        )

                    with col_inicio:
                        st.caption("Início")
                        st.write(
                            formatar_data(feira["data_inicio"])
                        )

                    with col_fim:
                        st.caption("Término")
                        st.write(
                            formatar_data(feira.get("data_fim"))
                        )

                    if feira.get("observacoes"):
                        st.caption(feira["observacoes"])

    # =================================================
    # EDITAR FEIRA
    # =================================================

    elif secao == "Editar feira":

        st.subheader("Editar informações da feira")

        if not feiras:

            st.info("Cadastre uma feira para habilitar a edição.")

        else:

            feira_por_id = {
                feira["id"]: feira
                for feira in feiras
            }

            feira_id = st.selectbox(
                "Selecione a feira",
                options=list(feira_por_id.keys()),
                format_func=lambda id: feira_por_id[id]["nome"]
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

            # Data de início e opção de término lado a lado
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

            if st.button(
                "Salvar alterações",
                type="primary",
                use_container_width=True
            ):

                if not nome_editado.strip():

                    st.warning("Informe o nome da feira.")

                elif fim_editado and fim_editado < inicio_editado:

                    st.warning(
                        "A data de término não pode ser anterior "
                        "à data de início."
                    )

                else:

                    dados_atualizados = {
                        "nome": nome_editado.strip(),
                        "local": local_editado.strip() or None,
                        "data_inicio": inicio_editado.isoformat(),
                        "data_fim": (
                            fim_editado.isoformat()
                            if fim_editado else None
                        ),
                        "observacoes": (
                            observacoes_editadas.strip() or None
                        )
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
                        st.error(
                            f"Erro ao atualizar a feira: {erro}"
                        )


# =====================================================
# VISÃO GERAL
# =====================================================

def tela_inicio():

    st.title("Visão geral")

    st.write(
        "Bem-vindo ao sistema de gestão de feiras."
    )

    st.divider()

    try:
        feiras = buscar_feiras()
        st.metric("Feiras cadastradas", len(feiras))

    except Exception:
        st.warning("Não foi possível carregar os indicadores.")

    st.info(
        "Os indicadores de vendas, estoque e financeiro "
        "serão disponibilizados conforme os módulos forem "
        "implementados."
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
            "Vendas",
            "Estoque",
            "Financeiro",
            "Relatórios",
            "Configurações"
        ]
    )

    st.sidebar.divider()

    if st.sidebar.button(
        "Sair da conta",
        use_container_width=True
    ):

        try:
            supabase.auth.sign_out()
        finally:
            st.session_state.usuario_email = None
            st.rerun()

    if pagina == "Visão geral":

        tela_inicio()

    elif pagina == "Feiras":

        modulo_feiras()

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
