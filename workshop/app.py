"""STEP 8 - THE APP: a Streamlit chatbot for your PDFs. Run it with:  streamlit run app.py

Where things are saved:
  ChromaDB   the chunks and their vectors (what the search reads)
  PostgreSQL the list of documents, the conversations and every message (what the app remembers)

How Streamlit works (the one thing to know): every time you click or type, Streamlit runs this
WHOLE file again from the top. So we keep the choices that must survive (which document, which
conversation) in st.session_state, and we read the saved chat back from the database each time.
"""

import asyncio
from pathlib import Path

import streamlit as st

from db import repository
from evaluation.evaluate import answerable, evaluate_cases  # retrieval scores, used on the Evaluate view
from evaluation.generate import generate_cases, load_cases  # test questions for any document
from rag.config import JUDGE_MODEL
from rag.chatbot import prepare, stream_answer  # the conversational RAG turn: prepare (rewrite + retrieve), then stream the answer
from rag.retriever import RETRIEVERS  # {"simple": ..., "hybrid": ..., "rerank": ...}
from rag.store import index_pdf  # load -> chunk -> embed -> store

SAMPLE_PDF = Path(__file__).parent / "data" / "catalogue.pdf"
SAMPLE_QUESTIONS = Path(__file__).parent / "data" / "questions.json"
UPLOADS_DIR = Path(__file__).parent / "uploads"  # saved PDFs: uploads/<document id>.pdf (git-ignored)
NEW_CHAT = None  # the "conversation id" of a chat that has not been saved yet

st.set_page_config(page_title="PDF chatbot with sources", layout="wide")
st.title("Chat with your PDFs")

# A friendly error if the database is not reachable, instead of a long traceback.
try:
    documents = repository.list_ready_documents()
except Exception as error:  # noqa: BLE001 - any connection problem should show the same hint
    st.error(f"Cannot reach the workshop database ({type(error).__name__}). Start PostgreSQL and run: python -m db.setup")
    st.stop()


def build_index(document_id: int, path: Path) -> bool:
    """Read, chunk, embed and store one saved PDF, then mark the document ready (or failed)."""
    try:
        with st.spinner("Reading, chunking and embedding..."):
            count = index_pdf(str(path), document_id=str(document_id))  # chunks are tagged with this id
    except Exception as error:  # noqa: BLE001 - record any failure, then show it
        repository.mark_failed(document_id, type(error).__name__)
        st.error(f"Indexing failed: {type(error).__name__}")
        return False
    repository.mark_ready(document_id, count)  # status = 'ready'
    st.success(f"{count} chunks stored")
    return True


def index_uploaded_pdf(upload) -> None:
    """Save the PDF under uploads/, then index it and record the run in the database."""
    name, content = (SAMPLE_PDF.name, SAMPLE_PDF.read_bytes()) if upload is None else (upload.name, upload.getvalue())
    document_id = repository.create_document(name)  # status = 'indexing'
    # The file name is the database id, never the uploaded name, so a name like "../../x.pdf" cannot escape the folder.
    UPLOADS_DIR.mkdir(exist_ok=True)
    saved_path = UPLOADS_DIR / f"{document_id}.pdf"
    saved_path.write_bytes(content)
    repository.set_file_path(document_id, f"uploads/{saved_path.name}")
    if build_index(document_id, saved_path):
        st.session_state.document_id = document_id  # select it (done BEFORE the selectbox below is drawn)
        st.session_state.conversation_id = NEW_CHAT


def reindex_document(document: dict) -> None:
    """Rebuild the chunks of a saved document from its saved PDF."""
    saved_path = Path(__file__).parent / document["file_path"] if document["file_path"] else None
    if saved_path is None or not saved_path.is_file():
        st.error("The saved PDF is missing, so this document cannot be re-indexed. Upload it again.")
        return
    build_index(document["id"], saved_path)


def open_conversation(conversation_id: int | None) -> None:
    """Switch the chat window to a saved conversation (None = a fresh, empty chat). Used as a button callback."""
    st.session_state.conversation_id = conversation_id


