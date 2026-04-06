import os
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sentence_transformers import SentenceTransformer, util
from rouge_score import rouge_scorer
import glob
from datetime import datetime

# ================= CONFIGURAÇÕES =================
# Caminhos base (relativos ao local do main.py)
BASE_PATH = os.path.dirname(os.path.abspath(__file__))
ORIGINAL_DIR = os.path.join(BASE_PATH, "ORIGINAL")
RESULTS_DIR = os.path.join(BASE_PATH, "RESULTADOS")

# Lista de arquivos esperados (baseado na sua imagem)
TARGET_FILES = [
    "auth.txt",
    "bankaccounts.txt",
    "new-transaction.txt",
    "notifications.txt",
    "transaction-feeds.txt",
    "transaction-view.txt",
    "user-settings.txt"
]

# Inicializando modelos (carregados apenas uma vez para performance)
print("Carregando modelos de IA... (isso pode demorar um pouco na primeira vez)")
# 'all-MiniLM-L6-v2' é rápido e eficiente para similaridade semântica genérica
bert_model = SentenceTransformer('all-MiniLM-L6-v2') 
rouge_calc = rouge_scorer.RougeScorer(['rougeL'], use_stemmer=True)

# ================= FUNÇÕES DE MÉTRICAS =================

def get_tfidf_similarity(text1, text2):
    """Calcula Cosine Similarity baseada em TF-IDF"""
    try:
        # stop_words=None para considerar palavras chave de código como 'if', 'for'
        vectorizer = TfidfVectorizer(token_pattern=r'\b\w+\b') 
        tfidf_matrix = vectorizer.fit_transform([text1, text2])
        return cosine_similarity(tfidf_matrix)[0][1]
    except Exception as e:
        print(f"Erro TF-IDF: {e}")
        return 0.0

def get_bert_similarity(text1, text2):
    """Calcula Similaridade Semântica usando Embeddings (BERT)"""
    try:
        embeddings = bert_model.encode([text1, text2], convert_to_tensor=True)
        # Cosine similarity entre os embeddings
        score = util.pytorch_cos_sim(embeddings[0], embeddings[1])
        return score.item()
    except Exception as e:
        print(f"Erro BERT: {e}")
        return 0.0

def get_rouge_l_score(text1, text2):
    """Calcula ROUGE-L (F-Measure)"""
    try:
        scores = rouge_calc.score(text1, text2)
        return scores['rougeL'].fmeasure
    except Exception as e:
        print(f"Erro ROUGE: {e}")
        return 0.0

def read_file(filepath):
    """Lê o arquivo e retorna o conteúdo como string"""
    if not os.path.exists(filepath):
        return None
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            return f.read()
    except UnicodeDecodeError:
        # Tenta fallback para latin-1 se utf-8 falhar
        with open(filepath, 'r', encoding='latin-1') as f:
            return f.read()

# ================= LOOP PRINCIPAL =================

results_data = []

print(f"Iniciando comparação...")

# Estrutura: RESULTADOS -> ESTRATEGIA -> LLM -> ARQUIVOS
# Vamos listar as estratégias (Zero-shot, CoT)
strategies = [d for d in os.listdir(RESULTS_DIR) if os.path.isdir(os.path.join(RESULTS_DIR, d))]

for strategy in strategies:
    strategy_path = os.path.join(RESULTS_DIR, strategy)
    
    # Listar as LLMs dentro da estratégia (gemini, llama, etc.)
    llm_models = [d for d in os.listdir(strategy_path) if os.path.isdir(os.path.join(strategy_path, d))]
    
    for llm in llm_models:
        llm_path = os.path.join(strategy_path, llm)
        
        for filename in TARGET_FILES:
            # Caminhos dos arquivos
            path_original = os.path.join(ORIGINAL_DIR, filename)
            path_generated = os.path.join(llm_path, filename)
            
            # Ler conteúdos
            content_original = read_file(path_original)
            content_generated = read_file(path_generated)
            
            if content_original is None:
                print(f"AVISO: Original não encontrado: {filename}")
                continue
                
            if content_generated is None:
                # Se o arquivo não existe na pasta da LLM, registramos como não encontrado/erro
                results_data.append({
                    "Strategy": strategy,
                    "Model": llm,
                    "File": filename,
                    "TF-IDF": 0,
                    "BERT": 0,
                    "ROUGE-L": 0,
                    "Status": "File Not Found"
                })
                continue

            # Calcular métricas
            score_tfidf = get_tfidf_similarity(content_original, content_generated)
            score_bert = get_bert_similarity(content_original, content_generated)
            score_rouge = get_rouge_l_score(content_original, content_generated)
            
            # Adicionar ao report
            results_data.append({
                "Strategy": strategy,
                "Model": llm,
                "File": filename,
                "TF-IDF": round(score_tfidf, 4),
                "BERT": round(score_bert, 4),
                "ROUGE-L": round(score_rouge, 4),
                "Status": "Success"
            })
            
            print(f"Processado: {strategy} | {llm} | {filename}")

# ================= SALVAR RELATÓRIO =================

df = pd.DataFrame(results_data)

# Ordenar para facilitar leitura
df = df.sort_values(by=['Strategy', 'Model', 'File'])

# Salvar em CSV e Excel
output_csv = "relatorio_comparacao_metricas.csv"
output_xlsx = "relatorio_comparacao_metricas.xlsx"

df.to_csv(output_csv, index=False)
df.to_excel(output_xlsx, index=False)

print("\n" + "="*50)
print(f"Análise concluída!")
print(f"Relatórios salvos em:\n1. {output_csv}\n2. {output_xlsx}")
print("="*50)

