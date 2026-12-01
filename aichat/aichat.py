from __future__ import annotations

import base64
from typing import Any, Dict, List, Optional, Tuple

import aiohttp
import discord
from redbot.core import Config, commands
from redbot.core.bot import Red

OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_MODELS_URL = "https://openrouter.ai/api/v1/models"

DEFAULT_SYSTEM_PROMPT = (
    "You are a helpful, clear, and concise assistant inside a Discord server. "
    "Keep explanations crisp and easy to read. Do not include multiple links in "
    "explanatory replies; include at most one link only if explicitly requested."
)

IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp", ".gif")


def _select_options(
    ws_state: str,
    vis_state: str,
    mem_state: str,
    max_tok: int,
    temp: float,
) -> List[discord.SelectOption]:
    return [
        discord.SelectOption(
            label=f"Web Search: {ws_state} (Toggle)",
            value="toggle_search",
            emoji="🌐",
            description="Enable live internet grounding/search for answers",
        ),
        discord.SelectOption(
            label=f"Image Vision: {vis_state} (Toggle)",
            value="toggle_vision",
            emoji="👁️",
            description="Allow AI to read attached or replied-to images",
        ),
        discord.SelectOption(
            label=f"Channel Memory: {mem_state} (Toggle)",
            value="toggle_memory",
            emoji="💭",
            description="Remember recent conversation turns in each channel",
        ),
        discord.SelectOption(
            label=f"Max Tokens: 1024 {'(Active)' if max_tok == 1024 else ''}".strip(),
            value="tok_1024",
            emoji="⚡",
            description="Snappier replies & safe credit reservation on OpenRouter",
        ),
        discord.SelectOption(
            label=f"Max Tokens: 2048 {'(Active)' if max_tok == 2048 else ''}".strip(),
            value="tok_2048",
            emoji="📦",
            description="Balanced reply length & credit usage",
        ),
        discord.SelectOption(
            label=f"Max Tokens: 4096 {'(Active)' if max_tok == 4096 else ''}".strip(),
            value="tok_4096",
            emoji="📚",
            description="Longer answers (requires enough credits on OpenRouter)",
        ),
        discord.SelectOption(
            label=f"Temperature: 0.2 (Focused) {'(Active)' if abs(temp - 0.2) < 0.05 else ''}".strip(),
            value="temp_0.2",
            emoji="🎯",
            description="Best for coding, facts, and deterministic answers",
        ),
        discord.SelectOption(
            label=f"Temperature: 0.7 (Balanced) {'(Active)' if abs(temp - 0.7) < 0.05 else ''}".strip(),
            value="temp_0.7",
            emoji="⚖️",
            description="General purpose conversation and assistance",
        ),
        discord.SelectOption(
            label=f"Temperature: 1.1 (Creative) {'(Active)' if abs(temp - 1.1) < 0.05 else ''}".strip(),
            value="temp_1.1",
            emoji="🎨",
            description="More varied, expressive, and imaginative responses",
        ),
        discord.SelectOption(
            label="Clear Channel Chat History",
            value="clear_history",
            emoji="🧹",
            description="Wipe saved conversation context for this channel",
        ),
    ]


