# 📻 Radio247

A persistent **24/7 internet radio** cog for **Red-DiscordBot (v3.5+)** powered by Red's built-in `Audio` / Lavalink engine, featuring a persistent Discord dropdown station selector, automatic stream recovery, and reboot auto-reconnect.

---

## ✨ Features

* **10 Curated 24/7 Stations:**
  * 🎧 **Bassdrive** *(Liquid & Soulful DnB)*
  * 🎧 **Different Drumz** *(UK Soulful & Liquid DnB)*
  * 🎧 **DNBRadio** *(Liquid / Jungle / DnB)*
  * 🎧 **Liquid DnB UK** *(MC-free Liquid DnB mixes)*
  * ☕ **Chillhop / Lofi Beats**
  * 🌿 **SomaFM: Groove Salad** *(Ambient / Downtempo)*
  * 🌌 **SomaFM: Drone Zone** *(Atmospheric Ambient)*
  * 💻 **SomaFM: DEF CON Radio** *(Electronic / Industrial)*
  * 🌆 **Nightride FM** *(Synthwave / Outrun / Cyberpunk)*
  * 💤 **Ambient Sleeping Pill** *(Calm Ambient / Sleep)*
* **Persistent Discord UI (`[p]radio`):** Includes a station dropdown menu and a **Stop 24/7 Radio** button that remain interactive even after bot restarts.
* **True 24/7 Lock & Auto-Recovery:**
  * Stays connected in empty voice channels (self-deafened).
  * Automatically reconnects on bot startup/reboot if 24/7 mode was active.
  * Re-joins within 2 seconds if disconnected or kicked from voice.
  * Built-in **45-second stream watchdog** restarts playback automatically if a stream drops.
* **No Extra Pip Dependencies:** Uses Red's native `Audio` cog (`lavalink`) and `discord.py`.

---

## ⚠️ Prerequisites

* Red's core **`Audio`** cog must be loaded (`[p]load audio`) with a working **Lavalink** node connected.
* Your bot needs **Connect** and **Speak** permissions in the target voice channel.

---

## 📥 Installation

1. **Load `downloader` and add the `aether` repo:**
   ```text
   [p]load downloader
   [p]repo add aether https://github.com/umbrisu/aether
   ```
2. **Install and load `radio247`:**
   ```text
   [p]cog install aether radio247
   [p]load radio247
   ```

---

## 💬 Commands

| Command | Access | Description |
| :--- | :--- | :--- |
| `[p]radio` | Everyone | Opens the interactive 24/7 Radio Player embed with the station dropdown and stop button. |
| `[p]radio setchannel <voice_channel>` | Admin / Manage Server | Locks the 24/7 radio to a specific voice channel and starts playing immediately. |
| `[p]radio stop` | Everyone | Disables 24/7 mode, stops playback, and disconnects from voice. |
| `[p]radio status` | Everyone | Displays whether 24/7 mode is enabled, the active station, and the locked voice channel. |

---

## 🛠️ Built By
* **umbrisu**