# Exibir um preview
print(df.head())


# ================= GERAR RELATÓRIO EM PDF =================
def generate_pdf_report(df, output_pdf="relatorio_comparacao_metricas.pdf", top_n=10):
    """Gera um relatório PDF com tabelas e gráficos. Dependências opcionais: reportlab, matplotlib.
    Se as bibliotecas não estiverem instaladas, a função apenas avisa e retorna."""
    try:
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        import matplotlib.pyplot as plt
        from io import BytesIO
    except Exception:
        print("Bibliotecas para gerar PDF ausentes (`reportlab`, `matplotlib`). Instale-as para habilitar saída em PDF.")
        return

    styles = getSampleStyleSheet()
    styleH = styles['Heading1']
    styleN = styles['Normal']
    small_mono = ParagraphStyle('Mono', fontName='Courier', fontSize=8)

    doc = SimpleDocTemplate(output_pdf, pagesize=A4, rightMargin=36, leftMargin=36, topMargin=36, bottomMargin=36)
    story = []

    # Cabeçalho
    story.append(Paragraph('Relatório de Similaridade - Comparação entre Original e Geração', styleH))
    story.append(Spacer(1, 6))
    story.append(Paragraph(f'Data: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}', styleN))
    story.append(Spacer(1, 12))

    # Sumário rápido
    total_rows = len(df)
    strategies = df['Strategy'].nunique()
    models = df['Model'].nunique()
    story.append(Paragraph(f'Total de comparações: {total_rows} — Estratégias: {strategies} — Modelos: {models}', styleN))
    story.append(Spacer(1, 12))

    metrics = ['TF-IDF', 'BERT', 'ROUGE-L']
    # Para cada arquivo, incluir uma seção com tabelas ordenadas por cada métrica
    files = df['File'].unique()
    for f in files:
        story.append(Paragraph(f'Arquivo: {f}', styles['Heading2']))
        story.append(Spacer(1, 6))

        df_file = df[df['File'] == f].copy()
        if df_file.empty:
            story.append(Paragraph('Nenhuma comparação encontrada para este arquivo.', styleN))
            story.append(Spacer(1, 6))
            continue

        for metric in metrics:
            story.append(Paragraph(f'Top {top_n} por {metric}', styles['Heading3']))
            df_sorted = df_file.sort_values(by=metric, ascending=False).head(top_n)
            table_data = [[ 'Pos', 'Strategy', 'Model', 'Status', metric ]]
            for i, (_, row) in enumerate(df_sorted.reset_index(drop=True).iterrows(), start=1):
                val = float(row[metric]) if pd.notna(row[metric]) else 0.0
                table_data.append([i, row['Strategy'], row['Model'], row['Status'], f"{val:.4f}"])

            t = Table(table_data, hAlign='LEFT')
            t.setStyle(TableStyle([
                ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#d5dae6')),
                ('GRID', (0,0), (-1,-1), 0.25, colors.grey),
                ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
                ('VALIGN', (0,0), (-1,-1), 'TOP'),
            ]))
            story.append(t)
            story.append(Spacer(1, 6))

            # Gráfico de barras — top_n
            try:
                fig, ax = plt.subplots(figsize=(6, 2.5))
                labels = [f"{s} / {m}" for s, m in zip(df_sorted['Strategy'], df_sorted['Model'])]
                values = df_sorted[metric].astype(float).values
                ax.barh(range(len(values))[::-1], values, color='#4c78a8')
                ax.set_yticks(range(len(values))[::-1])
                ax.set_yticklabels(labels)
                ax.set_xlabel(metric)
                plt.tight_layout()
                buf = BytesIO()
                plt.savefig(buf, format='png', dpi=150)
                plt.close(fig)
                buf.seek(0)
                img = Image(buf, width=450, height=90 + 10 * len(values))
                story.append(img)
                story.append(Spacer(1, 8))
            except Exception:
                # Não bloquear o relatório se o gráfico falhar
                pass

            # Incluir comparação de texto (trecho) do melhor modelo nessa métrica
            best = df_sorted.head(1)
            if not best.empty:
                best_row = best.iloc[0]
                story.append(Paragraph(f'Melhor por {metric}: {best_row.Strategy} / {best_row.Model} — {metric}={best_row[metric]:.4f}', styles['Normal']))
                # Ler trechos de original e gerado
                orig_path = os.path.join(ORIGINAL_DIR, f)
                gen_path = os.path.join(RESULTS_DIR, best_row.Strategy, best_row.Model, f)
                orig_text = read_file(orig_path) or ''
                gen_text = read_file(gen_path) or ''
                excerpt_orig = (orig_text.strip()[:1000] + '...') if len(orig_text) > 1000 else orig_text
                excerpt_gen = (gen_text.strip()[:1000] + '...') if len(gen_text) > 1000 else gen_text
                story.append(Paragraph('Original (trecho):', styles['BodyText']))
                story.append(Paragraph(excerpt_orig.replace('\n', '<br/>'), small_mono))
                story.append(Spacer(1, 4))
                story.append(Paragraph('Gerado (trecho):', styles['BodyText']))
                story.append(Paragraph(excerpt_gen.replace('\n', '<br/>'), small_mono))
                story.append(Spacer(1, 12))

        story.append(Spacer(1, 18))

    # Concluir e gerar arquivo
    try:
        doc.build(story)
        print(f"PDF gerado: {output_pdf}")
    except Exception as e:
        print(f"Falha ao gerar PDF: {e}")


generate_pdf_report(df)