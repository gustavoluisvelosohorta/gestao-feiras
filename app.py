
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
            senha = st.text_input(
                "Senha",
                type="password"
            )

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
                        "Não foi possível entrar. "
                        "Confira o e-mail e a senha."
                    )


# =====================================================
# MÓDULO FEIRAS
# =====================================================

def modulo_feiras():

    st.title("Feiras")
    st.caption(
        "Cadastre e acompanhe os eventos e feiras comerciais."
    )

    try:
        feiras = buscar_feiras()

    except Exception as erro:
        st.error(f"Não foi possível carregar as feiras: {erro}")
        return

    # Indicadores
    total_feiras = len(feiras)

    hoje = date.today()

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

    # Abas do módulo
    aba_cadastro, aba_consulta, aba_edicao = st.tabs([
        "＋ Nova feira",
        "Lista de feiras",
        "Editar feira"
    ])

    # -------------------------------------------------
    # CADASTRAR
    # -------------------------------------------------

    with aba_cadastro:

        st.subheader("Cadastrar nova feira")

        with st.form("form_nova_feira"):

            nome = st.text_input(
                "Nome da feira *",
                placeholder="Ex.: Feira Mano Down - TJ Raja"
            )

            local = st.text_input(
                "Local",
                placeholder="Ex.: Tribunal de Justiça - Raja Gabaglia"
            )

            col_data1, col_data2 = st.columns(2)

            with col_data1:
                data_inicio = st.date_input(
                    "Data de início *",
                    value=date.today(),
                    format="DD/MM/YYYY"
                )

            with col_data2:

                possui_data_fim = st.checkbox(
                    "Informar data de término"
                )

                if possui_data_fim:
                    data_fim = st.date_input(
                        "Data de término",
                        value=data_inicio,
                        format="DD/MM/YYYY"
                    )
                else:
                    data_fim = None

            observacoes = st.text_area(
                "Observações",
                placeholder="Informações adicionais sobre a feira..."
            )

            salvar = st.form_submit_button(
                "Salvar feira",
                type="primary",
                use_container_width=True
            )

        if salvar:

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

                    st.success("Feira cadastrada com sucesso!")
                    st.rerun()

                except Exception as erro:
                    st.error(f"Erro ao cadastrar a feira: {erro}")

    # -------------------------------------------------
    # CONSULTAR
    # -------------------------------------------------

    with aba_consulta:

        st.subheader("Feiras cadastradas")

        if not feiras:

            st.info(
                "Nenhuma feira cadastrada até o momento."
            )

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
                        st.write(feira.get("local") or "Não informado")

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

    # -------------------------------------------------
    # EDITAR
    # -------------------------------------------------

    with aba_edicao:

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

            with st.form("form_editar_feira"):

                nome_editado = st.text_input(
                    "Nome da feira *",
                    value=feira["nome"],
                    key=f"nome_editar_{feira_id}"
                )

                local_editado = st.text_input(
                    "Local",
                    value=feira.get("local") or "",
                    key=f"local_editar_{feira_id}"
                )

                col_data1, col_data2 = st.columns(2)

                with col_data1:
                    inicio_editado = st.date_input(
                        "Data de início *",
                        value=date.fromisoformat(
                            feira["data_inicio"]
                        ),
                        format="DD/MM/YYYY",
                        key=f"inicio_editar_{feira_id}"
                    )

                with col_data2:

                    fim_existente = feira.get("data_fim")

                    possui_fim_editado = st.checkbox(
                        "Informar data de término",
                        value=bool(fim_existente),
                        key=f"possui_fim_{feira_id}"
                    )

                    if possui_fim_editado:
                        fim_editado = st.date_input(
                            "Data de término",
                            value=(
                                date.fromisoformat(fim_existente)
                                if fim_existente
                                else date.fromisoformat(
                                    feira["data_inicio"]
                                )
                            ),
                            format="DD/MM/YYYY",
                            key=f"fim_editar_{feira_id}"
                        )
                    else:
                        fim_editado = None

                observacoes_editadas = st.text_area(
                    "Observações",
                    value=feira.get("observacoes") or "",
                    key=f"obs_editar_{feira_id}"
                )

                atualizar = st.form_submit_button(
                    "Salvar alterações",
                    type="primary",
                    use_container_width=True
                )

            if atualizar:

                if not nome_editado.strip():
                    st.warning("Informe o nome da feira.")

                elif (
                    fim_editado
                    and fim_editado < inicio_editado
                ):
                    st.warning(
                        "A data de término não pode ser "
                        "anterior à data de início."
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

                        st.success(
                            "Informações atualizadas com sucesso!"
                        )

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

    st.sidebar.caption(
        st.session_state.usuario_email
    )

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
