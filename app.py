
import streamlit as st

# Configuração da página
st.set_page_config(
    page_title="Gestão de Feiras",
    page_icon="📊",
    layout="wide"
)

# Cabeçalho
st.title("Gestão de Feiras")

st.write(
    "Sistema de controle de feiras, "
    "vendas, produtos e estoque."
)

st.divider()

# Menu inicial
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

st.caption("Sistema em desenvolvimento.")
