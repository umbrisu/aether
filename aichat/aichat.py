options = [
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