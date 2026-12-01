import base64
import re
from typing import Any, Dict, List, Optional, Tuple

import aiohttp
import discord
from redbot.core import Config, checks, commands
from redbot.core.bot import Red

PROVIDERS: Dict[str, Dict[str, Any]] = {
    "gemini": {
        "name": "Google Gemini",
        "emoji": "✨",
        "default_model": "gemini-3.8-flash",
        "description": "Google AI Studio / Gemini API with Google Search grounding & vision",
    },
    "openai": {
        "name": "OpenAI",
        "emoji": "🧠",
        "default_model": "gpt-6.1-sol",
        "description": "OpenAI API with native Responses web search & vision",
    },
    "anthropic": {
        "name": "Anthropic (Claude)",
        "emoji": "🎭",
        "default_model": "claude-sonnet-5-5",
        "description": "Anthropic Messages API with built-in web search & vision",
    },
    "openrouter": {
        "name": "OpenRouter",
        "emoji": "🔀",
        "default_model": "google/gemini-3.8-flash",
        "description": "Unified gateway to hundreds of models (:online web search & vision)",
    },
}

DEFAULT_SETTINGS: Dict[str, Any] = {
    "provider": "gemini",
    "model": "gemini-3.8-flash",
    "web_search": True,
    "vision_enabled": True,
    "temperature": 0.7,
    "max_tokens": 2048,
    "memory_enabled": True,
    "system_prompt": (
        "You are a super chill, friendly Discord bot. Keep replies concise, casual, and "
        "genuinely helpful, like a laid-back friend in chat. Never search the web for casual "
        "greetings or small talk, and NEVER mention URLs, website names, domains, or sources "
        "unless explicitly asked."
    ),
}

ALLOWED_IMAGE_TYPES = ("image/png", "image/jpeg", "image/webp", "image/gif")
MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB per attachment

SOURCE_REQUEST_KEYWORDS = (
    "source",
    "sources",
    "link",
    "links",
    "url",
    "urls",
    "cite",
    "citation",
    "citations",
    "reference",
    "references",
    "website",
    "websites",
)

MD_LINK_RE = re.compile(r"\[([^\]]+)\]\(<?https?://[^)\s>]+>?\)")
RAW_URL_RE = re.compile(r"<?https?://[^\s>)]+>?")
PAREN_DOMAIN_RE = re.compile(
    r"\s*\((?:www\.)?[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+(?:/[^\s)]*)?\)"
)


def user_requested_sources(prompt: str) -> bool:
    lowered = prompt.lower()
    return any(re.search(rf"\b{re.escape(kw)}\b", lowered) for kw in SOURCE_REQUEST_KEYWORDS)


