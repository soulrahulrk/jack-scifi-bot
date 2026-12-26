"""
SciFi-Bot — Streamlit Chat Application
A chatbot that answers questions about sci-fi movies and TV series (up to 2026).

Run with: streamlit run app.py
Options:  streamlit run app.py -- --cpu-only
          streamlit run app.py -- --low-vram
"""
import json
import sys
import streamlit as st
from pathlib import Path

# Parse command-line flags before importing config (so config can be overridden)
if "--cpu-only" in sys.argv:
    import config
    config.CPU_ONLY_MODE = True
    print("🖥️ Running in CPU-only mode")
if "--low-vram" in sys.argv:
    import config
    config.LOW_VRAM_MODE = True
    print("💾 Running in low-VRAM mode")

from config import SYSTEM_PROMPT
from rag import SciFiRAG
from guardrails import SciFiGuardrails
from chat_history import ChatHistory
from metrics import QueryLogger, LatencyTimer


# ── Page Configuration ─────────────────────────────────
st.set_page_config(
    page_title="Jack | Sci-Fi Expert 🤖",
    page_icon="🤖",
    layout="centered",
    initial_sidebar_state="expanded",
)

# Jack's avatar (robot face with sci-fi colors)
JACK_AVATAR = "🤖"
USER_AVATAR = "👤"

