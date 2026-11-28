
import streamlit as st
from supabase import create_client

st.set_page_config(
    page_title="Gestão de Feiras",
    page_icon="📊",
    layout="wide"
)

# Conexão independente para cada sessão
if "supabase" not in st.session_state:
    st.session_state.supabase = create_client(
        st.secrets["supabase"]["url"],
        st.secrets["supabase"]["key"]
    )

supabase = st.session_state.supabase


# Inicialização da sessão
if "usuario_email" not in st.session_state:
    st.session_state.usuario_email = None


# Tela de login
def tela_login():
    st.title("Gestão de Feiras")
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


# Área principal
def tela_principal():
    st.title("Gestão de Feiras")

    st.write(
        "Sistema de controle de feiras, vendas, produtos e estoque."
    )

    st.sidebar.write("Usuário conectado:")
    st.sidebar.write(st.session_state.usuario_email)

    if st.sidebar.button("Sair"):
        supabase.auth.sign_out()
        st.session_state.usuario_email = None
        st.rerun()

    st.divider()

    st.header("Menu Principal")

    col1, col2, col3 = st.columns(3)

    with col1:
        st.button("📅 Feiras", use_container_width=True)
        st.button("📦 Produtos", use_container_width=True)

    with col2:
        st.button("🛒 Vendas", use_container_width=True)
        st.button("🏷️ Estoque", use_container_width=True)

    with col3:
        st.button("💰 Despesas", use_container_width=True)
        st.button("📊 Relatórios", use_container_width=True)

    st.divider()

    # Teste de conexão e autorização no banco
    st.subheader("Diagnóstico do sistema")

    if st.button("Testar conexão com o banco"):
        try:
            resultado = (
                supabase.table("feiras")
                .select("id")
                .limit(1)
                .execute()
            )

            st.success(
                "Conexão e autorização com o banco funcionando!"
            )

        except Exception as erro:
            st.error(f"Falha no acesso ao banco: {erro}")

    st.divider()
    st.caption("Sistema em desenvolvimento.")


# Controle de acesso
if st.session_state.usuario_email is None:
    tela_login()
else:
    tela_principal()
