import streamlit as st
import pandas as pd
from pathlib import Path
import os
import time

# Importa as classes do seu arquivo de backend
from backend import SistemaRecrutamento

# --- CONFIGURAÇÃO DA PÁGINA ---
# st.set_page_config deve ser a primeira chamada Streamlit
st.set_page_config(
    page_title="ResAn: Analisador de Currículos",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded" # Expande a sidebar por padrão
)

# --- SIDEBAR (Barra Lateral) ---
with st.sidebar:
    st.image("logo.png", width=250) # Caminho para sua logo
    st.title("ResAn: Menu")
    st.markdown("---")
    st.write("Bem-vindo ao ResAn, seu assistente inteligente para recrutamento e seleção.")
    st.markdown("---")
    
    # Adicionando um link para o GitHub (exemplo)
    st.markdown("Desenvolvido por: [Seu Nome/Organização](https://github.com/seu-usuario)")
    st.markdown("Versão: 1.0.0")

# --- INICIALIZAÇÃO DO SISTEMA E ESTADO DA SESSÃO ---
if 'sistema' not in st.session_state:
    if not os.path.exists('curriculos_upload'):
        os.makedirs('curriculos_upload')
    
    st.session_state.sistema = SistemaRecrutamento()
    st.info("Sistema de Recrutamento ResAn inicializado.")
    
def limpar_uploads():
    folder = 'curriculos_upload'
    for filename in os.listdir(folder):
        file_path = os.path.join(folder, filename)
        if os.path.isfile(file_path):
            os.unlink(file_path)

# --- LAYOUT DA INTERFACE ---

st.title("🚀 Analisador de Currículos com Inteligência Artificial")
st.markdown("Faça o upload dos currículos, descreva os requisitos da vaga e deixe a IA classificar os melhores candidatos.")

tab_analise, tab_relatorios, tab_candidatos = st.tabs(["Análise de Vaga", "Relatórios Gerais", "Gerenciar Candidatos"])

# --- ABA 1: ANÁLISE DE VAGA ---
with tab_analise:
    st.header("Analisar Candidatos para uma Vaga")

    col1, col2 = st.columns([1, 2])

    with col1:
        st.subheader("1. Adicionar Currículos")
        uploaded_files = st.file_uploader(
            "Selecione os arquivos de currículo (.pdf, .docx, .txt)",
            type=["pdf", "docx", "txt"],
            accept_multiple_files=True,
            help="Você pode arrastar e soltar múltiplos arquivos aqui."
        )

        if st.button("Adicionar Currículos ao Banco de Dados", use_container_width=True):
            if uploaded_files:
                limpar_uploads() # Limpa antes de adicionar novos
                
                with st.spinner('Processando e salvando currículos...'):
                    for uploaded_file in uploaded_files:
                        save_path = Path("curriculos_upload", uploaded_file.name)
                        with open(save_path, "wb") as f:
                            f.write(uploaded_file.getbuffer())
                        
                        st.session_state.sistema.adicionar_curriculo(str(save_path))
                
                st.success(f"{len(uploaded_files)} currículos foram adicionados com sucesso!")
                time.sleep(2)
                st.rerun()
            else:
                st.warning("Por favor, selecione ao menos um arquivo de currículo.")

    with col2:
        st.subheader("2. Descrever a Vaga")
        requisitos = st.text_area(
            "Cole ou digite os requisitos da vaga aqui:",
            height=200,
            placeholder="Ex: Desenvolvedor Python Pleno com experiência em Django, API REST, Docker e PostgreSQL..."
        )

        if st.button("Analisar e Classificar Candidatos", type="primary", use_container_width=True):
            if not requisitos:
                st.error("Por favor, insira os requisitos da vaga para a análise.")
            else:
                with st.spinner("A IA está analisando e classificando os candidatos..."):
                    st.session_state.sistema.processar_requisitos(requisitos)
                    resultados = st.session_state.sistema.avaliar_candidatos()
                    
                    if resultados:
                        df_resultados = pd.DataFrame(resultados)
                        df_resultados['score'] = df_resultados['score'].apply(lambda x: f"{x:.2%}")
                        df_resultados = df_resultados.rename(
                            columns={'nome': 'Nome', 'score': 'Pontuação', 'area': 'Área', 'nivel': 'Nível'}
                        )
                        
                        st.subheader("🏆 Ranking de Candidatos")
                        st.dataframe(
                            df_resultados[['Nome', 'Pontuação', 'Área', 'Nível', 'palavras_chave']],
                            use_container_width=True
                        )
                    else:
                        st.info("Nenhum candidato encontrado no banco de dados para analisar.")


# --- ABA 2: RELATÓRIOS ---
with tab_relatorios:
    st.header("Relatórios do Banco de Talentos")
    if st.button("Gerar Relatório", use_container_width=True):
        candidatos = st.session_state.sistema.db.buscar_todos()
        if not candidatos:
            st.warning("Nenhum candidato cadastrado para gerar relatório.")
        else:
            total = len(candidatos)
            st.metric("Total de Currículos no Banco", total)
            
            df = pd.DataFrame(candidatos, columns=['id', 'nome', 'caminho', 'resumo', 'palavras_chave', 'area', 'nivel'])
            
            col1, col2 = st.columns(2)
            with col1:
                st.subheader("Distribuição por Área")
                st.bar_chart(df['area'].value_counts())
            with col2:
                st.subheader("Distribuição por Nível")
                st.bar_chart(df['nivel'].value_counts())

            st.subheader("Top 10 Habilidades Mais Comuns")
            todas_palavras = [word for sublist in df['palavras_chave'].str.split(',') for word in sublist if word]
            top_10 = pd.Series(todas_palavras).value_counts().nlargest(10)
            st.bar_chart(top_10)

# --- ABA 3: GERENCIAR CANDIDATOS ---
with tab_candidatos:
    st.header("Gerenciar Candidatos Cadastrados")
    
    candidatos = st.session_state.sistema.db.buscar_todos()
    if candidatos:
        df_candidatos = pd.DataFrame(candidatos, columns=['id', 'nome', 'caminho', 'resumo', 'palavras_chave', 'area', 'nivel'])
        
        st.info(f"Total de {len(df_candidatos)} candidatos no banco de dados.")
        
        candidato_para_deletar = st.selectbox(
            "Selecione um candidato para visualizar ou deletar:",
            options=df_candidatos['nome'],
            index=None,
            placeholder="Digite ou selecione um nome..."
        )

        if candidato_para_deletar:
            candidato_selecionado = df_candidatos[df_candidatos['nome'] == candidato_para_deletar].iloc[0]
            
            with st.expander(f"Detalhes de {candidato_selecionado['nome']}"):
                st.text_area("Resumo", value=candidato_selecionado['resumo'], height=200, disabled=True)
                st.write(f"**Palavras-chave:** {candidato_selecionado['palavras_chave']}")

            if st.button(f"Deletar {candidato_selecionado['nome']}", type="secondary", use_container_width=True):
                id_para_deletar = int(candidato_selecionado['id'])
                if st.session_state.sistema.db.deletar_candidato(id_para_deletar):
                    st.success(f"Candidato '{candidato_selecionado['nome']}' deletado com sucesso!")
                    time.sleep(2)
                    st.rerun()
                else:
                    st.error("Ocorreu um erro ao deletar o candidato.")
    else:
        st.info("Nenhum candidato no banco de dados.")
        