# ── Custom CSS ─────────────────────────────────────────
st.markdown("""
<style>
    /* Dark sci-fi theme */
    .stApp {
        background: linear-gradient(180deg, #0a0a1a 0%, #1a1a2e 100%);
    }
    
    /* Chat message styling */
    .stChatMessage {
        padding: 1rem 1.2rem;
        border-radius: 12px;
        margin-bottom: 0.5rem;
    }
    
    [data-testid="stChatMessage"][data-testid*="user"] {
        background: linear-gradient(135deg, #1e3a5f 0%, #1a2a4a 100%);
        border: 1px solid #2a4a7f;
    }
    
    [data-testid="stChatMessage"][data-testid*="assistant"] {
        background: linear-gradient(135deg, #2a1a4a 0%, #1a1a3a 100%);
        border: 1px solid #4a2a7f;
    }
    
    /* Source tags */
    .source-tag {
        display: inline-block;
        background: linear-gradient(135deg, #1a3a5f 0%, #2a4a7f 100%);
        color: #8ab4ff;
        padding: 4px 12px;
        border-radius: 16px;
        font-size: 0.75rem;
        margin: 3px;
        border: 1px solid #3a5a9f;
        transition: all 0.2s ease;
    }
    
    .source-tag:hover {
        background: linear-gradient(135deg, #2a4a7f 0%, #3a5a9f 100%);
        transform: translateY(-1px);
    }
    
    /* Status bar */
    .status-bar {
        font-size: 0.8rem;
        color: #888;
        padding: 8px 0;
        border-top: 1px solid #333;
        margin-top: 8px;
    }
    
    /* Metrics cards */
    .metric-card {
        background: linear-gradient(135deg, #1a2a3a 0%, #0a1a2a 100%);
        padding: 12px 16px;
        border-radius: 10px;
        border: 1px solid #2a3a4a;
        text-align: center;
        margin: 4px 0;
    }
    
    .metric-value {
        font-size: 1.4rem;
        font-weight: bold;
        color: #8ab4ff;
    }
    
    .metric-label {
        font-size: 0.7rem;
        color: #888;
        text-transform: uppercase;
    }
    
    /* Sidebar styling */
    [data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0a0a1a 0%, #1a1a2e 100%);
    }
    
    /* Button styling */
    .stButton > button {
        background: linear-gradient(135deg, #2a4a7f 0%, #1a3a5f 100%);
        color: white;
        border: 1px solid #3a5a9f;
        border-radius: 8px;
        transition: all 0.2s ease;
    }
    
    .stButton > button:hover {
        background: linear-gradient(135deg, #3a5a9f 0%, #2a4a7f 100%);
        border-color: #4a6abf;
        transform: translateY(-1px);
    }
    
    /* Loading animation */
    @keyframes pulse-glow {
        0%, 100% { box-shadow: 0 0 5px #4a6abf; }
        50% { box-shadow: 0 0 20px #4a6abf, 0 0 30px #2a4a7f; }
    }
    
    .loading-pulse {
        animation: pulse-glow 1.5s ease-in-out infinite;
    }
    
    /* Title styling */
    h1, h2, h3 {
        background: linear-gradient(90deg, #8ab4ff 0%, #b8d4ff 50%, #8ab4ff 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        background-clip: text;
    }
    
    /* Chat input */
    .stChatInput > div {
        border: 1px solid #3a5a9f !important;
        border-radius: 12px !important;
    }
    
    /* Jack's avatar styling */
    .jack-avatar {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        width: 40px;
        height: 40px;
        background: linear-gradient(135deg, #4a2a7f 0%, #2a1a4f 100%);
        border-radius: 50%;
        font-size: 1.5rem;
        border: 2px solid #6a4a9f;
        box-shadow: 0 0 15px rgba(106, 74, 159, 0.4);
    }
    
    /* Response time badge */
    .response-time {
        display: inline-block;
        background: rgba(42, 74, 127, 0.3);
        color: #8ab4ff;
        padding: 2px 8px;
        border-radius: 10px;
        font-size: 0.7rem;
        margin-left: 8px;
    }
    
    /* Compact sources */
    .sources-compact {
        display: flex;
        flex-wrap: wrap;
        gap: 4px;
        margin-top: 8px;
        padding-top: 8px;
        border-top: 1px solid #2a3a4a;
    }
    
    .source-chip {
        background: linear-gradient(135deg, #1a2a3a 0%, #0a1a2a 100%);
        color: #6a9adf;
        padding: 3px 10px;
        border-radius: 12px;
        font-size: 0.7rem;
        border: 1px solid #2a3a4a;
    }
    
    /* Thinking animation */
    @keyframes thinking {
        0%, 80%, 100% { opacity: 0.3; }
        40% { opacity: 1; }
    }
    
    .thinking-dots span {
        animation: thinking 1.4s infinite;
        animation-fill-mode: both;
    }
    .thinking-dots span:nth-child(2) { animation-delay: 0.2s; }
    .thinking-dots span:nth-child(3) { animation-delay: 0.4s; }

    .stApp { --brand:#c3a7ff; --card-line:color-mix(in srgb,currentColor 14%, transparent); }
    [data-testid="stMainBlockContainer"] {max-width:1260px; padding-top:4.5rem;}
    [data-testid="stSidebar"] {border-right:1px solid var(--card-line)}
    [data-testid="stSidebar"] h2 {font-size:1.25rem; letter-spacing:-.03em}
    .stApp h1,.stApp h2,.stApp h3{letter-spacing:-.035em;line-height:1.2;text-wrap:balance}
    [data-testid="stMetric"] {border:1px solid var(--card-line);padding:1.1rem;border-radius:16px;background:color-mix(in srgb,var(--brand) 5%,transparent)}
    [data-testid="stMetricValue"]{font-variant-numeric:tabular-nums;letter-spacing:-.04em}
    .stApp .stButton>button,.stApp .stDownloadButton>button{min-height:44px;border-radius:10px;font-weight:600}
    .stApp .stTabs [role="tab"]{padding:0 14px;min-height:44px}
    .stApp .stTabs [aria-selected="true"]{color:var(--brand);font-weight:650}
    .stApp .stTabs [data-baseweb="tab-highlight"]{background:var(--brand)}
    .studio-head{background:#151429;border-radius:22px;padding:clamp(22px,4vw,48px);margin:0 0 20px;overflow:hidden}
    .stApp .studio-head h1{color:white!important;font-size:clamp(29px,4vw,50px)!important;padding:8px 0 12px;letter-spacing:-.045em}
    .studio-head p{color:#f2f5ff;font-size:16px;margin:0;max-width:620px}
    .studio-head strong{font-size:12px;letter-spacing:.11em;color:#e6eeff;text-transform:uppercase}
    @media(max-width:620px){[data-testid="stMainBlockContainer"]{padding-inline:1rem}.stApp .stTabs [role="tab"]{padding-inline:8px}}
    @media(prefers-reduced-motion:reduce){.stApp *{transition:none!important;animation:none!important}}

    .stApp{background:radial-gradient(ellipse at 65% 20%,#251c43,transparent 54%),#090a16;color:#f0efff}
    .stApp [data-testid="stSidebar"]{background:#101121;color:#f2f2ff}
    .stApp .stChatMessage{background:#18182d;color:#f4f2ff;border:1px solid #393955;padding:20px;border-radius:18px}
    .stApp .stChatMessage p,.stApp [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p{color:#e2e2f4}
    .stApp .jack-hero{position:relative;isolation:isolate;padding:clamp(24px,6vw,78px) 24px;text-align:center;overflow:hidden;border-radius:24px;background:radial-gradient(#afa1fc44 1px,transparent 1px) 0 0/27px 27px,#0d0d1b}
    .jack-hero:before{content:"";position:absolute;top:15%;right:-60px;width:260px;height:260px;border-radius:50%;background:radial-gradient(circle at 65% 65%,#0e0d21 31%,#493074 54%,#ae8df5 68%,#e5e5ff);opacity:.65;z-index:-1;mask-image:linear-gradient(black,transparent 80%)}
    .stApp .jack-hero h1{font-size:clamp(36px,5vw,64px);color:white;padding:12px}
    .stApp .jack-hero p{color:#cac6ea;font-size:17px;max-width:460px;margin:auto}
    .stApp .jack-hero strong{color:#cfbaff;letter-spacing:.14em;text-transform:uppercase;font-size:13px}
    .stApp .stButton>button,.stApp .source-tag{background:#24213d;color:#efeaff;border-color:#473e71}
    .stApp .stButton>button:hover{background:#433871}
    .stApp .metric-card{border-radius:14px;background:#1a192f;border:1px solid #353151}
    .stApp .metric-value{color:#cebbff}.stApp .metric-label{color:#beb9d7;font-size:13px}

</style>
""", unsafe_allow_html=True)


