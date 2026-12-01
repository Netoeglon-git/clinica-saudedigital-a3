"""
Aplicação CRUD - Clínica SaúdeDigital (Projeto Integrador A3)

Funções implementadas:
  - Consultar Prontuários (Read): filtros por nome, CNS, tipo e período.
  - Cadastrar Paciente (Create): INSERT na tabela `paciente`.

Como executar:
  pip install streamlit mysql-connector-python pandas
  streamlit run app.py

A conexão usa variáveis de ambiente (com valores padrão do laboratório):
  DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME
"""

import os
from datetime import date, timedelta

import mysql.connector
from mysql.connector import errorcode
import pandas as pd
import streamlit as st

# ---------------------------------------------------------------------------
# Configuração da conexão com o MariaDB que roda na VM (VirtualBox)
# ---------------------------------------------------------------------------
DB_CONFIG = {
    "host": os.getenv("DB_HOST", "192.168.100.19"),
    "port": int(os.getenv("DB_PORT", "3306")),
    "user": os.getenv("DB_USER", "dba"),
    "password": os.getenv("DB_PASSWORD", "dba123"),
    "database": os.getenv("DB_NAME", "saude_digital_a3"),
    "charset": "utf8mb4",
    # Collation explícita: evita incompatibilidade entre o conector e o MariaDB
    "collation": "utf8mb4_unicode_ci",
}


def get_connection():
    """Abre uma nova conexão com o banco usando DB_CONFIG."""
    return mysql.connector.connect(**DB_CONFIG)


def executar_consulta(sql, params=()):
    """
    Executa um SELECT parametrizado e devolve uma lista de dicionários.
    Usar parâmetros (%s) evita SQL Injection.
    """
    conn = get_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(sql, params)
        return cursor.fetchall()
    finally:
        conn.close()


