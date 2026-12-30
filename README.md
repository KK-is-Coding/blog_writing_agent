# ✍️ LangGraph Blog Writing Agent

An agentic technical blog writer built with LangGraph and Streamlit, powered by Google Gemini. Give it a topic and it decides whether web research is needed, plans an outline, writes the sections in parallel, adds diagrams where they help and saves the finished post as Markdown, with tracing in LangSmith.

## 🌟 Features

- **Smart Routing**: Chooses between no research, partial research or news-style research for each topic
- **Web Research**: Searches with Tavily and turns the results into sources the writer can cite
- **Structured Planning**: Builds an outline with a goal, key points and word target per section
- **Parallel Writing**: One worker writes each section, then the sections are merged in order
- **Image Generation**: Plans up to 3 diagrams and creates them with Gemini (can be switched off)
- **Streamlit UI**: Live progress with tabs for plan, evidence, preview, images and logs
- **Organised Output**: Each blog gets its own folder with its Markdown, details, images and log
- **Past Blogs**: Reload earlier posts from the sidebar
- **Monitoring**: LangSmith traces, local logs and a small evaluation script

## 📋 Prerequisites

- **Python**: 3.10 or higher
- **Google Gemini API key**: Required (the free tier covers some text models, with limits; image generation needs billing)
- **LangSmith API key**: Optional, for tracing and evaluation
- **Tavily API key**: Optional, for web research

## 🚀 Quick Start

### 1. Clone the Repository

```bash
git clone https://github.com/KK-is-Coding/blog_writing_agent.git
cd blog_writing_agent
```

### 2. Create a Virtual Environment

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate
```

### 3. Install Dependencies

```bash
python -m pip install -r requirements.txt
```

**Main packages:**
- `langgraph` - Agent graph orchestration
- `langchain-core` - LLM building blocks
- `langchain-google-genai` / `google-genai` - Gemini text and image models
- `langchain-community` - Tavily search tool
- `langsmith` - Tracing and evaluation
- `streamlit` / `pandas` - Web interface
- `pydantic` - Structured model output
- `python-dotenv` - Environment variables

### 4. Set Up Environment Variables

Create a `.env` file in the project root (see `.env.example`):

```bash
# Required
GOOGLE_API_KEY=your_google_api_key_here

# Optional: LangSmith tracing
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=your_langsmith_key_here
LANGSMITH_PROJECT=bwa_demo

# Optional: web research
TAVILY_API_KEY=your_tavily_key_here

# Optional: models and behaviour
GEMINI_TEXT_MODEL=gemini-3.5-flash-lite
GEMINI_IMAGE_MODEL=gemini-3.1-flash-lite-image
ENABLE_IMAGES=false
LOG_LEVEL=INFO
```

If you don't use LangSmith, set `LANGSMITH_TRACING=false`.

**Where to get API keys:**
- **Gemini**: [Google AI Studio](https://aistudio.google.com/apikey)
- **LangSmith**: [smith.langchain.com](https://smith.langchain.com)
- **Tavily**: [tavily.com](https://tavily.com)

> ⚠️ Never commit your `.env` file. It is already listed in `.gitignore`.

### 5. Run the App

Web interface:

```bash
streamlit run bwa_frontend.py
```

Command line:

```bash
python main.py "How self-attention works"
```

## 🧭 Research Modes

| Mode | When it is used | Research |
|---|---|---|
| `closed_book` | Evergreen concepts | None |
| `hybrid` | Evergreen topics that need current examples | Web search with citations |
| `open_book` | News, "latest", pricing, policy | Web search, keeping only dated results from the last 7 days |

## 💡 Usage

1. Enter a topic in the sidebar and pick the as-of date
2. Click **Generate Blog** and follow the progress
3. Review the tabs, then download the Markdown or the bundle with images

**Example topics:**

```
How self-attention works
Tutorial with Python code: building an agent with the latest LangGraph features
Latest AI model releases this week
```

> Check cited links and test any code before publishing.

## 📁 Project Structure

```
.
├── bwa_frontend.py          # Streamlit UI
├── main.py                  # Command-line entry point
├── evaluate.py              # LangSmith evaluation
├── requirements.txt         # Dependencies
├── .env.example             # Environment template
├── .gitignore
└── blog_agent/
    ├── config.py            # .env loading and Gemini models
    ├── schemas.py           # Pydantic models
    ├── state.py             # Graph state
    ├── prompts.py           # All system prompts
    ├── graph.py             # Main graph
    ├── storage.py           # Saving and loading blogs
    ├── logging_setup.py     # Console, shared and per-run logs
    ├── nodes/               # router, research, orchestrator, worker
    ├── reducer/             # merge, images, subgraph
    └── tools/               # Tavily search, Gemini image generation
```

Generated files (not committed):

```
outputs/<date_time_title>/   # title.md, details.json, run.log, images/
logs/                        # blog_agent.log and logs of failed runs
```

## 🔧 Configuration

- **Models**: `GEMINI_TEXT_MODEL` and `GEMINI_IMAGE_MODEL` in `.env`
- **Images**: `ENABLE_IMAGES=false` skips image planning and generation
- **Output folder**: `OUTPUT_DIR` (default `outputs`)
- **Writing style and rules**: `blog_agent/prompts.py`
- **Retries**: `max_retries` in `blog_agent/config.py`

## 📈 Monitoring

- **LangSmith**: each run appears as `blog: <topic>` with every step, model call, search and image request
- **Logs**: `run.log` in each blog folder, plus `logs/blog_agent.log` for all runs
- **Evaluation**: `python evaluate.py` scores two sample topics (uses API quota)

> Tracing uploads your topics, prompts and generated text to LangSmith. Don't include private data.

## 🐛 Troubleshooting

### `429 RESOURCE_EXHAUSTED` / quota exceeded
- Wait for the reset, choose another `GEMINI_TEXT_MODEL`, or enable billing
- A limit of `0` on the image model means your plan doesn't include it: set `ENABLE_IMAGES=false`

### `404 model not found`
- Check the model name in Google AI Studio and update `.env`

### Evidence tab is empty
- The topic may not need research
- Otherwise check `TAVILY_API_KEY` and look for a Tavily error in `run.log`

### No traces in LangSmith
- Check `LANGSMITH_TRACING=true`, the API key and the project name
- Accounts outside the US region also need `LANGSMITH_ENDPOINT`

## 📊 System Architecture

```
Topic + as-of date
    ↓
router ──→ research needed? ──→ research (Tavily)
    ↓                               ↓
orchestrator (plan) ←───────────────┘
    ↓
workers (one per section, in parallel)
    ↓
reducer
  ├─ merge_content
  ├─ decide_images
  └─ generate_and_place_images
    ↓
outputs/<blog folder>/
```

## 🤝 Contributing

Contributions are welcome! Feel free to:
- Report bugs
- Suggest features
- Submit pull requests

## 📝 License

This project is open source and available under the MIT License.

## 📧 Support

For questions or support, please open an issue on GitHub.

---

**Made with ❤️ using LangGraph, Gemini and Streamlit**