# ── Load Models (cached) ──────────────────────────────
@st.cache_resource
def load_rag():
    """Load RAG pipeline — cached across reruns."""
    rag = SciFiRAG()
    rag.load_models()
    return rag


@st.cache_resource
def load_guardrails(_rag):
    """
    Load guardrails with embedding model for V2 domain classifier.
    
    Args:
        _rag: RAG instance (underscore prefix tells Streamlit not to hash it)
    """
    # Pass embedding model for Layer 1b (embedding-based domain check)
    embed_model = _rag.embed_model if _rag else None
    return SciFiGuardrails(embed_model=embed_model)


# ── Initialize Session State ──────────────────────────
def init_session():
    """Initialize session state variables."""
    if "chat_history" not in st.session_state:
        st.session_state.chat_history = ChatHistory()
    if "processing" not in st.session_state:
        st.session_state.processing = False


# ── Sidebar ───────────────────────────────────────────
def render_sidebar():
    """Render the sidebar with bot info and controls."""
    with st.sidebar:
        st.markdown("""
        <div style='text-align: center; padding: 15px 0;'>
            <div class='jack-avatar' style='margin: 0 auto; width: 60px; height: 60px; font-size: 2rem;'>🤖</div>
            <h1 style='margin: 10px 0 5px 0; font-size: 2rem;'>Jack</h1>
            <p style='color: #6a9adf; font-size: 0.9rem; margin: 0;'>Sci-Fi Expert AI</p>
            <p style='color: #666; font-size: 0.75rem; margin-top: 5px;'>
                Movies & TV • Up to 2026
            </p>
        </div>
        """, unsafe_allow_html=True)

        st.divider()

        # Model Status with metrics
        rag = load_rag()
        
        col1, col2 = st.columns(2)
        with col1:
            if rag.faiss_index is not None:
                st.markdown(f"""
                <div class='metric-card'>
                    <div class='metric-value'>{rag.faiss_index.ntotal:,}</div>
                    <div class='metric-label'>Movies & Shows</div>
                </div>
                """, unsafe_allow_html=True)
            else:
                st.markdown("""
                <div class='metric-card'>
                    <div class='metric-value'>⚠️</div>
                    <div class='metric-label'>No Data</div>
                </div>
                """, unsafe_allow_html=True)
        
        with col2:
            if rag.llm is not None:
                st.markdown("""
                <div class='metric-card'>
                    <div class='metric-value'>🟢</div>
                    <div class='metric-label'>GPU Ready</div>
                </div>
                """, unsafe_allow_html=True)
            else:
                st.markdown("""
                <div class='metric-card'>
                    <div class='metric-value'>🔴</div>
                    <div class='metric-label'>LLM Offline</div>
                </div>
                """, unsafe_allow_html=True)

        st.divider()

        # Clear chat button
        if st.button("🗑️ Clear Chat", use_container_width=True):
            st.session_state.chat_history.clear()
            st.rerun()

        st.divider()

        # Quick questions - more compact
        st.markdown("**💡 Ask Jack:**")
        
        quick_questions = {
            "🎬 2025 hits": "Best sci-fi movies of 2025?",
            "🌌 Dune plot": "Explain Dune: Part Two plot",
            "📺 Like Black Mirror": "Shows similar to Black Mirror?",
            "🎥 Arrival director": "Who directed Arrival?",
        }
        
        cols = st.columns(2)
        for i, (label, question) in enumerate(quick_questions.items()):
            with cols[i % 2]:
                if st.button(label, key=f"q_{i}", use_container_width=True):
                    return question

        st.divider()

        # Compact tech footer
        version_info = load_data_version()
        version_str = version_info.get("version", "2.0")
        
        st.markdown(f"""
        <div style='text-align: center; color: #555; font-size: 0.7rem;'>
            <span style='color: #6a9adf;'>v{version_str}</span> • Phi-3.5 + FAISS
        </div>
        """, unsafe_allow_html=True)

    return None