def executar_comando(sql, params=()):
    """Executa um INSERT/UPDATE/DELETE parametrizado e confirma (commit)."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(sql, params)
        conn.commit()
        return cursor.rowcount
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Tela 1: Consultar Prontuários (READ)
# ---------------------------------------------------------------------------
def tela_consultar_prontuarios():
    st.header("Consultar Prontuários")

    # Lista de tipos de atendimento para o filtro (SELECT simples)
    tipos = executar_consulta(
        "SELECT id_tipo, descricao FROM tipo_atendimento ORDER BY descricao"
    )
    opcoes_tipo = {"Todos": None}
    opcoes_tipo.update({t["descricao"]: t["id_tipo"] for t in tipos})

    # Filtros da tela
    col1, col2 = st.columns(2)
    nome = col1.text_input("Nome do paciente (contém)")
    cns = col2.text_input("CNS do paciente (exato)")
    col3, col4 = st.columns(2)
    tipo_escolhido = col3.selectbox("Tipo de atendimento", list(opcoes_tipo))
    periodo = col4.date_input(
        "Período", value=(date(2020, 1, 1), date.today())
    )

    # O date_input devolve 1 data se o usuário ainda não escolheu o fim
    if isinstance(periodo, tuple) and len(periodo) == 2:
        data_ini, data_fim = periodo
    else:
        st.info("Selecione a data inicial e a data final do período.")
        return

    # Monta a cláusula WHERE dinamicamente, sempre com parâmetros
    condicoes = [
        "a.data_hora_atendimento >= %s",
        "a.data_hora_atendimento < %s",  # < dia seguinte inclui o dia final inteiro
    ]
    params = [data_ini, data_fim + timedelta(days=1)]

    if nome:
        condicoes.append("p.nome_completo LIKE %s")
        params.append(f"%{nome}%")
    if cns:
        condicoes.append("p.cns_paciente = %s")
        params.append(cns.strip())
    if opcoes_tipo[tipo_escolhido] is not None:
        condicoes.append("a.id_tipo_atendimento = %s")
        params.append(opcoes_tipo[tipo_escolhido])

    # Consulta principal: junção múltipla (INNER JOIN) de 4 tabelas
    sql = f"""
        SELECT a.id_atendimento        AS Atendimento,
               a.data_hora_atendimento AS Data_Hora,
               p.nome_completo         AS Paciente,
               p.cns_paciente          AS CNS,
               ps.nome                 AS Profissional,
               ps.funcao               AS Funcao,
               t.descricao             AS Tipo,
               a.motivo_consulta       AS Motivo,
               a.diagnostico_cid10     AS CID10,
               a.conduta               AS Conduta,
               a.status_registro_blockchain AS Status
        FROM atendimento a
        INNER JOIN paciente p            ON p.cns_paciente = a.cns_paciente
        INNER JOIN profissional_saude ps ON ps.registro_conselho = a.registro_profissional
        INNER JOIN tipo_atendimento t    ON t.id_tipo = a.id_tipo_atendimento
        WHERE {" AND ".join(condicoes)}
        ORDER BY a.data_hora_atendimento DESC
    """
    linhas = executar_consulta(sql, tuple(params))

    if not linhas:
        st.warning("Nenhum prontuário encontrado com esses filtros.")
        return

    st.success(f"{len(linhas)} atendimento(s) encontrado(s).")
    st.dataframe(pd.DataFrame(linhas), use_container_width=True, hide_index=True)

    # Detalhe dos procedimentos de um atendimento escolhido
    st.subheader("Procedimentos do atendimento")
    escolhido = st.selectbox(
        "Escolha um atendimento", [l["Atendimento"] for l in linhas]
    )
    # LEFT JOIN: mostra o procedimento mesmo que não tenha detalhes
    # GROUP BY + GROUP_CONCAT: junta os detalhes de cada procedimento em uma linha
    procedimentos = executar_consulta(
        """
        SELECT pr.nome_procedimento AS Procedimento,
               GROUP_CONCAT(CONCAT(d.chave_detalhe, ': ', d.valor_detalhe)
                            SEPARATOR '; ') AS Detalhes
        FROM procedimento_realizado pr
        LEFT JOIN procedimento_detalhe d ON d.id_procedimento = pr.id_procedimento
        WHERE pr.id_atendimento = %s
        GROUP BY pr.id_procedimento, pr.nome_procedimento
        """,
        (escolhido,),
    )
    if procedimentos:
        st.table(pd.DataFrame(procedimentos))
    else:
        st.info("Sem procedimentos registrados para este atendimento.")


# ---------------------------------------------------------------------------
# Tela 2: Cadastrar Paciente (CREATE)
# ---------------------------------------------------------------------------
def tela_cadastrar_paciente():
    st.header("Cadastrar Paciente")

    with st.form("form_paciente", clear_on_submit=True):
        cns = st.text_input("CNS (15 dígitos)", max_chars=15)
        nome = st.text_input("Nome completo", max_chars=120)
        enviado = st.form_submit_button("Cadastrar")

    if not enviado:
        return

    # Validações antes de falar com o banco
    cns = cns.strip()
    nome = nome.strip()
    if not (cns.isdigit() and len(cns) == 15):
        st.error("O CNS deve ter exatamente 15 dígitos numéricos.")
        return
    if not nome:
        st.error("Informe o nome completo do paciente.")
        return

    try:
        # INSERT parametrizado; `ativo` usa o DEFAULT 1 da tabela
        executar_comando(
            "INSERT INTO paciente (cns_paciente, nome_completo) VALUES (%s, %s)",
            (cns, nome),
        )
        st.success(f"Paciente '{nome}' cadastrado com sucesso.")
    except mysql.connector.Error as erro:
        if erro.errno == errorcode.ER_DUP_ENTRY:
            # Violação da PRIMARY KEY: CNS já existe
            st.error("Já existe um paciente com esse CNS.")
        else:
            st.error(f"Erro ao cadastrar: {erro}")

    # Lista dos últimos pacientes para confirmar a persistência no banco
    st.subheader("Pacientes cadastrados")
    pacientes = executar_consulta(
        "SELECT cns_paciente AS CNS, nome_completo AS Nome, ativo AS Ativo "
        "FROM paciente ORDER BY cns_paciente DESC LIMIT 15"
    )
    st.dataframe(pd.DataFrame(pacientes), use_container_width=True, hide_index=True)


# ---------------------------------------------------------------------------
# Programa principal
# ---------------------------------------------------------------------------
def main():
    st.set_page_config(page_title="SaúdeDigital", layout="wide")
    st.title("Clínica SaúdeDigital")

    # Testa a conexão logo no início, com mensagem clara se falhar
    try:
        get_connection().close()
    except mysql.connector.Error as erro:
        st.error(f"Não foi possível conectar ao banco: {erro}")
        st.stop()

    menu = st.sidebar.radio(
        "Menu", ["Consultar Prontuários", "Cadastrar Paciente"]
    )
    if menu == "Consultar Prontuários":
        tela_consultar_prontuarios()
    else:
        tela_cadastrar_paciente()


if __name__ == "__main__":
    main()
