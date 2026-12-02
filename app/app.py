import streamlit as st
import mysql.connector
from mysql.connector import Error
import pandas as pd
from datetime import datetime

# ==============================================================================
# 1. CONFIGURAÇÃO DE CONEXÃO COM O BANCO DE DADOS (MySQL / MariaDB)
# ==============================================================================
DB_CONFIG = {
    "host": "127.0.0.1",       # Na VM VirtualBox, altere para o IP da máquina virtual
    "port": 3306,              # Altere para 3307 se você mudou a porta na instalação
    "user": "root",
    "password": "3261@3655Ab",  # <--- COLOQUE SUA SENHA DO MYSQL AQUI
    "database": "saude_digital_a3"
}

def get_connection():
    """Estabelece e retorna uma conexão ativa com o SGBD."""
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        return conn
    except Error as e:
        st.error(f"Erro ao conectar ao MySQL: {e}")
        return None

def run_query(query, params=None, fetch=False):
    """Executa comandos SQL (SELECT, INSERT, UPDATE, DELETE) de forma segura."""
    conn = get_connection()
    if not conn:
        return None
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(query, params or ())
        if fetch:
            result = cursor.fetchall()
            return result
        else:
            conn.commit()
            return True
    except Error as e:
        conn.rollback()
        st.error(f"Erro na operação SQL: {e}")
        return False
    finally:
        cursor.close()
        conn.close()

# ==============================================================================
# 2. CONFIGURAÇÃO DA INTERFACE STREAMLIT
# ==============================================================================
st.set_page_config(
    page_title="Clínica SaúdeDigital - Prontuário Eletrônico",
    page_icon="🏥",
    layout="wide"
)

st.title("🏥 Clínica SaúdeDigital — Sistema de Gestão de Prontuários (A3)")
st.markdown("Interface integrada ao SGBDR MySQL/MariaDB para manipulação de registros clínicos.")

# Criação das abas do CRUD
aba_consulta, aba_paciente, aba_atendimento, aba_gerenciar = st.tabs([
    "🔍 Consultar Prontuários (Read)",
    "👤 Cadastrar Paciente (Create)",
    "🩺 Novo Atendimento (Create)",
    "⚙️ Atualizar / Excluir (Update & Delete)"
])

