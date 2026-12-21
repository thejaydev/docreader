"""Streamlit app: upload a PDF, ask questions, see answers with sources.

Run:  streamlit run app.py
"""

import tempfile
from pathlib import Path

import streamlit as st

from evaluate import evaluate
from pipeline import ask
from retriever import RETRIEVERS
from store import index_pdf

SAMPLE_PDF = Path(__file__).parent / "data" / "catalogue.pdf"
SAMPLE_QUESTIONS = Path(__file__).parent / "data" / "questions.json"

st.set_page_config(page_title="PDF Q&A with sources", layout="wide")
st.title("Ask your PDF")

with st.sidebar:
    st.header("1. Document")
    upload = st.file_uploader("PDF file", type="pdf")
    if st.button("Index PDF", type="primary"):
        if upload is None:
            path, name = SAMPLE_PDF, SAMPLE_PDF.name
        else:
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as temp:
                temp.write(upload.getvalue())
            path, name = Path(temp.name), upload.name
        with st.spinner("Reading, chunking and embedding..."):
            count = index_pdf(str(path))
        st.session_state.update(indexed=name, history=[], is_sample=upload is None)
        st.success(f"{count} chunks stored")
    st.caption(f"Indexed: {st.session_state.get('indexed', 'nothing yet (no upload = sample catalogue)')}")

    st.header("2. Retrieval")
    mode = st.radio("How to find chunks", list(RETRIEVERS), help="simple = meaning, hybrid = meaning + words, rerank = hybrid + re-read")
    top_k = st.slider("Chunks sent to the model", 1, 8, 4)
    compare = st.checkbox("Show all three side by side")

chat_tab, evaluate_tab = st.tabs(["Chat", "Evaluate"])

with chat_tab:
    if "indexed" not in st.session_state:
        st.info("Index a PDF in the sidebar first.")
    for turn in st.session_state.get("history", []):
        st.chat_message("user").write(turn["question"])
        with st.chat_message("assistant"):
            st.write(turn["answer"])
            with st.expander(f"Sources ({turn['mode']})"):
                for number, hit in enumerate(turn["hits"], start=1):
                    st.markdown(f"**[{number}] page {hit['page']}**")
                    st.text(hit["text"])
    question = st.chat_input("Ask a question about the PDF", disabled="indexed" not in st.session_state)
    if question:
        st.chat_message("user").write(question)
        with st.chat_message("assistant"), st.spinner("Thinking..."):
            answer, hits = ask(question, mode=mode, top_k=top_k)
            st.write(answer)
            if compare:
                for column, (name, retrieve) in zip(st.columns(len(RETRIEVERS)), RETRIEVERS.items()):
                    with column:
                        st.markdown(f"**{name}**")
                        for hit in retrieve(question, top_k):
                            st.caption(f"page {hit['page']}: {hit['text'][:90]}...")
        st.session_state.history.append({"question": question, "answer": answer, "hits": hits, "mode": mode})
        if not compare:
            st.rerun()

with evaluate_tab:
    st.write("Scores retrieval on the 15 sample questions (no model call, takes seconds). Sample catalogue only.")
    if st.button("Run retrieval scores"):
        if not st.session_state.get("is_sample"):
            st.warning("Index the sample catalogue first (click Index PDF with nothing uploaded).")
        else:
            rows = {name: evaluate(str(SAMPLE_QUESTIONS), name, top_k) for name in RETRIEVERS}
            st.dataframe({name: {k: round(v, 2) for k, v in scores.items() if k != "questions"} for name, scores in rows.items()})
    st.caption("RAGAS takes minutes and runs in the terminal: python ragas_eval.py data/catalogue.pdf data/questions.json")