# ----------------------------------------------------------------------------------------
# SIDEBAR: document, conversation and retrieval method
# ----------------------------------------------------------------------------------------
with st.sidebar:
    st.header("1. Document")
    upload = st.file_uploader("PDF file", type="pdf")
    if st.button("Index PDF", type="primary"):
        index_uploaded_pdf(upload)
        documents = repository.list_ready_documents()  # refresh the list to include the new one
    st.caption("No upload = the sample catalogue")

    document_ids = [document["id"] for document in documents]
    names = {document["id"]: f"{document['name']} (#{document['id']})" for document in documents}
    document_id = (
        # Another document means another set of chats, so start from a fresh chat.
        st.selectbox("Chat with", document_ids, format_func=names.get, key="document_id", on_change=open_conversation, args=(NEW_CHAT,))
        if documents
        else None
    )

    st.header("2. Chats")
    # Like ChatGPT: a "New chat" button, then every saved chat of this document. The open chat is highlighted.
    # We keep the open chat's id in st.session_state, so it never depends on a widget's label or position.
    conversations = repository.list_conversations(document_id) if document_id else []
    open_id = st.session_state.get("conversation_id", NEW_CHAT)
    if open_id not in {conversation["id"] for conversation in conversations}:
        open_id = NEW_CHAT  # e.g. the chat belonged to another document
    st.button("New chat", key="new-chat", on_click=open_conversation, args=(NEW_CHAT,), use_container_width=True,
              type="primary" if open_id is NEW_CHAT else "secondary")
    for conversation in conversations:
        st.button(
            conversation["title"], key=f"chat-{conversation['id']}", on_click=open_conversation,
            args=(conversation["id"],), use_container_width=True,
            type="primary" if conversation["id"] == open_id else "secondary",
        )
    conversation_id = open_id

    st.header("3. Retrieval")
    # This is the choice students explore: it decides WHICH retriever function finds the chunks.
    mode = st.radio(
        "How to find chunks",
        list(RETRIEVERS),
        help="simple = meaning, hybrid = meaning + exact words, rerank = hybrid + a model re-reads the best",
    )
    top_k = st.slider("Chunks sent to the model", 1, 8, 4)

    st.header("4. Tools")
    show_evaluation = st.toggle("Evaluate retrieval", help="Replaces the chat with retrieval scores for the three retrievers")



def show_details(searched_question: str | None, mode: str, sources: list[dict]) -> None:
    """Under an answer: what the bot really searched for, and the source chunks with their similarity."""
    # If the bot rewrote a follow-up, show what it really searched for (great for teaching).
    if searched_question:
        st.caption(f"Searched for: {searched_question}")
    # The numbers [1], [2] in the answer point to these chunks. Greetings and off-topic questions have none.
    if sources:
        with st.expander(f"Sources ({mode})"):
            for number, hit in enumerate(sources, start=1):
                # Chats saved before the score existed have none, so we only show it when it is there.
                score = f" · similarity {hit['similarity']:.2f}" if "similarity" in hit else ""
                st.markdown(f"**[{number}] page {hit['page']}**{score}")
                st.text(hit["text"])