class AIChatSettingsSelect(discord.ui.Select):
    def __init__(self, cog: "AIChat", channel_id: int, settings: Dict[str, Any]):
        self.cog = cog
        self.channel_id = channel_id

        ws_state = "ON" if settings["web_search"] else "OFF"
        vis_state = "ON" if settings["vision"] else "OFF"
        mem_state = "ON" if settings["memory"] else "OFF"
        max_tok = int(settings["max_tokens"])
        temp = float(settings["temperature"])

        super().__init__(
            placeholder="Adjust channel AI settings...",
            min_values=1,
            max_values=1,
            options=_select_options(ws_state, vis_state, mem_state, max_tok, temp),
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        choice = self.values[0]
        ch_group = self.cog.config.channel_from_id(self.channel_id)

        if choice == "toggle_search":
            current = await ch_group.web_search()
            await ch_group.web_search.set(not current)
        elif choice == "toggle_vision":
            current = await ch_group.vision()
            await ch_group.vision.set(not current)
        elif choice == "toggle_memory":
            current = await ch_group.memory()
            await ch_group.memory.set(not current)
        elif choice.startswith("tok_"):
            val = int(choice.split("_", 1)[1])
            await ch_group.max_tokens.set(val)
        elif choice.startswith("temp_"):
            val = float(choice.split("_", 1)[1])
            await ch_group.temperature.set(val)
        elif choice == "clear_history":
            await ch_group.history.set([])

        updated = await self.cog.get_channel_settings(self.channel_id)
        new_view = AIChatPanelView(self.cog, self.channel_id, updated, author_id=interaction.user.id)
        embed = self.cog.build_panel_embed(interaction.channel, updated)
        await interaction.response.edit_message(embed=embed, view=new_view)


class AIChatPanelView(discord.ui.View):
    def __init__(
        self,
        cog: "AIChat",
        channel_id: int,
        settings: Dict[str, Any],
        author_id: int,
        timeout: float = 180.0,
    ):
        super().__init__(timeout=timeout)
        self.cog = cog
        self.channel_id = channel_id
        self.author_id = author_id
        self.add_item(AIChatSettingsSelect(cog, channel_id, settings))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message(
                "Only the user who opened this panel can change its settings.",
                ephemeral=True,
            )
            return False
        return True


class AIChat(commands.Cog):
    """Multi-model OpenRouter AI chat cog with channel settings, vision, and web search."""

    __version__ = "1.0.0"
    __author__ = ["umbrisu"]

    def __init__(self, bot: Red):
        self.bot = bot
        self.config = Config.get_conf(self, identifier=948271605, force_registration=True)

        self.config.register_global(
            api_key="",
            default_model="openai/gpt-4o-mini",
            system_prompt=DEFAULT_SYSTEM_PROMPT,
            max_history_turns=10,
        )
        self.config.register_channel(
            model=None,
            web_search=False,
            vision=True,
            memory=True,
            max_tokens=1024,
            temperature=0.7,
            history=[],
        )

        self._session: Optional[aiohttp.ClientSession] = None

    async def cog_load(self) -> None:
        self._session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=60))

    async def cog_unload(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()

    async def _ensure_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=60))
        return self._session

    async def get_channel_settings(self, channel_id: int) -> Dict[str, Any]:
        default_model = await self.config.default_model()
        ch_data = await self.config.channel_from_id(channel_id).all()
        return {
            "model": ch_data["model"] or default_model,
            "web_search": bool(ch_data["web_search"]),
            "vision": bool(ch_data["vision"]),
            "memory": bool(ch_data["memory"]),
            "max_tokens": int(ch_data["max_tokens"]),
            "temperature": float(ch_data["temperature"]),
            "history_len": len(ch_data["history"]),
        }

    def build_panel_embed(
        self,
        channel: Optional[discord.abc.Messageable],
        settings: Dict[str, Any],
    ) -> discord.Embed:
        ch_name = getattr(channel, "mention", "this channel")
        embed = discord.Embed(
            title="AI Chat Control Panel",
            description=f"Active configuration for {ch_name}",
            color=discord.Color.blurple(),
        )
        embed.add_field(name="Model", value=f"`{settings['model']}`", inline=False)
        embed.add_field(
            name="Web Search",
            value="Enabled (`:online`)" if settings["web_search"] else "Disabled",
            inline=True,
        )
        embed.add_field(
            name="Image Vision",
            value="Enabled" if settings["vision"] else "Disabled",
            inline=True,
        )
        embed.add_field(
            name="Channel Memory",
            value=f"Enabled ({settings['history_len']} msgs)" if settings["memory"] else "Disabled",
            inline=True,
        )
        embed.add_field(name="Max Tokens", value=f"`{settings['max_tokens']}`", inline=True)
        embed.add_field(name="Temperature", value=f"`{settings['temperature']}`", inline=True)
        return embed

    async def _collect_image_data_urls(self, message: discord.Message) -> List[str]:
        data_urls: List[str] = []
        attachments: List[discord.Attachment] = list(message.attachments)

        if message.reference and isinstance(message.reference.resolved, discord.Message):
            attachments.extend(message.reference.resolved.attachments)

        session = await self._ensure_session()
        for att in attachments:
            is_img = (att.content_type and att.content_type.startswith("image/")) or (
                att.filename and att.filename.lower().endswith(IMAGE_EXTENSIONS)
            )
            if not is_img:
                continue
            try:
                async with session.get(att.url) as resp:
                    if resp.status != 200:
                        continue
                    raw = await resp.read()
                    if len(raw) > 6 * 1024 * 1024:
                        continue
                    mime = att.content_type or "image/png"
                    b64 = base64.b64encode(raw).decode("ascii")
                    data_urls.append(f"data:{mime};base64,{b64}")
            except Exception:
                continue
        return data_urls

    async def _call_openrouter(
        self,
        api_key: str,
        model: str,
        messages: List[Dict[str, Any]],
        max_tokens: int,
        temperature: float,
        web_search: bool,
    ) -> Tuple[Optional[str], Optional[str]]:
        effective_model = f"{model}:online" if (web_search and not model.endswith(":online")) else model
        payload: Dict[str, Any] = {
            "model": effective_model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/umbrisu/aether",
            "X-Title": "aether Red-DiscordBot AIChat",
        }

        session = await self._ensure_session()
        try:
            async with session.post(OPENROUTER_CHAT_URL, json=payload, headers=headers) as resp:
                data = await resp.json(content_type=None)
                if resp.status != 200:
                    err_msg = (
                        data.get("error", {}).get("message")
                        if isinstance(data, dict)
                        else str(data)
                    )
                    if resp.status == 402 or "credits" in str(err_msg).lower():
                        return (
                            None,
                            f"OpenRouter credit limit reached for `max_tokens={max_tokens}`. "
                            "Lower `Max Tokens` in `[p]ai panel` or add credits on OpenRouter.",
                        )
                    return None, f"OpenRouter error ({resp.status}): {err_msg}"

                choices = data.get("choices") or []
                if not choices:
                    return None, "OpenRouter returned an empty response."
                content = choices[0].get("message", {}).get("content", "")
                if isinstance(content, list):
                    text_parts = [
                        part.get("text", "")
                        for part in content
                        if isinstance(part, dict) and part.get("type") == "text"
                    ]
                    content = "\n".join(text_parts)
                return (content or "").strip() or "(Empty reply)", None
        except Exception as exc:
            return None, f"Request failed: {exc}"

    @staticmethod
    def _split_discord_chunks(text: str, limit: int = 1950) -> List[str]:
        if len(text) <= limit:
            return [text]
        chunks: List[str] = []
        while text:
            if len(text) <= limit:
                chunks.append(text)
                break
            split_at = text.rfind("\n", 0, limit)
            if split_at == -1:
                split_at = text.rfind(" ", 0, limit)
            if split_at <= 0:
                split_at = limit
            chunks.append(text[:split_at].rstrip())
            text = text[split_at:].lstrip()
        return chunks

    @commands.group(name="ai", invoke_without_command=True)
    async def ai_group(self, ctx: commands.Context, *, prompt: Optional[str] = None) -> None:
        """Chat with AI or manage channel AI settings."""
        if not prompt:
            await ctx.send_help()
            return
        await self._handle_chat(ctx, prompt)

    @ai_group.command(name="ask")
    async def ai_ask(self, ctx: commands.Context, *, prompt: str) -> None:
        """Send a prompt to the AI in this channel."""
        await self._handle_chat(ctx, prompt)

    @ai_group.command(name="panel")
    async def ai_panel(self, ctx: commands.Context) -> None:
        """Open the interactive settings panel for this channel."""
        settings = await self.get_channel_settings(ctx.channel.id)
        embed = self.build_panel_embed(ctx.channel, settings)
        view = AIChatPanelView(self, ctx.channel.id, settings, author_id=ctx.author.id)
        await ctx.send(embed=embed, view=view)

    @ai_group.command(name="model")
    async def ai_model(self, ctx: commands.Context, *, model_id: str) -> None:
        """Set the OpenRouter model for this channel (or 'default' to reset)."""
        cleaned = model_id.strip()
        ch_group = self.config.channel(ctx.channel)
        if cleaned.lower() == "default":
            await ch_group.model.set(None)
            default_model = await self.config.default_model()
            await ctx.send(f"Channel model reset to global default: `{default_model}`.")
            return
        await ch_group.model.set(cleaned)
        await ctx.send(f"Channel model set to `{cleaned}`.")

    @ai_group.command(name="clear")
    async def ai_clear(self, ctx: commands.Context) -> None:
        """Clear saved conversation history for this channel."""
        await self.config.channel(ctx.channel).history.set([])
        await ctx.send("Cleared channel conversation history.")

    @ai_group.command(name="models")
    async def ai_models(self, ctx: commands.Context, *, search: Optional[str] = None) -> None:
        """List available OpenRouter models (optionally filtered by keyword)."""
        api_key = await self.config.api_key()
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        session = await self._ensure_session()
        try:
            async with session.get(OPENROUTER_MODELS_URL, headers=headers) as resp:
                if resp.status != 200:
                    await ctx.send(f"Could not fetch models (HTTP {resp.status}).")
                    return
                data = await resp.json(content_type=None)
        except Exception as exc:
            await ctx.send(f"Failed to fetch models: {exc}")
            return

        models = [m.get("id", "") for m in data.get("data", []) if m.get("id")]
        if search:
            q = search.lower().strip()
            models = [m for m in models if q in m.lower()]

        if not models:
            await ctx.send("No matching models found.")
            return

        shown = models[:25]
        body = "\n".join(f"• `{m}`" for m in shown)
        suffix = f"\n*Showing {len(shown)} of {len(models)} models.*" if len(models) > 25 else ""
        await ctx.send(f"**OpenRouter Models:**\n{body}{suffix}")

    @ai_group.command(name="setkey")
    @commands.is_owner()
    async def ai_setkey(self, ctx: commands.Context, api_key: str) -> None:
        """Set the OpenRouter API key (bot owner only)."""
        try:
            await ctx.message.delete()
        except discord.HTTPException:
            pass
        await self.config.api_key.set(api_key.strip())
        await ctx.send("OpenRouter API key saved.", delete_after=10)

    @ai_group.command(name="setdefaultmodel")
    @commands.is_owner()
    async def ai_setdefaultmodel(self, ctx: commands.Context, *, model_id: str) -> None:
        """Set the global default OpenRouter model (bot owner only)."""
        await self.config.default_model.set(model_id.strip())
        await ctx.send(f"Global default model set to `{model_id.strip()}`.")

    async def _handle_chat(self, ctx: commands.Context, prompt: str) -> None:
        api_key = await self.config.api_key()
        if not api_key:
            await ctx.send("No OpenRouter API key configured. Ask the bot owner to run `[p]ai setkey <key>`.")
            return

        settings = await self.get_channel_settings(ctx.channel.id)
        system_prompt = await self.config.system_prompt()
        max_turns = int(await self.config.max_history_turns())
        ch_group = self.config.channel(ctx.channel)
        history: List[Dict[str, Any]] = await ch_group.history() if settings["memory"] else []

        image_urls: List[str] = []
        if settings["vision"]:
            image_urls = await self._collect_image_data_urls(ctx.message)

        if image_urls:
            user_content: Any = [{"type": "text", "text": prompt}] + [
                {"type": "image_url", "image_url": {"url": url}} for url in image_urls
            ]
        else:
            user_content = prompt

        messages: List[Dict[str, Any]] = [{"role": "system", "content": system_prompt}]
        messages.extend(history[-(max_turns * 2) :])
        messages.append({"role": "user", "content": user_content})

        async with ctx.typing():
            reply, err = await self._call_openrouter(
                api_key=api_key,
                model=settings["model"],
                messages=messages,
                max_tokens=settings["max_tokens"],
                temperature=settings["temperature"],
                web_search=settings["web_search"],
            )

        if err:
            await ctx.send(err)
            return

        if settings["memory"]:
            stored_user_text = f"{prompt} [+{len(image_urls)} image(s)]" if image_urls else prompt
            history.append({"role": "user", "content": stored_user_text})
            history.append({"role": "assistant", "content": reply or ""})
            await ch_group.history.set(history[-(max_turns * 2) :])

        for chunk in self._split_discord_chunks(reply or ""):
            await ctx.send(chunk)