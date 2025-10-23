import re
import sqlite3
from pathlib import Path
import pdfplumber
import docx
import spacy
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.neural_network import MLPClassifier
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder
from collections import Counter, defaultdict
import logging
import numpy as np

# Configuração de logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("recrutamento.log"),
        logging.StreamHandler()
    ]
)

# Carregamento do modelo Spacy
try:
    nlp = spacy.load("pt_core_news_sm")
except Exception as e:
    logging.error(f"Erro ao carregar modelo Spacy 'pt_core_news_sm'. Certifique-se de tê-lo baixado.")
    logging.error("Execute: python -m spacy download pt_core_news_sm")
    # Não usamos exit() aqui para não travar a importação, 
    # mas o app falhará se o nlp não for carregado.
    # Em um app real, trataríamos isso de forma mais elegante.
    nlp = None 

class GerenciadorBancoDados:
    def __init__(self, db_name='recrutamento.db'):
        self.conn = sqlite3.connect(db_name, check_same_thread=False)
        self.criar_tabelas()
    
    def criar_tabelas(self):
        cursor = self.conn.cursor()
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS candidatos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            caminho_curriculo TEXT,
            resumo TEXT,
            data_cadastro TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )''')
        self.conn.commit()

        # Verificação e adição de colunas ausentes
        cursor.execute("PRAGMA table_info(candidatos)")
        colunas = [info[1] for info in cursor.fetchall()]

        if 'palavras_chave' not in colunas:
            cursor.execute("ALTER TABLE candidatos ADD COLUMN palavras_chave TEXT")
        if 'area_interesse' not in colunas:
            cursor.execute("ALTER TABLE candidatos ADD COLUMN area_interesse TEXT")
        if 'nivel_experiencia' not in colunas:
            cursor.execute("ALTER TABLE candidatos ADD COLUMN nivel_experiencia TEXT")
        
        self.conn.commit()
    
    def inserir_candidato(self, nome, caminho, resumo, palavras_chave):
        try:
            cursor = self.conn.cursor()
            cursor.execute('''
            INSERT INTO candidatos (nome, caminho_curriculo, resumo, palavras_chave)
            VALUES (?, ?, ?, ?)''',
            (nome.strip(), caminho, resumo, ','.join(palavras_chave)))
            self.conn.commit()
            return cursor.lastrowid
        except Exception as e:
            logging.error(f"Erro ao inserir candidato: {e}")
            return None
    
    def buscar_todos(self):
        cursor = self.conn.cursor()
        cursor.execute('SELECT id, nome, caminho_curriculo, resumo, palavras_chave, area_interesse, nivel_experiencia FROM candidatos')
        return cursor.fetchall()
        
    def buscar_candidato_por_nome(self, nome):
        cursor = self.conn.cursor()
        cursor.execute('SELECT * FROM candidatos WHERE nome = ?', (nome,))
        return cursor.fetchone()
        
    def deletar_candidato(self, id):
        try:
            cursor = self.conn.cursor()
            cursor.execute('DELETE FROM candidatos WHERE id = ?', (id,))
            self.conn.commit()
            logging.info(f"Candidato com ID {id} deletado com sucesso.")
            return True
        except Exception as e:
            logging.error(f"Erro ao deletar candidato: {e}")
            return False


class ProcessadorCurriculos:
    @staticmethod
    def ler_arquivo(caminho):
        try:
            extensao = Path(caminho).suffix.lower()
            if extensao == '.txt':
                with open(caminho, 'r', encoding='utf-8', errors='ignore') as f:
                    return f.read()
            elif extensao == '.pdf':
                texto = ''
                with pdfplumber.open(caminho) as pdf:
                    for pagina in pdf.pages:
                        page_text = pagina.extract_text()
                        if page_text:
                            texto += page_text + '\n'
                return texto
            elif extensao == '.docx':
                doc = docx.Document(caminho)
                return '\n'.join([paragraph.text for paragraph in doc.paragraphs])
        except Exception as e:
            logging.error(f"Erro ao ler arquivo {caminho}: {e}")
            return None

    @staticmethod
    def extrair_palavras_chave(texto, top_k=15):
        if not texto or nlp is None:
            logging.warning("NLP model não carregado, pulando extração de palavras-chave.")
            return []
        doc = nlp(texto)
        counts = Counter()
        for token in doc:
            if token.is_alpha and not token.is_stop and len(token.lemma_) > 2:
                counts[token.lemma_.lower()] += 1
        return [w for w, _ in counts.most_common(top_k)]

class SistemaRecrutamento:
    def __init__(self):
        self.db = GerenciadorBancoDados()
        self.requisitos = None
        self.modelo = None
        self.label_encoder = LabelEncoder()

    def adicionar_curriculo(self, caminho):
        texto = ProcessadorCurriculos.ler_arquivo(caminho)
        if not texto:
            return False
        nome = Path(caminho).stem
        resumo = texto
        palavras_chave = ProcessadorCurriculos.extrair_palavras_chave(texto)
        self.db.inserir_candidato(nome, caminho, resumo, palavras_chave)
        return True

    def processar_requisitos(self, texto):
        self.requisitos = texto.strip()
        return True

    def avaliar_candidatos(self):
        candidatos = self.db.buscar_todos()
        if not candidatos or not self.requisitos:
            return []
        docs = [resumo for _, _, _, resumo, _, _, _ in candidatos]
        try:
            vectorizer = TfidfVectorizer(max_features=2000)
            matriz = vectorizer.fit_transform(docs + [self.requisitos])
            req_vec = matriz[-1]
            docs_vecs = matriz[:-1]
            scores = cosine_similarity(req_vec, docs_vecs)[0]
        except Exception as e:
            logging.error(f"Erro na análise TF-IDF: {e}")
            scores = [0.0] * len(docs)
        resultados = []
        for i, (id, nome, caminho, resumo, palavras, area, nivel) in enumerate(candidatos):
            resultados.append({
                'id': id,
                'nome': nome,
                'score': float(scores[i]),
                'resumo': resumo[:300],
                'palavras_chave': palavras.split(',') if palavras else [],
                'area': area or 'Não definida',
                'nivel': nivel or 'Não definido'
            })
        resultados.sort(key=lambda x: x['score'], reverse=True)
        return resultados

    def treinar_ia(self):
        candidatos = self.db.buscar_todos()
        if not candidatos:
            return False
        X = [resumo for _, _, _, resumo, _, _, _ in candidatos]
        y = [area if area else "Outros" for _, _, _, _, _, area, _ in candidatos]
        if len(set(y)) < 2:
            return False
        vectorizer = TfidfVectorizer(max_features=2000)
        X_vec = vectorizer.fit_transform(X)
        y_enc = self.label_encoder.fit_transform(y)
        X_train, X_test, y_train, y_test = train_test_split(X_vec, y_enc, test_size=0.2, random_state=42)
        self.modelo = MLPClassifier(hidden_layer_sizes=(64,), max_iter=500)
        self.modelo.fit(X_train, y_train)
        score = self.modelo.score(X_test, y_test)
        logging.info(f"Acurácia do modelo: {score:.2f}")
        return True
