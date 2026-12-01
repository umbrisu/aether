from redbot.core.bot import Red

from .aichat import AIChat


async def setup(bot: Red) -> None:
    await bot.add_cog(AIChat(bot))