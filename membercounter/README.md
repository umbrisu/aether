# 📊 MemberCounter

A **ServerStats-style** member counter cog for **Red-DiscordBot (v3.5+)** that creates and automatically updates locked voice channels displaying live server statistics, complete with an interactive multi-select dropdown setup and custom channel name formatting.

## ✨ Features

* **5 Live Stat Counters:**

  * 👥 **Total Members** (`👥 Total Members: {count}`)

  * 👤 **Humans (Non-Bots)** (`👤 Humans: {count}`)

  * 🤖 **Bots** (`🤖 Bots: {count}`)

  * 🟢 **Online / Idle / DND** (`🟢 Online: {count}`)

  * ⚫ **Offline** (`⚫ Offline: {count}`)

* **Interactive Dual-Dropdown Setup (`[p]membercounter`):**

  * **Dropdown 1 (Toggle Stats):** Multi-select menu to turn any combination of counter channels on or off. Automatically creates a locked `📊 Server Stats` category at the top of your server and cleans it up if all counters are disabled.

  * **Dropdown 2 (Rename / Customize):** Pick any stat to open a pop-up modal and customize its channel label using `{count}` as the placeholder.

* **Smart Rate-Limit Protection:** Debounces rapid join/leave bursts and status changes by 3 seconds to stay friendly with Discord's channel rename rate limits (`2 renames per 10 minutes per channel`).

* **No Extra Pip Dependencies:** Uses `discord.py` and `Red` built-ins only.

## ⚠️ Prerequisites

Before using `MemberCounter`, make sure:

1. Your bot has the **Manage Channels** permission in your server.

2. **Server Members Intent** and **Presence Intent** are enabled in the Discord Developer Portal (required for accurate human/bot and online/offline counts).

## 📥 Installation

1. **Load `downloader` and add the `aether` repo:**

   ```
   [p]load downloader
   [p]repo add aether https://github.com/umbrisu/aether
   
   ```

2. **Install and load `membercounter`:**

   ```
   [p]cog install aether membercounter
   [p]load membercounter
   
   ```

## 💬 Commands

*Aliases for `[p]membercounter`: `[p]mc`, `[p]serverstats`*

| Command | Access | Description | 
| ----- | ----- | ----- | 
| `[p]membercounter` | Admin / Manage Server | Opens the interactive dropdown panel to toggle counter channels and customize their names. | 
| `[p]membercounter resetnames` | Admin / Manage Server | Resets all counter channel formats back to their default templates. | 
| `[p]membercounter forceupdate` | Admin / Manage Server | Manually forces all active counter channels to refresh immediately. | 

---

## 🛠️ Built By
* **umbrisu**