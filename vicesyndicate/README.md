# 🌴 Vice Syndicate

> **Run the underworld of Los Santos 24/7 — right inside Discord.**  
> A GTA-inspired idle crime empire cog for [Red-DiscordBot](https://github.com/Cog-Creators/Red-DiscordBot) featuring live-rendered HUDs, background & co-op heists, LSPD raids, PvP stickups, street racing, a casino, and a reactive stock exchange.

---

## ✨ What's Inside (Season 1 · v2.0)

* **🏙️ 24/7 Idle Crime Empire (`.vs`)** — Buy and upgrade **16 Criminal Fronts** (up to Lv. 25 with milestone multipliers) that generate Cash, Scrap Parts, and Ammo Crates even while you're offline.
* **🎨 Live-Rendered GTA HUD & Showcases** — Dynamic Pillow-rendered empire dashboard, vehicle & weapon cards with real GTA V sprites, wanted stars, rank progress bar, and smart *Next Goals* tracking.
* **🚗 Garage & 🔫 Armory** — Collect **21 Vehicles** and **17 Weapons**, tune them with Scrap & Mk II Ammo mods (up to `+30`), or liquidate gear for 50% recovery.
* **🎭 Background & Co-op Heists (`.heist`)** — Dispatch your crew on **16 multi-hour heists** with selectable approaches (*Standard*, *Silent & Sneaky*, *Aggressive*, *The Big Con*), mid-heist live decisions, **8 recruitable specialists** (Lester, Pavel, Imani, Franklin, etc.), and **2–4 player Co-op Heist lobbies**.
* **🚨 Wanted Heat & LSPD Raids** — High Wanted Stars boost passive income (`+8%` per star) but attract **LSPD Raids** where you have 5 minutes to pick the right escape route before cops seize your stash.
* **🚛 Server-Wide World Events** — Team up to take down **Merryweather Armored Convoys** (live HP bar, Pistol/Sniper/RPG strikes, escort phases) and race to claim hourly **Contraband Drops** (with a chance for rare **Gold Bars**).
* **🛡️ PvP Stickups, Bounties, Turf & Crews** — Rob rival players (`.rob`) who have 90 seconds to **Defend**, trigger revenge hits, place hit-list bounties (`.bounty`), conquer **8 Turf Districts** (`.turf`), or form 5-player **Crews** (`.crew`).
* **🏁 Street Racing & 🎰 Diamond Casino** — Race NPCs or rivals with timed **NITRO** boosts (`.race`), spin the daily **Lucky Wheel** (`.wheel`), or wager at **Blackjack** (`.bj`), **Roulette** (`.roulette`), and **Coinflip** (`.cf`).
* **📈 Event-Driven BAWSAQ Exchange (`.stocks`)** — Trade 5 tickers with 24h price charts where server events (convoys, bank heists, raids, robberies) dynamically move the market.
* **👑 Kingpin Prestige & Black Market (`.bm`)** — Reset your run for permanent **Prestige Levels** and **Gold Bars** to unlock permanent Black Market perks, daily contracts (`.contracts`), and contraband crafting (`.craft`).

---

## 📦 Installation (Red Downloader)

Run the following commands in your Discord server (replace `.` with your bot's prefix):

```text
.load downloader
.repo add aether https://github.com/umbrisu/aether
.cog install aether vicesyndicate
.load vicesyndicate
```

### 🔄 Updating After a Push

```text
.cog update vicesyndicate
```

---

## 🎮 Quick Command Reference

| Category | Commands |
| :--- | :--- |
| **Dashboard & Info** | `.vs` (`.empire`) · `.vs help` · `.news` · `.vs notify` · `.achievements` · `.vstag <tag>` |
| **Heists & Daily** | `.heist` · `.heist host <id>` · `.heist status` · `.contracts [claim]` · `.run` · `.craft [recipe]` |
| **World & Factions** | `.convoy` · `.attack [pistol\|sniper\|rpg]` · `.claim` · `.turf` · `.takeover <id>` · `.crew` |
| **PvP & Casino** | `.rob @user` · `.bounty [@user amount]` · `.race [@user] [bet]` · `.wheel` · `.bj <bet>` · `.roulette <bet> <pick>` · `.cf @user <bet>` |
| **Economy & Prestige** | `.stocks [TICKER]` · `.buyshares <TICKER> <qty>` · `.sellshares <TICKER> <qty>` · `.bm [perk]` |
| **Server Admin** | `.vs admin` · `.spawndrop` · `.spawnconvoy` |

> 💡 **Tip:** Run `.vs notify` to opt into DM alerts for finished heists, mid-heist decisions, incoming robberies, and LSPD raids!

---

## 🛠️ Built By
* **umbrisu** & **qKuch**