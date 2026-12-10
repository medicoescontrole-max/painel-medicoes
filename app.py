import streamlit as st
import pandas as pd
import requests
import hashlib
from io import BytesIO
from datetime import datetime, timedelta, timezone
from urllib.parse import quote
import extra_streamlit_components as stx

st.set_page_config(
    page_title="Portal de Medições",
    page_icon="📊",
    layout="wide"
)

# Estilização visual fina para aproximar os cards e dar o acabamento premium do protótipo
st.markdown("""
    <style>
    /* Estilo para a barra compacta de status */
    .status-container {
        display: flex;
        flex-wrap: wrap;
        gap: 6px;
        padding: 10px 14px;
        background-color: #f0f4f8;
        border-radius: 8px;
        border-left: 4px solid #0d6efd;
        margin-bottom: 20px;
        align-items: center;
    }
    .status-title {
        font-weight: bold;
        color: #1e293b;
        margin-right: 8px;
        font-size: 0.9rem;
    }
    .status-badge {
        display: inline-flex;
        align-items: center;
        background-color: #ffffff;
        color: #475569;
        font-size: 0.8rem;
        font-weight: 600;
        padding: 3px 8px;
        border-radius: 6px;
        border: 1px solid #cbd5e1;
        box-shadow: 0 1px 2px rgba(0,0,0,0.05);
    }
    .status-badge .count {
        background-color: #3b82f6;
        color: #ffffff;
        font-size: 0.75rem;
        border-radius: 4px;
        padding: 0px 5px;
        margin-left: 5px;
    }
    .status-badge .delay-count {
        background-color: #dc2626;
        color: #ffffff;
        font-size: 0.75rem;
        border-radius: 4px;
        padding: 0px 5px;
        margin-left: 4px;
    }
    /* Cards customizados com sub-números por responsável */
    .kpi-card {
        background-color: #ffffff;
        border: 1px solid #e2e8f0;
        padding: 12px 16px;
        border-radius: 10px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.02);
        min-height: 104px;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
    }
    .kpi-label {
        color: #64748b;
        font-size: 0.85rem;
        font-weight: 600;
        margin-bottom: 2px;
    }
    .kpi-value {
        font-size: 1.75rem;
        font-weight: 700;
        color: #1e293b;
        line-height: 1.15;
    }
    .kpi-sub {
        font-size: 0.76rem;
        color: #475569;
        margin-top: 6px;
        padding-top: 5px;
        border-top: 1px dashed #e2e8f0;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .kpi-sub b {
        color: #0f172a;
        font-weight: 700;
    }
    /* Estilização para deixar os cards de métricas padrão (Visão Fornecedor) encorpados */
    [data-testid="stMetric"] {
        background-color: #ffffff;
        border: 1px solid #e2e8f0;
        padding: 12px 18px !important;
        border-radius: 10px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.02);
    }
    [data-testid="stMetricLabel"] {
        color: #64748b !important;
        font-size: 0.85rem !important;
        font-weight: 600 !important;
    }
    [data-testid="stMetricValue"] {
        font-size: 1.8rem !important;
        font-weight: 700 !important;
        color: #1e293b !important;
    }
    /* Reduz espaços em branco excessivos */
    .block-container {
        padding-top: 2rem !important;
        padding-bottom: 1rem !important;
    }
    </style>
""", unsafe_allow_html=True)

cookie_manager = stx.CookieManager(key="gerenciador_sessao")

# --- GERADOR / VALIDADOR DE TOKEN PARA LINK DIRETO (QR CODE) ---
def gerar_token_contrato(contrato):
    chave_mestra = str(st.secrets.get("CHAVE_QR", "medicoes_chave_padrao")).strip()
    base = f"{str(contrato).strip().upper()}:{chave_mestra}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:10]