# ==============================================================================
# ABA 1: CONSULTA (READ) — Médicos, Atendimentos e Prontuários
# ==============================================================================
with aba_consulta:
    st.subheader("Consulta de Atendimentos e Prontuários")

    # Filtros dinâmicos
    col1, col2, col3 = st.columns(3)
    
    # Busca lista de profissionais para o filtro
    profissionais = run_query("SELECT registro_conselho, nome, funcao FROM profissional_saude ORDER BY nome", fetch=True) or []
    opcoes_prof = ["Todos"] + [f"{p['nome']} ({p['registro_conselho']})" for p in profissionais]
    
    # Busca tipos de atendimento para o filtro
    tipos = run_query("SELECT id_tipo, descricao FROM tipo_atendimento ORDER BY descricao", fetch=True) or []
    opcoes_tipos = ["Todos"] + [t['descricao'] for t in tipos]

    with col1:
        filtro_prof = st.selectbox("Filtrar por Profissional:", opcoes_prof)
    with col2:
        filtro_tipo = st.selectbox("Filtrar por Tipo de Atendimento:", opcoes_tipos)
    with col3:
        filtro_cns = st.text_input("Buscar por CNS do Paciente (15 dígitos):")

    # Montagem dinâmica da query DQL com JOINs
    sql_consulta = """
        SELECT 
            a.id_atendimento AS 'ID Atendimento',
            a.data_hora_atendimento AS 'Data/Hora',
            p.cns_paciente AS 'CNS Paciente',
            p.nome_completo AS 'Paciente',
            t.descricao AS 'Tipo',
            prof.nome AS 'Profissional',
            prof.funcao AS 'Função',
            a.diagnostico_cid10 AS 'CID-10',
            a.motivo_consulta AS 'Motivo',
            a.conduta AS 'Conduta',
            a.status_registro_blockchain AS 'Status Blockchain'
        FROM atendimento a
        INNER JOIN paciente p ON a.cns_paciente = p.cns_paciente
        INNER JOIN tipo_atendimento t ON a.id_tipo_atendimento = t.id_tipo
        INNER JOIN profissional_saude prof ON a.registro_profissional = prof.registro_conselho
        WHERE 1=1
    """
    params_consulta = []

    if filtro_prof != "Todos":
        reg_selecionado = filtro_prof.split("(")[1].replace(")", "")
        sql_consulta += " AND a.registro_profissional = %s"
        params_consulta.append(reg_selecionado)

    if filtro_tipo != "Todos":
        sql_consulta += " AND t.descricao = %s"
        params_consulta.append(filtro_tipo)

    if filtro_cns.strip():
        sql_consulta += " AND a.cns_paciente LIKE %s"
        params_consulta.append(f"%{filtro_cns.strip()}%")

    sql_consulta += " ORDER BY a.data_hora_atendimento DESC"

    dados_atendimentos = run_query(sql_consulta, tuple(params_consulta), fetch=True)

    if dados_atendimentos:
        df_atend = pd.DataFrame(dados_atendimentos)
        st.dataframe(df_atend, use_container_width=True, hide_index=True)

        # Detalhamento de Procedimentos do Atendimento Selecionado
        st.divider()
        st.markdown("#### 📋 Detalhar Procedimentos e Medições de um Atendimento")
        ids_disponiveis = [row['ID Atendimento'] for row in dados_atendimentos]
        id_selecionado = st.selectbox("Selecione o ID do Atendimento para inspecionar procedimentos:", ids_disponiveis)

        if id_selecionado:
            sql_proc = """
                SELECT 
                    pr.nome_procedimento AS 'Procedimento Realizado',
                    pd.chave_detalhe AS 'Parâmetro',
                    pd.valor_detalhe AS 'Valor Registrado'
                FROM procedimento_realizado pr
                LEFT JOIN procedimento_detalhe pd ON pr.id_procedimento = pd.id_procedimento
                WHERE pr.id_atendimento = %s
            """
            detalhes_proc = run_query(sql_proc, (id_selecionado,), fetch=True)
            if detalhes_proc:
                st.table(pd.DataFrame(detalhes_proc))
            else:
                st.info("Nenhum procedimento específico registrado para este atendimento.")
    else:
        st.warning("Nenhum atendimento encontrado com os filtros informados.")

    # Exibição rápida do quadro de profissionais cadastrados
    with st.expander("👨‍⚕️ Ver Quadro de Profissionais de Saúde Cadastrados"):
        if profissionais:
            st.dataframe(pd.DataFrame(profissionais), use_container_width=True, hide_index=True)

# ==============================================================================
# ABA 2: CADASTRO DE PACIENTE (CREATE)
# ==============================================================================
with aba_paciente:
    st.subheader("Cadastrar Novo Paciente")
    with st.form("form_novo_paciente", clear_on_submit=True):
        cns_novo = st.text_input("Cartão Nacional de Saúde (CNS - 15 dígitos):", max_chars=15, placeholder="Ex: 900000000010011")
        nome_novo = st.text_input("Nome Completo do Paciente:", placeholder="Ex: João da Silva Santos")
        submitted_pac = st.form_submit_button("💾 Salvar Paciente")

        if submitted_pac:
            if len(cns_novo.strip()) != 15 or not cns_novo.isdigit():
                st.error("O CNS deve conter exatamente 15 dígitos numéricos.")
            elif not nome_novo.strip():
                st.error("Informe o nome completo do paciente.")
            else:
                sql_ins_pac = "INSERT INTO paciente (cns_paciente, nome_completo, ativo) VALUES (%s, %s, TRUE)"
                if run_query(sql_ins_pac, (cns_novo.strip(), nome_novo.strip())):
                    st.success(f"Paciente '{nome_novo}' (CNS: {cns_novo}) cadastrado com sucesso!")

    st.markdown("#### Pacientes Cadastrados no Sistema")
    lista_pacientes = run_query("SELECT cns_paciente AS 'CNS', nome_completo AS 'Nome Completo', IF(ativo, 'Ativo', 'Inativo') AS 'Status' FROM paciente", fetch=True)
    if lista_pacientes:
        st.dataframe(pd.DataFrame(lista_pacientes), use_container_width=True, hide_index=True)

