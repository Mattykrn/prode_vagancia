PM_STYLE = """
<style>
  .stApp {
    background: linear-gradient(160deg, #0a0a0a 0%, #111111 40%, #0e0e0e 100%);
    color: #ffffff;
  }
  .stApp::before {
    content: '';
    position: fixed;
    top: -40%;
    right: -20%;
    width: 700px;
    height: 700px;
    background: radial-gradient(circle, rgba(251,16,22,0.10) 0%, transparent 70%);
    pointer-events: none;
    z-index: 0;
  }
  .block-container {
    padding-top: 2rem !important;
    max-width: 960px !important;
  }
  h1, h2, h3, h4 {
    color: #ffffff !important;
    font-weight: 800 !important;
    letter-spacing: -0.02em !important;
  }
  h1 {
    font-size: 2.4rem !important;
    margin-bottom: 0.2rem !important;
  }
  h2 {
    font-size: 1.6rem !important;
    margin-top: 1.4rem !important;
  }
  h3 {
    font-size: 1.2rem !important;
    margin-top: 1.2rem !important;
  }
  [data-testid="stCaptionContainer"] p {
    color: #9ca3af !important;
    font-size: 0.85rem !important;
  }
  [data-testid="stMarkdownContainer"] p {
    color: #d1d5db !important;
  }
  .pm-red {
    color: #FB1016 !important;
    font-weight: 800 !important;
  }
  .pm-badge {
    display: inline-block;
    background: linear-gradient(135deg, #FB1016 0%, #cc0d12 100%);
    color: #ffffff;
    font-weight: 800;
    font-size: 0.75rem;
    padding: 4px 12px;
    border-radius: 999px;
    margin-bottom: 0.8rem;
  }
  .pm-card {
    background: rgba(255,255,255,0.03);
    border: 1px solid rgba(255,255,255,0.07);
    border-radius: 20px;
    padding: 1.2rem;
    margin: 0.7rem 0;
  }
  .pm-divider {
    height: 4px;
    width: 60px;
    background: linear-gradient(90deg, #FB1016, #cc0d12);
    border-radius: 2px;
    margin: 0.6rem 0 1.4rem 0;
  }
  .stButton > button {
    background: linear-gradient(135deg, #FB1016 0%, #cc0d12 100%) !important;
    color: #ffffff !important;
    font-weight: 800 !important;
    border-radius: 12px !important;
    border: none !important;
    padding: 0.7rem 1.4rem !important;
    transition: all 0.3s ease !important;
  }
  .stButton > button:hover {
    transform: translateY(-2px) !important;
    box-shadow: 0 12px 30px rgba(251,16,22,0.35) !important;
  }
  .stButton > button[kind="secondary"] {
    background: transparent !important;
    border: 2px solid rgba(255,255,255,0.2) !important;
    color: #ffffff !important;
  }
  .stForm {
    background: rgba(255,255,255,0.03) !important;
    border: 1px solid rgba(255,255,255,0.07) !important;
    border-radius: 20px !important;
    padding: 1.2rem !important;
  }
  input[type="number"] {
    background: #161616 !important;
    color: #ffffff !important;
    border: 1px solid rgba(255,255,255,0.12) !important;
    border-radius: 10px !important;
    text-align: center !important;
    font-weight: 800 !important;
    font-size: 1.1rem !important;
  }
  [data-testid="stDataFrame"] {
    border-radius: 16px !important;
    border: 1px solid rgba(255,255,255,0.07) !important;
  }
  [data-testid="stAlert"] {
    background: rgba(251,16,22,0.08) !important;
    border: 1px solid rgba(251,16,22,0.25) !important;
    border-radius: 12px !important;
    color: #fca5a5 !important;
  }
  hr {
    border-color: rgba(255,255,255,0.07) !important;
  }
</style>
"""
