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