# ==============================================================================
# ABA 3: NOVO ATENDIMENTO / AGENDAMENTO (CREATE)
# ==============================================================================
with aba_atendimento:
    st.subheader("Registrar Novo Atendimento Clínico")

    pacientes_ativos = run_query("SELECT cns_paciente, nome_completo FROM paciente WHERE ativo = TRUE ORDER BY nome_completo", fetch=True) or []
    unidades = run_query("SELECT cnes, nome FROM unidade_saude", fetch=True) or []

    if not pacientes_ativos or not profissionais or not tipos or not unidades:
        st.warning("Certifique-se de que existem pacientes ativos, profissionais, tipos e unidades cadastrados.")
    else:
        with st.form("form_novo_atendimento", clear_on_submit=True):
            c1, c2 = st.columns(2)
            with c1:
                id_atend_novo = st.text_input("ID do Atendimento:", value=f"ATND-{datetime.now().strftime('%Y%m%d-%H%M')}")
                pac_selecionado = st.selectbox(
                    "Paciente:",
                    options=[p['cns_paciente'] for p in pacientes_ativos],
                    format_func=lambda x: next((f"{p['nome_completo']} ({p['cns_paciente']})" for p in pacientes_ativos if p['cns_paciente'] == x), x)
                )
                prof_selecionado = st.selectbox(
                    "Profissional Responsável:",
                    options=[p['registro_conselho'] for p in profissionais],
                    format_func=lambda x: next((f"{p['nome']} - {p['funcao']}" for p in profissionais if p['registro_conselho'] == x), x)
                )
            with c2:
                unidade_selecionada = st.selectbox(
                    "Unidade de Saúde:",
                    options=[u['cnes'] for u in unidades],
                    format_func=lambda x: next((f"{u['nome']} (CNES: {u['cnes']})" for u in unidades if u['cnes'] == x), x)
                )
                tipo_selecionado = st.selectbox(
                    "Tipo de Atendimento:",
                    options=[t['id_tipo'] for t in tipos],
                    format_func=lambda x: next((t['descricao'] for t in tipos if t['id_tipo'] == x), str(x))
                )
                cid_novo = st.text_input("Diagnóstico CID-10:", placeholder="Ex: J00")

            c3, c4 = st.columns(2)
            with c3:
                peso_novo = st.number_input("Peso (kg) [Deixe 0 se não aferido]:", min_value=0.0, step=0.1)
            with c4:
                altura_nova = st.number_input("Altura (cm) [Deixe 0 se não aferida]:", min_value=0.0, step=0.5)

            motivo_novo = st.text_input("Motivo da Consulta:", placeholder="Ex: Dor de garganta e coriza")
            historico_novo = st.text_area("Histórico da Doença Atual:", placeholder="Ex: Sintomas iniciados há 2 dias, sem febre.")
            conduta_nova = st.text_area("Conduta Médica / Prescrição:", placeholder="Ex: Repouso, hidratação e sintomáticos.")

            st.markdown("**Procedimento Realizado (Opcional)**")
            cp1, cp2, cp3 = st.columns(3)
            with cp1:
                proc_nome = st.text_input("Nome do Procedimento:", placeholder="Ex: Aferição de temperatura")
            with cp2:
                proc_chave = st.text_input("Parâmetro (Chave):", placeholder="Ex: valorC")
            with cp3:
                proc_valor = st.text_input("Valor Medido:", placeholder="Ex: 36.8")

            submitted_atend = st.form_submit_button("✅ Gravar Atendimento no Banco")

            if submitted_atend:
                if not id_atend_novo or not cid_novo or not motivo_novo or not historico_novo or not conduta_nova:
                    st.error("Preencha todos os campos clínicos obrigatórios (ID, CID-10, Motivo, Histórico e Conduta).")
                else:
                    peso_db = peso_novo if peso_novo > 0 else None
                    altura_db = altura_nova if altura_nova > 0 else None

                    sql_ins_atend = """
                        INSERT INTO atendimento (
                            id_atendimento, cns_paciente, cnes_unidade, registro_profissional,
                            id_tipo_atendimento, data_hora_atendimento, motivo_consulta,
                            historico_doenca_atual, diagnostico_cid10, conduta,
                            status_registro_blockchain, peso_kg, altura_cm
                        ) VALUES (%s, %s, %s, %s, %s, NOW(), %s, %s, %s, %s, 'Pendente de Validação', %s, %s)
                    """
                    params_atend = (
                        id_atend_novo.strip(), pac_selecionado, unidade_selecionada,
                        prof_selecionado, tipo_selecionado, motivo_novo.strip(),
                        historico_novo.strip(), cid_novo.strip().upper(), conduta_nova.strip(),
                        peso_db, altura_db
                    )

                    if run_query(sql_ins_atend, params_atend):
                        if proc_nome.strip():
                            conn = get_connection()
                            cur = conn.cursor()
                            cur.execute(
                                "INSERT INTO procedimento_realizado (id_atendimento, nome_procedimento) VALUES (%s, %s)",
                                (id_atend_novo.strip(), proc_nome.strip())
                            )
                            id_proc_gerado = cur.lastrowid
                            if proc_chave.strip() and proc_valor.strip():
                                cur.execute(
                                    "INSERT INTO procedimento_detalhe (id_procedimento, chave_detalhe, valor_detalhe) VALUES (%s, %s, %s)",
                                    (id_proc_gerado, proc_chave.strip(), proc_valor.strip())
                                )
                            conn.commit()
                            cur.close()
                            conn.close()

                        st.success(f"Atendimento '{id_atend_novo}' registrado com sucesso no MySQL!")