# --- 1. AUTENTICAÇÃO ---
def checar_login():
    contrato_qr = st.query_params.get("contrato", "").strip().upper()
    chave_qr = st.query_params.get("chave", "").strip()
    if contrato_qr and chave_qr:
        if chave_qr == gerar_token_contrato(contrato_qr):
            st.session_state["acesso_qr"] = True
            st.session_state["contrato_qr"] = contrato_qr
            return True

    usuarios_validos = st.secrets.get("usuarios", {})

    usuario_cookie = cookie_manager.get(cookie="usuario_medicoes")
    if usuario_cookie and usuario_cookie in usuarios_validos:
        st.session_state["autenticado"] = True
        st.session_state["usuario_atual"] = usuario_cookie
        return True

    if st.session_state.get("autenticado", False):
        return True

    col1, col2, col3 = st.columns([1, 1.2, 1])
    with col2:
        st.markdown("## 🔒 Portal de Medições")
        st.caption("Insira seu login e senha para acompanhar o andamento.")
        with st.form("form_login"):
            usuario = st.text_input("Usuário").strip().lower()
            senha = st.text_input("Senha", type="password")
            lembrar = st.checkbox("Manter conectado por 7 dias", value=True)
            entrar = st.form_submit_button("Entrar", use_container_width=True)

            if entrar:
                if usuario in usuarios_validos and str(usuarios_validos[usuario]) == senha:
                    st.session_state["autenticado"] = True
                    st.session_state["usuario_atual"] = usuario
                    if lembrar:
                        expira = datetime.now() + timedelta(days=7)
                        cookie_manager.set("usuario_medicoes", usuario, expires_at=expira)
                    st.rerun()
                else:
                    st.error("Usuário ou senha inválidos.")
    return False

# --- 2. LEITURA DO GOOGLE DRIVE ---
@st.cache_data(ttl=60)
def baixar_arquivo_drive():
    file_id = st.secrets["DRIVE_FILE_ID"]
    url = f"https://drive.google.com/uc?export=download&id={file_id}"
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    return response.content

@st.cache_data(ttl=60)
def listar_abas(conteudo_bytes):
    excel = pd.ExcelFile(BytesIO(conteudo_bytes), engine="openpyxl")
    abas_status = [aba for aba in excel.sheet_names if "STATUS" in aba.upper()]
    return abas_status if abas_status else excel.sheet_names

@st.cache_data(ttl=60)
def processar_aba(conteudo_bytes, nome_aba):
    df = pd.read_excel(
        BytesIO(conteudo_bytes),
        sheet_name=nome_aba,
        header=2,
        usecols="A:O",
        engine="openpyxl"
    )
    df.columns = [" ".join(str(c).split()) for c in df.columns]
    if "N° CONTRATO" not in df.columns:
        return pd.DataFrame()

    df = df.dropna(subset=["N° CONTRATO"]).copy()
    df = df[~df["N° CONTRATO"].astype(str).str.upper().str.contains("TOTAL")].copy()

    cols_texto = [
        "N° CONTRATO", "EMPRESA", "CRITÉRIOS", "OBJETO", "RESPONSÁVEL", "VIGÊNCIA",
        "N° PERÍODO", "STATUS", "ENV. FONECEDOR ?", "LANÇ. NO RM", "OBS.:"
    ]
    for col in cols_texto:
        if col in df.columns:
            df[col] = df[col].fillna("-").astype(str).str.strip()

    # Converte datas mantendo referência numérica da coluna DATA para cálculo de dias corridos
    fuso_br = timezone(timedelta(hours=-3))
    hoje_br = datetime.now(fuso_br).date()

    if "DATA" in df.columns:
        dt_status = pd.to_datetime(df["DATA"], errors="coerce")
        df["DATA"] = dt_status.dt.strftime("%d/%m/%Y").fillna("-")

        def calcular_dias(row, dt_val):
            st_upper = str(row.get("STATUS", "")).upper()
            vig_upper = str(row.get("VIGÊNCIA", "")).upper()
            # Etapas já concluídas ou sem medição não contam atraso
            if (
                pd.isna(dt_val)
                or "FINANCEIRO" in st_upper
                or "SEM MEDIÇÃO" in st_upper
                or "ENCERRADO" in st_upper
                or "ENCERRADO" in vig_upper
                or st_upper == "-"
            ):
                return None
            dias = (hoje_br - dt_val.date()).days
            return max(dias, 0)

        df["DIAS_PARADO"] = [calcular_dias(row, dt_val) for (_, row), dt_val in zip(df.iterrows(), dt_status)]
    else:
        df["DIAS_PARADO"] = None

    def formatar_tempo(dias):
        if pd.isna(dias):
            return "-"
        d = int(dias)
        if d == 0:
            return "Hoje"
        elif d == 1:
            return "1 dia"
        return f"{d} dias"

    df["TEMPO"] = df["DIAS_PARADO"].apply(formatar_tempo)

    for col_data in ["INICIO", "FIM"]:
        if col_data in df.columns:
            df[col_data] = pd.to_datetime(df[col_data], errors="coerce").dt.strftime("%d/%m/%Y").fillna("-")

    col_valor = next((c for c in df.columns if "VALOR" in c.upper()), None)
    if col_valor:
        serie_val = df[col_valor].astype(str).str.replace("R$", "", regex=False).str.strip()
        df["VALOR_NUM"] = pd.to_numeric(df[col_valor], errors="coerce")
        mask_na = df["VALOR_NUM"].isna()
        if mask_na.any():
            limpo = serie_val[mask_na].str.replace(".", "", regex=False).str.replace(",", ".", regex=False)
            df.loc[mask_na, "VALOR_NUM"] = pd.to_numeric(limpo, errors="coerce")
        df["VALOR_NUM"] = df["VALOR_NUM"].fillna(0.0)
        df["VALOR_EXIBICAO"] = df["VALOR_NUM"].apply(
            lambda x: f"R$ {x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") if x > 0 else "-"
        )
    else:
        df["VALOR_NUM"] = 0.0
        df["VALOR_EXIBICAO"] = "-"

    return df

