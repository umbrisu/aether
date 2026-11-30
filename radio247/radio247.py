import asyncio
import logging
from typing import Dict, Optional

import discord
import lavalink
from discord.ext import tasks
from redbot.core import Config, checks, commands
from redbot.core.bot import Red

log = logging.getLogger("red.radio247")

RADIO_STATIONS: Dict[str, Dict[str, str]] = {
    "bassdrive": {
        "name": "Bassdrive (Liquid & Soulful DnB)",
        "description": "24/7 worldwide soulful & liquid drum and bass",
        "url": "http://shouthostdirect13.streams.bassdrive.com:8202/;stream.mp3",
    },
    "differentdrumz": {
        "name": "Different Drumz (Liquid DnB)",
        "description": "UK soulful & liquid drum and bass radio",
        "url": "https://differentdrumz.radioca.st/stream",
    },
    "dnbradio": {
        "name": "DNBRadio (Liquid / Jungle / DnB)",
        "description": "24/7 live DJ mixes & liquid drum and bass",
        "url": "http://ildnb1.dnbradio.com:8000/dnbradio_main.mp3",
    },
    "liquiddnb_uk": {
        "name": "Liquid DnB UK",
        "description": "Continuous MC-free liquid drum and bass mixes",
        "url": "https://stream.zeno.fm/0r0xa792kwzuv",
    },
    "chillhop": {
        "name": "Chillhop / Lofi Beats",
        "description": "24/7 lofi hip hop & chill beats",
        "url": "http://stream.zeno.fm/f3wvbbqmdg8uv",
    },
    "groove_salad": {
        "name": "SomaFM: Groove Salad",
        "description": "Ambient / downtempo / chillout beats",
        "url": "https://ice1.somafm.com/groovesalad-128-mp3",
    },
    "drone_zone": {
        "name": "SomaFM: Drone Zone",
        "description": "Atmospheric ambient textures",
        "url": "https://ice1.somafm.com/dronezone-128-mp3",
    },
    "defcon": {
        "name": "SomaFM: DEF CON Radio",
        "description": "Electronic, hacker & industrial beats",
        "url": "https://ice1.somafm.com/defcon-128-mp3",
    },
    "synthwave": {
        "name": "Nightride FM (Synthwave)",
        "description": "24/7 synthwave, outrun & cyberpunk",
        "url": "https://stream.nightride.fm/nightride.m4a",
    },
    "ambient_sleeping": {
        "name": "Ambient Sleeping Pill",
        "description": "24/7 calm ambient & sleep music",
        "url": "http://radio.stereoscenic.com/asp-h",
    },
}


