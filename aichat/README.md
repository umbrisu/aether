# 🤖 AIChat

A multi-provider AI assistant cog for **Red-DiscordBot (v3.5+)** featuring live model discovery from provider APIs, native web search grounding, image attachment vision, and an interactive Discord UI panel organized into categorized dropdown menus.

---

## ✨ Features

* **Multi-Provider Support:** Seamlessly switch between **Google Gemini**, **OpenAI**, **Anthropic (Claude)**, and **OpenRouter**.
* **Live Model Fetching:** Automatically queries your active provider's `/models` endpoint once an API key is set, populating the model dropdown with every model available on your account (with automatic pagination for large lists).
* **Categorized Dropdown Control Panel (`[p]ai panel`):**
  * **1️⃣ Provider Dropdown:** Switch between configured AI providers and see key status at a glance.
  * **2️⃣ Model Dropdown:** Pick any live-fetched model for the active provider.
  * **3️⃣ Settings & Features Dropdown:** Toggle **Web Search**, toggle **Image Vision**, toggle **Channel Memory**, switch **Temperature** presets (`0.2` Focused / `0.7` Balanced / `1.1` Creative), or wipe channel history.
  * **Quick Action Buttons:** Refresh available models from the API or edit the server's **System Prompt** via a pop-up modal.
* **Native Web Search:**
  * **Gemini:** Google Search grounding with cited source links.
  * **OpenAI:** Native Responses API `web_search` tool.
  * **Anthropic:** Built-in `web_search` tool.
  * **OpenRouter:** Automatic `:online` routing when enabled.
* **Image Attachment Vision:** Attach up to 4 images (`PNG`, `JPEG`, `WEBP`, `GIF`) to your command—or reply to a message containing an image—and ask the AI to analyze it.
* **No Extra Pip Dependencies:** Uses `aiohttp` and `discord.py` built directly into Red-DiscordBot.

---

## 📥 Installation

1. **Load `downloader` and add the `aether` repo:**
   ```text
   [p]load downloader
   [p]repo add aether https://github.com/umbrisu/aether
   ```
2. **Install and load `aichat`:**
   ```text
   [p]cog install aether aichat
   [p]load aichat
   ```

---

## ⚙️ Quick Setup

1. **Set an API key** *(the bot automatically deletes your command message to keep your key private, then fetches your available models)*:
   ```text
   [p]ai setkey gemini YOUR_API_KEY
   ```
   Supported provider keys: `gemini`, `openai`, `anthropic`, `openrouter`.

2. **Open the interactive control panel:**
   ```text
   [p]ai panel
   ```
   Use the dropdowns to choose your model, toggle **Web Search** or **Image Vision**, adjust **Temperature**, or customize the **System Prompt**.

---

## 💬 Commands

| Command | Access | Description |
| :--- | :--- | :--- |
| `[p]ai <prompt>` | Everyone | Ask the AI a question. Supports attached images or replying to an image. |
| `[p]ai panel` | Admin / Manage Server | Opens the categorized dropdown control panel (`aliases: settings, config, ui`). |
| `[p]ai setkey <provider> <key>` | Admin / Manage Server | Saves an API key for `gemini`, `openai`, `anthropic`, or `openrouter`, deletes your message, and fetches available models. |

---

## 🔒 Privacy & Security Notes
* Running `[p]ai setkey` immediately deletes the invoking message so API keys do not linger in channel history.
* Keys are stored per-guild in Red's `Config` (and also fall back to `[p]set api` shared tokens if configured).
* Channel conversation memory is stored in RAM only and is cleared automatically on cog reload/restart or via the panel's **Clear Channel Chat History** option.