# Deployment Guide: Hugging Face Docker Space

This guide provides exact, step-by-step instructions to deploy **Chronicle** to a Hugging Face Docker Space running on the free CPU tier (2 vCPUs, 16 GB RAM).

---

## 1. Prerequisites

1. A Hugging Face account ([huggingface.co](https://huggingface.co/join)).
2. A Google Gemini API Key from Google AI Studio ([aistudio.google.com](https://aistudio.google.com/)).
3. Git and Git LFS installed on your local machine:
   ```bash
   git --version
   git lfs version
   ```

---

## 2. Initialize Git & Git LFS in the Project

Navigate to the project root and ensure Git LFS is tracking the binary index files:

```bash
cd "C:\Users\Fredrik\vscode_projects\Projects\Historychat"

# Initialize git repository (if not already initialized)
git init

# Ensure Git LFS is active
git lfs install

# Verify .gitattributes tracks binary indexes
cat .gitattributes
```

Your `.gitattributes` file already specifies:
```gitattributes
data/*.faiss filter=lfs diff=lfs merge=lfs -text
data/*.pkl filter=lfs diff=lfs merge=lfs -text
data/*.index filter=lfs diff=lfs merge=lfs -text
```

Add and commit all files:
```bash
git add .
git commit -m "feat: complete Chronicle World History RAG with Gemini LLM integration"
```

---

## 3. Create the Space on Hugging Face

1. Go to [huggingface.co/new-space](https://huggingface.co/new-space).
2. Configure your Space:
   - **Space name**: `chronicle-history` (or your preferred name)
   - **License**: `mit` or `cc-by-sa-4.0`
   - **Space SDK**: Select **Docker** -> **Blank**
   - **Hardware**: Free CPU (`2 vCPU · 16 GB RAM`)
   - **Visibility**: `Public` (or `Private`)
3. Click **Create Space**.

---

## 4. Configure Space Secret (`GEMINI_API_KEY`)

Hugging Face Spaces require secrets to be configured in the Space settings (never committed to git):

1. On your newly created Space page, navigate to **Settings** -> **Variables and secrets**.
2. Under **New secret**, enter:
   - **Name**: `GEMINI_API_KEY`
   - **Value**: Your Google Gemini API key from Google AI Studio
3. Click **Save**.

*(Optional Variables)* You can also configure:
- `GEMINI_MODEL`: `gemini-3.5-flash-lite`
- `GEMINI_FALLBACK_MODEL`: `gemini-3.8-flash`
- `RATE_LIMIT_GLOBAL`: `9/minute`
- `RATE_LIMIT_DAILY`: `30/day`
- `RELEVANCE_THRESHOLD`: `0.15`

> **Note**: `HF_TOKEN` is **not required**. Inference is routed directly through Gemini's OpenAI-compatible endpoint.

---

## 5. Add Hugging Face Remote & Push

Link your local repository to your Hugging Face Space repository and push both code and Git LFS binary files:

```bash
# Add Hugging Face remote (replace USERNAME and SPACE_NAME with your details)
git remote add hf https://huggingface.co/spaces/YOUR_USERNAME/chronicle-history

# Push to Hugging Face main branch
git push hf master:main
```

Git LFS will automatically upload `data/index.faiss` and `data/bm25.pkl` to Hugging Face's LFS store.

---

## 6. Monitor Build & Verify

1. Navigate to the **App** tab on your Space.
2. Click **Building** or check the **Logs** tab:
   - Docker builds `python:3.11-slim`.
   - The build step pre-caches `BAAI/bge-base-en-v1.5` and `BAAI/bge-reranker-base` inside `/home/user/.cache/huggingface`.
   - The prebuilt FAISS and BM25 indexes are mounted under `/home/user/app/data`.
   - Uvicorn starts on `0.0.0.0:7860`.
3. Once the status transitions to **Running**, your Space is live!
4. Test with an inquiry:
   - *"What factors triggered the Late Bronze Age collapse around 1200 BCE?"*
   - Verify inline citations `[1]`, `[2]`, hover popovers, and collapsible sources scroll.

---

## 7. Quota Protection & Reliability

- **LRU In-Memory Cache**: Repeated identical questions are served instantly from memory without consuming API quota.
- **Rate Limiters**: Configured for 9 requests/minute globally and 30 requests/day per IP to keep within free-tier quotas.
- **Graceful Resting Handler**: If Gemini returns a 429, 5xx, or timeout after 1 retry with backoff, Chronicle outputs the in-theme message: *"The archives are resting, return shortly."* without leaking stack traces.