def strip_unrequested_links(text: str) -> str:
    # Replace [Label](https://example.com) with just Label
    cleaned = MD_LINK_RE.sub(r"\1", text)
    # Remove any leftover bare URLs
    cleaned = RAW_URL_RE.sub("", cleaned)
    # Remove parenthetical domain citations like (dictionary.reverso.net)
    cleaned = PAREN_DOMAIN_RE.sub("", cleaned)
    # Clean up empty parentheses, stray spaces before punctuation, or extra blank lines
    cleaned = re.sub(r"\(\s*\)", "", cleaned)
    cleaned = re.sub(r"\s+([.,!?;:])", r"\1", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


class SystemPromptModal(discord.ui.Modal, title="Edit AI System Prompt"):
    prompt_input = discord.ui.TextInput(
        label="System Prompt / Persona",
        style=discord.TextStyle.paragraph,
        placeholder="You are a super chill, friendly Discord bot...",
        max_length=1500,
        required=True,
    )

    def __init__(self, cog: "AIChat", panel_view: "AIConfigView", current_prompt: str):
        super().__init__()
        self.cog = cog
        self.panel_view = panel_view
        self.prompt_input.default = current_prompt

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.guild is None:
            return
        await self.cog.config.guild(interaction.guild).system_prompt.set(
            str(self.prompt_input.value).strip()
        )
        await self.panel_view.refresh_components()
        embed = await self.cog.build_status_embed(interaction.guild)
        await interaction.response.edit_message(embed=embed, view=self.panel_view)


class MaxTokensModal(discord.ui.Modal, title="Set Custom Max Tokens"):
    tokens_input = discord.ui.TextInput(
        label="Max Output Tokens (1 - 131072)",
        style=discord.TextStyle.short,
        placeholder="2048",
        max_length=7,
        required=True,
    )

    def __init__(self, cog: "AIChat", panel_view: "AIConfigView", current_tokens: int):
        super().__init__()
        self.cog = cog
        self.panel_view = panel_view
        self.tokens_input.default = str(current_tokens)

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.guild is None:
            return
        raw = str(self.tokens_input.value).strip()
        try:
            val = int(raw)
            if val < 1 or val > 131072:
                raise ValueError
        except ValueError:
            await interaction.response.send_message(
                "⚠️ Enter a valid whole number between `1` and `131072`.",
                ephemeral=True,
            )
            return

        await self.cog.config.guild(interaction.guild).max_tokens.set(val)
        await self.panel_view.refresh_components()
        embed = await self.cog.build_status_embed(interaction.guild)
        await interaction.response.edit_message(embed=embed, view=self.panel_view)


class ProviderSelect(discord.ui.Select):
    def __init__(self, current_provider: str, configured_keys: Dict[str, str]):
        options: List[discord.SelectOption] = []
        for key, meta in PROVIDERS.items():
            has_key = bool(configured_keys.get(key))
            status_tag = "Key Set" if has_key else "No Key"
            options.append(
                discord.SelectOption(
                    label=f"{meta['name']} ({status_tag})",
                    value=key,
                    emoji=meta["emoji"],
                    description=meta["description"][:100],
                    default=(key == current_provider),
                )
            )
        super().__init__(
            placeholder="1️⃣ Choose AI Provider...",
            min_values=1,
            max_values=1,
            options=options,
            row=0,
        )

    async def callback(self, interaction: discord.Interaction):
        if interaction.guild is None:
            return
        view: AIConfigView = self.view  # type: ignore
        chosen = self.values[0]
        await view.cog.config.guild(interaction.guild).provider.set(chosen)

        cached = await view.cog.get_available_models(interaction.guild, chosen)
        default_model = cached[0] if cached else PROVIDERS[chosen]["default_model"]
        await view.cog.config.guild(interaction.guild).model.set(default_model)

        view.model_page = 0
        await view.refresh_components()
        embed = await view.cog.build_status_embed(interaction.guild)
        await interaction.response.edit_message(embed=embed, view=view)


class ModelSelect(discord.ui.Select):
    def __init__(self, models: List[str], current_model: str, page: int = 0):
        per_page = 24 if len(models) > 25 else 25
        total_pages = max(1, (len(models) + per_page - 1) // per_page)
        page = max(0, min(page, total_pages - 1))

        chunk = models[page * per_page : (page + 1) * per_page]
        options: List[discord.SelectOption] = []

        if current_model and current_model not in chunk and page == 0:
            options.append(
                discord.SelectOption(
                    label=current_model[:100],
                    value=current_model[:100],
                    description="Currently active model",
                    default=True,
                )
            )
            chunk = chunk[: per_page - 1]

        for m in chunk:
            options.append(
                discord.SelectOption(
                    label=m[:100],
                    value=m[:100],
                    default=(m == current_model),
                )
            )

        if total_pages > 1:
            next_page = (page + 1) % total_pages
            options.append(
                discord.SelectOption(
                    label=f"Next Page ({page + 1}/{total_pages}) ➡️",
                    value=f"__page__:{next_page}",
                    description="Browse more available models from this provider",
                )
            )

        if not options:
            options.append(
                discord.SelectOption(
                    label="No models found — Set API key & Refresh",
                    value="__none__",
                    default=True,
                )
            )

        super().__init__(
            placeholder="2️⃣ Choose Available Model...",
            min_values=1,
            max_values=1,
            options=options[:25],
            row=1,
        )

    async def callback(self, interaction: discord.Interaction):
        if interaction.guild is None:
            return
        view: AIConfigView = self.view  # type: ignore
        val = self.values[0]

        if val == "__none__":
            await interaction.response.send_message(
                "Set an API key first with `[p]ai setkey <provider> <api_key>`, then click **Refresh Models**.",
                ephemeral=True,
            )
            return

        if val.startswith("__page__:"):
            view.model_page = int(val.split(":", 1)[1])
            await view.refresh_components()
            embed = await view.cog.build_status_embed(interaction.guild)
            await interaction.response.edit_message(embed=embed, view=view)
            return

        await view.cog.config.guild(interaction.guild).model.set(val)
        await view.refresh_components()
        embed = await view.cog.build_status_embed(interaction.guild)
        await interaction.response.edit_message(embed=embed, view=view)


class SettingsSelect(discord.ui.Select):
    def __init__(self, settings: Dict[str, Any]):
        ws_state = "ON" if settings["web_search"] else "OFF"
        vis_state = "ON" if settings.get("vision_enabled", True) else "OFF"
        mem_state = "ON" if settings["memory_enabled"] else "OFF"
        temp = settings["temperature"]
        max_tok = settings.get("max_tokens", 2048)

        # Discord requires at most 1 default option when min_values=1, max_values=1
        default_temp_val: Optional[str] = None
        if abs(temp - 0.2) < 0.05:
            default_temp_val = "temp_0.2"
        elif abs(temp - 0.7) < 0.05:
            default_temp_val = "temp_0.7"
        elif abs(temp - 1.1) < 0.05:
            default_temp_val = "temp_1.1"

        default_tokens_val: Optional[str] = None
        if default_temp_val is None:
            if max_tok == 1024:
                default_tokens_val = "tokens_1024"
            elif max_tok == 2048:
                default_tokens_val = "tokens_2048"
            elif max_tok == 4096:
                default_tokens_val = "tokens_4096"

        options = [
            discord.SelectOption(
                label=f"Web Search: {ws_state} (Click to Toggle)",
                value="toggle_search",
                emoji="🌐",
                description="Enable live internet grounding/search for answers",
            ),
            discord.SelectOption(
                label=f"Image Vision: {vis_state} (Click to Toggle)",
                value="toggle_vision",
                emoji="👁️",
                description="Allow AI to read attached or replied-to images",
            ),
            discord.SelectOption(
                label=f"Channel Memory: {mem_state} (Click to Toggle)",
                value="toggle_memory",
                emoji="💭",
                description="Remember recent conversation turns in each channel",
            ),
            discord.SelectOption(
                label="Temperature: 0.2 (Focused / Factual)",
                value="temp_0.2",
                emoji="🎯",
                description="Best for coding, facts, and deterministic answers",
                default=(default_temp_val == "temp_0.2"),
            ),
            discord.SelectOption(
                label="Temperature: 0.7 (Balanced)",
                value="temp_0.7",
                emoji="⚖️",
                description="General purpose conversation and assistance",
                default=(default_temp_val == "temp_0.7"),
            ),
            discord.SelectOption(
                label="Temperature: 1.1 (Creative)",
                value="temp_1.1",
                emoji="🎨",
                description="More varied, expressive, and imaginative responses",
                default=(default_temp_val == "temp_1.1"),
            ),
            discord.SelectOption(
                label=f"Max Tokens: 1024 (Current: {max_tok})",
                value="tokens_1024",
                emoji="🔢",
                description="Cap response token budget (avoids credit limit errors)",
                default=(default_tokens_val == "tokens_1024"),
            ),
            discord.SelectOption(
                label=f"Max Tokens: 2048 (Current: {max_tok})",
                value="tokens_2048",
                emoji="🔢",
                description="Default balanced response token limit",
                default=(default_tokens_val == "tokens_2048"),
            ),
            discord.SelectOption(
                label=f"Max Tokens: 4096 (Current: {max_tok})",
                value="tokens_4096",
                emoji="🔢",
                description="Allow longer detailed responses",
                default=(default_tokens_val == "tokens_4096"),
            ),
            discord.SelectOption(
                label="Clear Channel Chat History",
                value="clear_history",
                emoji="🧹",
                description="Wipe saved conversation context for this channel",
            ),
        ]
        super().__init__(
            placeholder="3️⃣ Settings & Features (Search, Vision, Memory, Temp, Tokens)...",
            min_values=1,
            max_values=1,
            options=options,
            row=2,
        )

    async def callback(self, interaction: discord.Interaction):
        if interaction.guild is None:
            return
        view: AIConfigView = self.view  # type: ignore
        guild_conf = view.cog.config.guild(interaction.guild)
        action = self.values[0]

        if action == "toggle_search":
            cur = await guild_conf.web_search()
            await guild_conf.web_search.set(not cur)
        elif action == "toggle_vision":
            cur = await guild_conf.vision_enabled()
            await guild_conf.vision_enabled.set(not cur)
        elif action == "toggle_memory":
            cur = await guild_conf.memory_enabled()
            await guild_conf.memory_enabled.set(not cur)
        elif action.startswith("temp_"):
            new_temp = float(action.split("_", 1)[1])
            await guild_conf.temperature.set(new_temp)
        elif action.startswith("tokens_"):
            new_tokens = int(action.split("_", 1)[1])
            await guild_conf.max_tokens.set(new_tokens)
        elif action == "clear_history" and interaction.channel is not None:
            view.cog.histories.pop(interaction.channel.id, None)

        await view.refresh_components()
        embed = await view.cog.build_status_embed(interaction.guild)
        await interaction.response.edit_message(embed=embed, view=view)


class AIConfigView(discord.ui.View):
    def __init__(self, cog: "AIChat", author_id: int, guild: discord.Guild):
        super().__init__(timeout=300)
        self.cog = cog
        self.author_id = author_id
        self.guild = guild
        self.model_page = 0

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message(
                "Only the admin who opened this panel can use these controls.",
                ephemeral=True,
            )
            return False
        return True

    async def refresh_components(self):
        self.clear_items()
        settings = await self.cog.config.guild(self.guild).all()
        keys = await self.cog.get_all_keys(self.guild)
        provider = settings["provider"]
        models = await self.cog.get_available_models(self.guild, provider)

        self.add_item(ProviderSelect(provider, keys))
        self.add_item(ModelSelect(models, settings["model"], self.model_page))
        self.add_item(SettingsSelect(settings))

        refresh_btn = discord.ui.Button(
            label="Refresh Models from API",
            style=discord.ButtonStyle.primary,
            emoji="🔄",
            row=3,
        )
        refresh_btn.callback = self.on_refresh_models

        prompt_btn = discord.ui.Button(
            label="Edit System Prompt",
            style=discord.ButtonStyle.secondary,
            emoji="📝",
            row=3,
        )
        prompt_btn.callback = self.on_edit_prompt

        tokens_btn = discord.ui.Button(
            label="Custom Max Tokens",
            style=discord.ButtonStyle.secondary,
            emoji="🔢",
            row=3,
        )
        tokens_btn.callback = self.on_edit_tokens

        self.add_item(refresh_btn)
        self.add_item(prompt_btn)
        self.add_item(tokens_btn)

    async def on_refresh_models(self, interaction: discord.Interaction):
        await interaction.response.defer()
        provider = await self.cog.config.guild(self.guild).provider()
        models, err = await self.cog.fetch_and_cache_models(self.guild, provider)
        if err:
            await interaction.followup.send(f"⚠️ Could not fetch models: {err}", ephemeral=True)
            return
        self.model_page = 0
        await self.refresh_components()
        embed = await self.cog.build_status_embed(self.guild)
        await interaction.edit_original_response(embed=embed, view=self)

    async def on_edit_prompt(self, interaction: discord.Interaction):
        current_prompt = await self.cog.config.guild(self.guild).system_prompt()
        await interaction.response.send_modal(SystemPromptModal(self.cog, self, current_prompt))

    async def on_edit_tokens(self, interaction: discord.Interaction):
        current_tokens = await self.cog.config.guild(self.guild).max_tokens()
        await interaction.response.send_modal(MaxTokensModal(self.cog, self, current_tokens))


class AIChat(commands.Cog):
    """Multi-provider AI assistant with live model discovery, web search, vision, and dropdown controls."""

    def __init__(self, bot: Red):
        self.bot = bot
        self.config = Config.get_conf(self, identifier=8847291044, force_registration=True)
        self.config.register_guild(
            **DEFAULT_SETTINGS,
            api_keys={"gemini": "", "openai": "", "anthropic": "", "openrouter": ""},
            cached_models={"gemini": [], "openai": [], "anthropic": [], "openrouter": []},
        )
        self.session: Optional[aiohttp.ClientSession] = None
        self.histories: Dict[int, List[Dict[str, str]]] = {}

    async def cog_load(self):
        self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90))

    async def cog_unload(self):
        if self.session and not self.session.closed:
            await self.session.close()

    async def get_all_keys(self, guild: discord.Guild) -> Dict[str, str]:
        guild_keys = await self.config.guild(guild).api_keys()
        shared_tokens = await self.bot.get_shared_api_tokens()
        merged: Dict[str, str] = {}
        for p in PROVIDERS:
            merged[p] = guild_keys.get(p) or shared_tokens.get(p, {}).get("api_key", "")
        return merged

    async def get_api_key(self, guild: discord.Guild, provider: str) -> str:
        keys = await self.get_all_keys(guild)
        return keys.get(provider, "")

    async def get_available_models(self, guild: discord.Guild, provider: str) -> List[str]:
        cached = await self.config.guild(guild).cached_models()
        models = cached.get(provider, [])
        if not models:
            models = [PROVIDERS[provider]["default_model"]]
        return models

    async def extract_images(self, ctx: commands.Context) -> List[Dict[str, str]]:
        """Download up to 4 valid images from the command message or replied-to message."""
        attachments: List[discord.Attachment] = list(ctx.message.attachments)
        if not attachments and ctx.message.reference and ctx.message.reference.message_id:
            try:
                ref_msg = ctx.message.reference.resolved or await ctx.channel.fetch_message(
                    ctx.message.reference.message_id
                )
                if isinstance(ref_msg, discord.Message):
                    attachments.extend(ref_msg.attachments)
            except (discord.NotFound, discord.HTTPException):
                pass

        images: List[Dict[str, str]] = []
        for att in attachments[:4]:
            ctype = (att.content_type or "").split(";")[0].strip().lower()
            if ctype not in ALLOWED_IMAGE_TYPES:
                continue
            if att.size > MAX_IMAGE_BYTES:
                continue
            raw_bytes = await att.read()
            b64 = base64.b64encode(raw_bytes).decode("utf-8")
            images.append({"mime_type": ctype, "b64": b64})
        return images

    async def fetch_and_cache_models(
        self, guild: discord.Guild, provider: str
    ) -> Tuple[List[str], Optional[str]]:
        api_key = await self.get_api_key(guild, provider)
        if not api_key:
            return [], f"No API key set for **{PROVIDERS[provider]['name']}**."

        if self.session is None or self.session.closed:
            self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90))

        models: List[str] = []

        try:
            if provider == "gemini":
                url = f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}"
                async with self.session.get(url) as resp:
                    data = await resp.json()
                    if resp.status != 200:
                        return [], data.get("error", {}).get("message", f"HTTP {resp.status}")
                    for item in data.get("models", []):
                        methods = item.get("supportedGenerationMethods", [])
                        if "generateContent" in methods:
                            name = item["name"].replace("models/", "")
                            models.append(name)

            elif provider == "openai":
                url = "https://api.openai.com/v1/models"
                headers = {"Authorization": f"Bearer {api_key}"}
                async with self.session.get(url, headers=headers) as resp:
                    data = await resp.json()
                    if resp.status != 200:
                        return [], data.get("error", {}).get("message", f"HTTP {resp.status}")
                    for item in data.get("data", []):
                        mid = item.get("id", "")
                        if any(k in mid for k in ("gpt", "o1", "o3", "o4")) and not any(
                            skip in mid
                            for skip in (
                                "realtime",
                                "audio",
                                "transcribe",
                                "tts",
                                "image",
                                "embedding",
                            )
                        ):
                            models.append(mid)
                    models.sort(reverse=True)

            elif provider == "anthropic":
                url = "https://api.anthropic.com/v1/models"
                headers = {
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                }
                async with self.session.get(url, headers=headers) as resp:
                    data = await resp.json()
                    if resp.status != 200:
                        return [], data.get("error", {}).get("message", f"HTTP {resp.status}")
                    for item in data.get("data", []):
                        models.append(item["id"])

            elif provider == "openrouter":
                url = "https://openrouter.ai/api/v1/models"
                headers = {"Authorization": f"Bearer {api_key}"}
                async with self.session.get(url, headers=headers) as resp:
                    data = await resp.json()
                    if resp.status != 200:
                        return [], data.get("error", {}).get("message", f"HTTP {resp.status}")
                    for item in data.get("data", []):
                        models.append(item["id"])

        except Exception as exc:
            return [], str(exc)

        if not models:
            return [], "Provider returned an empty model list."

        async with self.config.guild(guild).cached_models() as cached:
            cached[provider] = models

        return models, None

    async def build_status_embed(self, guild: discord.Guild) -> discord.Embed:
        settings = await self.config.guild(guild).all()
        keys = await self.get_all_keys(guild)
        provider = settings["provider"]
        meta = PROVIDERS[provider]
        cached = await self.get_available_models(guild, provider)

        embed = discord.Embed(
            title="🤖 AI Assistant Control Panel",
            description="Use the categorized dropdown menus below to switch providers, pick fetched models, or toggle features.",
            color=discord.Color.blurple(),
        )
        embed.add_field(
            name="Active Provider",
            value=f"{meta['emoji']} **{meta['name']}**",
            inline=True,
        )
        embed.add_field(
            name="Active Model",
            value=f"`{settings['model']}`",
            inline=True,
        )
        embed.add_field(
            name="Available Models",
            value=f"{len(cached)} loaded",
            inline=True,
        )
        embed.add_field(
            name="🌐 Web Search",
            value="Enabled" if settings["web_search"] else "Disabled",
            inline=True,
        )
        embed.add_field(
            name="👁️ Image Vision",
            value="Enabled" if settings.get("vision_enabled", True) else "Disabled",
            inline=True,
        )
        embed.add_field(
            name="💭 Memory",
            value="Enabled" if settings["memory_enabled"] else "Disabled",
            inline=True,
        )
        embed.add_field(
            name="🌡️ Temperature",
            value=f"`{settings['temperature']}`",
            inline=True,
        )
        embed.add_field(
            name="🔢 Max Tokens",
            value=f"`{settings.get('max_tokens', 2048)}`",
            inline=True,
        )

        key_status = " | ".join(
            f"{PROVIDERS[p]['emoji']} {'✅' if keys.get(p) else '❌'}" for p in PROVIDERS
        )
        embed.add_field(name="Configured Keys", value=key_status, inline=True)
        embed.add_field(
            name="📝 System Prompt",
            value=f"```{settings['system_prompt'][:300]}```",
            inline=False,
        )
        return embed

    async def generate_reply(
        self,
        guild: discord.Guild,
        channel_id: int,
        user_prompt: str,
        images: Optional[List[Dict[str, str]]] = None,
    ) -> str:
        settings = await self.config.guild(guild).all()
        provider = settings["provider"]
        model = settings["model"]
        web_search = settings["web_search"]
        temp = settings["temperature"]
        max_tokens = settings.get("max_tokens", 2048)
        sys_prompt = settings["system_prompt"]
        api_key = await self.get_api_key(guild, provider)
        images = images or []
        allow_links = user_requested_sources(user_prompt)

        if not allow_links:
            sys_prompt = (
                f"{sys_prompt}\n"
                "CRITICAL: Do NOT include any URLs, links, domain names (like site.com), or "
                "source citations in your reply, and do NOT run web searches for casual greetings."
            )

        if not api_key:
            return (
                f"⚠️ No API key configured for **{PROVIDERS[provider]['name']}**. "
                f"Run `[p]ai setkey {provider} <key>` first."
            )

        if self.session is None or self.session.closed:
            self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90))

        history = self.histories.get(channel_id, []) if settings["memory_enabled"] else []
        raw_reply = "Unsupported provider selected."

        if provider == "gemini":
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model}:generateContent?key={api_key}"
            )
            contents: List[Dict[str, Any]] = []
            for turn in history[-10:]:
                role = "user" if turn["role"] == "user" else "model"
                contents.append({"role": role, "parts": [{"text": turn["content"]}]})

            user_parts: List[Dict[str, Any]] = [{"text": user_prompt}]
            for img in images:
                user_parts.append(
                    {"inline_data": {"mime_type": img["mime_type"], "data": img["b64"]}}
                )
            contents.append({"role": "user", "parts": user_parts})

            payload: Dict[str, Any] = {
                "contents": contents,
                "systemInstruction": {"parts": [{"text": sys_prompt}]},
                "generationConfig": {"temperature": temp, "maxOutputTokens": max_tokens},
            }
            if web_search:
                payload["tools"] = [{"google_search": {}}]

            async with self.session.post(url, json=payload) as resp:
                data = await resp.json()
                if resp.status != 200:
                    raise RuntimeError(data.get("error", {}).get("message", f"HTTP {resp.status}"))
                candidate = data["candidates"][0]
                parts = candidate.get("content", {}).get("parts", [])
                text = "".join(p.get("text", "") for p in parts)

                if allow_links:
                    grounding = candidate.get("groundingMetadata", {})
                    chunks = grounding.get("groundingChunks", [])
                    links: List[str] = []
                    for ch in chunks:
                        web = ch.get("web", {})
                        if web.get("uri") and web.get("title"):
                            links.append(f"[{web['title']}](<{web['uri']}>)")
                    if links:
                        unique_links = list(dict.fromkeys(links))[:4]
                        text += "\n\n**Sources:** " + " • ".join(unique_links)

                raw_reply = text

        elif provider == "openai":
            if web_search:
                url = "https://api.openai.com/v1/responses"
                input_items: List[Dict[str, Any]] = [{"role": "system", "content": sys_prompt}]
                input_items.extend(history[-10:])
                if images:
                    user_content: List[Dict[str, Any]] = [{"type": "input_text", "text": user_prompt}]
                    for img in images:
                        user_content.append(
                            {
                                "type": "input_image",
                                "image_url": f"data:{img['mime_type']};base64,{img['b64']}",
                            }
                        )
                    input_items.append({"role": "user", "content": user_content})
                else:
                    input_items.append({"role": "user", "content": user_prompt})

                payload = {
                    "model": model,
                    "input": input_items,
                    "tools": [{"type": "web_search"}],
                    "temperature": temp,
                    "max_output_tokens": max_tokens,
                }
                headers = {"Authorization": f"Bearer {api_key}"}
                async with self.session.post(url, headers=headers, json=payload) as resp:
                    data = await resp.json()
                    if resp.status != 200:
                        raise RuntimeError(
                            data.get("error", {}).get("message", f"HTTP {resp.status}")
                        )
                    if data.get("output_text"):
                        raw_reply = data["output_text"]
                    else:
                        chunks = []
                        for item in data.get("output", []):
                            if item.get("type") == "message":
                                for c in item.get("content", []):
                                    if c.get("text"):
                                        chunks.append(c["text"])
                        raw_reply = "\n".join(chunks) or "(No response text returned)"
            else:
                url = "https://api.openai.com/v1/chat/completions"
                messages: List[Dict[str, Any]] = [{"role": "system", "content": sys_prompt}]
                messages.extend(history[-10:])
                if images:
                    user_content = [{"type": "text", "text": user_prompt}]
                    for img in images:
                        user_content.append(
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:{img['mime_type']};base64,{img['b64']}"},
                            }
                        )
                    messages.append({"role": "user", "content": user_content})
                else:
                    messages.append({"role": "user", "content": user_prompt})

                payload = {
                    "model": model,
                    "messages": messages,
                    "temperature": temp,
                    "max_tokens": max_tokens,
                }
                headers = {"Authorization": f"Bearer {api_key}"}
                async with self.session.post(url, headers=headers, json=payload) as resp:
                    data = await resp.json()
                    if resp.status != 200:
                        raise RuntimeError(
                            data.get("error", {}).get("message", f"HTTP {resp.status}")
                        )
                    raw_reply = data["choices"][0]["message"]["content"]

        elif provider == "anthropic":
            url = "https://api.anthropic.com/v1/messages"
            messages = list(history[-10:])
            if images:
                anth_content: List[Dict[str, Any]] = []
                for img in images:
                    anth_content.append(
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": img["mime_type"],
                                "data": img["b64"],
                            },
                        }
                    )
                anth_content.append({"type": "text", "text": user_prompt})
                messages.append({"role": "user", "content": anth_content})
            else:
                messages.append({"role": "user", "content": user_prompt})

            payload = {
                "model": model,
                "max_tokens": max_tokens,
                "system": sys_prompt,
                "messages": messages,
                "temperature": temp,
            }
            if web_search:
                payload["tools"] = [
                    {"type": "web_search_20250305", "name": "web_search", "max_uses": 3}
                ]
            headers = {
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
            }
            async with self.session.post(url, headers=headers, json=payload) as resp:
                data = await resp.json()
                if resp.status != 200:
                    raise RuntimeError(data.get("error", {}).get("message", f"HTTP {resp.status}"))
                texts = [b["text"] for b in data.get("content", []) if b.get("type") == "text"]
                raw_reply = "\n".join(texts) or "(No response text returned)"

        elif provider == "openrouter":
            url = "https://openrouter.ai/api/v1/chat/completions"
            target_model = (
                f"{model}:online" if (web_search and not model.endswith(":online")) else model
            )
            messages = [{"role": "system", "content": sys_prompt}]
            messages.extend(history[-10:])
            if images:
                or_content: List[Dict[str, Any]] = [{"type": "text", "text": user_prompt}]
                for img in images:
                    or_content.append(
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{img['mime_type']};base64,{img['b64']}"},
                        }
                    )
                messages.append({"role": "user", "content": or_content})
            else:
                messages.append({"role": "user", "content": user_prompt})

            payload = {
                "model": target_model,
                "messages": messages,
                "temperature": temp,
                "max_tokens": max_tokens,
            }
            headers = {"Authorization": f"Bearer {api_key}"}
            async with self.session.post(url, headers=headers, json=payload) as resp:
                data = await resp.json()
                if resp.status != 200:
                    raise RuntimeError(data.get("error", {}).get("message", f"HTTP {resp.status}"))
                raw_reply = data["choices"][0]["message"]["content"]

        if not allow_links:
            return strip_unrequested_links(raw_reply)
        return raw_reply

    @commands.group(name="ai", invoke_without_command=True)
    @commands.guild_only()
    async def ai_group(self, ctx: commands.Context, *, prompt: Optional[str] = None):
        """Ask the AI a question (supports image attachments & replies), or run `[p]ai panel`."""
        vision_on = await self.config.guild(ctx.guild).vision_enabled()
        images = await self.extract_images(ctx) if vision_on else []

        if not prompt and not images:
            await ctx.send_help(ctx.command)
            return

        effective_prompt = prompt or "Describe and analyze the attached image(s)."

        async with ctx.typing():
            try:
                reply = await self.generate_reply(
                    ctx.guild, ctx.channel.id, effective_prompt, images=images
                )
            except Exception as exc:
                await ctx.send(f"❌ **AI Request Failed:** `{exc}`")
                return

        if await self.config.guild(ctx.guild).memory_enabled():
            hist = self.histories.setdefault(ctx.channel.id, [])
            note = f" [Attached {len(images)} image(s)]" if images else ""
            hist.append({"role": "user", "content": effective_prompt + note})
            hist.append({"role": "assistant", "content": reply})
            if len(hist) > 20:
                self.histories[ctx.channel.id] = hist[-20:]

        for i in range(0, len(reply), 1990):
            await ctx.reply(reply[i : i + 1990], mention_author=False)

    @ai_group.command(name="panel", aliases=["settings", "config", "ui"])
    @commands.guild_only()
    @checks.admin_or_permissions(manage_guild=True)
    async def ai_panel(self, ctx: commands.Context):
        """Open the interactive dropdown control panel for Providers, Models, and Settings."""
        view = AIConfigView(self, ctx.author.id, ctx.guild)
        await view.refresh_components()
        embed = await self.build_status_embed(ctx.guild)
        await ctx.send(embed=embed, view=view)

    @ai_group.command(name="setkey")
    @commands.guild_only()
    @checks.admin_or_permissions(manage_guild=True)
    async def ai_setkey(self, ctx: commands.Context, provider: str, api_key: str):
        """Set an API key for `gemini`, `openai`, `anthropic`, or `openrouter` and auto-fetch models."""
        provider = provider.lower().strip()
        if provider not in PROVIDERS:
            valid = ", ".join(f"`{p}`" for p in PROVIDERS)
            await ctx.send(f"❌ Unknown provider. Choose one of: {valid}")
            return

        try:
            await ctx.message.delete()
        except discord.HTTPException:
            pass

        async with self.config.guild(ctx.guild).api_keys() as keys:
            keys[provider] = api_key.strip()

        await self.config.guild(ctx.guild).provider.set(provider)
        models, err = await self.fetch_and_cache_models(ctx.guild, provider)

        if err:
            await ctx.send(
                f"✅ Saved API key for **{PROVIDERS[provider]['name']}**, but model auto-fetch returned: `{err}`"
            )
            return

        await self.config.guild(ctx.guild).model.set(models[0])
        await ctx.send(
            f"✅ Saved API key for **{PROVIDERS[provider]['name']}** and loaded **{len(models)}** available models! "
            f"Run `{ctx.clean_prefix}ai panel` to pick your model and settings."
        )