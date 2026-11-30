from .radio247 import Radio247


async def setup(bot):
    await bot.add_cog(Radio247(bot))
