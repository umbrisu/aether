import asyncio
import discord
from typing import Dict, List
from redbot.core import commands, Config
from redbot.core.bot import Red

STAT_DEFINITIONS = {
    "total": {"label": "Total Members", "default_template": "👥 Total Members: {count}", "emoji": "👥"},
    "humans": {"label": "Humans (Non-Bots)", "default_template": "👤 Humans: {count}", "emoji": "👤"},
    "bots": {"label": "Bots", "default_template": "🤖 Bots: {count}", "emoji": "🤖"},
    "online": {"label": "Online / Idle / DND", "default_template": "🟢 Online: {count}", "emoji": "🟢"},
    "offline": {"label": "Offline", "default_template": "⚫ Offline: {count}", "emoji": "⚫"},
}


class EditTemplateModal(discord.ui.Modal):
    """Pop-up modal allowing an admin to customize a single stat's channel name format."""

    def __init__(self, cog: "MemberCounter", guild: discord.Guild, stat_key: str, current_template: str):
        stat_label = STAT_DEFINITIONS[stat_key]["label"]
        super().__init__(title=f"Edit {stat_label} Format"[:45])
        self.cog = cog
        self.guild = guild
        self.stat_key = stat_key

        self.template_input = discord.ui.TextInput(
            label="Channel Name Format (include {count})",
            placeholder="e.g., 🫂 Friends: {count}",
            default=current_template,
            min_length=1,
            max_length=90,
            required=True,
        )
        self.add_item(self.template_input)

    async def on_submit(self, interaction: discord.Interaction):
        new_template = self.template_input.value.strip()

        # Automatically append {count} if the admin forgot to include it
        if "{count}" not in new_template:
            new_template = f"{new_template}: {{count}}"

        async with self.cog.config.guild(self.guild).templates() as templates:
            templates[self.stat_key] = new_template

        await interaction.response.defer(ephemeral=True)

        # Immediately apply the new name if this counter is currently enabled
        enabled_stats = await self.cog.config.guild(self.guild).enabled_stats()
        if self.stat_key in enabled_stats:
            await self.cog._update_existing_counts(self.guild)
            status_note = "Your active voice channel has been updated."
        else:
            status_note = "Saved! Enable this stat in the top dropdown to create the channel."

        await interaction.followup.send(
            f"✅ Updated **{STAT_DEFINITIONS[self.stat_key]['label']}** format to:\n`{new_template}`\n{status_note}",
            ephemeral=True,
        )


class StatToggleSelect(discord.ui.Select):
    """Multi-select dropdown to turn counters on or off."""

    def __init__(self, cog: "MemberCounter", guild: discord.Guild, current_enabled: List[str], templates: Dict[str, str]):
        self.cog = cog
        self.guild = guild

        options = [
            discord.SelectOption(
                label=data["label"],
                value=key,
                emoji=data["emoji"],
                description=f"Format: {templates[key].format(count=123)}"[:100],
                default=(key in current_enabled),
            )
            for key, data in STAT_DEFINITIONS.items()
        ]

        super().__init__(
            placeholder="1. Toggle which stats are displayed...",
            min_values=0,
            max_values=len(options),
            options=options,
            row=0,
        )

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        selected_keys = self.values

        await self.cog.sync_guild_channels(self.guild, selected_keys)

        if selected_keys:
            chosen_labels = ", ".join(STAT_DEFINITIONS[k]["label"] for k in selected_keys)
            msg = (
                f"✅ Updated! Active counters: **{chosen_labels}**.\n"
                "*(Note: Discord limits channel renames to 2 per 10 minutes per channel.)*"
            )
        else:
            msg = "🗑️ All counter channels and the stats category have been removed."

        await interaction.followup.send(msg, ephemeral=True)


class StatCustomizeSelect(discord.ui.Select):
    """Single-select dropdown to open the rename modal for a specific stat."""

    def __init__(self, cog: "MemberCounter", guild: discord.Guild, templates: Dict[str, str]):
        self.cog = cog
        self.guild = guild

        options = [
            discord.SelectOption(
                label=f"Customize: {data['label']}",
                value=key,
                emoji="✏️",
                description=f"Current: {templates[key]}"[:100],
            )
            for key, data in STAT_DEFINITIONS.items()
        ]

        super().__init__(
            placeholder="2. Rename / customize a counter's text...",
            min_values=1,
            max_values=1,
            options=options,
            row=1,
        )

    async def callback(self, interaction: discord.Interaction):
        chosen_key = self.values[0]
        templates = await self.cog.get_guild_templates(self.guild)
        modal = EditTemplateModal(self.cog, self.guild, chosen_key, templates[chosen_key])
        await interaction.response.send_modal(modal)


