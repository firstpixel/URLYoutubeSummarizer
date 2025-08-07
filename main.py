import streamlit as st
import requests
from urllib.parse import urlparse, parse_qs
import re
import ollama

# ---- Ollama LLM API Call ----
def ollama_chat(system_prompt, user_content, model="gemma3:latest"):
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_content}
    ]
    response = ollama.chat(model=model, messages=messages)
    return response['message']['content']

# ---- URL DETECTION HELPERS ----
def is_youtube(url):
    youtube_patterns = [
        "youtube.com/watch",
        "youtu.be/",
        "youtube.com/embed/",
        "youtube.com/v/",
        "youtube.com/shorts/"
    ]
    return any(pattern in url for pattern in youtube_patterns)

def extract_youtube_id(url):
    if "youtu.be/" in url:
        return url.split("youtu.be/")[1].split("?")[0].split("&")[0]
    elif "youtube.com/shorts/" in url:
        return url.split("shorts/")[1].split("?")[0].split("&")[0]
    elif "youtube.com" in url:
        if "v=" in url:
            # Regular watch URL
            return url.split("v=")[1].split("&")[0]
        elif "/embed/" in url:
            # Embed URL format
            return url.split("/embed/")[1].split("?")[0].split("&")[0]
        elif "/v/" in url:
            # Another format
            return url.split("/v/")[1].split("?")[0].split("&")[0]
    return None

def is_github(url):
    parsed = urlparse(url)
    return "github.com" in parsed.netloc and len(parsed.path.strip("/").split("/")) >= 2

def is_website(url):
    return urlparse(url).scheme in {"http", "https"}

def is_pdf_link(url):
    parsed = urlparse(url)
    return parsed.path.lower().endswith(".pdf")

def is_arxiv_pdf(url):
    return "arxiv.org/pdf/" in url

# ---- EXTRACTION HELPERS ----

def extract_youtube_transcript(url):
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
    except ImportError:
        return None, "youtube-transcript-api not installed. Run: pip install youtube-transcript-api"
    
    video_id = extract_youtube_id(url)
    if not video_id:
        return None, "Could not extract video ID from URL."
    
    try:
        # Try to get the transcript
        transcript = YouTubeTranscriptApi.get_transcript(video_id)
        text = "\n".join([entry["text"] for entry in transcript])
        return text, None
    except Exception as first_error:
        try:
            # Debug info about available languages
            transcript_list = YouTubeTranscriptApi.list_transcripts(video_id)
            available_langs = [t.language_code for t in transcript_list._manually_created_transcripts.values()]
            
            if available_langs:
                # Try the first available language if any exist
                transcript = transcript_list.find_transcript(available_langs)
                text = "\n".join([entry["text"] for entry in transcript.fetch()])
                return text, f"Note: Using transcript in {transcript.language_code} language (auto-translated to English not available)"
            else:
                return None, f"No manual transcripts available. Error: {str(first_error)}"
        except Exception as second_error:
            if "HTTPError: 403" in str(second_error) or "Forbidden" in str(second_error):
                return None, "YouTube API access forbidden. YouTube might be restricting automated access to captions."
            elif "Could not find any transcripts" in str(second_error):
                return None, "No captions available for this video. Try a different video or check if it has captions on YouTube."
            else:
                return None, f"Error accessing transcript: {str(second_error)}"
def extract_github_readme(url):
    m = re.match(r"https?://github.com/([^/]+)/([^/]+)", url)
    if not m:
        return None, "Invalid GitHub repo URL."
    owner, repo = m.groups()
    raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/HEAD/README.md"
    r = requests.get(raw_url)
    if r.status_code != 200:
        return None, f"Could not fetch README: HTTP {r.status_code}"
    return r.text, None

def extract_webpage_text(url):
    try:
        import html2text
    except ImportError:
        return None, "html2text not installed. Run: pip install html2text"
    r = requests.get(url, timeout=10)
    if r.status_code != 200:
        return None, f"Could not fetch page: HTTP {r.status_code}"
    h = html2text.HTML2Text()
    h.ignore_links = False
    markdown = h.handle(r.text)
    return markdown, None