# ----------------------------------------------------------------------------------------
# EVALUATE VIEW: how good is each retriever? (no language model involved, so it is quick)
# ----------------------------------------------------------------------------------------
if show_evaluation:
    st.subheader("Evaluate retrieval")
    if document_id is None:
        st.info("Index a PDF in the sidebar first.")
        st.stop()
    st.write("Scores the three retrievers on the same test questions: did they bring back the right page? (no answer is written, so it is quick)")

    # The sample catalogue has hand-written questions. Any other document gets questions written by the model.
    is_sample = names[document_id].startswith(SAMPLE_PDF.name)
    if is_sample:
        cases = answerable(str(SAMPLE_QUESTIONS))
        st.caption(f"Using the {len(cases)} hand-written questions for the sample catalogue.")
    else:
        cases = load_cases(str(document_id))
        if cases is None:
            st.caption("This document has no test questions yet. The model will write one question per part of the document.")
            count = st.slider("How many questions", 4, 12, 8)
            if st.button("Generate test questions"):
                with st.spinner("The model is writing questions..."):
                    generate_cases(str(document_id), count)
                st.rerun()
            st.stop()
        st.caption(
            f"Using {len(cases)} questions the model wrote from this document. They are easier than real questions "
            "(they reuse the document's own words), so read the scores as a quick health check."
        )
        if st.button("Write new questions"):
            with st.spinner("The model is writing questions..."):
                generate_cases(str(document_id), len(cases) or 8)
            st.rerun()
    with st.expander("The questions and their correct page"):
        for case in cases:
            st.write(f"page {case['reference_pages'][0]}: {case['question']}")

    st.markdown("**Quick check: retrieval only** (seconds)")
    if st.button("Run retrieval scores"):
        rows = {name: evaluate_cases(cases, name, top_k, str(document_id)) for name in RETRIEVERS}
        st.dataframe({name: {k: round(v, 2) for k, v in scores.items() if k != "questions"} for name, scores in rows.items()})

    # ---- RAGAS: the full framework. A judge model reads every answer, so it is slow.
    st.divider()
    st.markdown("**RAGAS: retrieval and generation** (minutes)")
    st.caption(
        "Retrieval: context precision (useful chunks ranked first?) and context recall (everything needed found?). "
        "Generation: faithfulness (every claim backed by the sources?) and response relevancy (does the answer address the question?). "
        f"A second model ({JUDGE_MODEL}) judges each answer, so every question takes about half a minute per retriever."
    )
    ragas_modes = st.multiselect("Retrievers to score", list(RETRIEVERS), default=[mode])
    ragas_count = st.slider("Questions to score", 1, len(cases), min(3, len(cases)))
    if st.button("Run RAGAS", disabled=not ragas_modes):
        from evaluation.ragas_eval import NAMES, run  # imported here: RAGAS is heavy and only needed on this click

        steps, finished = len(ragas_modes) * ragas_count, 0
        progress = st.progress(0.0, text="Starting...")
        averages, details = {}, {}
        for ragas_mode in ragas_modes:
            def show_progress(number: int, total: int, current=ragas_mode) -> None:
                progress.progress((finished + number) / steps, text=f"{current}: question {number} of {total}")

            averages[ragas_mode], details[ragas_mode] = asyncio.run(
                run(cases, ragas_mode, ragas_count, str(document_id), on_progress=show_progress)
            )
            finished += ragas_count
        progress.empty()
        st.session_state.ragas = {"document_id": document_id, "averages": averages, "details": details, "names": NAMES}

    result = st.session_state.get("ragas")
    if result and result["document_id"] == document_id:  # keep showing the last run for this document
        st.dataframe({mode_name: {k: round(v, 2) for k, v in scores.items()} for mode_name, scores in result["averages"].items()})
        for mode_name, rows in result["details"].items():
            with st.expander(f"Per question: {mode_name}"):
                st.dataframe(
                    [{"question": r["question"], **{k: round(r[k], 2) for k in result["names"]}, "answer": r["answer"]} for r in rows]
                )
        st.caption("Scores from a small, local judge model vary from run to run. Use them to compare retrievers, not as exact grades.")
    st.stop()

# ----------------------------------------------------------------------------------------
# CHAT VIEW. The input box is NOT inside a tab or column, so Streamlit pins it to the bottom of the page.
# ----------------------------------------------------------------------------------------
if document_id is None:
    st.info("Index a PDF in the sidebar first.")

# 1) The saved conversation, read back from the database, oldest message first.
saved = repository.get_messages(conversation_id) if conversation_id else []
if not saved:
    st.caption("Ask a question about the PDF below. Say hello if you like.")
for message in saved:
    with st.chat_message(message["role"]):
        st.write(message["content"])
        if message["role"] == "assistant":
            show_details(message["searched_question"], message["mode"], message["sources"])

# 2) The input box (the arrow is the send button). It is disabled until a document exists.
question = st.chat_input("Ask a question about the PDF", disabled=document_id is None)

# 3) A message was sent: show it at once, show "Thinking...", then stream the reply into a new bubble.
if question:
    with st.chat_message("user"):
        st.write(question)
    # The bot's memory = the earlier (question, answer) pairs of this conversation.
    earlier = []  # a list of (question, answer) pairs, oldest first
    for i in range(len(saved) - 1):
        is_pair = saved[i]["role"] == "user" and saved[i + 1]["role"] == "assistant"
        if is_pair:
            earlier.append((saved[i]["content"], saved[i + 1]["content"]))
    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):  # rewrite the follow-up, then search the document
            hits, searched = prepare(question, earlier, mode=mode, top_k=top_k, document_id=str(document_id))
        answer = st.write_stream(stream_answer(earlier, hits, searched))  # words appear as the model writes them
        sources = []
        for hit in hits:
            sources.append({"page": hit["page"], "text": hit["text"], "similarity": hit["similarity"]})
        searched_question = searched if searched != question else None
        show_details(searched_question, mode, sources)

    is_new_chat = conversation_id is NEW_CHAT
    if is_new_chat:  # the first message of a chat names it and creates it
        conversation_id = repository.create_conversation(document_id, question[:60])
    st.session_state.conversation_id = conversation_id  # stay in this chat for the next message
    repository.add_message(conversation_id, "user", question)
    repository.add_message(
        conversation_id, "assistant", answer, searched_question=searched_question, mode=mode, sources=sources
    )
    if is_new_chat:
        st.rerun()  # redraw the sidebar so the new chat appears in the list