def load_data_version():
    """Load data version info from data_version.json."""
    version_file = Path(__file__).parent / "data_version.json"
    if version_file.exists():
        with open(version_file, "r") as f:
            return json.load(f)
    return {}


# ── Chat Message Rendering ────────────────────────────
def render_chat_history():
    """Display all messages in the chat history with avatars."""
    for msg in st.session_state.chat_history.messages:
        avatar = JACK_AVATAR if msg["role"] == "assistant" else USER_AVATAR
        with st.chat_message(msg["role"], avatar=avatar):
            st.markdown(msg["content"])


def render_sources(sources: list, latency_ms: float = None):
    """Render unique source tags below a response - smart display."""
    if not sources:
        return
    
    # Deduplicate and limit to 3 most relevant (already sorted by score)
    unique_sources = list(dict.fromkeys(sources))[:3]
    
    chips = " ".join(f'<span class="source-chip">{s}</span>' for s in unique_sources)
    time_badge = f'<span class="response-time">⚡ {latency_ms:.0f}ms</span>' if latency_ms else ""
    
    st.markdown(f"""
    <div class='sources-compact'>
        {chips}
        {time_badge}
    </div>
    """, unsafe_allow_html=True)


# ── Response Generation ───────────────────────────────
def generate_response(query: str, rag: SciFiRAG, guardrails: SciFiGuardrails):
    """
    Full pipeline: guardrails → retrieve → generate → stream.
    
    Returns:
        (result, sources, guardrail_result, faiss_scores)
        - result: str (rejection) or list[dict] (messages for LLM)
        - sources: list of source titles
        - guardrail_result: dict from guardrails.check_query()
        - faiss_scores: list of FAISS scores for logging
    """

    # ── Layer 1: Keyword + Embedding pre-check ────────
    guard_result = guardrails.check_query(query)

    if not guard_result["allowed"]:
        # Rejected by keyword/embedding gate alone — don't even call FAISS
        return guardrails.get_rejection_message(), [], guard_result, []

    # ── Retrieve from FAISS ───────────────────────────
    retrieved = rag.retrieve(query)
    top_score = rag.get_top_score(retrieved)
    faiss_scores = [r["score"] for r in retrieved]

    # ── Layer 2: FAISS score check ────────────────────
    guard_result = guardrails.check_query(query, faiss_top_score=top_score)

    if not guard_result["allowed"]:
        return guardrails.get_rejection_message(), [], guard_result, faiss_scores

    # ── Build prompt with context ─────────────────────
    chat_context = st.session_state.chat_history.build_context_for_prompt()
    messages = rag.build_prompt(query, retrieved, chat_context)

    # ── Extract sources ───────────────────────────────
    sources = [r["chunk"]["title"] for r in retrieved if r["score"] > 0.2]

    return messages, sources, guard_result, faiss_scores