class RadioSelect(discord.ui.Select):
    def __init__(self, cog: "Radio247", current_key: Optional[str] = None):
        options = [
            discord.SelectOption(
                label=data["name"][:100],
                value=key,
                description=data["description"][:100],
                default=(key == current_key),
            )
            for key, data in list(RADIO_STATIONS.items())[:25]
        ]
        super().__init__(
            placeholder="Select a 24/7 radio station...",
            min_values=1,
            max_values=1,
            options=options,
            custom_id="radio247:station_select",
        )
        self.cog = cog

    async def callback(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message(
                "This menu can only be used inside a server.", ephemeral=True
            )
            return

        station_key = self.values[0]
        station = RADIO_STATIONS[station_key]

        target_channel = None
        if isinstance(interaction.user, discord.Member) and interaction.user.voice:
            target_channel = interaction.user.voice.channel
        elif interaction.guild.me and interaction.guild.me.voice:
            target_channel = interaction.guild.me.voice.channel
        else:
            saved_vc_id = await self.cog.config.guild(interaction.guild).channel_id()
            if saved_vc_id:
                target_channel = interaction.guild.get_channel(saved_vc_id)

        if not isinstance(target_channel, discord.VoiceChannel):
            await interaction.response.send_message(
                "Join a voice channel first (or use `.radio setchannel`) so I know where to connect.",
                ephemeral=True,
            )
            return

        await interaction.response.defer()
        await self.cog.config.guild(interaction.guild).channel_id.set(target_channel.id)
        await self.cog.config.guild(interaction.guild).station_key.set(station_key)
        await self.cog.config.guild(interaction.guild).enabled.set(True)

        success, msg = await self.cog.play_station(interaction.guild, target_channel, station_key)
        view = RadioView(self.cog, current_key=station_key)

        if success:
            desc = (
                f"**Now Playing:** {station['name']}\n"
                f"**Channel:** {target_channel.mention}\n"
                "**24/7 Lock:** Enabled (stays in empty VC & auto-reconnects on reboot)"
            )
            color = discord.Color.green()
        else:
            desc = f"**Error:** {msg}"
            color = discord.Color.red()

        embed = discord.Embed(title="24/7 Radio Player", description=desc, color=color)
        await interaction.edit_original_response(embed=embed, view=view)


class StopRadioButton(discord.ui.Button):
    def __init__(self, cog: "Radio247"):
        super().__init__(
            label="Stop 24/7 Radio",
            style=discord.ButtonStyle.danger,
            custom_id="radio247:stop_button",
        )
        self.cog = cog

    async def callback(self, interaction: discord.Interaction):
        if not interaction.guild:
            return
        await self.cog.config.guild(interaction.guild).enabled.set(False)
        try:
            player = lavalink.get_player(interaction.guild.id)
            player.queue.clear()
            await player.stop()
            await player.disconnect()
        except Exception:
            pass

        embed = discord.Embed(
            title="24/7 Radio Player",
            description="24/7 mode disabled and disconnected. Select a station below to start again.",
            color=discord.Color.orange(),
        )
        await interaction.response.edit_message(
            embed=embed, view=RadioView(self.cog, current_key=None)
        )


class RadioView(discord.ui.View):
    def __init__(self, cog: "Radio247", current_key: Optional[str] = None):
        super().__init__(timeout=None)
        self.add_item(RadioSelect(cog, current_key=current_key))
        self.add_item(StopRadioButton(cog))


class Radio247(commands.Cog):
    """Persistent 24/7 Radio with Dropdown Menu using Red's Audio/Lavalink engine."""

    def __init__(self, bot: Red):
        self.bot = bot
        self.config = Config.get_conf(self, identifier=9482716350, force_registration=True)
        self.config.register_guild(
            channel_id=None,
            station_key="bassdrive",
            enabled=False,
        )
        self.persistent_view_added = False
        self._startup_task: Optional[asyncio.Task] = None
        self._guild_locks: Dict[int, asyncio.Lock] = {}

    async def cog_load(self) -> None:
        if not self.persistent_view_added:
            self.bot.add_view(RadioView(self))
            self.persistent_view_added = True
        self._startup_task = asyncio.create_task(self._reconnect_all_on_startup())
        self.stream_watchdog.start()

    async def cog_unload(self) -> None:
        self.stream_watchdog.cancel()
        if self._startup_task:
            self._startup_task.cancel()

    def _has_ready_lavalink_node(self) -> bool:
        audio_cog = self.bot.get_cog("Audio")
        if audio_cog is None:
            return False
        if hasattr(lavalink, "get_all_nodes"):
            nodes = lavalink.get_all_nodes()
            return any(getattr(n, "ready", True) for n in nodes)
        nodes_dict = getattr(getattr(lavalink, "node", None), "_nodes", {})
        return any(getattr(n, "ready", True) for n in nodes_dict.values())

    async def _wait_for_lavalink(self, timeout: int = 90) -> bool:
        await self.bot.wait_until_red_ready()
        for _ in range(timeout):
            if self._has_ready_lavalink_node():
                return True
            await asyncio.sleep(1)
        return False

    async def _reconnect_all_on_startup(self) -> None:
        if not await self._wait_for_lavalink():
            log.warning("Lavalink did not become ready in time; skipping startup radio reconnect.")
            return

        await asyncio.sleep(3)

        all_guilds = await self.config.all_guilds()
        for guild_id, settings in all_guilds.items():
            if not settings.get("enabled"):
                continue
            guild = self.bot.get_guild(guild_id)
            channel_id = settings.get("channel_id")
            station_key = settings.get("station_key") or "bassdrive"

            if not guild or not channel_id or station_key not in RADIO_STATIONS:
                continue

            channel = guild.get_channel(channel_id)
            if isinstance(channel, discord.VoiceChannel):
                log.info(f"Reconnecting 24/7 radio in {guild.name} -> #{channel.name}")
                await self.play_station(guild, channel, station_key)

    def _get_guild_lock(self, guild_id: int) -> asyncio.Lock:
        lock = self._guild_locks.get(guild_id)
        if lock is None:
            lock = asyncio.Lock()
            self._guild_locks[guild_id] = lock
        return lock

    async def play_station(
        self, guild: discord.Guild, channel: discord.VoiceChannel, station_key: str
    ) -> tuple[bool, str]:
        async with self._get_guild_lock(guild.id):
            return await self._play_station_locked(guild, channel, station_key)

    async def _play_station_locked(
        self, guild: discord.Guild, channel: discord.VoiceChannel, station_key: str
    ) -> tuple[bool, str]:
        audio_cog = self.bot.get_cog("Audio")
        if audio_cog is None:
            return False, "Red's `Audio` cog is not loaded. Run `.load audio` first."

        station = RADIO_STATIONS[station_key]
        try:
            try:
                player = lavalink.get_player(guild.id)
                if not player.channel or player.channel.id != channel.id:
                    player = await lavalink.connect(channel)
            except Exception:
                player = await lavalink.connect(channel)
            try:
                await guild.change_voice_state(channel=channel, self_deaf=True)
            except Exception:
                pass
        except Exception as exc:
            log.exception("Failed connecting to voice channel %s", channel.id)
            return False, f"Voice connect error: {exc}"

        try:
            result = await player.load_tracks(station["url"])
        except Exception as exc:
            log.exception("Failed loading radio stream %s", station["url"])
            return False, f"Lavalink stream load error for **{station['name']}**: {exc}"

        tracks = getattr(result, "tracks", None) or []
        if not tracks:
            load_type = getattr(result, "load_type", "unknown")
            return False, (
                f"No tracks returned for **{station['name']}** "
                f"(load_type: `{load_type}`, url: `{station['url']}`)."
            )

        try:
            await player.stop()
            player.queue.clear()
            player.add(guild.me, tracks[0])
            await player.play()
        except Exception as exc:
            log.exception("Failed starting playback for %s", station["name"])
            return False, f"Playback start error: {exc}"

        return True, "OK"

    @tasks.loop(seconds=45)
    async def stream_watchdog(self):
        if not self.bot.is_ready() or not self._has_ready_lavalink_node():
            return

        all_guilds = await self.config.all_guilds()
        for guild_id, settings in all_guilds.items():
            if not settings.get("enabled"):
                continue

            guild = self.bot.get_guild(guild_id)
            channel_id = settings.get("channel_id")
            station_key = settings.get("station_key") or "bassdrive"
            if not guild or not channel_id or station_key not in RADIO_STATIONS:
                continue

            channel = guild.get_channel(channel_id)
            if not isinstance(channel, discord.VoiceChannel):
                continue

            try:
                player = lavalink.get_player(guild.id)
                needs_reconnect = (
                    not player.channel
                    or player.channel.id != channel.id
                    or not player.current
                )
            except KeyError:
                needs_reconnect = True

            if needs_reconnect:
                await self.play_station(guild, channel, station_key)

    @commands.Cog.listener()
    async def on_voice_state_update(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ):
        if not self.bot.user or member.id != self.bot.user.id:
            return
        if before.channel is not None and after.channel is None:
            enabled = await self.config.guild(member.guild).enabled()
            if not enabled:
                return
            channel_id = await self.config.guild(member.guild).channel_id()
            station_key = await self.config.guild(member.guild).station_key()
            channel = member.guild.get_channel(channel_id) if channel_id else None
            if isinstance(channel, discord.VoiceChannel) and station_key in RADIO_STATIONS:
                await asyncio.sleep(2)
                await self.play_station(member.guild, channel, station_key)

    @commands.group(name="radio", invoke_without_command=True)
    @commands.guild_only()
    async def radio(self, ctx: commands.Context):
        """Open the 24/7 Radio station selector dropdown."""
        enabled = await self.config.guild(ctx.guild).enabled()
        station_key = await self.config.guild(ctx.guild).station_key()
        channel_id = await self.config.guild(ctx.guild).channel_id()

        current_station = RADIO_STATIONS.get(station_key, {}).get("name", "None")
        channel_mention = f"<#{channel_id}>" if channel_id else "Not set (join a VC and pick a station)"

        desc = (
            f"**Status:** {'Active (24/7)' if enabled else 'Inactive'}\n"
            f"**Station:** {current_station}\n"
            f"**Target Channel:** {channel_mention}\n\n"
            "Choose a radio station from the dropdown below:"
        )
        embed = discord.Embed(title="24/7 Radio Player", description=desc, color=discord.Color.blurple())
        await ctx.send(embed=embed, view=RadioView(self, current_key=station_key if enabled else None))

    @radio.command(name="setchannel")
    @commands.guild_only()
    @checks.admin_or_permissions(manage_guild=True)
    async def radio_setchannel(self, ctx: commands.Context, channel: discord.VoiceChannel):
        """Set the permanent voice channel for the 24/7 radio."""
        await self.config.guild(ctx.guild).channel_id.set(channel.id)
        await self.config.guild(ctx.guild).enabled.set(True)
        station_key = await self.config.guild(ctx.guild).station_key()
        await self.play_station(ctx.guild, channel, station_key)
        await ctx.send(f"Locked 24/7 radio to {channel.mention}.")

    @radio.command(name="stop")
    @commands.guild_only()
    async def radio_stop(self, ctx: commands.Context):
        """Disable 24/7 mode, stop playback, and disconnect from voice."""
        await self.config.guild(ctx.guild).enabled.set(False)
        try:
            player = lavalink.get_player(ctx.guild.id)
            player.queue.clear()
            await player.stop()
            await player.disconnect()
        except Exception:
            pass
        await ctx.send("Stopped 24/7 radio and disabled auto-reconnect for this server.")

    @radio.command(name="status")
    @commands.guild_only()
    async def radio_status(self, ctx: commands.Context):
        """Show current 24/7 radio status, station, and voice channel."""
        enabled = await self.config.guild(ctx.guild).enabled()
        station_key = await self.config.guild(ctx.guild).station_key()
        channel_id = await self.config.guild(ctx.guild).channel_id()

        station_name = RADIO_STATIONS.get(station_key, {}).get("name", "None")
        channel_mention = f"<#{channel_id}>" if channel_id else "None"
        await ctx.send(
            f"**24/7 Enabled:** {enabled}\n"
            f"**Station:** {station_name}\n"
            f"**Channel:** {channel_mention}"
        )