# --- GERADOR DE ARQUIVO EXCEL (.XLSX) PARA DOWNLOAD ---
def gerar_excel_bytes(df_export):
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df_export.to_excel(writer, index=False, sheet_name="Medicoes_Filtradas")
        ws = writer.sheets["Medicoes_Filtradas"]

        for idx, col_name in enumerate(df_export.columns, 1):
            col_letter = ws.cell(row=1, column=idx).column_letter
            max_len = max(
                df_export[col_name].astype(str).map(len).max() if not df_export.empty else 10,
                len(str(col_name))
            ) + 4
            ws.column_dimensions[col_letter].width = min(max_len, 45)

            if col_name == "VALOR REALIZADO":
                for row_idx in range(2, len(df_export) + 2):
                    cell = ws.cell(row=row_idx, column=idx)
                    cell.number_format = 'R$ #,##0.00'

    return buffer.getvalue()

# --- 3. REGRA DE TRADUÇÃO DE % PARA O FORNECEDOR (OPÇÃO 1: INTELIGENTE) ---
def calcular_etapa_fornecedor(status_interno):
    s = str(status_interno).strip().upper()

    # 0% — Sem medição aberta ou contrato encerrado
    if s in ["-", "", "NAN", "NONE"] or "SEM MEDIÇÃO" in s or "ENCERRADO" in s:
        return 0, "Sem medição aberta para este período"

    # 100% — Concluído / Financeiro
    elif "FINANCEIRO" in s:
        return 100, "Concluído e encaminhado ao setor Financeiro"

    # 90% — Aprovação Final da Gerência (penúltima etapa)
    elif "GERENTE" in s or "VAGNER" in s:
        return 90, "Em aprovação Final"

    # 60% — Etapa com o Fornecedor (assinatura / retorno)
    elif "FORNECEDOR" in s:
        return 60, "Aguardando assinatura / retorno do Fornecedor"

    # 40% — Elaboração e conferência no setor de Medições / Contratos
    elif any(k in s for k in ["MEDIÇÕES", "CONTRATOS", "PROVISORIO", "PROVISÓRIO", "FINALIZADO", "ADITIVO"]):
        return 40, "Em conferência e fechamento no setor de Medições"

    # 10% — Levantamento de informações iniciais / pendências antes de fechar o boletim
    elif any(k in s for k in ["AGUARD", "PENDÊNCIA", "PENDENCIA", "REVISÃO", "REVISAO", "APROPRIAÇÃO", "APROPRIACAO", "ALMOXARIFADO", "SETOR", "ESPELHO"]):
        return 10, "Em levantamento de informações iniciais / apuração"

    # 75% — Qualquer outro texto preenchido = Nome de aprovador/engenheiro (pós-fornecedor)
    return 75, "Assinatura do fornecedor recebida — Em validação interna"