def extract_pdf_to_markdown(url):
    try:
        from docling.document_converter import DocumentConverter
    except ImportError:
        return None, "docling not installed. Run: pip install docling"
    try:
        converter = DocumentConverter()
        result = converter.convert(url)  # Handles URL or file path
        markdown = result.document.export_to_markdown()
        # Filter out PDF structure/metadata
        if not markdown or any(x in markdown.lower() for x in ["trailer", "startxref", "%%eof"]):
            return None, "PDF extraction did not yield readable content."
        if len(markdown.strip()) < 100:
            return None, "Extracted PDF content is too short to summarize."
        return markdown, None
    except Exception as e:
        return None, f"Error extracting PDF: {e}"

# ---- APP LAYOUT ----

st.set_page_config("Universal URL/Paper Extractor", layout="centered")
st.title("Universal Extractor with Ollama ✨")
st.write("Paste a YouTube, GitHub, Website, or PDF Paper URL. Extracts content, can summarize and translate using your local Ollama LLM.")

with st.form("url_form"):
    url = st.text_input("Enter YouTube, GitHub, Website or PDF Paper URL", "")
    summarize = st.checkbox("Summarize", value=True)
    translate = st.checkbox("Translate to Portuguese (PT-BR)", value=False)
    submit = st.form_submit_button("Extract")

if "chat_history" not in st.session_state:
    st.session_state.chat_history = []

def process_url(url, summarize, translate):
    if is_youtube(url):
        content, err = extract_youtube_transcript(url)
        content_type = "YouTube Transcript"
    elif is_github(url):
        content, err = extract_github_readme(url)
        content_type = "GitHub README"
    elif is_pdf_link(url) or is_arxiv_pdf(url):  # <--- Handles Arxiv & PDFs
        content, err = extract_pdf_to_markdown(url)
        content_type = "PDF Paper"
    elif is_website(url):
        content, err = extract_webpage_text(url)
        content_type = "Webpage"
    else:
        content, err = None, "URL type not recognized."

    if err or not content or not content.strip():
        return f"❌ Error: {err or 'No content extracted.'}", content_type

    result = content
    if summarize:
        system_prompt = "You are a helpful assistant that summarizes documents or transcripts in clear markdown bullet points. Summarize the following content: \n ---\n"
        result = ollama_chat(system_prompt, content)
    if translate:
        system_prompt = "You are a professional translator. Translate the following text into Brazilian Portuguese. Keep the markdown formatting: \n ---\n"
        result = ollama_chat(system_prompt, result)
    return result, content_type

if submit and url:
    with st.spinner("Extracting and processing..."):
        result, ctype = process_url(url, summarize, translate)
        st.session_state.chat_history.append({
            "user": url,
            "type": ctype,
            "result": result,
            "summarize": summarize,
            "translate": translate
        })

for msg in st.session_state.chat_history[::-1]:
    st.markdown(f"**URL**: {msg['user']} ({msg['type']})")
    if msg["summarize"]:
        st.markdown("🔹 **Summarized**")
    if msg["translate"]:
        st.markdown("🔹 **Translated to PT-BR**")
    st.markdown("---")
    st.markdown(msg["result"][:4000])
    st.markdown("---")

st.subheader("Chat about the last extracted content")
if st.session_state.chat_history:
    user_prompt = st.text_input("Ask anything about the latest content", "")
    if st.button("Send Question") and user_prompt.strip():
        last_content = st.session_state.chat_history[-1]["result"]
        system_prompt = "You are an expert research assistant. Given the following document, answer the user's question in detail. Document:"
        answer = ollama_chat(system_prompt, last_content + "\n\nUser question: " + user_prompt)
        st.markdown("**AI:** " + answer)
        st.session_state.chat_history.append({
            "user": user_prompt,
            "type": "Chat",
            "result": answer,
            "summarize": False,
            "translate": False
        })