# ── Main App ──────────────────────────────────────────
def main():
    init_session()

    # Load models
    rag = load_rag()
    guardrails = load_guardrails(rag)  # Pass RAG for embedding-based domain check

    # Render sidebar (may return an example question)
    example_query = render_sidebar()

    # Welcome screen
    if not st.session_state.chat_history.messages:
        st.markdown("""
        <div class="jack-hero">
            <strong>Sci-fi film &amp; television</strong>
            <h1>Ask Jack</h1>
            <p>Find a movie, explore a sci-fi universe or ask about a cast member. Try an example in the sidebar to begin.</p>
        </div>
        """, unsafe_allow_html=True)

    # Render existing chat messages
    render_chat_history()

    # Handle chat input (from text input or example button)
    prompt = st.chat_input("Ask Jack about any sci-fi movie or show...")

    # Use example question if clicked
    if example_query:
        prompt = example_query

    # Initialize query logger
    logger = QueryLogger()

    if prompt:
        # Display user message
        with st.chat_message("user", avatar=USER_AVATAR):
            st.markdown(prompt)
        st.session_state.chat_history.add_message("user", prompt)

        # Generate response with timing
        with st.chat_message("assistant", avatar=JACK_AVATAR):
            result, sources, guard_result, faiss_scores = generate_response(prompt, rag, guardrails)
            latency_ms = None

            if isinstance(result, str):
                # Direct rejection message (no LLM call needed)
                st.markdown(result)
                response_text = result
                # Log rejected query
                logger.log_query(prompt, guard_result, faiss_scores, latency_ms=0)
            elif isinstance(result, list):
                # LLM messages — stream the response
                if rag.llm is not None:
                    # Stream response directly (no status indicator)
                    with LatencyTimer() as timer:
                        response_text = st.write_stream(rag.generate_stream(result))
                    latency_ms = timer.elapsed_ms

                    # Smart sources: unique titles only, max 3, with response time
                    render_sources(sources, latency_ms)
                    
                    # Log successful query
                    logger.log_query(prompt, guard_result, faiss_scores, latency_ms)
                else:
                    response_text = (
                        "⚠️ **LLM not loaded.** Please download the model first:\n\n"
                        "```bash\npython download_model.py\n```\n\n"
                        "Then restart the app."
                    )
                    st.markdown(response_text)
            else:
                response_text = "An unexpected error occurred."
                st.markdown(response_text)

        # Save assistant response
        st.session_state.chat_history.add_message("assistant", response_text)

        # ── Summarize old history if needed ────────────
        if st.session_state.chat_history.needs_summarization():
            if rag.llm is not None:
                summarize_prompt = st.session_state.chat_history.get_summarization_prompt()
                if summarize_prompt:
                    summary = rag.summarize_conversation(summarize_prompt)
                    st.session_state.chat_history.apply_summary(summary)


if __name__ == "__main__":
    main()