# --- HELPER PARA RESUMO POR RESPONSÁVEL NOS CARDS ---
def formatar_rateio_responsavel(df_sub):
    if df_sub.empty or "RESPONSÁVEL" not in df_sub.columns:
        return "&nbsp;"
    validos = df_sub[df_sub["RESPONSÁVEL"] != "-"]["RESPONSÁVEL"]
    if validos.empty:
        return "&nbsp;"
    contagem = validos.value_counts()
    partes = [f"{nome.title()}: <b>{qtd}</b>" for nome, qtd in contagem.items()]
    return " &bull; ".join(partes)

# --- 4. EXECUÇÃO DO PAINEL ---
if checar_login():
    acesso_via_qr = st.session_state.get("acesso_qr", False)

    if acesso_via_qr:
        escopo = st.session_state.get("contrato_qr", "")
        eh_interno = False
    else:
        usuario_logado = st.session_state.get("usuario_atual", "")
        permissoes = st.secrets.get("permissoes", {})
        escopo = str(permissoes.get(usuario_logado, "TODOS")).strip()
        eh_interno = (escopo.upper() == "TODOS")

    try:
        conteudo_excel = baixar_arquivo_drive()
        abas_disponiveis = listar_abas(conteudo_excel)
    except Exception as e:
        st.error(f"Falha ao conectar com a planilha no Google Drive: {e}")
        st.stop()

    aba_padrao = st.secrets.get("ABA_PLANILHA", abas_disponiveis[0])
    idx_padrao = abas_disponiveis.index(aba_padrao) if aba_padrao in abas_disponiveis else 0

    # ==========================================================
    # VISÃO A: EQUIPE INTERNA (COMPLETA + FILTRO INCLUIR/EXCLUIR)
    # ==========================================================
    if eh_interno:
        st.sidebar.header("🔎 Filtros")
        aba_selecionada = st.sidebar.selectbox("Período / Aba", abas_disponiveis, index=idx_padrao)
        df = processar_aba(conteudo_excel, aba_selecionada)

        if df.empty:
            st.warning("Nenhum dado encontrado nesta aba.")
            st.stop()

        vigencia_sel = st.sidebar.radio("Vigência do Contrato", ["ATIVO", "ENCERRADO", "Todos"], index=0)
        busca = st.sidebar.text_input("Buscar Contrato ou Empresa", placeholder="Ex: 053-0017 ou ARMAC")
        df_base = df if vigencia_sel == "Todos" else df[df["VIGÊNCIA"] == vigencia_sel]

        contagem_base = df_base["STATUS"].value_counts().to_dict()
        lista_status = sorted(contagem_base.keys())

        st.sidebar.markdown("---")
        modo_status = st.sidebar.radio(
            "Filtro de Status / Localização",
            ["Incluir apenas", "Excluir selecionados"],
            horizontal=True
        )
        status_selecionados = st.sidebar.multiselect(
            "Selecione um ou mais status:",
            options=lista_status,
            default=[],
            format_func=lambda s: f"{s} ({contagem_base.get(s, 0)})",
            placeholder="Todos (nenhum filtro aplicado)"
        )

        apenas_atrasados = st.sidebar.checkbox("⚠️ Mostrar apenas paradas há 2+ dias", value=False)

        st.sidebar.markdown("---")
        lista_objeto = ["Todos"] + sorted([x for x in df_base["OBJETO"].unique().tolist() if x != "-"])
        objeto_sel = st.sidebar.selectbox("Objeto", lista_objeto)

        lista_resp = ["Todos"] + sorted([x for x in df_base["RESPONSÁVEL"].unique().tolist() if x != "-"]) if "RESPONSÁVEL" in df_base.columns else ["Todos"]
        resp_sel = st.sidebar.selectbox("Responsável", lista_resp)

        # Aplicação dos filtros
        df_filtrado = df_base.copy()
        if busca:
            termo = busca.lower()
            df_filtrado = df_filtrado[
                df_filtrado["N° CONTRATO"].str.lower().str.contains(termo) |
                df_filtrado["EMPRESA"].str.lower().str.contains(termo)
            ]

        if status_selecionados:
            if modo_status == "Incluir apenas":
                df_filtrado = df_filtrado[df_filtrado["STATUS"].isin(status_selecionados)]
            else:
                df_filtrado = df_filtrado[~df_filtrado["STATUS"].isin(status_selecionados)]

        if apenas_atrasados:
            df_filtrado = df_filtrado[df_filtrado["DIAS_PARADO"].fillna(-1) >= 2]

        if objeto_sel != "Todos":
            df_filtrado = df_filtrado[df_filtrado["OBJETO"] == objeto_sel]

        if resp_sel != "Todos" and "RESPONSÁVEL" in df_filtrado.columns:
            df_filtrado = df_filtrado[df_filtrado["RESPONSÁVEL"] == resp_sel]

        # Prepara colunas para exibição e exportação
        colunas_desejadas = [
            "N° CONTRATO", "EMPRESA", "OBJETO", "RESPONSÁVEL", "VALOR_EXIBICAO",
            "N° PERÍODO", "STATUS", "DATA", "TEMPO", "ENV. FONECEDOR ?", "LANÇ. NO RM", "OBS.:"
        ]
        colunas_existentes = [c for c in colunas_desejadas if c in df_filtrado.columns]
        df_exibir = df_filtrado[colunas_existentes].rename(columns={"VALOR_EXIBICAO": "VALOR REALIZADO"})

        # Prepara versão numérica limpa para o Excel
        colunas_excel = [
            "N° CONTRATO", "EMPRESA", "OBJETO", "RESPONSÁVEL", "VIGÊNCIA", "INICIO", "FIM", "VALOR_NUM",
            "N° PERÍODO", "STATUS", "DATA", "TEMPO", "ENV. FONECEDOR ?", "LANÇ. NO RM", "OBS.:"
        ]
        colunas_excel_existentes = [c for c in colunas_excel if c in df_filtrado.columns]
        df_para_excel = df_filtrado[colunas_excel_existentes].rename(columns={"VALOR_NUM": "VALOR REALIZADO"})
        arquivo_xlsx = gerar_excel_bytes(df_para_excel)
        nome_arquivo = f"Medicoes_{aba_selecionada.replace(' ', '_').replace('.', '')}.xlsx"

        # Cabeçalho com botões Atualizar, Excel e Sair
        topo_esq, topo_dir = st.columns([3.2, 1.8])
        with topo_esq:
            st.title("📊 Status de Medições")
        with topo_dir:
            c_btn1, c_btn2, c_btn3 = st.columns(3)
            with c_btn1:
                if st.button("🔄 Atualizar", use_container_width=True):
                    st.cache_data.clear()
                    st.rerun()
            with c_btn2:
                st.download_button(
                    label="📥 Excel",
                    data=arquivo_xlsx,
                    file_name=nome_arquivo,
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True
                )
            with c_btn3:
                if st.button("Sair", use_container_width=True):
                    st.session_state["autenticado"] = False
                    cookie_manager.delete("usuario_medicoes")
                    st.rerun()

        # --- INDICADORES GERAIS COM SUB-NÚMEROS POR RESPONSÁVEL ---
        total = len(df_filtrado)
        mask_sem_medicao = df_filtrado["STATUS"].str.upper().str.contains("SEM MEDIÇÃO NO PERÍODO", na=False)
        mask_realizadas = (df_filtrado["VALOR_NUM"] > 0) & (~mask_sem_medicao)
        mask_faltantes = (df_filtrado["VALOR_NUM"] <= 0) & (~mask_sem_medicao)

        df_realizadas = df_filtrado[mask_realizadas]
        df_faltantes = df_filtrado[mask_faltantes]
        df_sem_medicao = df_filtrado[mask_sem_medicao]

        realizadas = len(df_realizadas)
        faltantes = len(df_faltantes)
        sem_medicao = len(df_sem_medicao)
        valor_total = df_filtrado["VALOR_NUM"].sum()
        valor_formatado = f"R$ {valor_total:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

        sub_total = formatar_rateio_responsavel(df_filtrado)
        sub_realizadas = formatar_rateio_responsavel(df_realizadas)
        sub_faltantes = formatar_rateio_responsavel(df_faltantes)
        sub_sem_medicao = formatar_rateio_responsavel(df_sem_medicao)

        def render_kpi_card(col, titulo, valor, sub_html):
            col.markdown(
                f'<div class="kpi-card">'
                f'<div><div class="kpi-label">{titulo}</div>'
                f'<div class="kpi-value">{valor}</div></div>'
                f'<div class="kpi-sub">{sub_html}</div>'
                f'</div>',
                unsafe_allow_html=True
            )

        m1, m2, m3, m4, m5 = st.columns([1, 1, 1, 1.15, 1.35])
        render_kpi_card(m1, "Contratos Filtrados", total, sub_total)
        render_kpi_card(m2, "Realizadas (c/ Valor)", realizadas, sub_realizadas)
        render_kpi_card(m3, "Faltantes / Zeradas", faltantes, sub_faltantes)
        render_kpi_card(m4, "Sem Medição no Período", sem_medicao, sub_sem_medicao)
        render_kpi_card(m5, "Valor Realizado", valor_formatado, "Soma financeira da seleção")

        st.markdown("<div style='margin-bottom: 12px;'></div>", unsafe_allow_html=True)

        # --- CONTAGEM DETALHADA EM BADGES COMPACTOS (COM ALERTA DE 2+ DIAS POR PESSOA) ---
        if not df_filtrado.empty:
            resumo_status = df_filtrado["STATUS"].value_counts().items()
            atrasos_por_status = (
                df_filtrado[df_filtrado["DIAS_PARADO"].fillna(-1) >= 2]["STATUS"]
                .value_counts()
                .to_dict()
            )
            badges_list = []
            for st_nome, qtd in resumo_status:
                qtd_atraso = atrasos_por_status.get(st_nome, 0)
                badge_atraso = f'<span class="delay-count">⚠️ {qtd_atraso}</span>' if qtd_atraso > 0 else ""
                badges_list.append(
                    f'<span class="status-badge">{st_nome}<span class="count">{qtd}</span>{badge_atraso}</span>'
                )
            badges_html = "".join(badges_list)
            st.markdown(
                f'<div class="status-container">'
                f'<span class="status-title">📍 Quantidades na seleção atual ({total} total):</span>'
                f'{badges_html}'
                f'</div>',
                unsafe_allow_html=True
            )

        st.divider()

        def colorir_status(val):
            v = str(val).upper()
            if "FINANCEIRO" in v:
                return "background-color: #198754; color: white; font-weight: bold;"
            elif "MEDIÇÕES" in v or "PENDÊNCIA" in v:
                return "background-color: #dc3545; color: white; font-weight: bold;"
            elif "GERENTE" in v:
                return "background-color: #0d6efd; color: white; font-weight: bold;"
            elif "FORNECEDOR" in v or "TIAGO" in v or "PEDRO" in v or "ADITIVO" in v:
                return "background-color: #ffc107; color: black; font-weight: bold;"
            return ""

        def colorir_tempo(val):
            v = str(val)
            if "dias" in v:
                try:
                    num = int(v.split()[0])
                    if num >= 2:
                        return "background-color: #fee2e2; color: #b91c1c; font-weight: bold;"
                except ValueError:
                    pass
            return ""

        estilo_tabela = (
            df_exibir.style
            .map(colorir_status, subset=["STATUS"])
            .map(colorir_tempo, subset=["TEMPO"])
        )

        evento_tabela = st.dataframe(
            estilo_tabela,
            use_container_width=False,
            hide_index=True,
            height=550,
            on_select="rerun",
            selection_mode="single-row",
            column_config={
                "N° CONTRATO": st.column_config.TextColumn("N° CONTRATO", width=115),
                "EMPRESA": st.column_config.TextColumn("EMPRESA", width=210),
                "OBJETO": st.column_config.TextColumn("OBJETO", width=120),
                "RESPONSÁVEL": st.column_config.TextColumn("RESPONSÁVEL", width=110),
                "VALOR REALIZADO": st.column_config.TextColumn("VALOR REALIZADO", width=135),
                "N° PERÍODO": st.column_config.TextColumn("N° PERÍODO", width=85),
                "STATUS": st.column_config.TextColumn("STATUS", width=210),
                "DATA": st.column_config.TextColumn("DATA", width=95),
                "TEMPO": st.column_config.TextColumn("TEMPO", width=80),
                "ENV. FONECEDOR ?": st.column_config.TextColumn("ENV. FORN.?", width=85),
                "LANÇ. NO RM": st.column_config.TextColumn("LANÇ. RM", width=80),
                "OBS.:": st.column_config.TextColumn("OBS.:", width=350),
            }
        )

        # Mostra a observação completa e o link direto do fornecedor ao clicar em qualquer linha
        linhas_selecionadas = evento_tabela.selection.rows
        if linhas_selecionadas:
            idx_linha = linhas_selecionadas[0]
            reg = df_exibir.iloc[idx_linha]
            contrato_sel = str(reg["N° CONTRATO"]).strip()
            url_base = str(st.secrets.get("URL_BASE", "")).rstrip("/")
            token_sel = gerar_token_contrato(contrato_sel)
            link_fornecedor = (
                f"{url_base}/?contrato={quote(contrato_sel)}&chave={token_sel}"
                if url_base else f"?contrato={quote(contrato_sel)}&chave={token_sel}"
            )

            st.info(
                f"📝 **Observação completa — {contrato_sel} ({reg['EMPRESA']}):** "
                f"{reg['OBS.:']}"
            )
            st.caption("🔗 **Link direto para o fornecedor (para gerar QR Code ou enviar no WhatsApp):**")
            st.code(link_fornecedor, language=None)

    # ==========================================================
    # VISÃO B: FORNECEDOR (RESTRITA AO CONTRATO + % PROGRESSO)
    # ==========================================================
    else:
        topo_esq, topo_dir = st.columns([4, 1])
        with topo_esq:
            st.title("📋 Acompanhamento de Medição")
        with topo_dir:
            if acesso_via_qr:
                if st.button("🔄 Atualizar", use_container_width=True):
                    st.cache_data.clear()
                    st.rerun()
            else:
                c_btn1, c_btn2 = st.columns(2)
                with c_btn1:
                    if st.button("🔄 Atualizar", use_container_width=True):
                        st.cache_data.clear()
                        st.rerun()
                with c_btn2:
                    if st.button("Sair", use_container_width=True):
                        st.session_state["autenticado"] = False
                        cookie_manager.delete("usuario_medicoes")
                        st.rerun()

        aba_selecionada = st.selectbox("Selecione o Período de Referência:", abas_disponiveis, index=idx_padrao)
        df = processar_aba(conteudo_excel, aba_selecionada)

        contratos_permitidos = [c.strip().upper() for c in escopo.split(",")]
        df_forn = df[df["N° CONTRATO"].str.upper().isin(contratos_permitidos)].copy()

        if df_forn.empty:
            st.info("Nenhum registro localizado para o seu contrato neste período.")
            st.stop()

        for _, row in df_forn.iterrows():
            pct, descricao_etapa = calcular_etapa_fornecedor(row["STATUS"])

            with st.container(border=True):
                c1, c2 = st.columns([3, 1])
                with c1:
                    st.subheader(f"{row['EMPRESA']} — Contrato {row['N° CONTRATO']}")
                    st.caption(f"Período: {row.get('INICIO', '-')} a {row.get('FIM', '-')}  |  Medição Nº: {row.get('N° PERÍODO', '-')}")
                with c2:
                    st.metric("Progresso de Assinaturas", f"{pct}%")

                st.progress(pct / 100.0)
                st.markdown(f"**Situação Atual:** {descricao_etapa} *(Atualizado em {row.get('DATA', '-')})*")

                if pct == 60:
                    st.warning("Ação necessária: A medição já foi enviada e aguarda assinatura/retorno da sua empresa.")
                elif pct == 100:
                    st.success("Processo de assinatura concluído e encaminhado ao setor Financeiro.")
                    st.error(
                        "🚫 **ATENÇÃO — NÃO EMITA NOTA FISCAL SEM AUTORIZAÇÃO:** "
                        "A emissão da Nota Fiscal (NF) só deve ser realizada após liberação expressa do setor Financeiro. "
                        "Para solicitar autorização de faturamento, entre em contato pelos canais abaixo:\n\n"
                        "📞 **Telefone / WhatsApp:** +55 85 8964-3282 — Financeiro Agis (Carlos Fernandes)\n\n"
                        "✉️ **E-mails:**\n"
                        "- **Carlos Fernandes:** cfernandes@grupoagis.com.br\n"
                        "- **Camila Cristina:** cgaldino@grupoagis.com.br\n"
                        "- **Vagner Luis Sales:** vlsales@grupoagis.com.br"
                    )
