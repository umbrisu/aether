from .vicesyndicate import ViceSyndicate

__red_end_user_data_statement__ = (
    "This cog stores per-server game progress for each player (Discord user ID, in-game cash, "
    "items, levels and settings). Data is only used for the game and is never shared."
)


async def setup(bot):
    await bot.add_cog(ViceSyndicate(bot))