class StatConfigView(discord.ui.View):
    def __init__(
        self,
        cog: "MemberCounter",
        author_id: int,
        guild: discord.Guild,
        current_enabled: List[str],
        templates: Dict[str, str],
    ):
        super().__init__(timeout=180)
        self.author_id = author_id
        self.add_item(StatToggleSelect(cog, guild, current_enabled, templates))
        self.add_item(StatCustomizeSelect(cog, guild, templates))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message(
                "Only the admin who ran the command can use this menu.", ephemeral=True
            )
            return False
        return True


class MemberCounter(commands.Cog):
    """ServerStats-style member counter channels with customizable text and dropdown setup."""

    def __init__(self, bot: Red):
        self.bot = bot
        self.config = Config.get_conf(self, identifier=9847261503, force_registration=True)

        default_guild = {
            "category_id": None,
            "enabled_stats": [],
            "channels": {},   # e.g., {"total": 123456789}
            "templates": {},  # e.g., {"total": "🫂 Friends: {count}"}
        }
        self.config.register_guild(**default_guild)
        self._pending_updates: Dict[int, asyncio.Task] = {}

    def cog_unload(self):
        for task in self._pending_updates.values():
            task.cancel()

    async def get_guild_templates(self, guild: discord.Guild) -> Dict[str, str]:
        """Returns custom templates merged with defaults."""
        saved = await self.config.guild(guild).templates()
        return {
            key: saved.get(key, data["default_template"])
            for key, data in STAT_DEFINITIONS.items()
        }

    def _calculate_stats(self, guild: discord.Guild) -> Dict[str, int]:
        members = guild.members
        total = guild.member_count or len(members)
        bots = sum(1 for m in members if m.bot)
        humans = total - bots
        online = sum(1 for m in members if m.status != discord.Status.offline)
        offline = sum(1 for m in members if m.status == discord.Status.offline)

        return {
            "total": total,
            "humans": humans,
            "bots": bots,
            "online": online,
            "offline": offline,
        }

    async def sync_guild_channels(self, guild: discord.Guild, selected_keys: List[str]):
        """Creates/deletes channels to match admin selection and updates counts."""
        data = await self.config.guild(guild).all()
        category_id = data["category_id"]
        channels_map: Dict[str, int] = data["channels"]
        templates = await self.get_guild_templates(guild)

        # Remove unselected channels
        for key in list(channels_map.keys()):
            if key not in selected_keys:
                ch = guild.get_channel(channels_map[key])
                if ch:
                    try:
                        await ch.delete(reason="MemberCounter: Stat disabled by admin")
                    except discord.Forbidden:
                        pass
                del channels_map[key]

        # If nothing is selected, clean up the category too
        if not selected_keys:
            if category_id:
                cat = guild.get_channel(category_id)
                if cat and isinstance(cat, discord.CategoryChannel) and len(cat.channels) == 0:
                    try:
                        await cat.delete(reason="MemberCounter: All stats disabled")
                    except discord.Forbidden:
                        pass
            await self.config.guild(guild).category_id.set(None)
            await self.config.guild(guild).enabled_stats.set([])
            await self.config.guild(guild).channels.set({})
            return

        # Ensure Category exists
        category = guild.get_channel(category_id) if category_id else None
        if not isinstance(category, discord.CategoryChannel):
            overwrites = {
                guild.default_role: discord.PermissionOverwrite(connect=False, view_channel=True),
                guild.me: discord.PermissionOverwrite(connect=True, manage_channels=True, view_channel=True),
            }
            category = await guild.create_category(
                name="📊 Server Stats", overwrites=overwrites, position=0, reason="MemberCounter setup"
            )
            await self.config.guild(guild).category_id.set(category.id)

        stats = self._calculate_stats(guild)

        # Create or update selected channels
        for key in selected_keys:
            formatted_name = templates[key].format(count=stats[key])[:100]
            ch_id = channels_map.get(key)
            channel = guild.get_channel(ch_id) if ch_id else None

            if channel is None:
                overwrites = {
                    guild.default_role: discord.PermissionOverwrite(connect=False, view_channel=True),
                    guild.me: discord.PermissionOverwrite(connect=True, manage_channels=True, view_channel=True),
                }
                new_ch = await guild.create_voice_channel(
                    name=formatted_name,
                    category=category,
                    overwrites=overwrites,
                    reason="MemberCounter: Stat enabled",
                )
                channels_map[key] = new_ch.id
            else:
                if channel.name != formatted_name:
                    try:
                        await channel.edit(name=formatted_name, reason="MemberCounter: Count update")
                    except discord.HTTPException:
                        pass

        await self.config.guild(guild).enabled_stats.set(selected_keys)
        await self.config.guild(guild).channels.set(channels_map)

    async def _update_existing_counts(self, guild: discord.Guild):
        """Updates channel names when members join, leave, or change status."""
        data = await self.config.guild(guild).all()
        enabled_stats = data["enabled_stats"]
        channels_map = data["channels"]

        if not enabled_stats or not channels_map:
            return

        templates = await self.get_guild_templates(guild)
        stats = self._calculate_stats(guild)

        for key in enabled_stats:
            ch_id = channels_map.get(key)
            if not ch_id:
                continue
            channel = guild.get_channel(ch_id)
            if not channel:
                continue

            desired_name = templates[key].format(count=stats[key])[:100]
            if channel.name != desired_name:
                try:
                    await channel.edit(name=desired_name, reason="MemberCounter auto-update")
                except discord.HTTPException:
                    pass

    def _schedule_update(self, guild: discord.Guild):
        """Debounces rapid join/leave bursts by 3 seconds so Discord doesn't rate-limit edits."""
        if guild.id in self._pending_updates and not self._pending_updates[guild.id].done():
            return

        async def _delayed_run():
            try:
                await asyncio.sleep(3)
                await self._update_existing_counts(guild)
            except asyncio.CancelledError:
                pass

        self._pending_updates[guild.id] = asyncio.create_task(_delayed_run())

    # --- Event Listeners ---

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        self._schedule_update(member.guild)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        self._schedule_update(member.guild)

    @commands.Cog.listener()
    async def on_presence_update(self, before: discord.Member, after: discord.Member):
        was_online = before.status != discord.Status.offline
        is_online = after.status != discord.Status.offline
        if was_online != is_online:
            enabled = await self.config.guild(after.guild).enabled_stats()
            if "online" in enabled or "offline" in enabled:
                self._schedule_update(after.guild)

    # --- Admin Commands ---

    @commands.group(name="membercounter", aliases=["mc", "serverstats"], invoke_without_command=True)
    @commands.guild_only()
    @commands.admin_or_permissions(manage_guild=True)
    @commands.bot_has_permissions(manage_channels=True)
    async def membercounter(self, ctx: commands.Context):
        """Configure which member stats are displayed and customize their names."""
        current_enabled = await self.config.guild(ctx.guild).enabled_stats()
        templates = await self.get_guild_templates(ctx.guild)
        view = StatConfigView(self, ctx.author.id, ctx.guild, current_enabled, templates)

        lines = []
        for key, data in STAT_DEFINITIONS.items():
            status = "✅" if key in current_enabled else "❌"
            lines.append(f"{status} **{data['label']}** → `{templates[key]}`")

        embed = discord.Embed(
            title="📊 Member Counter Configuration",
            description=(
                "**Dropdown 1:** Toggle which stats appear as voice channels.\n"
                "**Dropdown 2:** Pick any stat to customize its label (use `{count}` for the number).\n\n"
                + "\n".join(lines)
            ),
            color=await ctx.embed_color(),
        )
        await ctx.send(embed=embed, view=view)

    @membercounter.command(name="resetnames")
    @commands.guild_only()
    @commands.admin_or_permissions(manage_guild=True)
    async def mc_resetnames(self, ctx: commands.Context):
        """Reset all counter channel formats back to their defaults."""
        await self.config.guild(ctx.guild).templates.set({})
        await self._update_existing_counts(ctx.guild)
        await ctx.send("✅ All counter formats have been reset to defaults.")

    @membercounter.command(name="forceupdate")
    @commands.guild_only()
    @commands.admin_or_permissions(manage_guild=True)
    async def mc_forceupdate(self, ctx: commands.Context):
        """Manually force all active counter channels to refresh right now."""
        await self._update_existing_counts(ctx.guild)
        await ctx.tick()