# ==============================================================================
# ABA 4: ATUALIZAR E EXCLUIR / INATIVAR (UPDATE & DELETE)
# ==============================================================================
with aba_gerenciar:
    col_upd, col_del = st.columns(2)

    # --- BLOCO DE ATUALIZAÇÃO (UPDATE) ---
    with col_upd:
        st.subheader("🔄 Atualizar Status Blockchain (Update)")
        todos_atend = run_query("SELECT id_atendimento, status_registro_blockchain FROM atendimento ORDER BY id_atendimento", fetch=True) or []
        if todos_atend:
            atend_upd = st.selectbox(
                "Selecione o Atendimento:",
                options=[a['id_atendimento'] for a in todos_atend],
                format_func=lambda x: next((f"{a['id_atendimento']} [{a['status_registro_blockchain']}]" for a in todos_atend if a['id_atendimento'] == x), x),
                key="sel_upd"
            )
            novo_status = st.selectbox("Novo Status de Validação:", ["Validado", "Pendente de Validação", "Rejeitado"])
            if st.button("Atualizar Status"):
                if run_query("UPDATE atendimento SET status_registro_blockchain = %s WHERE id_atendimento = %s", (novo_status, atend_upd)):
                    st.success(f"Status do atendimento {atend_upd} atualizado para '{novo_status}'!")
                    st.rerun()

    # --- BLOCO DE EXCLUSÃO / INATIVAÇÃO (DELETE) ---
    with col_del:
        st.subheader("🗑️ Exclusão e Inativação (Delete)")
        
        st.markdown("**1. Excluir Atendimento (Remoção Física)**")
        if todos_atend:
            atend_del = st.selectbox(
                "Selecione o Atendimento para Excluir:",
                options=[a['id_atendimento'] for a in todos_atend],
                key="sel_del_atend"
            )
            if st.button("❌ Excluir Atendimento Permanentemente", type="primary"):
                if run_query("DELETE FROM atendimento WHERE id_atendimento = %s", (atend_del,)):
                    st.warning(f"Atendimento {atend_del} e seus procedimentos vinculados foram excluídos!")
                    st.rerun()

        st.divider()

        st.markdown("**2. Inativar/Reativar Paciente (Exclusão Lógica)**")
        todos_pac = run_query("SELECT cns_paciente, nome_completo, ativo FROM paciente", fetch=True) or []
        if todos_pac:
            pac_inativar = st.selectbox(
                "Selecione o Paciente:",
                options=[p['cns_paciente'] for p in todos_pac],
                format_func=lambda x: next((f"{p['nome_completo']} ({'Ativo' if p['ativo'] else 'Inativo'})" for p in todos_pac if p['cns_paciente'] == x), x),
                key="sel_inat_pac"
            )
            c_b1, c_b2 = st.columns(2)
            with c_b1:
                if st.button("🚫 Inativar Paciente"):
                    if run_query("UPDATE paciente SET ativo = FALSE WHERE cns_paciente = %s", (pac_inativar,)):
                        st.info("Paciente marcado como INATIVO (histórico preservado).")
                        st.rerun()
            with c_b2:
                if st.button("✅ Reativar Paciente"):
                    if run_query("UPDATE paciente SET ativo = TRUE WHERE cns_paciente = %s", (pac_inativar,)):
                        st.success("Paciente REATIVADO com sucesso.")
                        st.rerun()

