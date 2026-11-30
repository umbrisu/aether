import asyncio
import contextlib
import copy
import io
import json
import logging
import math
import os
import random
import statistics
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import aiohttp
import discord
from PIL import Image, ImageDraw, ImageFont
from redbot.core import Config, commands
from redbot.core.data_manager import cog_data_path

log = logging.getLogger("red.vicesyndicate")

# =====================================================================
# GAME DATA DEFINITIONS (8 Fronts, 14 Vehicles, 12 Weapons, 8 Heists)
# =====================================================================

RANKS = [
    (0, "Street Hustler"),
    (10_000, "Corner Boss"),
    (100_000, "Enforcer"),
    (1_000_000, "Capo"),
    (5_000_000, "Underboss"),
    (25_000_000, "Syndicate Kingpin"),
    (100_000_000, "Los Santos Legend"),
    (500_000_000, "Cartel Overlord"),
    (2_000_000_000, "Shadow Architect"),
    (10_000_000_000, "Vice Immortal"),
    (25_000_000_000, "Untouchable God"),
    (50_000_000_000, "Apex Syndicate Sovereign"),
    (100_000_000_000, "Vice Architect"),
]

FRONTS = [
    {
        "id": "corner_store",
        "name": "24/7 Corner Store",
        "desc": "Fronts petty cash & untraceable bills.",
        "base_cost": 250,
        "cost_mult": 1.20,
        "base_cash_hr": 120,
        "scrap_hr": 0,
        "ammo_hr": 0,
        "global_mult_per_lv": 0.0,
        "heat_hr": 0.04,
    },
    {
        "id": "chop_shop",
        "name": "LS Chop Shop",
        "desc": "Strips boosted rides for cash & Scrap Parts.",
        "base_cost": 620,
        "cost_mult": 1.20,
        "base_cash_hr": 210,
        "scrap_hr": 6,
        "ammo_hr": 0,
        "global_mult_per_lv": 0.0,
        "heat_hr": 0.08,
    },
    {
        "id": "cash_press",
        "name": "Counterfeit Cash Press",
        "desc": "High-volume printing press. Generates extra Heat.",
        "base_cost": 1_600,
        "cost_mult": 1.20,
        "base_cash_hr": 380,
        "scrap_hr": 0,
        "ammo_hr": 0,
        "global_mult_per_lv": 0.0,
        "heat_hr": 0.16,
    },
    {
        "id": "fight_club",
        "name": "Underground Fight Club",
        "desc": "High-roller wagers & street notoriety.",
        "base_cost": 3_900,
        "cost_mult": 1.20,
        "base_cash_hr": 640,
        "scrap_hr": 4,
        "ammo_hr": 2,
        "global_mult_per_lv": 0.0,
        "heat_hr": 0.10,
    },
    {
        "id": "nightclub",
        "name": "Eclipse Nightclub",
        "desc": "VIP bottle service that passively cools Wanted Stars.",
        "base_cost": 9_800,
        "cost_mult": 1.20,
        "base_cash_hr": 1_100,
        "scrap_hr": 0,
        "ammo_hr": 0,
        "global_mult_per_lv": 0.0,
        "heat_hr": -0.35,
    },
    {
        "id": "bunker",
        "name": "Paleto Gunrunning Bunker",
        "desc": "Underground arms manufacturing. Produces Ammo Crates.",
        "base_cost": 24_000,
        "cost_mult": 1.20,
        "base_cash_hr": 1_900,
        "scrap_hr": 10,
        "ammo_hr": 12,
        "global_mult_per_lv": 0.0,
        "heat_hr": 0.14,
    },
    {
        "id": "shell_corp",
        "name": "Maze Bank Shell Corp",
        "desc": "Offshore laundering: +3% global cash output per level.",
        "base_cost": 61_000,
        "cost_mult": 1.20,
        "base_cash_hr": 3_300,
        "scrap_hr": 0,
        "ammo_hr": 0,
        "global_mult_per_lv": 0.03,
        "heat_hr": -0.20,
    },
    {
        "id": "casino",
        "name": "Diamond Penthouse & Casino",
        "desc": "Endgame luxury empire with massive hourly returns.",
        "base_cost": 150_000,
        "cost_mult": 1.20,
        "base_cash_hr": 5_600,
        "scrap_hr": 25,
        "ammo_hr": 25,
        "global_mult_per_lv": 0.02,
        "heat_hr": 0.05,
    },
    {
        "id": "perico_strip",
        "name": "Cayo Perico Smuggling Strip",
        "desc": "Private island cartel airstrip moving high-grade contraband.",
        "base_cost": 380_000,
        "cost_mult": 1.20,
        "base_cash_hr": 9_700,
        "scrap_hr": 55,
        "ammo_hr": 0,
        "global_mult_per_lv": 0.0,
        "heat_hr": 0.12,
    },
    {
        "id": "orbital_relay",
        "name": "Orbital Surveillance Relay",
        "desc": "Private spy-satellite network: +3% global empire income per level.",
        "base_cost": 950_000,
        "cost_mult": 1.20,
        "base_cash_hr": 17_000,
        "scrap_hr": 0,
        "ammo_hr": 45,
        "global_mult_per_lv": 0.03,
        "heat_hr": -0.25,
    },
    {
        "id": "iaa_black_budget",
        "name": "IAA Black-Budget Shell",
        "desc": "Untraceable intelligence slush fund & heavy ordnance supply.",
        "base_cost": 2_400_000,
        "cost_mult": 1.20,
        "base_cash_hr": 29_000,
        "scrap_hr": 110,
        "ammo_hr": 110,
        "global_mult_per_lv": 0.0,
        "heat_hr": 0.10,
    },
    {
        "id": "shadow_reserve",
        "name": "Los Santos Shadow Reserve",
        "desc": "Sovereign syndicate vault: +2% global empire income per level.",
        "base_cost": 6_000_000,
        "cost_mult": 1.20,
        "base_cash_hr": 50_000,
        "scrap_hr": 200,
        "ammo_hr": 200,
        "global_mult_per_lv": 0.02,
        "heat_hr": 0.05,
    },
    {
        "id": "pacific_fleet",
        "name": "Pacific Fleet Smuggling Ring",
        "desc": "Trans-oceanic cargo armada moving heavy contraband.",
        "base_cost": 15_000_000,
        "cost_mult": 1.20,
        "base_cash_hr": 87_000,
        "scrap_hr": 450,
        "ammo_hr": 200,
        "global_mult_per_lv": 0.0,
        "heat_hr": 0.14,
    },
    {
        "id": "quantum_exchange",
        "name": "Orbital Quantum Exchange",
        "desc": "High-frequency darknet clearinghouse: +4% global cash per level.",
        "base_cost": 37_000_000,
        "cost_mult": 1.20,
        "base_cash_hr": 150_000,
        "scrap_hr": 0,
        "ammo_hr": 350,
        "global_mult_per_lv": 0.04,
        "heat_hr": -0.30,
    },
    {
        "id": "sovereign_fund",
        "name": "Shadow Syndicate Sovereign Fund",
        "desc": "Offshore shadow banking empire with massive passive yield.",
        "base_cost": 93_000_000,
        "cost_mult": 1.20,
        "base_cash_hr": 260_000,
        "scrap_hr": 900,
        "ammo_hr": 900,
        "global_mult_per_lv": 0.0,
        "heat_hr": 0.08,
    },
    {
        "id": "central_reserve",
        "name": "Los Santos Central Reserve",
        "desc": "Total economic dominion: +3% global cash per level.",
        "base_cost": 230_000_000,
        "cost_mult": 1.20,
        "base_cash_hr": 440_000,
        "scrap_hr": 1800,
        "ammo_hr": 1800,
        "global_mult_per_lv": 0.03,
        "heat_hr": 0.05,
    },
]

VEHICLES = [
    {"id": "blista", "name": "Dinka Blista Compact", "tier": "Street", "cost": 0, "speed": 45, "armor": 25, "income_bonus": 0.00},
    {"id": "sultan", "name": "Karin Sultan RS", "tier": "Street", "cost": 8_000, "speed": 65, "armor": 40, "income_bonus": 0.05},
    {"id": "elegy2", "name": "Annis Elegy RH8", "tier": "Sports", "cost": 15_000, "speed": 78, "armor": 45, "income_bonus": 0.15},
    {"id": "kuruma2", "name": "Karin Kuruma (Armored)", "tier": "Armored", "cost": 29_000, "speed": 74, "armor": 88, "income_bonus": 0.26},
    {"id": "insurgent2", "name": "HVY Insurgent Pick-Up", "tier": "Armored", "cost": 57_000, "speed": 68, "armor": 125, "income_bonus": 0.36},
    {"id": "zentorno", "name": "Pegassi Zentorno", "tier": "Supercar", "cost": 110_000, "speed": 115, "armor": 65, "income_bonus": 0.46},
    {"id": "t20", "name": "Progen T20", "tier": "Supercar", "cost": 210_000, "speed": 128, "armor": 70, "income_bonus": 0.56},
    {"id": "scramjet", "name": "Declasse Scramjet", "tier": "Special", "cost": 400_000, "speed": 145, "armor": 75, "income_bonus": 0.67},
    {"id": "deluxo", "name": "Imponte Deluxo", "tier": "Weaponized", "cost": 770_000, "speed": 135, "armor": 95, "income_bonus": 0.77},
    {"id": "vigilante", "name": "Grotti Vigilante", "tier": "Weaponized", "cost": 1_500_000, "speed": 160, "armor": 110, "income_bonus": 0.87},
    {"id": "apc", "name": "HVY APC", "tier": "Heavy Military", "cost": 2_800_000, "speed": 95, "armor": 195, "income_bonus": 0.97},
    {"id": "khanjali", "name": "TM-02 Khanjali", "tier": "Heavy Military", "cost": 5_400_000, "speed": 90, "armor": 240, "income_bonus": 1.08},
    {"id": "oppressor2", "name": "Pegassi Oppressor Mk II", "tier": "Kingpin", "cost": 10_000_000, "speed": 195, "armor": 140, "income_bonus": 1.18},
    {"id": "luxor2", "name": "Buckingham Luxor Deluxe", "tier": "Kingpin", "cost": 20_000_000, "speed": 220, "armor": 180, "income_bonus": 1.28},
    {"id": "toreador", "name": "Pegassi Toreador", "tier": "Submersible", "cost": 39_000_000, "speed": 235, "armor": 215, "income_bonus": 1.38},
    {"id": "krieger", "name": "Benefactor Krieger", "tier": "Hypercar", "cost": 74_000_000, "speed": 265, "armor": 195, "income_bonus": 1.49},
    {"id": "tezeract", "name": "Pegassi Tezeract", "tier": "Hypercar", "cost": 140_000_000, "speed": 290, "armor": 210, "income_bonus": 1.59},
    {"id": "ruiner2", "name": "Imponte Ruiner 2000", "tier": "Prototype", "cost": 270_000_000, "speed": 280, "armor": 265, "income_bonus": 1.69},
    {"id": "chernobog", "name": "HVY Chernobog", "tier": "Strategic", "cost": 520_000_000, "speed": 175, "armor": 420, "income_bonus": 1.79},
    {"id": "hydra", "name": "Mammoth Hydra VTOL", "tier": "Air Supremacy", "cost": 1_000_000_000, "speed": 360, "armor": 310, "income_bonus": 1.90},
    {"id": "lazer", "name": "JoBuilt P-996 LAZER", "tier": "Apex Jet", "cost": 1_900_000_000, "speed": 430, "armor": 360, "income_bonus": 2.00},
]

WEAPONS = [
    {"id": "weapon_pistol", "name": "9mm Pistol", "tier": "Sidearm", "cost": 0, "firepower": 30, "heist_bonus": 0.00},
    {"id": "weapon_microsmg", "name": "Micro SMG", "tier": "SMG", "cost": 6_500, "firepower": 55, "heist_bonus": 0.06},
    {"id": "weapon_sawnoffshotgun", "name": "Sawed-Off Shotgun", "tier": "Shotgun", "cost": 14_000, "firepower": 82, "heist_bonus": 0.16},
    {"id": "weapon_compactrifle", "name": "Compact Rifle", "tier": "Assault", "cost": 32_000, "firepower": 115, "heist_bonus": 0.25},
    {"id": "weapon_carbinerifle", "name": "Carbine Rifle", "tier": "Assault", "cost": 71_000, "firepower": 155, "heist_bonus": 0.35},
    {"id": "weapon_combatmg", "name": "Combat MG", "tier": "Heavy MG", "cost": 160_000, "firepower": 210, "heist_bonus": 0.44},
    {"id": "weapon_sniperrifle", "name": "Heavy Sniper", "tier": "Precision", "cost": 350_000, "firepower": 270, "heist_bonus": 0.54},
    {"id": "weapon_grenadelauncher", "name": "Grenade Launcher", "tier": "Explosive", "cost": 780_000, "firepower": 340, "heist_bonus": 0.64},
    {"id": "weapon_rpg", "name": "RPG-7", "tier": "Explosive", "cost": 1_700_000, "firepower": 430, "heist_bonus": 0.73},
    {"id": "weapon_minigun", "name": "Vulcan Minigun", "tier": "Ordnance", "cost": 3_800_000, "firepower": 560, "heist_bonus": 0.83},
    {"id": "weapon_railgun", "name": "Coil Railgun", "tier": "Prototype", "cost": 8_500_000, "firepower": 720, "heist_bonus": 0.92},
    {"id": "weapon_raypistol", "name": "Up-n-Atomizer", "tier": "Alien Tech", "cost": 19_000_000, "firepower": 920, "heist_bonus": 1.02},
    {"id": "weapon_revolver_mk2", "name": "Heavy Revolver Mk II", "tier": "Custom", "cost": 42_000_000, "firepower": 1150, "heist_bonus": 1.12},
    {"id": "weapon_emplauncher", "name": "Compact EMP Launcher", "tier": "Tactical", "cost": 93_000_000, "firepower": 1420, "heist_bonus": 1.21},
    {"id": "weapon_precisionrifle", "name": "Precision Rifle", "tier": "Marksman", "cost": 210_000_000, "firepower": 1760, "heist_bonus": 1.31},
    {"id": "weapon_raycarbine", "name": "Unholy Hellbringer", "tier": "Alien Tech", "cost": 460_000_000, "firepower": 2200, "heist_bonus": 1.40},
    {"id": "weapon_rayminigun", "name": "Widowmaker Plasma Cannon", "tier": "Apex Tech", "cost": 1_000_000_000, "firepower": 2850, "heist_bonus": 1.50},
]

SPECIALISTS = [
    {
        "id": "lester",
        "name": "Lester Crest",
        "role": "Master Hacker",
        "desc": "+30% Heist payouts & -20% Heist duration.",
        "cost": 50_000,
    },
    {
        "id": "paige",
        "name": "Paige Harris",
        "role": "Tech & Logistics",
        "desc": "+50% offline Scrap Parts & Ammo Crate production.",
        "cost": 250_000,
    },
    {
        "id": "agent14",
        "name": "Agent 14",
        "role": "Arms Broker",
        "desc": "+25% global passive cash income across all fronts.",
        "cost": 1_000_000,
    },
    {
        "id": "pavel",
        "name": "Pavel",
        "role": "Submarine Captain",
        "desc": "+24h offline vault cap & cuts Heat buildup by 40%.",
        "cost": 5_000_000,
    },
    {
        "id": "franklin",
        "name": "Franklin Clinton",
        "role": "Celebrity Fixer",
        "desc": "+45% global passive cash income & +15% Crew Power.",
        "cost": 25_000_000,
    },
    {
        "id": "imani",
        "name": "Imani",
        "role": "Out-of-Sight Tech",
        "desc": "Cuts Heat buildup by an extra 35% & +10% Heist success odds.",
        "cost": 100_000_000,
    },
    {
        "id": "tony",
        "name": "Tony Prince",
        "role": "Nightlife Mogul",
        "desc": "+65% global passive cash income across all fronts.",
        "cost": 500_000_000,
    },
    {
        "id": "ron",
        "name": "Nervous Ron",
        "role": "Smuggling Coordinator",
        "desc": "+100% offline Scrap & Ammo production + 24h extra vault cap.",
        "cost": 2_000_000_000,
    },
]

HEISTS = [
    {"id": "fleeca", "name": "Fleeca Bank Job", "hours": 1.0, "req_power": 50, "cash": 10_000, "scrap": 8, "ammo": 4, "heat": 0.4},
    {"id": "gruppe", "name": "Gruppe Sechs Armored Van", "hours": 2.0, "req_power": 130, "cash": 22_000, "scrap": 24, "ammo": 10, "heat": 0.6},
    {"id": "vangelico", "name": "Vangelico Jewelry Store", "hours": 3.0, "req_power": 240, "cash": 46_000, "scrap": 40, "ammo": 22, "heat": 0.8},
    {"id": "humane", "name": "Humane Labs Raid", "hours": 4.0, "req_power": 400, "cash": 99_000, "scrap": 75, "ammo": 65, "heat": 1.0},
    {"id": "pacific", "name": "Pacific Standard Vault", "hours": 6.0, "req_power": 620, "cash": 210_000, "scrap": 140, "ammo": 120, "heat": 1.3},
    {"id": "bogdan", "name": "Doomsday: Bogdan Problem", "hours": 8.0, "req_power": 920, "cash": 460_000, "scrap": 260, "ammo": 240, "heat": 1.5},
    {"id": "casino_heist", "name": "Diamond Casino Big Con", "hours": 10.0, "req_power": 1300, "cash": 990_000, "scrap": 480, "ammo": 450, "heat": 1.8},
    {"id": "cayo", "name": "Cayo Perico Island Finale", "hours": 12.0, "req_power": 1800, "cash": 2_100_000, "scrap": 900, "ammo": 850, "heat": 2.0},
    {"id": "union_depository", "name": "Union Depository Gold Vault", "hours": 14.0, "req_power": 2400, "cash": 4_600_000, "scrap": 1800, "ammo": 1700, "heat": 2.2},
    {"id": "doomsday_act3", "name": "Doomsday: Act III Orbital Finale", "hours": 16.0, "req_power": 3200, "cash": 9_800_000, "scrap": 3500, "ammo": 3200, "heat": 2.5},
    {"id": "fib_blackout", "name": "FIB Headquarters Blackout", "hours": 20.0, "req_power": 4100, "cash": 21_000_000, "scrap": 6800, "ammo": 6500, "heat": 2.8},
    {"id": "fed_reserve", "name": "Federal Reserve Hostile Takeover", "hours": 24.0, "req_power": 5200, "cash": 45_000_000, "scrap": 14000, "ammo": 14000, "heat": 3.0},
    {"id": "iaa_vault", "name": "IAA Sub-Level Black Vault", "hours": 28.0, "req_power": 6800, "cash": 98_000_000, "scrap": 28000, "ammo": 28000, "heat": 3.3},
    {"id": "orbital_heist", "name": "Orbital Defense Satellite Hijack", "hours": 32.0, "req_power": 8600, "cash": 210_000_000, "scrap": 55000, "ammo": 55000, "heat": 3.6},
    {"id": "fort_zancudo", "name": "Fort Zancudo Strategic Raid", "hours": 36.0, "req_power": 10800, "cash": 450_000_000, "scrap": 110000, "ammo": 110000, "heat": 4.0},
    {"id": "global_syndicate", "name": "San Andreas Sovereign Takeover", "hours": 48.0, "req_power": 13500, "cash": 970_000_000, "scrap": 250000, "ammo": 250000, "heat": 4.5},
]

TURF_DISTRICTS = [
    {"id": "del_perro", "name": "Del Perro Pier", "base_cost": 5_000_000, "req_power": 900, "bonus": 0.10},
    {"id": "vinewood", "name": "Vinewood Hills", "base_cost": 12_000_000, "req_power": 1500, "bonus": 0.12},
    {"id": "paleto", "name": "Paleto Bay Timberland", "base_cost": 31_000_000, "req_power": 2200, "bonus": 0.14},
    {"id": "lsia", "name": "LSIA Cargo Docks", "base_cost": 77_000_000, "req_power": 3000, "bonus": 0.16},
    {"id": "downtown", "name": "Downtown Maze District", "base_cost": 190_000_000, "req_power": 4000, "bonus": 0.22},
    {"id": "sandy_airfield", "name": "Sandy Shores Airfield", "base_cost": 480_000_000, "req_power": 5400, "bonus": 0.26},
    {"id": "pacific_bluffs", "name": "Pacific Bluffs Estate", "base_cost": 1_200_000_000, "req_power": 7200, "bonus": 0.32},
    {"id": "chiliad_bunker", "name": "Mount Chiliad Command Bunker", "base_cost": 3_000_000_000, "req_power": 9500, "bonus": 0.40},
]
TURF_MAP = {t["id"]: t for t in TURF_DISTRICTS}

BLACK_MARKET_PERKS = [
    {"id": "swiss_launder", "name": "Swiss Laundering Network", "desc": "+10% global passive cash per level.", "base_cost": 1, "max_lv": 20},
    {"id": "offshore_vault", "name": "Offshore Mega-Vault", "desc": "+12h max offline vault capacity per level.", "base_cost": 1, "max_lv": 10},
    {"id": "bribed_dispatch", "name": "Bribed LSPD Dispatchers", "desc": "-6% heist duration per level (max -48%).", "base_cost": 2, "max_lv": 8},
    {"id": "apex_tactician", "name": "Apex Tactical Doctrine", "desc": "+12% Crew Power per level.", "base_cost": 2, "max_lv": 15},
]
BM_MAP = {b["id"]: b for b in BLACK_MARKET_PERKS}

STOCK_TICKERS = {
    "MAZE": {"name": "Maze Bank Holdings", "base": 100_000.0, "vol": 0.14},
    "MERRY": {"name": "Merryweather Security", "base": 250_000.0, "vol": 0.18},
    "PEG": {"name": "Pegassi Motors", "base": 500_000.0, "vol": 0.16},
    "LIFE": {"name": "Lifeinvader Tech", "base": 1_200_000.0, "vol": 0.24},
    "CLUCK": {"name": "Cluckin' Bell Cartel", "base": 50_000.0, "vol": 0.12},
}

VEHICLE_MAP = {v["id"]: v for v in VEHICLES}
WEAPON_MAP = {w["id"]: w for w in WEAPONS}
FRONT_MAP = {f["id"]: f for f in FRONTS}
HEIST_MAP = {h["id"]: h for h in HEISTS}
SPEC_MAP = {s["id"]: s for s in SPECIALISTS}


# =====================================================================
# FORMATTING & MATH HELPERS
# =====================================================================

_NUM_SUFFIXES = [("Qi", 1e18), ("Qa", 1e15), ("T", 1e12), ("B", 1e9), ("M", 1e6), ("K", 1e3)]


def fmt_money(val: float) -> str:
    val = float(val)
    if abs(val) < 1_000:
        return f"${val:,.0f}"
    for suffix, div in _NUM_SUFFIXES:
        if abs(val) >= div:
            return f"${val / div:,.2f}{suffix}"
    return f"${val:,.0f}"


def fmt_num(val: float) -> str:
    val = float(val)
    if abs(val) < 1_000:
        return f"{val:,.0f}"
    for suffix, div in _NUM_SUFFIXES:
        if abs(val) >= div:
            return f"{val / div:,.2f}{suffix}"
    return f"{val:,.0f}"


def fmt_duration(seconds: float) -> str:
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h}h {m}m"
    if m > 0:
        return f"{m}m {s}s"
    return f"{s}s"


def interval_overlap(a_start: float, a_end: float, b_start: float, b_end: float) -> float:
    """Seconds of overlap between [a_start, a_end] and [b_start, b_end]."""
    return max(0.0, min(a_end, b_end) - max(a_start, b_start))


def parse_admin_number(raw: str) -> float:
    """Parses an admin modal number (accepts 1,000,000 / 1_000_000). Raises ValueError on junk / inf / nan."""
    cleaned = raw.strip().replace(",", "").replace("_", "").replace(" ", "")
    val = float(cleaned)
    if not math.isfinite(val):
        raise ValueError("non-finite")
    return val


ECONOMY_VERSION = 3          # Season 1: compact economy + Economy 3.0
GOLDBAR_CRAFTS_PER_DAY = 1
CONVOY_GOLD_PER_DAY = 3
CONVOY_GOLD_MIN_STRIKERS = 2


def prestige_income_bonus(level: int) -> float:
    """Permanent income bonus from Prestige Level (diminishing): +15%/lvl to 10, +5%/lvl to 50, then +1%/lvl."""
    L = max(0, int(level))
    return 0.15 * min(L, 10) + 0.05 * min(max(L - 10, 0), 40) + 0.01 * max(L - 50, 0)


def prestige_heist_bonus(level: int) -> float:
    return prestige_income_bonus(level) * 2.0 / 3.0


def prestige_requirement(level: int) -> float:
    """Lifetime Earnings (this run) needed to prestige from `level` to `level + 1`."""
    return min(50_000_000_000.0, 5_000_000.0 * (2 ** max(0, int(level))))


def prestige_bonus_bars(run_lifetime: float, req: float) -> int:
    """Extra Gold Bars for overshooting the requirement: exact = 1, 2x = 2, 4x = 3 … max 10."""
    if run_lifetime < req:
        return 0
    return min(10, int(math.floor(math.log2(run_lifetime / req))) + 1)


def daily_counter(p: Dict[str, Any], key: str) -> Dict[str, int]:
    """{'day', 'count'} counter that resets every UTC day (contract_day)."""
    today = int(time.time() // 86400)
    c = p.get(key)
    if not isinstance(c, dict) or int(c.get("day", -1)) != today:
        c = {"day": today, "count": 0}
        p[key] = c
    return c


def default_player() -> Dict[str, Any]:
    return {
        "cash": 500.0,
        "lifetime_cash": 500.0,
        "scrap": 10.0,
        "ammo": 10.0,
        "gold_bars": 0,
        "prestige_level": 0,
        "economy_version": ECONOMY_VERSION,
        "heat": 0.0,
        "last_tick": time.time(),
        "vault_cash": 0.0,
        "vault_scrap": 0.0,
        "vault_ammo": 0.0,
        "fronts": {"corner_store": 1},
        "owned_vehicles": ["blista"],
        "equipped_vehicle": "blista",
        "vehicle_upgrades": {"blista": 0},
        "owned_weapons": ["weapon_pistol"],
        "equipped_weapon": "weapon_pistol",
        "weapon_upgrades": {"weapon_pistol": 0},
        "specialists": [],
        "active_heist": None,
        "heists_completed": 0,
        "last_rob_at": 0.0,
    }


MAX_FRONT_LEVEL = 25

# Settings (not progress) that survive the Season 1 wipe
SEASON1_KEEP_KEYS = ("notify", "syndicate_tag")


def played_before(data: Dict[str, Any]) -> bool:
    """True if an old save shows real progress (so the player earns the VETERAN tag)."""
    try:
        fronts_total = sum(int(v) for v in (data.get("fronts") or {}).values())
    except Exception:
        fronts_total = 0
    return (float(data.get("lifetime_cash", 0.0) or 0.0) > 500.0 or fronts_total > 1
            or int(data.get("gold_bars", 0) or 0) > 0 or int(data.get("heists_completed", 0) or 0) > 0
            or len(data.get("owned_vehicles") or []) > 1)


def season1_wipe(data: Dict[str, Any]) -> Dict[str, Any]:
    """FULL wipe for Season 1. Only notification settings + HUD tag survive; players with progress get VETERAN."""
    fresh = default_player()
    for key in SEASON1_KEEP_KEYS:
        if key in data:
            fresh[key] = data[key]
    if played_before(data) or data.get("veteran"):
        fresh["veteran"] = True
    return fresh
MAX_GEAR_UPGRADE = 30
HEIST_MIN_HOURS = min(h["hours"] for h in HEISTS)
HEIST_MAX_HOURS = max(h["hours"] for h in HEISTS)
LEGACY_MAZE_BUTTON_PRICE = 120.0  # what the old broken Ops button charged per share


def front_upgrade_cost(front_id: str, current_lv: int) -> float:
    if current_lv >= MAX_FRONT_LEVEL:
        return 0.0
    f = FRONT_MAP[front_id]
    return math.floor(f["base_cost"] * (f["cost_mult"] ** current_lv))


def front_milestone_mult(lv: int) -> float:
    mult = 1.0
    for threshold in (10, 25):
        if lv >= threshold:
            mult *= 1.25
    return mult


def front_output(f: Dict[str, Any], lv: int, specs: List[str]) -> Tuple[float, float, float]:
    """Raw (pre global multiplier) cash/hr, scrap/hr and ammo/hr of one front at a given level."""
    if lv <= 0:
        return 0.0, 0.0, 0.0
    cash = f["base_cash_hr"] * lv * front_milestone_mult(lv)
    tier = 1.0 + 0.1 * (lv // 10)
    scrap = f["scrap_hr"] * lv * tier
    ammo = f["ammo_hr"] * lv * tier
    res_mult = 1.0
    if "paige" in specs:
        res_mult *= 1.50
    if "ron" in specs:
        res_mult *= 2.00
    return cash, scrap * res_mult, ammo * res_mult


def plan_front_max(fronts: Dict[str, Any], cash: float, only_fid: Optional[str] = None) -> Tuple[Dict[str, int], float, int]:
    """Buys front levels one at a time (cheapest next level first, or only `only_fid`) while cash covers the
    NEXT level's exact cost. Returns (levels added per front, total cost, total levels). Never overspends."""
    levels = {k: int(v) for k, v in fronts.items()}
    added: Dict[str, int] = {}
    spent, n = 0.0, 0
    while True:
        if only_fid is not None:
            cand = only_fid if levels.get(only_fid, 0) < MAX_FRONT_LEVEL else None
        else:
            upgradable = [f["id"] for f in FRONTS if levels.get(f["id"], 0) < MAX_FRONT_LEVEL]
            cand = min(upgradable, key=lambda fid: front_upgrade_cost(fid, levels.get(fid, 0))) if upgradable else None
        if cand is None:
            break
        cost = front_upgrade_cost(cand, levels.get(cand, 0))
        if cash - spent < cost:
            break
        spent += cost
        levels[cand] = levels.get(cand, 0) + 1
        added[cand] = added.get(cand, 0) + 1
        n += 1
    return added, spent, n


def plan_gear_max(current_lv: int, resource: float) -> Tuple[int, float, int]:
    """Tuning / Mk II levels affordable with Scrap or Ammo, using EXACTLY the same rule as the single-level
    button (cost = 10 × next level). Returns (levels, resource left, resource spent)."""
    lv, res, spent, n = int(current_lv), float(resource), 0, 0
    while lv < MAX_GEAR_UPGRADE:
        cost = 10 * (lv + 1)
        shown = round(res) if res < 1000 else int(res)
        if shown < cost:
            break
        res = max(0.0, res - cost)
        spent += cost
        lv += 1
        n += 1
    return n, res, spent


def get_rank_name(lifetime_cash: float) -> str:
    current = RANKS[0][1]
    for req, title in RANKS:
        if lifetime_cash >= req:
            current = title
    return current


def compute_stats(p: Dict[str, Any], overdrive: Optional[bool] = None, now: Optional[float] = None) -> Dict[str, float]:
    """overdrive=None -> use the player's live Overdrive timer; True/False forces it on/off."""
    now = time.time() if now is None else now
    veh = VEHICLE_MAP.get(p.get("equipped_vehicle"), VEHICLES[0])
    wep = WEAPON_MAP.get(p.get("equipped_weapon"), WEAPONS[0])
    v_upg = min(MAX_GEAR_UPGRADE, int(p.get("vehicle_upgrades", {}).get(veh["id"], 0)))
    w_upg = min(MAX_GEAR_UPGRADE, int(p.get("weapon_upgrades", {}).get(wep["id"], 0)))

    speed = veh["speed"] * (1.0 + 0.12 * v_upg)
    armor = veh["armor"] * (1.0 + 0.12 * v_upg)
    firepower = wep["firepower"] * (1.0 + 0.15 * w_upg)
    crew_power = round(speed + armor + firepower)

    specs = p.get("specialists", [])
    bm = p.get("black_market", {})
    bm_swiss = int(bm.get("swiss_launder", 0))
    bm_vault = min(BM_MAP["offshore_vault"]["max_lv"], int(bm.get("offshore_vault", 0)))
    bm_dispatch = min(BM_MAP["bribed_dispatch"]["max_lv"], int(bm.get("bribed_dispatch", 0)))
    bm_tactician = int(bm.get("apex_tactician", 0))

    # Global multipliers (additive part)
    global_mult = 1.0
    global_mult += veh["income_bonus"] * (1.0 + 0.02 * v_upg)
    global_mult += prestige_income_bonus(p.get("prestige_level", 0))  # Gold Bars no longer give income

    if "agent14" in specs:
        global_mult += 0.25
    if "franklin" in specs:
        global_mult += 0.45
        crew_power = round(crew_power * 1.15)
    if "tony" in specs:
        global_mult += 0.65
    if bm_swiss > 0:
        global_mult += 0.10 * bm_swiss
    if bm_tactician > 0:
        crew_power = round(crew_power * (1.0 + 0.12 * bm_tactician))

    # Notoriety bonus from Wanted Stars (up to +40%)
    heat = min(5.0, max(0.0, float(p.get("heat", 0.0))))
    global_mult += heat * 0.08

    raw_cash_hr = 0.0
    raw_scrap_hr = 0.0
    raw_ammo_hr = 0.0
    net_heat_hr = -0.15  # Natural baseline cooldown while idle!

    for f in FRONTS:
        lv = int(p.get("fronts", {}).get(f["id"], 0))
        if lv <= 0:
            continue
        # Shell Corp / Casino / Relay / Reserve / Exchange global multipliers
        if f["global_mult_per_lv"] > 0:
            global_mult += lv * f["global_mult_per_lv"]
        c, s, a = front_output(f, lv, specs)
        raw_cash_hr += c
        raw_scrap_hr += s
        raw_ammo_hr += a
        net_heat_hr += f["heat_hr"] * math.sqrt(lv)

    if net_heat_hr > 0:
        if "pavel" in specs:
            net_heat_hr *= 0.60
        if "imani" in specs:
            net_heat_hr *= 0.65

    # Overdrive is a true 2x on the final multiplier (applied last)
    od_active = (float(p.get("overdrive_until", 0.0)) > now) if overdrive is None else bool(overdrive)
    if od_active:
        global_mult *= 2.0

    cash_hr = raw_cash_hr * global_mult

    cap_hours = 24.0
    if "pavel" in specs:
        cap_hours += 24.0
    if "ron" in specs:
        cap_hours += 24.0
    cap_hours += 12.0 * bm_vault

    heist_payout_mult = 1.0 + wep["heist_bonus"] * (1.0 + 0.03 * w_upg) + prestige_heist_bonus(p.get("prestige_level", 0))
    if "lester" in specs:
        heist_payout_mult += 0.30

    heist_time_mult = 0.80 if "lester" in specs else 1.0
    heist_time_mult *= max(0.0, 1.0 - 0.06 * bm_dispatch)

    heist_odds_bonus = 0.10 if "imani" in specs else 0.0

    return {
        "cash_hr": cash_hr,
        "scrap_hr": raw_scrap_hr,
        "ammo_hr": raw_ammo_hr,
        "net_heat_hr": net_heat_hr,
        "global_mult": global_mult,
        "overdrive_active": od_active,
        "cap_hours": cap_hours,
        "speed": round(speed),
        "armor": round(armor),
        "firepower": round(firepower),
        "crew_power": crew_power,
        "heist_payout_mult": heist_payout_mult,
        "heist_time_mult": heist_time_mult,
        "heist_odds_bonus": heist_odds_bonus,
    }


# =====================================================================
# 2.0 FEATURE DATA: HEIST APPROACHES & EVENTS, LSPD RAIDS, CONTRACTS, CASINO, MARKET
# =====================================================================

HEIST_APPROACHES = {
    "standard": {"name": "Standard", "emoji": "🎯", "odds": 0.0, "payout": 1.0, "heat": 1.0, "time": 1.0, "req": None,
                 "desc": "Balanced plan, no modifiers."},
    "silent": {"name": "Silent & Sneaky", "emoji": "🤫", "odds": 0.10, "payout": 0.85, "heat": 0.5, "time": 1.0, "req": None,
               "desc": "+10% odds, -15% payout, half Heat."},
    "aggressive": {"name": "Aggressive", "emoji": "💥", "odds": -0.10, "payout": 1.30, "heat": 1.6, "time": 0.75, "req": None,
                   "desc": "-10% odds, +30% payout, +60% Heat, 25% faster."},
    "bigcon": {"name": "The Big Con", "emoji": "🎭", "odds": 0.05, "payout": 1.15, "heat": 0.8, "time": 1.25, "req": "lester",
               "desc": "+5% odds, +15% payout, -20% Heat, 25% slower. Needs Lester."},
}
APPROACH_ORDER = ["standard", "silent", "aggressive", "bigcon"]

HEIST_EVENTS = {
    "guard": {
        "title": "🔦 A guard spotted your crew!",
        "desc": "A night-shift guard is walking straight toward your inside man.",
        "options": [
            {"id": "bribe", "label": "Bribe him", "emoji": "💵", "odds": 0.10, "payout": -0.10, "heat": 0.0, "hint": "+10% odds, -10% payout"},
            {"id": "knockout", "label": "Knock him out", "emoji": "🥊", "odds": 0.05, "payout": 0.0, "heat": 0.5, "hint": "+5% odds, +0.5★ Heat"},
            {"id": "hide", "label": "Hide & wait", "emoji": "🫥", "gamble": {"chance": 0.5, "win": {"odds": 0.15}, "lose": {"odds": -0.10}},
             "hint": "50/50: +15% or -10% odds"},
        ],
    },
    "timelock": {
        "title": "⏱️ The vault has a time lock!",
        "desc": "The vault door won't open for another 40 minutes. Your crew needs a call.",
        "options": [
            {"id": "drill", "label": "Drill it", "emoji": "🛠️", "odds": 0.05, "payout": 0.0, "heat": 0.3, "hint": "+5% odds, +0.3★ Heat"},
            {"id": "hack", "label": "Hack the panel", "emoji": "💻", "odds": 0.08, "payout": 0.0, "heat": 0.0, "tech_bonus": 0.07,
             "hint": "+8% odds (+15% with Lester or Paige)"},
            {"id": "blast", "label": "Blow the door", "emoji": "🧨", "odds": -0.05, "payout": 0.20, "heat": 0.8,
             "hint": "+20% payout, -5% odds, +0.8★ Heat"},
        ],
    },
    "scanner": {
        "title": "📻 Police scanner chatter nearby!",
        "desc": "Dispatch just sent a patrol two blocks away from the job.",
        "options": [
            {"id": "laylow", "label": "Lay low", "emoji": "🧊", "odds": 0.08, "payout": -0.05, "heat": -0.3, "hint": "+8% odds, -5% payout, -0.3★ Heat"},
            {"id": "pushon", "label": "Push on", "emoji": "🏃", "odds": -0.05, "payout": 0.10, "heat": 0.2, "hint": "+10% payout, -5% odds"},
            {"id": "diversion", "label": "Create a diversion", "emoji": "🎆",
             "gamble": {"chance": 0.6, "win": {"odds": 0.15}, "lose": {"odds": -0.05, "heat": 1.0}},
             "hint": "60%: +15% odds · 40%: -5% odds & +1★"},
        ],
    },
}
HEIST_EVENT_DEFAULT = {"odds": -0.05, "payout": 0.0, "heat": 0.0}

RAID_ROUTES = {
    "tunnel": {"label": "Storm Drain Tunnel", "emoji": "🕳️", "hint": "Flooding reported in the storm drains"},
    "rooftop": {"label": "Rooftops", "emoji": "🏢", "hint": "A police chopper is circling the rooftops"},
    "car": {"label": "Getaway Car", "emoji": "🚗", "hint": "Roadblocks on every highway exit"},
}
RAID_MIN_HEAT = 3.0
RAID_COOLDOWN = 3 * 3600          # at most one raid every 3h per player
RAID_WINDOW = 300                 # 5 minutes to pick an escape route
RAID_ACTIVE_WINDOW = 24 * 3600    # only players active in the last 24h get raided
RAID_LOSS_WRONG = 0.15
RAID_LOSS_TIMEOUT = 0.25
RAID_LOSS_CAP_HOURS = 6.0         # a raid never takes more than 6h of income

CONTRACT_POOL = {
    "heists": {"label": "Complete {n} heist(s)", "range": (1, 2)},
    "upgrade_front": {"label": "Upgrade Criminal Fronts {n} times", "range": (5, 15)},
    "collect": {"label": "Collect your Safe {n} times", "range": (2, 4)},
    "convoy_hit": {"label": "Strike the Armored Convoy {n} times", "range": (3, 6), "needs_events": True},
    "smuggle": {"label": "Finish {n} smuggle runs (`.run`)", "range": (2, 4)},
    "casino": {"label": "Play {n} casino games", "range": (3, 6)},
    "wheel": {"label": "Spin the Lucky Wheel (`.wheel`)", "range": (1, 1)},
    "tune": {"label": "Tune / Mk II-mod your gear {n} times", "range": (2, 5)},
    "craft": {"label": "Craft {n} item(s) at the Foundry (`.craft`)", "range": (1, 2)},
    "race_any": {"label": "Finish {n} street race(s) (`.race`)", "range": (1, 3)},
    "drop_claim": {"label": "Claim {n} contraband drop", "range": (1, 1), "needs_events": True},
}
CONTRACTS_PER_DAY = 3
CONTRACT_STREAK_MILESTONES = {3: 1, 7: 2, 14: 3}  # streak day -> Gold Bars (and +2 every 7 days after 14)

WHEEL_COOLDOWN = 24 * 3600
WHEEL_PRIZES = [
    {"id": "cash1", "emoji": "💵", "label": "1h of income", "weight": 30},
    {"id": "cash3", "emoji": "💵", "label": "3h of income", "weight": 15},
    {"id": "cash8", "emoji": "💰", "label": "8h of income", "weight": 5},
    {"id": "parts", "emoji": "🔩", "label": "300 Scrap + 300 Ammo", "weight": 20},
    {"id": "overdrive", "emoji": "⚡", "label": "1h Empire Overdrive", "weight": 10},
    {"id": "scrub", "emoji": "🧼", "label": "Heat wiped to 0★", "weight": 10},
    {"id": "gold", "emoji": "🪙", "label": "1 Gold Bar", "weight": 2},
    {"id": "nothing", "emoji": "❌", "label": "Better luck tomorrow", "weight": 8},
]
ROULETTE_REDS = {1, 3, 5, 7, 9, 12, 14, 16, 18, 19, 21, 23, 25, 27, 30, 32, 34, 36}
CARD_RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]
CARD_SUITS = ["♠", "♥", "♦", "♣"]

# Stock market events: key -> (ticker, multiplier, seconds, headline, max stacks)
MARKET_EVENT_RULES = {
    "convoy": ("MERRY", 0.90, 3600, "Merryweather gold convoy destroyed", 1),
    "race": ("PEG", 1.05, 3600, "Street-race hype boosts Pegassi", 1),
    "bankheist": ("MAZE", 0.97, 3600, "Bank heist losses", 3),
    "raid": ("MERRY", 1.05, 3600, "LSPD hires private security", 1),
    "rob": ("LIFE", 1.03, 3600, "Robbery gossip trends on Lifeinvader", 1),
    "drop": ("CLUCK", 1.02, 1800, "Contraband found in the fryers", 1),
}
MARKET_FACTOR_BOUNDS = (0.60, 1.50)
BANK_HEISTS = {"fleeca", "pacific", "union_depository", "fed_reserve"}

CONVOY_ATTACKS = {
    "pistol": {"name": "Pistol Strike", "emoji": "🔫", "mult": 1.0, "ammo": 0, "scrap": 0, "own_cd": 0},
    "sniper": {"name": "Sniper Shot", "emoji": "🎯", "mult": 2.0, "ammo": 25, "scrap": 0, "own_cd": 0},
    "rpg": {"name": "RPG Barrage", "emoji": "🚀", "mult": 4.0, "ammo": 60, "scrap": 40, "own_cd": 180},
}
CONVOY_SHARED_CD = 60.0
CONVOY_ESCORT_SECONDS = 120.0

DROP_GOLD_CHANCE = 0.05  # fixed 5% chance that a claimed drop also contains +1 Gold Bar

NOTIFY_KEYS = [
    ("heist_done", "Heist finished"),
    ("heist_event", "Heist events (answer in DM)"),
    ("safe_full", "Safe full (vault cap reached)"),
    ("robbed", "Someone is robbing you"),
    ("raid", "LSPD raids (escape in DM)"),
    ("race", "Race / coinflip challenges"),
]

COOP_MAX_MEMBERS = 4
COOP_LOBBY_SECONDS = 600


def heist_raw_chance(stats: Dict[str, float], h: Dict[str, Any]) -> float:
    ratio = stats["crew_power"] / max(1, h["req_power"])
    return (ratio ** 0.75) * 0.80 + float(stats.get("heist_odds_bonus", 0.0))


def heist_success_chance(stats: Dict[str, float], h: Dict[str, Any]) -> float:
    return min(0.98, max(0.02, heist_raw_chance(stats, h)))


def approach_available(key: str, specs: List[str]) -> bool:
    a = HEIST_APPROACHES.get(key)
    return bool(a) and (a["req"] is None or a["req"] in specs)


def heist_event_effect(active: Dict[str, Any]) -> Dict[str, float]:
    """Modifiers from the mid-heist event (default penalty if it was never answered)."""
    ev = active.get("event") if isinstance(active, dict) else None
    if not isinstance(ev, dict):
        return {"odds": 0.0, "payout": 0.0, "heat": 0.0}
    eff = ev.get("effect") if ev.get("choice") else HEIST_EVENT_DEFAULT
    eff = eff or {}
    return {"odds": float(eff.get("odds", 0.0)), "payout": float(eff.get("payout", 0.0)), "heat": float(eff.get("heat", 0.0))}


def heist_final_chance(stats: Dict[str, float], h: Dict[str, Any], approach: str = "standard", extra_odds: float = 0.0) -> float:
    appr = HEIST_APPROACHES.get(approach, HEIST_APPROACHES["standard"])
    return min(0.98, max(0.02, heist_raw_chance(stats, h) + appr["odds"] + extra_odds))


def resolve_event_option(event_id: str, option_id: str, specs: List[str]) -> Tuple[Dict[str, float], str]:
    """Rolls gambles / tech bonuses once, returns (effect, human readable result)."""
    ev = HEIST_EVENTS[event_id]
    opt = next(o for o in ev["options"] if o["id"] == option_id)
    if "gamble" in opt:
        g = opt["gamble"]
        won = random.random() <= g["chance"]
        eff = dict(g["win"] if won else g["lose"])
        txt = "🎲 It paid off!" if won else "🎲 It went sideways…"
    else:
        eff = {"odds": opt.get("odds", 0.0), "payout": opt.get("payout", 0.0), "heat": opt.get("heat", 0.0)}
        txt = "✅ Locked in."
        if opt.get("tech_bonus") and ("lester" in specs or "paige" in specs):
            eff["odds"] = float(eff.get("odds", 0.0)) + float(opt["tech_bonus"])
            txt = "✅ Your tech crew made it look easy."
    parts = []
    if eff.get("odds"):
        parts.append(f"{eff['odds'] * 100:+.0f}% odds")
    if eff.get("payout"):
        parts.append(f"{eff['payout'] * 100:+.0f}% payout")
    if eff.get("heat"):
        parts.append(f"{eff['heat']:+.1f}★ Heat")
    full = {"odds": float(eff.get("odds", 0.0)), "payout": float(eff.get("payout", 0.0)), "heat": float(eff.get("heat", 0.0))}
    return full, f"{txt} **{opt['emoji']} {opt['label']}** → " + (", ".join(parts) if parts else "no change")


def raid_chance_per_check(heat: float) -> float:
    """Chance per 60s watcher check. 3★ ≈ one raid every ~11h, 5★ ≈ one every ~75 min (3h cooldown applies)."""
    if heat < RAID_MIN_HEAT:
        return 0.0
    return 0.0015 * (heat - 2.0) ** 2


def apply_raid_outcome(p: Dict[str, Any], route: Optional[str]) -> str:
    """Resolves p['raid'] in place (route=None means the player never answered). Returns a summary line."""
    raid = p.pop("raid", None) or {}
    stats = compute_stats(p)
    if route is not None and route == raid.get("correct"):
        p["heat"] = max(0.0, float(p.get("heat", 0.0)) - 1.0)
        r = RAID_ROUTES[route]
        return f"🚨 **LSPD RAID — ESCAPED!** You slipped out through the **{r['emoji']} {r['label']}**. Heat dropped by 1★."
    pct = RAID_LOSS_WRONG if route is not None else RAID_LOSS_TIMEOUT
    vault = float(p.get("vault_cash", 0.0))
    cash = float(p.get("cash", 0.0))
    loss = min((vault + cash) * pct, max(25_000.0, stats["cash_hr"] * RAID_LOSS_CAP_HOURS))
    from_vault = min(vault, loss)
    from_cash = min(cash, loss - from_vault)
    p["vault_cash"] = vault - from_vault
    p["cash"] = cash - from_cash
    p["heat"] = max(0.0, float(p.get("heat", 0.0)) - 0.5)
    lost = fmt_money(from_vault + from_cash)
    if route is None:
        return f"🚨 **LSPD RAID — NO RESPONSE!** Cops kicked in the door and seized **{lost}** (Safe first, then wallet)."
    r = RAID_ROUTES[route]
    return f"🚨 **LSPD RAID — CAUGHT!** The **{r['emoji']} {r['label']}** was covered. Cops seized **{lost}**."


def contract_day(now: Optional[float] = None) -> int:
    return int((time.time() if now is None else now) // 86400)


def _fresh_contract_state(day: int) -> Dict[str, Any]:
    return {"day": day, "progress": {}, "objectives": None, "claimed": [], "streak_counted": False}


def _contract_state_for_today(p: Dict[str, Any]) -> Dict[str, Any]:
    day = contract_day()
    cs = p.get("contracts")
    # Old format was {"day", "claimed": bool} -> replaced by the rotating format
    if not isinstance(cs, dict) or int(cs.get("day", -1)) != day or not isinstance(cs.get("claimed"), list) or "progress" not in cs:
        cs = _fresh_contract_state(day)
        p["contracts"] = cs
    return cs


def bump_contract(p: Dict[str, Any], key: str, n: int = 1):
    cs = _contract_state_for_today(p)
    cs["progress"][key] = int(cs["progress"].get(key, 0)) + int(n)


def ensure_contracts(p: Dict[str, Any], user_id: int, events_enabled: bool) -> Dict[str, Any]:
    cs = _contract_state_for_today(p)
    if not cs.get("objectives"):
        rng = random.Random(f"vs_contract_{user_id}_{cs['day']}")
        pool = [k for k, v in CONTRACT_POOL.items() if events_enabled or not v.get("needs_events")]
        keys = rng.sample(pool, min(CONTRACTS_PER_DAY, len(pool)))
        cs["objectives"] = [{"key": k, "target": rng.randint(*CONTRACT_POOL[k]["range"])} for k in keys]
    return cs


def contract_streak_reward(streak_day: int) -> int:
    if streak_day in CONTRACT_STREAK_MILESTONES:
        return CONTRACT_STREAK_MILESTONES[streak_day]
    if streak_day > 14 and (streak_day - 14) % 7 == 0:
        return 2
    return 0


def add_note(p: Dict[str, Any], text: str):
    """Queues a one-time banner shown on the next dashboard refresh."""
    notes = p.setdefault("pending_notes", [])
    notes.append(text)
    del notes[:-8]


def escrow_put(p: Dict[str, Any], eid: str, amount: float, kind: str, ttl: float = 300.0):
    p["cash"] = float(p.get("cash", 0.0)) - amount
    p.setdefault("escrow", {})[eid] = {"amount": float(amount), "kind": kind, "until": time.time() + ttl}


def escrow_take(p: Dict[str, Any], eid: str) -> Optional[float]:
    """Removes an escrow entry. Returns its amount, or None if it no longer exists (already refunded)."""
    entry = p.get("escrow", {}).pop(eid, None)
    return float(entry["amount"]) if entry else None


def casino_max_bet(stats: Dict[str, float]) -> float:
    return max(10_000.0, stats["cash_hr"] * 6.0)


def parse_amount(raw: Optional[str]) -> Optional[float]:
    """'50k' -> 50000, '1.5m' -> 1500000, '2b', '3t'. Returns None if not a valid non-negative number."""
    if raw is None:
        return None
    s = str(raw).strip().lower().replace(",", "").replace("$", "").replace("_", "")
    if not s:
        return None
    mult = 1.0
    for suf, m in (("t", 1e12), ("b", 1e9), ("m", 1e6), ("k", 1e3)):
        if s.endswith(suf):
            mult, s = m, s[:-1]
            break
    try:
        val = float(s) * mult
    except ValueError:
        return None
    if not math.isfinite(val) or val < 0:
        return None
    return round(val, 2)


def card_value(hand: List[str]) -> int:
    total, aces = 0, 0
    for c in hand:
        rank = c[:-1]
        if rank == "A":
            total, aces = total + 11, aces + 1
        elif rank in ("J", "Q", "K"):
            total += 10
        else:
            total += int(rank)
    while total > 21 and aces:
        total, aces = total - 10, aces - 1
    return total


def draw_card() -> str:
    return random.choice(CARD_RANKS) + random.choice(CARD_SUITS)


def rank_progress(lifetime_cash: float) -> Tuple[str, Optional[str], float]:
    """(current rank, next rank or None, progress 0..1)."""
    cur_i = 0
    for i, (req, _) in enumerate(RANKS):
        if lifetime_cash >= req:
            cur_i = i
    if cur_i + 1 >= len(RANKS):
        return RANKS[cur_i][1], None, 1.0
    lo, hi = RANKS[cur_i][0], RANKS[cur_i + 1][0]
    return RANKS[cur_i][1], RANKS[cur_i + 1][1], max(0.0, min(1.0, (lifetime_cash - lo) / max(1.0, hi - lo)))


def next_goal_text(p: Dict[str, Any], stats: Dict[str, float]) -> str:
    """One-line 'what should I buy next' hint for the dashboard."""
    budget = float(p.get("cash", 0.0)) + float(p.get("vault_cash", 0.0))
    fronts = p.get("fronts", {})
    options = []
    upg = [f for f in FRONTS if int(fronts.get(f["id"], 0)) < MAX_FRONT_LEVEL]
    if upg:
        f = min(upg, key=lambda x: front_upgrade_cost(x["id"], int(fronts.get(x["id"], 0))))
        lv = int(fronts.get(f["id"], 0))
        options.append((front_upgrade_cost(f["id"], lv), f"**{f['name']} → Lv.{lv + 1}**"))
    # Next ride = the one right ABOVE the best ride you already own (never suggest a downgrade)
    owned_v = set(p.get("owned_vehicles", []))
    best_v_idx = max((i for i, v in enumerate(VEHICLES) if v["id"] in owned_v), default=0)
    nv = VEHICLES[best_v_idx + 1] if best_v_idx + 1 < len(VEHICLES) else None
    if nv:
        options.append((nv["cost"], f"**{nv['name']}** (ride)"))
    hired = set(p.get("specialists", []))
    ns = next((s for s in SPECIALISTS if s["id"] not in hired), None)
    if ns:
        options.append((ns["cost"], f"**{ns['name']}** (specialist)"))
    if not options:
        return "🎯 **Next goal:** everything maxed — time for **Kingpin Prestige**!"
    lines = []
    for cost, label in sorted(options)[:2]:
        if budget >= cost:
            eta = "✅ affordable now (collect your Safe)" if float(p.get("cash", 0.0)) < cost else "✅ affordable now"
        elif stats["cash_hr"] > 0:
            eta = f"⏳ ~{fmt_duration((cost - budget) / stats['cash_hr'] * 3600)}"
        else:
            eta = "⏳ earn more cash first"
        lines.append(f"{label} — `{fmt_money(cost)}` · {eta}")
    return "🎯 **Next goals:** " + "  |  ".join(lines)


def advance_idle_state(p: Dict[str, Any], now: Optional[float] = None) -> Tuple[Optional[Dict[str, Any]], Dict[str, float]]:
    """Advances offline accumulation and auto-completes finished heists into the vault.

    Returns (heist_report, info). info = {passive_cash, heist_cash, window_start, window_end}
    so the caller can apply time-windowed server bonuses (Happy Hour) exactly.
    """
    now = time.time() if now is None else now
    last = float(p.get("last_tick", now))
    if last > now:
        last = now
    p["last_tick"] = now

    stats = compute_stats(p, overdrive=False, now=now)
    cap_sec = stats["cap_hours"] * 3600.0
    window_start = max(last, now - cap_sec)
    eff_sec = max(0.0, now - window_start)
    eff_hours = eff_sec / 3600.0

    passive_cash = 0.0
    if eff_hours > 0:
        # Overdrive only counts for the part of the window where it was actually running
        od_sec = interval_overlap(window_start, now, window_start, float(p.get("overdrive_until", 0.0)))
        passive_cash = stats["cash_hr"] * eff_hours
        if od_sec > 0:
            od_stats = compute_stats(p, overdrive=True, now=now)
            passive_cash += (od_stats["cash_hr"] - stats["cash_hr"]) * (od_sec / 3600.0)
        p["vault_cash"] = float(p.get("vault_cash", 0.0)) + passive_cash
        p["vault_scrap"] = float(p.get("vault_scrap", 0.0)) + stats["scrap_hr"] * eff_hours
        p["vault_ammo"] = float(p.get("vault_ammo", 0.0)) + stats["ammo_hr"] * eff_hours
        new_heat = float(p.get("heat", 0.0)) + stats["net_heat_hr"] * eff_hours
        p["heat"] = max(0.0, min(5.0, new_heat))

    # Check if active background heist completed while away
    completed_heist_report = None
    heist_cash = 0.0
    active = p.get("active_heist")
    heist_id = None
    heist_success = False
    if active and now >= float(active.get("end_time", 0)):
        h = HEIST_MAP.get(active.get("id"))
        if h:
            heist_id = h["id"]
            approach_key = active.get("approach", "standard")
            appr = HEIST_APPROACHES.get(approach_key, HEIST_APPROACHES["standard"])
            ev_eff = heist_event_effect(active)
            success_chance = heist_final_chance(stats, h, approach_key, ev_eff["odds"])
            payout_mult = appr["payout"] * max(0.10, 1.0 + ev_eff["payout"])
            heat_gain = h["heat"] * appr["heat"] + ev_eff["heat"]
            paige = "paige" in p.get("specialists", [])
            tag = "" if approach_key == "standard" else f"{appr['emoji']} {appr['name']}"
            if random.random() <= success_chance:
                payout = round(h["cash"] * stats["heist_payout_mult"] * payout_mult)
                scrap_gain = round(h["scrap"] * (1.25 if paige else 1.0))
                ammo_gain = round(h["ammo"] * (1.25 if paige else 1.0))
                p["vault_cash"] = float(p.get("vault_cash", 0.0)) + payout
                p["vault_scrap"] = float(p.get("vault_scrap", 0.0)) + scrap_gain
                p["vault_ammo"] = float(p.get("vault_ammo", 0.0)) + ammo_gain
                p["heat"] = max(0.0, min(5.0, float(p.get("heat", 0.0)) + heat_gain))
                p["heists_completed"] = int(p.get("heists_completed", 0)) + 1
                heist_cash = float(payout)
                heist_success = True
                completed_heist_report = {
                    "success": True,
                    "name": h["name"],
                    "cash": payout,
                    "scrap": scrap_gain,
                    "ammo": ammo_gain,
                    "approach": tag,
                }
            else:
                consolation = round(h["cash"] * 0.20)
                p["vault_cash"] = float(p.get("vault_cash", 0.0)) + consolation
                p["heat"] = max(0.0, min(5.0, float(p.get("heat", 0.0)) + heat_gain * 0.5))
                heist_cash = float(consolation)
                completed_heist_report = {
                    "success": False,
                    "name": h["name"],
                    "cash": consolation,
                    "scrap": 0,
                    "ammo": 0,
                    "approach": tag,
                }
            bump_contract(p, "heists")
        p["active_heist"] = None

    info = {
        "passive_cash": passive_cash,
        "heist_cash": heist_cash,
        "window_start": window_start,
        "window_end": now,
        "heist_id": heist_id,
        "heist_success": heist_success,
    }
    return completed_heist_report, info


# =====================================================================
# ASSET CACHE & PILLOW HUD RENDERER
# =====================================================================

class AssetRenderer:
    def __init__(self, cache_dir: Path):
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._font_cache: Dict[Tuple[int, bool], ImageFont.FreeTypeFont] = {}

    def _font(self, size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
        key = (size, bold)
        if key in self._font_cache:
            return self._font_cache[key]
        candidates = (
            [
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            ]
            if bold
            else [
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            ]
        )
        for path in candidates:
            if os.path.exists(path):
                f = ImageFont.truetype(path, size=size)
                self._font_cache[key] = f
                return f
        f = ImageFont.load_default()
        self._font_cache[key] = f
        return f

    async def get_sprite(
        self, session: aiohttp.ClientSession, kind: str, model_id: str, target_size: Tuple[int, int]
    ) -> Image.Image:
        """Fetches transparent GTA V vehicle/weapon PNG/WebP from public CDN and caches locally."""
        local_path = self.cache_dir / f"{kind}_{model_id}.png"
        img: Optional[Image.Image] = None

        if local_path.exists() and local_path.stat().st_size > 200:
            try:
                img = Image.open(local_path).convert("RGBA")
            except Exception:
                img = None

        if img is None:
            if kind == "vehicle":
                urls = [
                    f"https://cdn.msk-scripts.de/vehicles/{model_id}.png",
                    f"https://cdn.msk-scripts.de/vehicles/{model_id}.webp",
                    f"https://raw.githubusercontent.com/Stuyk/gtav-image-archive/master/vehicles/{model_id}.png",
                ]
            else:
                clean_name = model_id.replace("weapon_", "")
                urls = [
                    f"https://cdn.msk-scripts.de/weapons/{model_id}.png",
                    f"https://cdn.msk-scripts.de/weapons/{model_id}.webp",
                    f"https://raw.githubusercontent.com/R3DIANCE/GTA-V-Weapons-images/main/{clean_name}.png",
                    f"https://raw.githubusercontent.com/R3DIANCE/GTA-V-Weapons-images/main/{clean_name.upper()}.png",
                    f"https://raw.githubusercontent.com/Stuyk/gtav-image-archive/master/weapons/{model_id}.png",
                ]

            headers = {"User-Agent": "RedBot-ViceSyndicate/1.0"}
            for url in urls:
                try:
                    async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=6)) as resp:
                        if resp.status == 200:
                            raw = await resp.read()
                            parsed = Image.open(io.BytesIO(raw)).convert("RGBA")
                            # Trim transparent padding so renders fill their card cleanly
                            bbox = parsed.getbbox()
                            if bbox:
                                parsed = parsed.crop(bbox)
                            parsed.save(local_path, format="PNG")
                            img = parsed
                            break
                except Exception:
                    continue

        if img is None:
            img = self._fallback_badge(kind, model_id, target_size)

        # Fit proportionally inside target_size
        copy_img = img.copy()
        copy_img.thumbnail(target_size, Image.Resampling.LANCZOS)
        return copy_img

    def _fallback_badge(self, kind: str, model_id: str, size: Tuple[int, int]) -> Image.Image:
        w, h = size
        badge = Image.new("RGBA", (w, h), (30, 34, 46, 230))
        d = ImageDraw.Draw(badge)
        d.rounded_rectangle([2, 2, w - 3, h - 3], radius=12, outline=(235, 180, 52, 255), width=2)
        label = model_id.replace("weapon_", "").upper()
        d.text((w // 2, h // 2), label, fill=(240, 240, 245, 255), font=self._font(16, True), anchor="mm")
        return badge

    def _draw_gta_panel(
        self,
        canvas: Image.Image,
        box: Tuple[int, int, int, int],
        radius: int = 14,
        top_rgb: Tuple[int, int, int] = (54, 34, 58),
        mid_rgb: Tuple[int, int, int] = (34, 36, 68),
        bottom_rgb: Tuple[int, int, int] = (4, 42, 86),
        outline: Tuple[int, int, int, int] = (0, 168, 255, 175),
        width: int = 1,
    ):
        x1, y1, x2, y2 = box
        w, h = max(1, x2 - x1), max(1, y2 - y1)
        grad = Image.new("RGBA", (w, h))
        gdraw = ImageDraw.Draw(grad)

        for y in range(h):
            t = y / max(1, h - 1)
            if t < 0.45:
                st = t / 0.45
                r = int(top_rgb[0] * (1 - st) + mid_rgb[0] * st)
                g = int(top_rgb[1] * (1 - st) + mid_rgb[1] * st)
                b = int(top_rgb[2] * (1 - st) + mid_rgb[2] * st)
            else:
                st = (t - 0.45) / 0.55
                r = int(mid_rgb[0] * (1 - st) + bottom_rgb[0] * st)
                g = int(mid_rgb[1] * (1 - st) + bottom_rgb[1] * st)
                b = int(mid_rgb[2] * (1 - st) + bottom_rgb[2] * st)
            gdraw.line([(0, y), (w, y)], fill=(r, g, b, 248))

        # Soft Pastel Pink (#f4afc2) top rim highlight
        gdraw.line([(radius, 1), (w - radius, 1)], fill=(244, 175, 194, 55), width=1)

        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
        canvas.paste(grad, (x1, y1), mask)
        ImageDraw.Draw(canvas).rounded_rectangle(box, radius=radius, outline=outline, width=width)

    def _draw_stars(self, draw: ImageDraw.Draw, x: int, y: int, heat: float):
        filled = int(round(heat))
        for i in range(5):
            cx = x + i * 26
            color = (255, 72, 72, 255) if i < filled else (70, 75, 92, 255)
            # Simple crisp 5-point star polygon
            pts = []
            for j in range(10):
                angle = math.radians(-90 + j * 36)
                r = 10 if j % 2 == 0 else 4.5
                pts.append((cx + r * math.cos(angle), y + r * math.sin(angle)))
            draw.polygon(pts, fill=color)

    async def render_empire_hud(
        self,
        session: aiohttp.ClientSession,
        user_name: str,
        p: Dict[str, Any],
        stats: Dict[str, float],
    ) -> io.BytesIO:
        W, H = 920, 480
        canvas = Image.new("RGBA", (W, H), (6, 18, 36, 255))
        draw = ImageDraw.Draw(canvas)

        for i in range(W):
            t = i / W
            if t < 0.5:
                st = t / 0.5
                r = int(241 * (1 - st) + 178 * st)
                g = int(149 * (1 - st) + 139 * st)
                b = int(172 * (1 - st) + 192 * st)
            else:
                st = (t - 0.5) / 0.5
                r = int(178 * (1 - st) + 0 * st)
                g = int(139 * (1 - st) + 168 * st)
                b = int(192 * (1 - st) + 255 * st)
            draw.line([(i, 0), (i, 5)], fill=(r, g, b, 255))

        # Header panel
        self._draw_gta_panel(canvas, (18, 18, W - 18, 86), radius=14, top_rgb=(64, 38, 62), mid_rgb=(36, 38, 72), bottom_rgb=(4, 44, 92), outline=(241, 149, 172, 185))
        rank_title = get_rank_name(p.get("lifetime_cash", 0))
        gold = int(p.get("gold_bars", 0))
        plv = int(p.get("prestige_level", 0))
        tag = str(p.get("syndicate_tag", "")).strip()
        header_title = f"{f'[{tag.upper()}] ' if tag else ''}{user_name.upper()}  •  {rank_title.upper()}"
        if plv > 0:
            header_title += f"  •  PRESTIGE LV {plv}"
        if gold > 0:
            header_title += f"  •  {gold} GOLD"
        if p.get("veteran"):
            header_title += "  •  VETERAN"
        # Shrink (then truncate) the header so it never runs into the WANTED LEVEL stars
        max_w = W - 200 - 34
        size = 20
        while size > 13 and draw.textlength(header_title, font=self._font(size, True)) > max_w:
            size -= 1
        while len(header_title) > 4 and draw.textlength(header_title, font=self._font(size, True)) > max_w:
            header_title = header_title[:-2].rstrip() + "…"
        draw.text((34, 34 + (20 - size) // 2), header_title, fill=(255, 255, 255, 255), font=self._font(size, True))
        draw.text(
            (34, 60),
            f"Crew Power: {stats['crew_power']:,}  |  Global Multiplier: {stats['global_mult']:.2f}x  |  Vault Cap: {int(stats['cap_hours'])}h",
            fill=(155, 168, 196, 255),
            font=self._font(13, False),
        )
        # Rank progress bar (bottom edge of the header)
        _cur_rank, nxt_rank, rank_pct = rank_progress(float(p.get("lifetime_cash", 0.0)))
        rb_x1, rb_y1, rb_x2, rb_y2 = 34, 79, 520, 83
        draw.rounded_rectangle([rb_x1, rb_y1, rb_x2, rb_y2], radius=2, fill=(40, 46, 66, 255))
        rb_fill = int((rb_x2 - rb_x1) * rank_pct)
        if rb_fill > 3:
            draw.rounded_rectangle([rb_x1, rb_y1, rb_x1 + rb_fill, rb_y2], radius=2, fill=(245, 185, 66, 255))
        rank_lbl = f"Next rank: {nxt_rank} ({int(rank_pct * 100)}%)" if nxt_rank else "MAX RANK REACHED"
        draw.text((530, 81), rank_lbl, fill=(245, 185, 66, 255), font=self._font(10, True), anchor="lm")

        # Wanted Stars top-right
        draw.text((W - 165, 28), "WANTED LEVEL", fill=(165, 175, 200, 255), font=self._font(11, True))
        self._draw_stars(draw, W - 152, 56, p.get("heat", 0.0))

        # Left column: Wallet & Offline Vault
        self._draw_gta_panel(canvas, (18, 100, 445, 285), radius=14, top_rgb=(20, 46, 78), mid_rgb=(18, 42, 74), bottom_rgb=(4, 34, 72), outline=(0, 168, 255, 170))
        draw.text((34, 114), "LIQUID ASSETS & PASSIVE RATE", fill=(0, 212, 255, 255), font=self._font(13, True))
        draw.text((34, 138), fmt_money(p["cash"]), fill=(88, 235, 145, 255), font=self._font(30, True))
        draw.text(
            (34, 176),
            f"+{fmt_money(stats['cash_hr'])}/hr   |   Scrap: {fmt_num(p['scrap'])} (+{fmt_num(stats['scrap_hr'])}/hr)   |   Ammo: {fmt_num(p['ammo'])} (+{fmt_num(stats['ammo_hr'])}/hr)",
            fill=(195, 205, 225, 255),
            font=self._font(12, False),
        )

        # Offline Safe Box inside Left Column
        self._draw_gta_panel(canvas, (32, 204, 431, 271), radius=10, top_rgb=(62, 42, 64), mid_rgb=(38, 38, 70), bottom_rgb=(6, 40, 84), outline=(244, 175, 194, 185))
        draw.text((44, 214), "OFFLINE SAFE (READY TO COLLECT)", fill=(245, 185, 66, 255), font=self._font(11, True))
        draw.text(
            (44, 236),
            f"{fmt_money(p['vault_cash'])}   •   {fmt_num(p['vault_scrap'])} Scrap   •   {fmt_num(p['vault_ammo'])} Ammo",
            fill=(255, 255, 255, 255),
            font=self._font(16, True),
        )

        # Bottom-Left: Active Heist Status
        self._draw_gta_panel(canvas, (18, 298, 445, 462), radius=14, top_rgb=(66, 36, 58), mid_rgb=(42, 34, 66), bottom_rgb=(6, 36, 78), outline=(241, 149, 172, 175))
        draw.text((34, 312), "BACKGROUND HEIST CONTRACT", fill=(255, 92, 155, 255), font=self._font(13, True))
        active = p.get("active_heist")
        if active and active["id"] in HEIST_MAP:
            h = HEIST_MAP[active["id"]]
            now = time.time()
            start_t = float(active["start_time"])
            end_t = float(active["end_time"])
            pct = min(1.0, max(0.0, (now - start_t) / max(1.0, end_t - start_t)))
            rem = max(0.0, end_t - now)
            appr = HEIST_APPROACHES.get(active.get("approach", "standard"), HEIST_APPROACHES["standard"])
            ev_eff = heist_event_effect(active)
            title = h["name"] if appr is HEIST_APPROACHES["standard"] else f"{h['name']} · {appr['name']}"
            draw.text((34, 338), title[:44], fill=(255, 255, 255, 255), font=self._font(18, True))
            est = h["cash"] * stats["heist_payout_mult"] * appr["payout"] * max(0.10, 1.0 + ev_eff["payout"])
            draw.text(
                (34, 365),
                f"Est. Payout: {fmt_money(est)}   |   Time Left: {fmt_duration(rem)}",
                fill=(185, 195, 215, 255),
                font=self._font(13, False),
            )
            # Progress bar
            bx1, by1, bx2, by2 = 34, 398, 428, 420
            draw.rounded_rectangle([bx1, by1, bx2, by2], radius=8, fill=(40, 46, 66, 255))
            fill_w = int((bx2 - bx1) * pct)
            if fill_w > 6:
                draw.rounded_rectangle([bx1, by1, bx1 + fill_w, by2], radius=8, fill=(255, 92, 155, 255))
            draw.text((231, 409), f"{int(pct * 100)}%", fill=(255, 255, 255, 255), font=self._font(12, True), anchor="mm")
            draw.text(
                (34, 432),
                f"Heists Completed: {p.get('heists_completed', 0)}   |   Hired Crew: {len(p.get('specialists', []))}/{len(SPECIALISTS)}",
                fill=(145, 156, 180, 255),
                font=self._font(12, False),
            )
        else:
            draw.text((34, 342), "No Active Crew Operation", fill=(210, 215, 230, 255), font=self._font(17, True))
            draw.text(
                (34, 370),
                f"Dispatch your crew on a {int(HEIST_MIN_HOURS)}h–{int(HEIST_MAX_HOURS)}h heist before logging off.",
                fill=(150, 160, 185, 255),
                font=self._font(13, False),
            )
            draw.text(
                (34, 425),
                f"Total Heists Completed: {p.get('heists_completed', 0)}   |   Specialists Hired: {len(p.get('specialists', []))}/{len(SPECIALISTS)}",
                fill=(145, 156, 180, 255),
                font=self._font(12, False),
            )

        # Right Column: Garage Showcase + Armory Showcase
        veh = VEHICLE_MAP.get(p["equipped_vehicle"], VEHICLES[0])
        wep = WEAPON_MAP.get(p["equipped_weapon"], WEAPONS[0])
        v_lv = min(MAX_GEAR_UPGRADE, int(p.get("vehicle_upgrades", {}).get(veh["id"], 0)))
        w_lv = min(MAX_GEAR_UPGRADE, int(p.get("weapon_upgrades", {}).get(wep["id"], 0)))

        veh_sprite, wep_sprite = await asyncio.gather(
            self.get_sprite(session, "vehicle", veh["id"], (390, 155)),
            self.get_sprite(session, "weapon", wep["id"], (340, 82)),
        )

        # Garage Card (Top Right)
        self._draw_gta_panel(canvas, (460, 100, W - 18, 315), radius=14, top_rgb=(8, 56, 98), mid_rgb=(18, 44, 80), bottom_rgb=(38, 34, 66), outline=(0, 168, 255, 185))
        draw.text((476, 112), f"GARAGE • {veh['name'].upper()} (+{v_lv}/{MAX_GEAR_UPGRADE})", fill=(0, 212, 255, 255), font=self._font(13, True))
        veh_cp = round(float(stats["speed"]) + float(stats["armor"]))
        draw.text(
            (476, 132),
            f"Tier: {veh['tier']}  |  Crew Power: +{veh_cp}  |  Spd {round(stats['speed'])} / Arm {round(stats['armor'])}",
            fill=(165, 175, 200, 255),
            font=self._font(12, False),
        )
        vx = 460 + ((W - 18 - 460) - veh_sprite.width) // 2
        vy = 152 + (155 - veh_sprite.height) // 2
        canvas.alpha_composite(veh_sprite, (vx, vy))

        # Armory Card (Bottom Right)
        self._draw_gta_panel(canvas, (460, 328, W - 18, 462), radius=14, top_rgb=(54, 38, 68), mid_rgb=(28, 38, 72), bottom_rgb=(4, 38, 82), outline=(178, 139, 192, 180))
        draw.text((476, 340), f"ARMORY • {wep['name'].upper()} (+{w_lv}/{MAX_GEAR_UPGRADE})", fill=(245, 185, 66, 255), font=self._font(13, True))
        draw.text(
            (476, 360),
            f"Class: {wep['tier']}  |  Firepower: {stats['firepower']}",
            fill=(165, 175, 200, 255),
            font=self._font(12, False),
        )
        wx = 460 + ((W - 18 - 460) - wep_sprite.width) // 2
        wy = 376 + (80 - wep_sprite.height) // 2
        canvas.alpha_composite(wep_sprite, (wx, wy))

        buf = io.BytesIO()
        canvas.save(buf, format="PNG")
        buf.seek(0)
        return buf

    def render_convoy_bar(self, hp: float, max_hp: float, escort: bool) -> io.BytesIO:
        W, H = 640, 64
        canvas = Image.new("RGBA", (W, H), (6, 18, 36, 255))
        self._draw_gta_panel(canvas, (2, 2, W - 2, H - 2), radius=12, outline=(245, 185, 66, 200))
        draw = ImageDraw.Draw(canvas)
        pct = max(0.0, min(1.0, float(hp) / max(1.0, float(max_hp))))
        bx1, by1, bx2, by2 = 16, 30, W - 16, 50
        draw.rounded_rectangle([bx1, by1, bx2, by2], radius=8, fill=(40, 46, 66, 255))
        fill_w = int((bx2 - bx1) * pct)
        color = (88, 235, 145, 255) if pct > 0.5 else ((245, 185, 66, 255) if pct > 0.2 else (255, 72, 72, 255))
        if fill_w > 8:
            draw.rounded_rectangle([bx1, by1, bx1 + fill_w, by2], radius=8, fill=color)
        label = f"ARMOR {int(hp):,} / {int(max_hp):,}  ({int(round(pct * 100))}%)"
        draw.text((16, 9), label, fill=(255, 255, 255, 255), font=self._font(14, True))
        if escort:
            draw.text((W - 16, 9), "ESCORT ACTIVE", fill=(255, 92, 155, 255), font=self._font(14, True), anchor="ra")
        buf = io.BytesIO()
        canvas.save(buf, format="PNG")
        buf.seek(0)
        return buf

    def render_stock_chart(self, sym: str, points: List[float]) -> io.BytesIO:
        W, H = 720, 300
        canvas = Image.new("RGBA", (W, H), (6, 18, 36, 255))
        self._draw_gta_panel(canvas, (2, 2, W - 2, H - 2), radius=14)
        draw = ImageDraw.Draw(canvas)
        lo, hi = min(points), max(points)
        span = max(1e-9, hi - lo)
        x1, y1, x2, y2 = 70, 46, W - 24, H - 34
        for k in range(5):
            gy = y1 + (y2 - y1) * k / 4
            draw.line([(x1, gy), (x2, gy)], fill=(60, 70, 96, 255), width=1)
            val = hi - span * k / 4
            draw.text((x1 - 8, gy), fmt_money(val), fill=(150, 160, 185, 255), font=self._font(10, False), anchor="rm")
        pts = []
        for i, v in enumerate(points):
            px = x1 + (x2 - x1) * i / max(1, len(points) - 1)
            py = y2 - (y2 - y1) * (v - lo) / span
            pts.append((px, py))
        up = points[-1] >= points[0]
        draw.line(pts, fill=(88, 235, 145, 255) if up else (255, 72, 72, 255), width=3)
        change = (points[-1] / max(1e-9, points[0]) - 1.0) * 100
        draw.text((24, 14), f"{sym} · last 24h", fill=(255, 255, 255, 255), font=self._font(16, True))
        draw.text((W - 24, 14), f"{fmt_money(points[-1])}  ({change:+.1f}%)",
                  fill=(88, 235, 145, 255) if up else (255, 72, 72, 255), font=self._font(16, True), anchor="ra")
        draw.text((x1, H - 18), "24h ago", fill=(150, 160, 185, 255), font=self._font(10, False), anchor="lm")
        draw.text((x2, H - 18), "now", fill=(150, 160, 185, 255), font=self._font(10, False), anchor="rm")
        buf = io.BytesIO()
        canvas.save(buf, format="PNG")
        buf.seek(0)
        return buf

    async def render_showcase_card(
        self,
        session: aiohttp.ClientSession,
        kind: str,
        item: Dict[str, Any],
        owned: bool,
        equipped: bool,
        upg_lv: int,
    ) -> io.BytesIO:
        W, H = 760, 300
        canvas = Image.new("RGBA", (W, H), (6, 18, 36, 255))
        draw = ImageDraw.Draw(canvas)
        border = (88, 235, 145, 255) if equipped else ((0, 212, 255, 200) if owned else (60, 68, 92, 255))
        self._draw_gta_panel(canvas, (10, 10, W - 10, H - 10), radius=16, top_rgb=(56, 38, 66), mid_rgb=(24, 40, 76), bottom_rgb=(4, 38, 84), outline=border, width=2)

        sprite = await self.get_sprite(session, kind, item["id"], (380, 210))
        sx = 28 + (380 - sprite.width) // 2
        sy = 45 + (210 - sprite.height) // 2
        canvas.alpha_composite(sprite, (sx, sy))

        # Right side specs
        rx = 430
        status = "EQUIPPED" if equipped else ("OWNED" if owned else "LOCKED")
        status_col = (88, 235, 145, 255) if equipped else ((0, 212, 255, 255) if owned else (245, 185, 66, 255))
        draw.text((rx, 32), f"{item['tier'].upper()}  •  {status}", fill=status_col, font=self._font(13, True))
        draw.text((rx, 58), item["name"], fill=(255, 255, 255, 255), font=self._font(22, True))

        if kind == "vehicle":
            spd = round(item["speed"] * (1 + 0.12 * upg_lv))
            arm = round(item["armor"] * (1 + 0.12 * upg_lv))
            veh_cp = round(spd + arm)
            inc = round(item["income_bonus"] * (1 + 0.02 * upg_lv) * 100)
            lines = [
                f"Crew Power: +{veh_cp} (Spd {spd} + Arm {arm})",
                f"Upgrade Tier: +{min(MAX_GEAR_UPGRADE, int(upg_lv))}/{MAX_GEAR_UPGRADE}",
                f"Passive Cash Bonus: +{inc}%",
                f"Purchase Price: {fmt_money(item['cost'])}",
            ]
        else:
            fp = round(item["firepower"] * (1 + 0.15 * upg_lv))
            hb = round(item["heist_bonus"] * (1 + 0.03 * upg_lv) * 100)
            lines = [
                f"Upgrade Tier: +{min(MAX_GEAR_UPGRADE, int(upg_lv))}/{MAX_GEAR_UPGRADE}",
                f"Crew Firepower: {fp}",
                f"Heist Payout Bonus: +{hb}%",
                f"Purchase Price: {fmt_money(item['cost'])}",
            ]

        for idx, line in enumerate(lines):
            draw.text((rx, 102 + idx * 30), line, fill=(195, 205, 225, 255), font=self._font(15, False))

        buf = io.BytesIO()
        canvas.save(buf, format="PNG")
        buf.seek(0)
        return buf


# =====================================================================
# INTERACTIVE DISCORD UI VIEWS (PERSISTENT / LONG-LIVED DASHBOARD)
# =====================================================================

class FrontSelect(discord.ui.Select):
    def __init__(self, view_ref: "ViceDashboardView", p: Dict[str, Any]):
        self.view_ref = view_ref
        stats = compute_stats(p)
        max_mode = getattr(view_ref, "front_mode", "one") == "max"
        cash = float(p.get("cash", 0.0))
        options = []
        for f in FRONTS:
            lv = min(MAX_FRONT_LEVEL, int(p.get("fronts", {}).get(f["id"], 0)))
            if lv >= MAX_FRONT_LEVEL:
                options.append(
                    discord.SelectOption(
                        label=f"{f['name']} (Lvl {lv}/{MAX_FRONT_LEVEL} MAX)"[:100],
                        value=f["id"],
                        description=f"Max level reached ({MAX_FRONT_LEVEL}/{MAX_FRONT_LEVEL})"[:100],
                    )
                )
                continue

            nxt = lv + 1
            cost = front_upgrade_cost(f["id"], lv)

            # Exact gain: simulate the empire with this front one level higher
            sim = dict(p)
            sim["fronts"] = dict(p.get("fronts", {}))
            sim["fronts"][f["id"]] = nxt
            nxt_stats = compute_stats(sim)
            gain_cash = nxt_stats["cash_hr"] - stats["cash_hr"]

            extras = [f"+{fmt_money(gain_cash)}/hr"]
            if f["scrap_hr"] > 0:
                extras.append(f"+{fmt_num(nxt_stats['scrap_hr'] - stats['scrap_hr'])} Scrap/hr")
            if f["ammo_hr"] > 0:
                extras.append(f"+{fmt_num(nxt_stats['ammo_hr'] - stats['ammo_hr'])} Ammo/hr")
            if f["global_mult_per_lv"] > 0:
                extras.append(f"+{int(round(f['global_mult_per_lv'] * 100))}% Global")

            desc = f"Cost: {fmt_money(cost)} | Gain: {', '.join(extras)}"
            if max_mode:
                _, m_cost, m_n = plan_front_max(p.get("fronts", {}), cash, f["id"])
                desc = (f"MAX: +{m_n} lv → Lvl {lv + m_n} for {fmt_money(m_cost)}" if m_n
                        else f"MAX: can't afford Lvl {nxt} yet ({fmt_money(cost)})")
            options.append(
                discord.SelectOption(
                    label=f"{f['name']} (Lvl {lv}/{MAX_FRONT_LEVEL})"[:100],
                    value=f["id"],
                    description=desc[:100],
                )
            )
        placeholder = ("⏫ MAX mode: pick a Front to buy as many levels as you can afford..." if max_mode
                       else "Select a Criminal Front to Buy / Upgrade (+1 level)...")
        super().__init__(placeholder=placeholder, options=options, row=2)

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.view_ref.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own empire dashboard.", ephemeral=True)
        fid = self.values[0]
        if getattr(self.view_ref, "front_mode", "one") == "max":
            await self.view_ref.cog.upgrade_front_max(interaction, self.view_ref, fid)
        else:
            await self.view_ref.cog.upgrade_front(interaction, self.view_ref, fid)


class VehicleSelect(discord.ui.Select):
    def __init__(self, view_ref: "ViceDashboardView", p: Dict[str, Any]):
        self.view_ref = view_ref
        options = []
        owned = set(p.get("owned_vehicles", []))
        eq = p.get("equipped_vehicle")
        for v in VEHICLES:
            tag = "Equipped" if v["id"] == eq else ("Owned" if v["id"] in owned else fmt_money(v["cost"]))
            options.append(
                discord.SelectOption(
                    label=f"{v['name']} [{tag}]",
                    value=v["id"],
                    description=f"Speed {v['speed']} | Armor {v['armor']} | +{int(v['income_bonus']*100)}% Cash",
                )
            )
        super().__init__(placeholder="Inspect / Buy / Equip GTA Vehicle...", options=options, row=2)

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.view_ref.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own empire dashboard.", ephemeral=True)
        self.view_ref.selected_vehicle = self.values[0]
        await self.view_ref.refresh(interaction, note=f"Selected **{VEHICLE_MAP[self.values[0]]['name']}**.")


class WeaponSelect(discord.ui.Select):
    def __init__(self, view_ref: "ViceDashboardView", p: Dict[str, Any]):
        self.view_ref = view_ref
        options = []
        owned = set(p.get("owned_weapons", []))
        eq = p.get("equipped_weapon")
        for w in WEAPONS:
            tag = "Equipped" if w["id"] == eq else ("Owned" if w["id"] in owned else fmt_money(w["cost"]))
            options.append(
                discord.SelectOption(
                    label=f"{w['name']} [{tag}]",
                    value=w["id"],
                    description=f"Firepower {w['firepower']} | +{int(w['heist_bonus']*100)}% Heist Loot",
                )
            )
        super().__init__(placeholder="Inspect / Buy / Equip GTA Weapon...", options=options, row=2)

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.view_ref.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own empire dashboard.", ephemeral=True)
        self.view_ref.selected_weapon = self.values[0]
        await self.view_ref.refresh(interaction, note=f"Selected **{WEAPON_MAP[self.values[0]]['name']}**.")


class HeistSelect(discord.ui.Select):
    def __init__(self, view_ref: "ViceDashboardView", stats: Dict[str, float], approach: str = "standard"):
        self.view_ref = view_ref
        appr = HEIST_APPROACHES.get(approach, HEIST_APPROACHES["standard"])
        options = []
        cur_power = stats["crew_power"]
        for h in HEISTS:
            dur = fmt_duration(h["hours"] * 3600 * stats["heist_time_mult"] * appr["time"])
            est_cash = fmt_money(h["cash"] * stats["heist_payout_mult"] * appr["payout"])
            chance = int(round(heist_final_chance(stats, h, approach) * 100))
            options.append(
                discord.SelectOption(
                    label=f"{h['name']} ({dur}) — {chance}% Success"[:100],
                    value=h["id"],
                    description=f"Est. {est_cash} | Success: {chance}% (Power {cur_power}/{h['req_power']})"[:100],
                )
            )
        super().__init__(placeholder=f"Dispatch Crew on Background Heist ({appr['emoji']} {appr['name']})..."[:150], options=options, row=2)

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.view_ref.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own empire dashboard.", ephemeral=True)
        await self.view_ref.cog.start_heist(interaction, self.view_ref, self.values[0])


class SpecialistSelect(discord.ui.Select):
    def __init__(self, view_ref: "ViceDashboardView", p: Dict[str, Any]):
        self.view_ref = view_ref
        hired = set(p.get("specialists", []))
        options = []
        for s in SPECIALISTS:
            status = "HIRED" if s["id"] in hired else fmt_money(s["cost"])
            options.append(
                discord.SelectOption(
                    label=f"{s['name']} — {s['role']} [{status}]",
                    value=s["id"],
                    description=s["desc"][:95],
                )
            )
        super().__init__(placeholder="Recruit Permanent Crew Specialist...", options=options, row=3)

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.view_ref.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own empire dashboard.", ephemeral=True)
        await self.view_ref.cog.hire_specialist(interaction, self.view_ref, self.values[0])


class ViceDashboardView(discord.ui.View):
    def __init__(self, cog: "ViceSyndicate", author: discord.abc.User, p: Dict[str, Any]):
        super().__init__(timeout=600)
        self.cog = cog
        self.author = author
        self.author_id = author.id
        self.tab = "empire"
        self.selected_vehicle = p.get("equipped_vehicle", "blista")
        self.selected_weapon = p.get("equipped_weapon", "weapon_pistol")
        self.heist_approach = "standard"
        self.front_mode = "one"  # "one" = select buys +1 level, "max" = select buys every affordable level
        self.message: Optional[discord.Message] = None
        self._rebuild_items(p)

    def _rebuild_items(self, p: Dict[str, Any]):
        self.clear_items()
        stats = compute_stats(p)

        # Row 0: Navigation & Primary Idle Collect Button
        btn_collect = discord.ui.Button(
            label=fmt_money(p["vault_cash"]),
            style=discord.ButtonStyle.success,
            row=0,
        )
        btn_collect.callback = self._on_collect
        self.add_item(btn_collect)

        for tab_id, label in [
            ("empire", "Empire"),
            ("fronts", "Fronts"),
            ("garage", "Garage"),
            ("armory", "Armory"),
            ("ops", "Ops"),
        ]:
            b = discord.ui.Button(
                label=label,
                style=discord.ButtonStyle.primary if self.tab == tab_id else discord.ButtonStyle.secondary,
                row=1 if tab_id in ("garage", "armory", "ops") else 0,
            )
            b.callback = self._make_tab_cb(tab_id)
            self.add_item(b)

        # Tab-specific controls
        if self.tab == "empire":
            if not approach_available(self.heist_approach, p.get("specialists", [])):
                self.heist_approach = "standard"
            self.add_item(HeistSelect(self, stats, self.heist_approach))
            self.add_item(SpecialistSelect(self, p))

            btn_launder = discord.ui.Button(
                label=f"Bribe Cops (-1★: {fmt_money(max(500, stats['cash_hr'] * 0.25))})",
                style=discord.ButtonStyle.secondary,
                row=4,
            )
            btn_launder.callback = self._on_bribe
            self.add_item(btn_launder)

            btn_turf = discord.ui.Button(label="Server Turf Ranks", style=discord.ButtonStyle.secondary, row=4)
            btn_turf.callback = self._on_leaderboard
            self.add_item(btn_turf)

            btn_prestige = discord.ui.Button(label="Kingpin Prestige", style=discord.ButtonStyle.danger, row=4)
            btn_prestige.callback = self._on_prestige
            self.add_item(btn_prestige)

            appr = HEIST_APPROACHES[self.heist_approach]
            btn_appr = discord.ui.Button(label=f"Approach: {appr['name']}", emoji=appr["emoji"], style=discord.ButtonStyle.primary, row=4)
            btn_appr.callback = self._on_cycle_approach
            self.add_item(btn_appr)

            active = p.get("active_heist")
            ev = active.get("event") if isinstance(active, dict) else None
            if isinstance(ev, dict) and not ev.get("choice") and time.time() >= float(ev.get("at", 0)) and ev.get("id") in HEIST_EVENTS:
                btn_ev = discord.ui.Button(label="Heist Event!", emoji="⚠️", style=discord.ButtonStyle.danger, row=4)
                btn_ev.callback = self._on_heist_event
                self.add_item(btn_ev)

        elif self.tab == "fronts":
            self.add_item(FrontSelect(self, p))
            btn_buy5 = discord.ui.Button(label="+1 Cheapest Front", style=discord.ButtonStyle.primary, row=3)
            btn_buy5.callback = self._on_upgrade_cheapest
            self.add_item(btn_buy5)

            _, all_cost, all_n = plan_front_max(p.get("fronts", {}), float(p.get("cash", 0.0)))
            btn_all = discord.ui.Button(
                label=(f"Max Upgrade All (+{all_n} lv, {fmt_money(all_cost)})" if all_n else "Max Upgrade All (not enough cash)")[:80],
                emoji="⏫", style=discord.ButtonStyle.success, row=3, disabled=all_n == 0,
            )
            btn_all.callback = self._on_front_max_all
            self.add_item(btn_all)

            btn_mode = discord.ui.Button(
                label="Select Mode: MAX levels" if self.front_mode == "max" else "Select Mode: +1 level",
                emoji="🔁", style=discord.ButtonStyle.secondary, row=3,
            )
            btn_mode.callback = self._on_toggle_front_mode
            self.add_item(btn_mode)

        elif self.tab == "garage":
            self.add_item(VehicleSelect(self, p))
            vid = self.selected_vehicle
            v = VEHICLE_MAP[vid]
            owned = vid in p.get("owned_vehicles", [])
            upg_lv = min(MAX_GEAR_UPGRADE, int(p.get("vehicle_upgrades", {}).get(vid, 0)))
            scrap_cost = 10 * (upg_lv + 1)

            if not owned:
                b_buy = discord.ui.Button(label=f"Buy {v['name']} ({fmt_money(v['cost'])})", style=discord.ButtonStyle.success, row=3)
                b_buy.callback = self._on_buy_or_equip_vehicle
                self.add_item(b_buy)
            else:
                if p.get("equipped_vehicle") != vid:
                    b_eq = discord.ui.Button(label=f"Set as Flagship Ride", style=discord.ButtonStyle.primary, row=3)
                    b_eq.callback = self._on_buy_or_equip_vehicle
                    self.add_item(b_eq)
                if upg_lv >= MAX_GEAR_UPGRADE:
                    b_upg = discord.ui.Button(
                        label=f"Tuned Max (+{MAX_GEAR_UPGRADE}/{MAX_GEAR_UPGRADE})",
                        style=discord.ButtonStyle.secondary,
                        disabled=True,
                        row=3,
                    )
                else:
                    b_upg = discord.ui.Button(
                        label=f"Tune Ride (+{upg_lv + 1}/{MAX_GEAR_UPGRADE}) [{scrap_cost} Scrap]",
                        style=discord.ButtonStyle.secondary,
                        row=3,
                    )
                    b_upg.callback = self._on_upgrade_vehicle
                self.add_item(b_upg)
                if upg_lv < MAX_GEAR_UPGRADE:
                    t_n, _, t_spent = plan_gear_max(upg_lv, float(p.get("scrap", 0.0)))
                    b_tmax = discord.ui.Button(
                        label=(f"Tune Max → +{upg_lv + t_n}/{MAX_GEAR_UPGRADE} [{t_spent} Scrap]" if t_n else "Tune Max (not enough Scrap)")[:80],
                        emoji="⏫", style=discord.ButtonStyle.success, row=3, disabled=t_n == 0,
                    )
                    b_tmax.callback = self._on_tune_max
                    self.add_item(b_tmax)
                if vid != "blista":
                    b_sell_v = discord.ui.Button(label="Sell Ride (50%)", style=discord.ButtonStyle.danger, row=3)
                    b_sell_v.callback = self._on_sell_vehicle
                    self.add_item(b_sell_v)

        elif self.tab == "armory":
            self.add_item(WeaponSelect(self, p))
            wid = self.selected_weapon
            w = WEAPON_MAP[wid]
            owned = wid in p.get("owned_weapons", [])
            upg_lv = min(MAX_GEAR_UPGRADE, int(p.get("weapon_upgrades", {}).get(wid, 0)))
            ammo_cost = 10 * (upg_lv + 1)

            if not owned:
                b_buy = discord.ui.Button(label=f"Buy {w['name']} ({fmt_money(w['cost'])})", style=discord.ButtonStyle.success, row=3)
                b_buy.callback = self._on_buy_or_equip_weapon
                self.add_item(b_buy)

            else:
                if p.get("equipped_weapon") != wid:
                    b_eq = discord.ui.Button(label="Equip Loadout", style=discord.ButtonStyle.primary, row=3)
                    b_eq.callback = self._on_buy_or_equip_weapon
                    self.add_item(b_eq)
                if upg_lv >= MAX_GEAR_UPGRADE:
                    b_upg = discord.ui.Button(
                        label=f"Mk II Max (+{MAX_GEAR_UPGRADE}/{MAX_GEAR_UPGRADE})",
                        style=discord.ButtonStyle.secondary,
                        disabled=True,
                        row=3,
                    )
                else:
                    b_upg = discord.ui.Button(
                        label=f"Mk II Mod (+{upg_lv + 1}/{MAX_GEAR_UPGRADE}) [{ammo_cost} Ammo]",
                        style=discord.ButtonStyle.secondary,
                        row=3,
                    )
                    b_upg.callback = self._on_upgrade_weapon
                self.add_item(b_upg)
                if upg_lv < MAX_GEAR_UPGRADE:
                    m_n, _, m_spent = plan_gear_max(upg_lv, float(p.get("ammo", 0.0)))
                    b_mmax = discord.ui.Button(
                        label=(f"Mk II Max → +{upg_lv + m_n}/{MAX_GEAR_UPGRADE} [{m_spent} Ammo]" if m_n else "Mk II Max (not enough Ammo)")[:80],
                        emoji="⏫", style=discord.ButtonStyle.success, row=3, disabled=m_n == 0,
                    )
                    b_mmax.callback = self._on_mk2_max
                    self.add_item(b_mmax)
                if wid != "weapon_pistol":
                    b_sell_w = discord.ui.Button(label="Sell Gear (50%)", style=discord.ButtonStyle.danger, row=3)
                    b_sell_w.callback = self._on_sell_weapon
                    self.add_item(b_sell_w)

        elif self.tab == "ops":
            for lbl, sty, r, cb in [
                ("Overdrive (2x 2h)", discord.ButtonStyle.success, 2, self._on_ops_od),
                ("Heat Scrubber", discord.ButtonStyle.secondary, 2, self._on_ops_sc),
                ("BM: +10% Cash", discord.ButtonStyle.primary, 2, self._on_ops_bm),
                ("Buy 1 MAZE Share", discord.ButtonStyle.secondary, 2, self._on_ops_stock),
                ("Attack Convoy", discord.ButtonStyle.danger, 3, self._on_ops_atk),
                ("Smuggle Run", discord.ButtonStyle.success, 3, self._on_ops_run),
                ("Claim Contracts", discord.ButtonStyle.primary, 3, self._on_ops_clm),
                ("Lucky Wheel", discord.ButtonStyle.success, 3, self._on_ops_wheel),
                ("NPC Street Race", discord.ButtonStyle.secondary, 3, self._on_ops_race),
            ]:
                b = discord.ui.Button(label=lbl, style=sty, row=r)
                b.callback = cb
                self.add_item(b)

    def _make_tab_cb(self, tab_id: str):
        async def cb(interaction: discord.Interaction):
            if interaction.user.id != self.author_id:
                return await interaction.response.send_message("Run `.vs` to open your own empire dashboard.", ephemeral=True)
            self.tab = tab_id
            await self.refresh(interaction)
        return cb

    async def _on_collect(self, interaction: discord.Interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own empire dashboard.", ephemeral=True)
        await self.cog.collect_vault(interaction, self)

    async def _on_bribe(self, interaction: discord.Interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own empire dashboard.", ephemeral=True)
        await self.cog.bribe_cops(interaction, self)

    async def _on_leaderboard(self, interaction: discord.Interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own empire dashboard.", ephemeral=True)
        await self.cog.show_leaderboard(interaction)

    async def _on_prestige(self, interaction: discord.Interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own empire dashboard.", ephemeral=True)
        await self.cog.do_prestige(interaction, self)

    async def _on_upgrade_cheapest(self, interaction: discord.Interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own empire dashboard.", ephemeral=True)
        p = await self.cog.load_player(interaction.guild.id, interaction.user.id)
        upgradable = [
            f["id"]
            for f in FRONTS
            if int(p.get("fronts", {}).get(f["id"], 0)) < MAX_FRONT_LEVEL
        ]
        if not upgradable:
            return await interaction.response.send_message(
                f"All Criminal Fronts are already at the max level (**Lvl {MAX_FRONT_LEVEL}/{MAX_FRONT_LEVEL}**).",
                ephemeral=True,
            )
        best_fid = min(upgradable, key=lambda fid: front_upgrade_cost(fid, int(p.get("fronts", {}).get(fid, 0))))
        await self.cog.upgrade_front(interaction, self, best_fid)

    async def _on_front_max_all(self, interaction: discord.Interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own empire dashboard.", ephemeral=True)
        await self.cog.upgrade_front_max(interaction, self, None)

    async def _on_toggle_front_mode(self, interaction: discord.Interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own empire dashboard.", ephemeral=True)
        self.front_mode = "one" if self.front_mode == "max" else "max"
        note = ("🔁 Select mode: **MAX** — picking a Front now buys **every level you can afford** for it."
                if self.front_mode == "max" else "🔁 Select mode: **+1 level** per pick.")
        await self.refresh(interaction, note=note)

    async def _on_tune_max(self, interaction: discord.Interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own empire dashboard.", ephemeral=True)
        await self.cog.upgrade_gear_max(interaction, self, "vehicle")

    async def _on_mk2_max(self, interaction: discord.Interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own empire dashboard.", ephemeral=True)
        await self.cog.upgrade_gear_max(interaction, self, "weapon")

    async def _on_buy_or_equip_vehicle(self, interaction: discord.Interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own empire dashboard.", ephemeral=True)
        await self.cog.buy_or_equip_vehicle(interaction, self, self.selected_vehicle)

    async def _on_upgrade_vehicle(self, interaction: discord.Interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own empire dashboard.", ephemeral=True)
        await self.cog.upgrade_vehicle(interaction, self, self.selected_vehicle)

    async def _on_buy_or_equip_weapon(self, interaction: discord.Interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own empire dashboard.", ephemeral=True)
        await self.cog.buy_or_equip_weapon(interaction, self, self.selected_weapon)

    async def _on_upgrade_weapon(self, interaction: discord.Interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own empire dashboard.", ephemeral=True)
        await self.cog.upgrade_weapon(interaction, self, self.selected_weapon)

    async def refresh(self, interaction: discord.Interaction, note: str = ""):
        if not interaction.response.is_done():
            await interaction.response.defer()
        gid, uid = interaction.guild.id, interaction.user.id
        async with self.cog.player_lock(gid, uid):
            p, _ = await self.cog.tick_and_load(gid, uid)
            # Heist results finished during ANY action/command are shown here once
            heist_report = p.pop("pending_heist_report", None)
            queued = p.pop("pending_notes", None)
            if heist_report is not None or queued:
                await self.cog.save_player(gid, uid, p)
        if queued:
            note = "\n".join(list(queued) + ([note] if note else []))
        self._rebuild_items(p)
        embed, file = await self.cog.build_tab_payload(interaction.user, p, self.tab, self.selected_vehicle, self.selected_weapon, note, heist_report)
        if file:
            await interaction.edit_original_response(embed=embed, attachments=[file], view=self)
        else:
            await interaction.edit_original_response(embed=embed, attachments=[], view=self)

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        if self.message is not None:
            try:
                await self.message.edit(content="⌛ Dashboard expired — run `.vs` again to reopen it.", view=self)
            except Exception:
                pass

    async def _on_ops_od(self, interaction: discord.Interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own dashboard.", ephemeral=True)
        gid, uid = interaction.guild.id, interaction.user.id
        async with self.cog.player_lock(gid, uid):
            p, _ = await self.cog.tick_and_load(gid, uid)
            if float(p.get("scrap", 0.0)) < 250 or float(p.get("ammo", 0.0)) < 250:
                return await interaction.response.send_message("Need `250 Scrap` and `250 Ammo` for Overdrive.", ephemeral=True)
            p["scrap"] = float(p["scrap"]) - 250
            p["ammo"] = float(p["ammo"]) - 250
            p["overdrive_until"] = max(time.time(), float(p.get("overdrive_until", 0.0))) + 7200.0
            await self.cog.save_player(gid, uid, p)
        await self.refresh(interaction, note="Activated **2x Empire Overdrive** for 2 hours!")

    async def _on_ops_sc(self, interaction: discord.Interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own dashboard.", ephemeral=True)
        gid, uid = interaction.guild.id, interaction.user.id
        async with self.cog.player_lock(gid, uid):
            p, _ = await self.cog.tick_and_load(gid, uid)
            if float(p.get("scrap", 0.0)) < 50 or float(p.get("ammo", 0.0)) < 50:
                return await interaction.response.send_message("Need `50 Scrap` and `50 Ammo` for Heat Scrubber.", ephemeral=True)
            p["scrap"] = float(p["scrap"]) - 50
            p["ammo"] = float(p["ammo"]) - 50
            p["heat"] = 0.0
            await self.cog.save_player(gid, uid, p)
        await self.refresh(interaction, note="Wiped Wanted Heat to `0.0★`!")

    async def _on_ops_bm(self, interaction: discord.Interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own dashboard.", ephemeral=True)
        gid, uid = interaction.guild.id, interaction.user.id
        perk = BM_MAP["swiss_launder"]
        async with self.cog.player_lock(gid, uid):
            p, _ = await self.cog.tick_and_load(gid, uid)
            bm = p.setdefault("black_market", {})
            lv = int(bm.get("swiss_launder", 0))
            if lv >= perk["max_lv"]:
                return await interaction.response.send_message(
                    f"**{perk['name']}** is already maxed out (`Lvl {lv}/{perk['max_lv']}`)!", ephemeral=True
                )
            cost = perk["base_cost"] * (lv + 1)
            if int(p.get("gold_bars", 0)) < cost:
                return await interaction.response.send_message(f"Need `{cost}` Gold Bars for Swiss Laundering (you have `{int(p.get('gold_bars', 0))}`).", ephemeral=True)
            p["gold_bars"] = int(p["gold_bars"]) - cost
            bm["swiss_launder"] = lv + 1
            await self.cog.save_player(gid, uid, p)
        await self.refresh(interaction, note=f"Swiss Laundering upgraded to `Lvl {lv + 1}/{perk['max_lv']}` (+10% cash)!")

    async def _on_ops_stock(self, interaction: discord.Interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own dashboard.", ephemeral=True)
        gid, uid = interaction.guild.id, interaction.user.id
        async with self.cog.player_lock(gid, uid):
            p, _ = await self.cog.tick_and_load(gid, uid)
            prices, _ = await self.cog.get_stock_prices(gid)
            px = float(prices["MAZE"])
            held = int(p.get("stocks", {}).get("MAZE", 0))
            if (held + 1) * px > self.cog._position_cap(p):
                return await interaction.response.send_message("📛 MAZE position limit reached (grows with your income).", ephemeral=True)
            if float(p.get("cash", 0.0)) < px:
                return await interaction.response.send_message(f"Need `{fmt_money(px)}` for 1 `MAZE` share.", ephemeral=True)
            p["cash"] = float(p["cash"]) - px
            port = p.setdefault("stocks", {})
            port["MAZE"] = int(port.get("MAZE", 0)) + 1
            await self.cog.save_player(gid, uid, p)
        await self.refresh(interaction, note=f"Bought **1 MAZE** share for `{fmt_money(px)}`! (Sell with `.sellshares MAZE 1`)")

    async def _run_sub(self, interaction: discord.Interaction, fn):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own dashboard.", ephemeral=True)
        ctx = await self.cog.bot.get_context(interaction.message)
        ctx.author = interaction.user
        await interaction.response.defer()
        await fn(ctx)

    async def _on_ops_atk(self, interaction: discord.Interaction):
        await self._run_sub(interaction, self.cog.attack_convoy_cmd)

    async def _on_ops_wheel(self, interaction: discord.Interaction):
        await self._run_sub(interaction, self.cog.wheel_cmd)

    async def _on_ops_race(self, interaction: discord.Interaction):
        await self._run_sub(interaction, self.cog.race_cmd)

    async def _on_cycle_approach(self, interaction: discord.Interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own empire dashboard.", ephemeral=True)
        p = await self.cog.load_player(interaction.guild.id, interaction.user.id)
        specs = p.get("specialists", [])
        idx = APPROACH_ORDER.index(self.heist_approach) if self.heist_approach in APPROACH_ORDER else 0
        for step in range(1, len(APPROACH_ORDER) + 1):
            cand = APPROACH_ORDER[(idx + step) % len(APPROACH_ORDER)]
            if approach_available(cand, specs):
                self.heist_approach = cand
                break
        a = HEIST_APPROACHES[self.heist_approach]
        extra = "" if "lester" in specs else " (*The Big Con* unlocks with **Lester**.)"
        await self.refresh(interaction, note=f"Heist approach set to **{a['emoji']} {a['name']}** — {a['desc']}{extra}")

    async def _on_heist_event(self, interaction: discord.Interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own empire dashboard.", ephemeral=True)
        await self.cog.open_heist_event(interaction, interaction.guild.id)

    async def _on_ops_run(self, interaction: discord.Interaction):
        await self._run_sub(interaction, self.cog.smuggle_run_cmd)

    async def _on_ops_clm(self, interaction: discord.Interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own dashboard.", ephemeral=True)
        ctx = await self.cog.bot.get_context(interaction.message)
        ctx.author = interaction.user
        await interaction.response.defer()
        await self.cog.contracts_cmd(ctx, action="claim")

    async def _on_sell_vehicle(self, interaction: discord.Interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own dashboard.", ephemeral=True)
        vid = self.selected_vehicle
        if vid == "blista" or vid not in VEHICLE_MAP:
            return await interaction.response.send_message("Starter vehicles cannot be sold.", ephemeral=True)
        gid, uid = interaction.guild.id, interaction.user.id
        async with self.cog.player_lock(gid, uid):
            p, _ = await self.cog.tick_and_load(gid, uid)
            owned = list(p.get("owned_vehicles", []))
            if vid not in owned:
                return await interaction.response.send_message("You don't own that vehicle.", ephemeral=True)
            v = VEHICLE_MAP[vid]
            upg_lv = min(MAX_GEAR_UPGRADE, int(p.get("vehicle_upgrades", {}).get(vid, 0)))
            spent_scrap = sum(10 * i for i in range(1, upg_lv + 1))
            refund_cash = round(float(v["cost"]) * 0.5, 2)
            refund_scrap = round(spent_scrap * 0.5, 2)
            owned.remove(vid)
            if "blista" not in owned:
                owned.insert(0, "blista")
            p["owned_vehicles"] = owned
            p.get("vehicle_upgrades", {}).pop(vid, None)
            if p.get("equipped_vehicle") == vid:
                best_v = max(owned, key=lambda k: VEHICLE_MAP.get(k, VEHICLES[0])["speed"] + VEHICLE_MAP.get(k, VEHICLES[0])["armor"])
                p["equipped_vehicle"] = best_v
                self.selected_vehicle = best_v
            p["cash"] = float(p.get("cash", 0.0)) + refund_cash
            p["scrap"] = float(p.get("scrap", 0.0)) + refund_scrap
            await self.cog.save_player(gid, uid, p)
        await self.refresh(interaction, note=f"Sold **{v['name']}** for **+{fmt_money(refund_cash)}** & **+{fmt_num(refund_scrap)} Scrap** (50% recovery)!")

    async def _on_sell_weapon(self, interaction: discord.Interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Run `.vs` to open your own dashboard.", ephemeral=True)
        wid = self.selected_weapon
        if wid == "weapon_pistol" or wid not in WEAPON_MAP:
            return await interaction.response.send_message("Starter weapons cannot be sold.", ephemeral=True)
        gid, uid = interaction.guild.id, interaction.user.id
        async with self.cog.player_lock(gid, uid):
            p, _ = await self.cog.tick_and_load(gid, uid)
            owned = list(p.get("owned_weapons", []))
            if wid not in owned:
                return await interaction.response.send_message("You don't own that weapon.", ephemeral=True)
            w = WEAPON_MAP[wid]
            upg_lv = min(MAX_GEAR_UPGRADE, int(p.get("weapon_upgrades", {}).get(wid, 0)))
            spent_ammo = sum(10 * i for i in range(1, upg_lv + 1))
            refund_cash = round(float(w["cost"]) * 0.5, 2)
            refund_ammo = round(spent_ammo * 0.5, 2)
            owned.remove(wid)
            if "weapon_pistol" not in owned:
                owned.insert(0, "weapon_pistol")
            p["owned_weapons"] = owned
            p.get("weapon_upgrades", {}).pop(wid, None)
            if p.get("equipped_weapon") == wid:
                best_w = max(owned, key=lambda k: WEAPON_MAP.get(k, WEAPONS[0])["firepower"])
                p["equipped_weapon"] = best_w
                self.selected_weapon = best_w
            p["cash"] = float(p.get("cash", 0.0)) + refund_cash
            p["ammo"] = float(p.get("ammo", 0.0)) + refund_ammo
            await self.cog.save_player(gid, uid, p)
        await self.refresh(interaction, note=f"Sold **{w['name']}** for **+{fmt_money(refund_cash)}** & **+{fmt_num(refund_ammo)} Ammo** (50% recovery)!")



class DropChannelSelect(discord.ui.ChannelSelect):
    def __init__(self, view_ref: "ViceAdminView"):
        self.view_ref = view_ref
        super().__init__(
            placeholder="Select Channel for Contraband Drops...",
            channel_types=[discord.ChannelType.text, discord.ChannelType.news],
            min_values=1,
            max_values=1,
            row=0,
        )

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.view_ref.author_id:
            return await interaction.response.send_message("Only the admin who opened this panel can use it.", ephemeral=True)
        selected = self.values[0]
        await self.view_ref.cog.config.guild(interaction.guild).drop_channel_id.set(selected.id)
        await self.view_ref.refresh(interaction, note=f"Drop channel set to {selected.mention} (`{selected.id}`).")


class AdminCurrencyModal(discord.ui.Modal, title="Edit Player Currencies"):
    cash_in = discord.ui.TextInput(label="Liquid Cash ($)", required=False, placeholder="Leave blank to keep unchanged")
    lifetime_in = discord.ui.TextInput(label="Lifetime Cash ($)", required=False, placeholder="Leave blank to keep unchanged")
    scrap_in = discord.ui.TextInput(label="Scrap Parts", required=False, placeholder="Leave blank to keep unchanged")
    ammo_in = discord.ui.TextInput(label="Ammo Crates", required=False, placeholder="Leave blank to keep unchanged")
    gold_in = discord.ui.TextInput(label="Gold Bars", required=False, placeholder="Leave blank to keep unchanged")

    def __init__(self, view: "ViceAdminView", target: discord.abc.User):
        super().__init__()
        self.admin_view = view
        self.target = target

    async def on_submit(self, interaction: discord.Interaction):
        try:
            vals = {
                "cash": parse_admin_number(self.cash_in.value) if self.cash_in.value.strip() else None,
                "lifetime_cash": parse_admin_number(self.lifetime_in.value) if self.lifetime_in.value.strip() else None,
                "scrap": parse_admin_number(self.scrap_in.value) if self.scrap_in.value.strip() else None,
                "ammo": parse_admin_number(self.ammo_in.value) if self.ammo_in.value.strip() else None,
                "gold": parse_admin_number(self.gold_in.value) if self.gold_in.value.strip() else None,
            }
        except ValueError:
            return await interaction.response.send_message(
                "❌ Invalid number. Use plain numbers like `2500000` or `2,500,000` (no `$`, no `K/M/B`).", ephemeral=True
            )
        cog = self.admin_view.cog
        gid, tid = interaction.guild.id, self.target.id
        async with cog.player_lock(gid, tid):
            st, _ = await cog.tick_and_load(gid, tid)  # bank pending offline income first
            for key in ("cash", "lifetime_cash", "scrap", "ammo"):
                if vals[key] is not None:
                    st[key] = max(0.0, vals[key])
            if vals["gold"] is not None:
                st["gold_bars"] = max(0, int(vals["gold"]))
            await cog.save_player(gid, tid, st)
        await self.admin_view.refresh(interaction, note=f"Updated currencies for **{self.target.display_name}**.")


class AdminStateModal(discord.ui.Modal, title="Edit Prestige, Heat, Vault & Front Level"):
    prestige_in = discord.ui.TextInput(label="Prestige Level", required=False, placeholder="e.g. 1")
    heat_in = discord.ui.TextInput(label="Wanted Stars (0.0 to 5.0)", required=False, placeholder="e.g. 0")
    vault_in = discord.ui.TextInput(label="Safe Vault Cash ($)", required=False, placeholder="e.g. 0")
    front_lv_in = discord.ui.TextInput(label="Set ALL Fronts to Level (0-25)", required=False, placeholder="Leave blank to keep current fronts")

    def __init__(self, view: "ViceAdminView", target: discord.abc.User):
        super().__init__()
        self.admin_view = view
        self.target = target

    async def on_submit(self, interaction: discord.Interaction):
        try:
            prestige = parse_admin_number(self.prestige_in.value) if self.prestige_in.value.strip() else None
            heat = parse_admin_number(self.heat_in.value) if self.heat_in.value.strip() else None
            vault = parse_admin_number(self.vault_in.value) if self.vault_in.value.strip() else None
            front_lv = parse_admin_number(self.front_lv_in.value) if self.front_lv_in.value.strip() else None
        except ValueError:
            return await interaction.response.send_message(
                "❌ Invalid number. Use plain numbers like `3`, `2.5` or `1,000,000`.", ephemeral=True
            )
        cog = self.admin_view.cog
        gid, tid = interaction.guild.id, self.target.id
        async with cog.player_lock(gid, tid):
            st, _ = await cog.tick_and_load(gid, tid)  # bank pending offline income first
            if prestige is not None:
                st["prestige_level"] = max(0, int(prestige))
            if heat is not None:
                st["heat"] = min(5.0, max(0.0, heat))
            if vault is not None:
                st["vault_cash"] = max(0.0, vault)
            if front_lv is not None:
                flv = min(MAX_FRONT_LEVEL, max(0, int(front_lv)))
                st["fronts"] = {f["id"]: flv for f in FRONTS if flv > 0}
                if not st["fronts"]:
                    st["fronts"] = {"corner_store": 1}
            await cog.save_player(gid, tid, st)
        await self.admin_view.refresh(interaction, note=f"Updated state/fronts for **{self.target.display_name}**.")


class AdminTargetSelect(discord.ui.UserSelect):
    def __init__(self, admin_view: "ViceAdminView"):
        super().__init__(placeholder="Select ANY player to inspect & control...", min_values=1, max_values=1, row=1)
        self.admin_view = admin_view

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.admin_view.author_id:
            return await interaction.response.send_message("Only the admin who opened this panel can use it.", ephemeral=True)
        chosen = self.values[0]
        if chosen.bot:
            return await interaction.response.send_message("Bots don't have syndicate saves.", ephemeral=True)
        # Saves are keyed by ID, so uncached users / users who left still work
        self.admin_view.target_member = chosen
        await self.admin_view.refresh(interaction, note=f"Target locked: **{chosen.display_name}** (`{chosen.id}`)")


class ViceAdminView(discord.ui.View):
    def __init__(self, cog: "ViceSyndicate", author: discord.Member):
        super().__init__(timeout=600)
        self.cog = cog
        self.author_id = author.id
        self.target_member: discord.abc.User = author
        self.wipe_armed_at: float = 0.0
        self.message: Optional[discord.Message] = None
        self.add_item(DropChannelSelect(self))
        self.add_item(AdminTargetSelect(self))

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        if self.message is not None:
            try:
                await self.message.edit(content="⌛ Admin panel expired — run `.vs admin` again.", view=self)
            except Exception:
                pass

    async def build_embed(self, guild: discord.Guild, note: str = "") -> discord.Embed:
        gconf = self.cog.config.guild(guild)
        ch_id = await gconf.drop_channel_id()
        auto_on = await gconf.auto_drops()
        hh_end = float(await gconf.happy_hour_end())
        ch = guild.get_channel(int(ch_id)) if ch_id else None
        ch_display = f"{ch.mention}" if ch else (f"`{ch_id}` ⚠️ not found" if ch_id else "Not set")
        next_t = self.cog.next_drop_at.get(guild.id)
        sched_txt = f"<t:{int(next_t)}:R>" if (auto_on and next_t) else ("ON" if auto_on else "OFF")
        hh_txt = f"ACTIVE until <t:{int(hh_end)}:t>" if hh_end > time.time() else "Off"
        raids_txt = "ON" if await gconf.raids_enabled() else "OFF"

        t = self.target_member
        st = await self.cog.load_player(guild.id, t.id)
        stats = compute_stats(st)
        veh = VEHICLE_MAP.get(st.get("equipped_vehicle", "blista"), VEHICLES[0])
        wep = WEAPON_MAP.get(st.get("equipped_weapon", "weapon_pistol"), WEAPONS[0])
        v_lv = st.get("vehicle_upgrades", {}).get(veh["id"], 0)
        w_lv = st.get("weapon_upgrades", {}).get(wep["id"], 0)
        active_h = st.get("active_heist")
        if isinstance(active_h, dict):
            h_title = HEIST_MAP.get(active_h.get("id", ""), {}).get("name", "Active Heist")
            heist_str = f"{h_title} (<t:{int(float(active_h.get('end_time', 0)))}:R>)"
        else:
            heist_str = "None"
        fronts_owned = sum(1 for v in st.get("fronts", {}).values() if int(v) > 0)

        nl = chr(10)
        prefix = f"✅ {note}{nl}{nl}" if note else ""
        desc = nl.join([
            f"{prefix}**🌐 SERVER CONTROLS**",
            f"• **Drop Channel:** {ch_display} • **Auto-Drops (every 1h):** **{sched_txt}** • **Happy Hour:** {hh_txt} • **LSPD Raids:** **{raids_txt}**",
            "",
            f"**🎯 INSPECTING PLAYER: {t.display_name} (`{t.id}`)**",
            f"• **Rank:** `{get_rank_name(st.get('lifetime_cash', 0.0))}` • **Prestige Lv:** `{st.get('prestige_level', 0)}` • **Gold Bars:** `{st.get('gold_bars', 0)}`{' • 🎖️ Veteran' if st.get('veteran') else ''}",
            f"• **Cash:** `{fmt_money(st.get('cash', 0.0))}` • **Lifetime:** `{fmt_money(st.get('lifetime_cash', 0.0))}` • **Vault:** `{fmt_money(st.get('vault_cash', 0.0))}`",
            f"• **Scrap:** `{fmt_num(st.get('scrap', 0.0))}` • **Ammo:** `{fmt_num(st.get('ammo', 0.0))}` • **Heat:** `{float(st.get('heat', 0.0)):.2f}★`",
            f"• **Rates/hr:** `{fmt_money(stats['cash_hr'])}/hr` • `{fmt_num(stats['scrap_hr'])} Scrap/hr` • `{fmt_num(stats['ammo_hr'])} Ammo/hr`",
            f"• **Crew Power:** `{int(stats['crew_power']):,}` • **Ride:** `{veh['name']} (+{v_lv})` • **Weapon:** `{wep['name']} (+{w_lv})`",
            f"• **Fronts Active:** `{fronts_owned}/{len(FRONTS)}` • **Rides:** `{len(st.get('owned_vehicles', []))}/{len(VEHICLES)}` • **Weapons:** `{len(st.get('owned_weapons', []))}/{len(WEAPONS)}` • **Crew:** `{len(st.get('specialists', []))}/{len(SPECIALISTS)}`",
            f"• **Active Heist:** {heist_str}",
        ])
        return discord.Embed(
            title="🛠️ Vice Syndicate — Master Admin Control Center",
            description=desc,
            color=discord.Color.from_rgb(245, 185, 66),
        )

    async def refresh(self, interaction: discord.Interaction, note: str = ""):
        if not interaction.response.is_done():
            await interaction.response.defer()
        embed = await self.build_embed(interaction.guild, note=note)
        await interaction.edit_original_response(embed=embed, view=self)

    @discord.ui.button(label="Edit Currencies", style=discord.ButtonStyle.primary, row=2)
    async def btn_edit_curr(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Only the admin who opened this panel can use it.", ephemeral=True)
        await interaction.response.send_modal(AdminCurrencyModal(self, self.target_member))

    @discord.ui.button(label="Edit Prestige/Heat/Fronts", style=discord.ButtonStyle.primary, row=2)
    async def btn_edit_state(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Only the admin who opened this panel can use it.", ephemeral=True)
        await interaction.response.send_modal(AdminStateModal(self, self.target_member))

    @discord.ui.button(label="Unlock & Max All Gear", style=discord.ButtonStyle.success, row=2)
    async def btn_max_gear(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Only the admin who opened this panel can use it.", ephemeral=True)
        gid, tid = interaction.guild.id, self.target_member.id
        async with self.cog.player_lock(gid, tid):
            st, _ = await self.cog.tick_and_load(gid, tid)
            st["owned_vehicles"] = [v["id"] for v in VEHICLES]
            st["equipped_vehicle"] = VEHICLES[-1]["id"]
            st["vehicle_upgrades"] = {v["id"]: MAX_GEAR_UPGRADE for v in VEHICLES}
            st["owned_weapons"] = [w["id"] for w in WEAPONS]
            st["equipped_weapon"] = WEAPONS[-1]["id"]
            st["weapon_upgrades"] = {w["id"]: MAX_GEAR_UPGRADE for w in WEAPONS}
            st["specialists"] = [s["id"] for s in SPECIALISTS]
            await self.cog.save_player(gid, tid, st)
        await self.refresh(interaction, note=f"Unlocked & maxed all Rides, Weapons (+{MAX_GEAR_UPGRADE}), and Specialists for **{self.target_member.display_name}**!")

    @discord.ui.button(label="Clear Cooldowns & Finish Heist", style=discord.ButtonStyle.secondary, row=3)
    async def btn_clear_cd(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Only the admin who opened this panel can use it.", ephemeral=True)
        gid, tid = interaction.guild.id, self.target_member.id
        heist_txt = "no active heist"
        async with self.cog.player_lock(gid, tid):
            st, _ = await self.cog.tick_and_load(gid, tid)
            if st.get("active_heist"):
                # Force-finish: move the end time into the past, then let the normal tick resolve it
                st["active_heist"]["end_time"] = time.time() - 5.0
                await self.cog.save_player(gid, tid, st)
                st, report = await self.cog.tick_and_load(gid, tid)
                if report:
                    outcome = "succeeded" if report["success"] else "was blown"
                    heist_txt = f"heist **{report['name']}** {outcome} (+{fmt_money(report['cash'])} banked in Safe)"
            st["last_rob_at"] = 0.0
            st["last_run_at"] = 0.0
            st["heat"] = 0.0
            await self.cog.save_player(gid, tid, st)
        await self.refresh(interaction, note=f"Cleared `.rob`/`.run` cooldowns, wiped Wanted Heat, {heist_txt} for **{self.target_member.display_name}**!")

    @discord.ui.button(label="Toggle Auto-Drops", style=discord.ButtonStyle.secondary, row=3)
    async def btn_toggle_auto(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Only the admin who opened this panel can use it.", ephemeral=True)
        gconf = self.cog.config.guild(interaction.guild)
        cur = await gconf.auto_drops()
        await gconf.auto_drops.set(not cur)
        if not cur:
            self.cog.next_drop_at[interaction.guild.id] = time.time() + self.cog._random_drop_delay()
            self.cog.next_convoy_at.pop(interaction.guild.id, None)  # re-stagger 30m from the next drop
        await self.refresh(interaction, note=f"Auto-drops & Convoys {'enabled (every 1h, 30m apart)' if not cur else 'disabled'}.")

    @discord.ui.button(label="Spawn Drop / Convoy", style=discord.ButtonStyle.success, row=3)
    async def btn_spawn_events(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Only the admin who opened this panel can use it.", ephemeral=True)
        await interaction.response.defer()
        await self.cog._cleanup_expired_drops()
        prev = self.cog.active_drops.pop(interaction.guild.id, None)
        if prev and prev.get("claimed_by") is None:
            await self.cog._delete_drop_message(interaction.guild, prev)
        drop = self.cog._create_drop_payload(interaction.guild.id)
        self.cog.active_drops[interaction.guild.id] = drop
        await self.cog._post_drop_announcement(interaction.guild, drop, fallback_channel=interaction.channel)
        await self.cog._spawn_convoy_event(interaction.guild, fallback_channel=interaction.channel)
        await self.refresh(interaction, note="Deployed live Contraband Drop AND Armored Convoy Raid Boss!")

    @discord.ui.button(label="Happy Hour (2x 1h)", style=discord.ButtonStyle.primary, row=2)
    async def btn_happy_hour(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Only the admin who opened this panel can use it.", ephemeral=True)
        gconf = self.cog.config.guild(interaction.guild)
        now = time.time()
        hh_start = float(await gconf.happy_hour_start())
        hh_end = float(await gconf.happy_hour_end())
        if hh_end > now:
            # Already running: extend by 1h, keep the original start
            hh_end += 3600.0
        else:
            hh_start, hh_end = now, now + 3600.0
        await gconf.happy_hour_start.set(hh_start)
        await gconf.happy_hour_end.set(hh_end)
        await self.refresh(interaction, note=f"🎉 **SERVER HAPPY HOUR ACTIVE!** `2×` passive cash until <t:{int(hh_end)}:t>!")

    @discord.ui.button(label="Toggle LSPD Raids", style=discord.ButtonStyle.secondary, row=2)
    async def btn_toggle_raids(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Only the admin who opened this panel can use it.", ephemeral=True)
        gconf = self.cog.config.guild(interaction.guild)
        cur = await gconf.raids_enabled()
        await gconf.raids_enabled.set(not cur)
        await self.refresh(interaction, note=f"LSPD raids {'disabled' if cur else 'enabled'} for this server.")

    @discord.ui.button(label="Wipe Player Save", style=discord.ButtonStyle.danger, row=3)
    async def btn_wipe_player(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("Only the admin who opened this panel can use it.", ephemeral=True)
        now = time.time()
        if now - self.wipe_armed_at > 20.0:
            self.wipe_armed_at = now
            return await interaction.response.send_message(
                f"⚠️ Click **Wipe Player Save** again within 20s to completely reset **{self.target_member.display_name}** back to starter gear!",
                ephemeral=True,
            )
        self.wipe_armed_at = 0.0
        gid, tid = interaction.guild.id, self.target_member.id
        async with self.cog.player_lock(gid, tid):
            await self.cog.save_player(gid, tid, default_player())
        await self.refresh(interaction, note=f"Reset **{self.target_member.display_name}** to a fresh starter save.")


# =====================================================================
# 2.0 INTERACTIVE VIEWS (work in servers AND in DMs: they carry their own guild id)
# =====================================================================

def heist_event_embed(active: Dict[str, Any]) -> discord.Embed:
    ev = HEIST_EVENTS[active["event"]["id"]]
    h = HEIST_MAP.get(active.get("id"), {"name": "Heist"})
    lines = [ev["desc"], ""]
    for opt in ev["options"]:
        lines.append(f"{opt['emoji']} **{opt['label']}** — {opt['hint']}")
    lines += ["", f"⏳ Decide before the job ends <t:{int(float(active.get('end_time', 0)))}:R>. "
                  f"No answer = default `-5%` odds."]
    return discord.Embed(title=f"{ev['title']} — {h['name']}", description="\n".join(lines), color=discord.Color.from_rgb(255, 92, 155))


class HeistEventView(discord.ui.View):
    def __init__(self, cog: "ViceSyndicate", guild_id: int, user_id: int, end_key: float, event_id: str, timeout: float):
        super().__init__(timeout=max(30.0, min(float(timeout), 86400.0)))
        self.cog, self.guild_id, self.user_id, self.end_key, self.event_id = cog, guild_id, user_id, end_key, event_id
        for opt in HEIST_EVENTS[event_id]["options"]:
            b = discord.ui.Button(label=opt["label"][:80], emoji=opt["emoji"], style=discord.ButtonStyle.primary)
            b.callback = self._make_cb(opt["id"])
            self.add_item(b)

    def _make_cb(self, option_id: str):
        async def cb(interaction: discord.Interaction):
            if interaction.user.id != self.user_id:
                return await interaction.response.send_message("This isn't your heist.", ephemeral=True)
            await self.cog.answer_heist_event(interaction, self, option_id)
        return cb


class RaidView(discord.ui.View):
    def __init__(self, cog: "ViceSyndicate", guild_id: int, user_id: int, raid_id: str, timeout: float):
        super().__init__(timeout=max(10.0, float(timeout)))
        self.cog, self.guild_id, self.user_id, self.raid_id = cog, guild_id, user_id, raid_id
        self.message: Optional[discord.Message] = None
        for rid, r in RAID_ROUTES.items():
            b = discord.ui.Button(label=r["label"], emoji=r["emoji"], style=discord.ButtonStyle.danger)
            b.callback = self._make_cb(rid)
            self.add_item(b)

    def _make_cb(self, route: str):
        async def cb(interaction: discord.Interaction):
            if interaction.user.id != self.user_id:
                return await interaction.response.send_message("This raid isn't at your door.", ephemeral=True)
            text = await self.cog.resolve_raid(self.guild_id, self.user_id, self.raid_id, route)
            self.stop()
            for item in self.children:
                item.disabled = True
            await interaction.response.edit_message(
                embed=discord.Embed(title="🚨 LSPD RAID", description=text or "⏰ Too late — this raid was already resolved.",
                                    color=discord.Color.from_rgb(255, 72, 72)),
                view=self,
            )
        return cb

    async def on_timeout(self):
        text = await self.cog.resolve_raid(self.guild_id, self.user_id, self.raid_id, None)
        for item in self.children:
            item.disabled = True
        if self.message is not None:
            try:
                await self.message.edit(
                    embed=discord.Embed(title="🚨 LSPD RAID", description=text or "This raid was already resolved.",
                                        color=discord.Color.from_rgb(255, 72, 72)),
                    view=self,
                )
            except Exception:
                pass


class RobDefenseView(discord.ui.View):
    def __init__(self, victim_id: int, timeout: float = 90.0):
        super().__init__(timeout=timeout)
        self.victim_id = victim_id
        self.defended = False

    @discord.ui.button(label="Defend!", emoji="🛡️", style=discord.ButtonStyle.success)
    async def defend(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.victim_id:
            return await interaction.response.send_message("Only the target can defend their stash.", ephemeral=True)
        self.defended = True
        button.disabled = True
        await interaction.response.edit_message(view=self)
        self.stop()


class ChallengeView(discord.ui.View):
    """Accept / Decline prompt for races & coinflips."""

    def __init__(self, target_id: int, timeout: float = 60.0):
        super().__init__(timeout=timeout)
        self.target_id = target_id
        self.accepted: Optional[bool] = None

    async def _answer(self, interaction: discord.Interaction, ok: bool):
        if interaction.user.id != self.target_id:
            return await interaction.response.send_message("This challenge isn't for you.", ephemeral=True)
        self.accepted = ok
        for item in self.children:
            item.disabled = True
        await interaction.response.edit_message(view=self)
        self.stop()

    @discord.ui.button(label="Accept", emoji="✅", style=discord.ButtonStyle.success)
    async def accept(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._answer(interaction, True)

    @discord.ui.button(label="Decline", emoji="✖️", style=discord.ButtonStyle.secondary)
    async def decline(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._answer(interaction, False)


class RaceView(discord.ui.View):
    def __init__(self, race: Dict[str, Any]):
        super().__init__(timeout=120)
        self.race = race

    @discord.ui.button(label="NITRO", emoji="🔥", style=discord.ButtonStyle.danger)
    async def nitro(self, interaction: discord.Interaction, button: discord.ui.Button):
        racer = next((r for r in self.race["racers"] if r.get("uid") == interaction.user.id), None)
        if racer is None:
            return await interaction.response.send_message("You're not in this race.", ephemeral=True)
        if self.race.get("finished"):
            return await interaction.response.send_message("The race is already over!", ephemeral=True)
        if racer["nitro_used"]:
            return await interaction.response.send_message("You already burned your nitro!", ephemeral=True)
        racer["nitro_used"] = True
        boost = 22.0 if self.race.get("green") else 8.0
        racer["dist"] += boost
        racer["nitro_note"] = "🔥 perfect" if self.race.get("green") else "💨 early"
        await interaction.response.send_message(
            f"🔥 **NITRO!** +{int(boost)}% track {'(perfect timing!)' if self.race.get('green') else '(outside the green window)'}",
            ephemeral=True,
        )


class BlackjackView(discord.ui.View):
    def __init__(self, cog: "ViceSyndicate", game: Dict[str, Any]):
        super().__init__(timeout=120)
        self.cog, self.game = cog, game
        self.message: Optional[discord.Message] = None

    async def _guard(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.game["uid"]:
            await interaction.response.send_message("Sit at your own table: `.blackjack <bet>`.", ephemeral=True)
            return False
        if self.game.get("done"):
            await interaction.response.send_message("This hand is over.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Hit", emoji="🃏", style=discord.ButtonStyle.primary)
    async def hit(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self._guard(interaction):
            return
        await self.cog.blackjack_action(interaction, self, "hit")

    @discord.ui.button(label="Stand", emoji="✋", style=discord.ButtonStyle.secondary)
    async def stand(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self._guard(interaction):
            return
        await self.cog.blackjack_action(interaction, self, "stand")

    @discord.ui.button(label="Double", emoji="💰", style=discord.ButtonStyle.success)
    async def double(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self._guard(interaction):
            return
        await self.cog.blackjack_action(interaction, self, "double")

    async def on_timeout(self):
        if not self.game.get("done"):
            await self.cog.blackjack_action(None, self, "stand")


class CoopLobbyView(discord.ui.View):
    def __init__(self, cog: "ViceSyndicate", guild_id: int, lobby_id: str):
        super().__init__(timeout=COOP_LOBBY_SECONDS)
        self.cog, self.guild_id, self.lobby_id = cog, guild_id, lobby_id
        self.message: Optional[discord.Message] = None

    @discord.ui.button(label="Join Crew", emoji="🤝", style=discord.ButtonStyle.success)
    async def join(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.cog.coop_lobby_action(interaction, self, "join")

    @discord.ui.button(label="Leave", emoji="🚪", style=discord.ButtonStyle.secondary)
    async def leave(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.cog.coop_lobby_action(interaction, self, "leave")

    @discord.ui.button(label="Start Heist", emoji="🚀", style=discord.ButtonStyle.primary)
    async def start(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.cog.coop_lobby_action(interaction, self, "start")

    @discord.ui.button(label="Cancel", emoji="✖️", style=discord.ButtonStyle.danger)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.cog.coop_lobby_action(interaction, self, "cancel")

    async def on_timeout(self):
        await self.cog.coop_lobby_expire(self)


class ConvoyView(discord.ui.View):
    """Persistent (survives bot restarts): registered once with bot.add_view in cog_load."""

    def __init__(self, cog: "ViceSyndicate"):
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(label="Pistol", emoji="🔫", style=discord.ButtonStyle.secondary, custom_id="vs:convoy:pistol")
    async def pistol(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.cog.convoy_button(interaction, "pistol")

    @discord.ui.button(label="Sniper (25 Ammo)", emoji="🎯", style=discord.ButtonStyle.primary, custom_id="vs:convoy:sniper")
    async def sniper(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.cog.convoy_button(interaction, "sniper")

    @discord.ui.button(label="RPG (60 Ammo + 40 Scrap)", emoji="🚀", style=discord.ButtonStyle.danger, custom_id="vs:convoy:rpg")
    async def rpg(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.cog.convoy_button(interaction, "rpg")


class DropView(discord.ui.View):
    """Persistent claim button for contraband drops."""

    def __init__(self, cog: "ViceSyndicate"):
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(label="Claim Drop", emoji="📦", style=discord.ButtonStyle.success, custom_id="vs:drop:claim")
    async def claim(self, interaction: discord.Interaction, button: discord.ui.Button):
        drop = self.cog.active_drops.get(interaction.guild.id) if interaction.guild else None
        msg_id = getattr(getattr(interaction, "message", None), "id", None)
        stale = drop is not None and drop.get("message_id") and msg_id and int(drop["message_id"]) != int(msg_id)
        if not drop or stale or time.time() > float(drop.get("expires_at", 0)) or drop.get("claimed_by") is not None:
            return await interaction.response.send_message("This drop is gone — watch for the next one!", ephemeral=True)
        await self.cog.try_claim_drop(interaction.guild, interaction.user, interaction=interaction, drop_id=drop["id"])


class NotifyView(discord.ui.View):
    def __init__(self, cog: "ViceSyndicate", guild_id: int, user_id: int, settings: Dict[str, bool]):
        super().__init__(timeout=300)
        self.cog, self.guild_id, self.user_id, self.settings = cog, guild_id, user_id, dict(settings)
        self._build()

    def _build(self):
        self.clear_items()
        for idx, (key, label) in enumerate(NOTIFY_KEYS):
            on = bool(self.settings.get(key))
            b = discord.ui.Button(label=label[:80], emoji="✅" if on else "❌",
                                  style=discord.ButtonStyle.success if on else discord.ButtonStyle.secondary, row=idx // 2)
            b.callback = self._make_cb(key)
            self.add_item(b)

    def embed(self) -> discord.Embed:
        lines = ["Toggle which alerts the bot sends to your **DMs**. Raids & heist events can then be answered right from the DM.", ""]
        for key, label in NOTIFY_KEYS:
            lines.append(f"{'✅' if self.settings.get(key) else '❌'} {label}")
        return discord.Embed(title="🔔 Vice Syndicate — DM Notifications", description="\n".join(lines), color=discord.Color.blurple())

    def _make_cb(self, key: str):
        async def cb(interaction: discord.Interaction):
            if interaction.user.id != self.user_id:
                return await interaction.response.send_message("Run `.vs notify` for your own settings.", ephemeral=True)

            def patch(p):
                cur = p.setdefault("notify", {})
                cur[key] = not bool(cur.get(key))
                self.settings = dict(cur)
                return True

            await self.cog._patch_player(self.guild_id, self.user_id, patch)
            self._build()
            await interaction.response.edit_message(embed=self.embed(), view=self)
        return cb


class NewsView(discord.ui.View):
    def __init__(self, pages: Dict[str, List[Tuple[str, str]]], lang: str = "ro"):
        super().__init__(timeout=900)
        self.pages, self.lang, self.idx = pages, lang, 0

    def embed(self) -> discord.Embed:
        title, desc = self.pages[self.lang][self.idx]
        e = discord.Embed(title=title, description=desc, color=discord.Color.from_rgb(255, 75, 145))
        e.set_footer(text=f"Vice Syndicate 2.0 · {self.idx + 1}/{len(self.pages[self.lang])}")
        return e

    @discord.ui.button(emoji="◀️", style=discord.ButtonStyle.secondary)
    async def prev(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.idx = (self.idx - 1) % len(self.pages[self.lang])
        await interaction.response.edit_message(embed=self.embed(), view=self)

    @discord.ui.button(emoji="▶️", style=discord.ButtonStyle.secondary)
    async def nxt(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.idx = (self.idx + 1) % len(self.pages[self.lang])
        await interaction.response.edit_message(embed=self.embed(), view=self)

    @discord.ui.button(label="English / Română", emoji="🌐", style=discord.ButtonStyle.primary)
    async def lang_toggle(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.lang = "en" if self.lang == "ro" else "ro"
        self.idx = min(self.idx, len(self.pages[self.lang]) - 1)
        await interaction.response.edit_message(embed=self.embed(), view=self)


# =====================================================================
# .news PATCH NOTES (sent to DMs, RO / EN toggle)
# =====================================================================

NEWS_PAGES: Dict[str, List[Tuple[str, str]]] = {
    "ro": [
        ("🏁 SEZONUL 1 — Economie nouă",
         "**Economia a fost refăcută de la zero.** Gata cu quadrilioanele: vei vedea doar K / M / B.\n\n"
         "🔄 **Toată lumea pornește de la zero.** Cine a jucat înainte are tag-ul 🎖️ **VETERAN** (pe HUD, în clasament și la `.achievements`).\n\n"
         "👑 **Prestige Level** — fiecare Kingpin Prestige dă **+1 nivel** de bonus permanent la venit: +15%/nivel până la Lv10, "
         "+5%/nivel până la Lv50, apoi +1%. Cerința: **$5M × 2^nivel** (Lv5 $160M · Lv10 $5.12B · max $50B).\n"
         "🪙 **Gold Bars** sunt acum **doar monedă** pentru Black Market (nu mai dau venit). Primești la prestige (mai multe dacă depășești cerința), "
         "din drop-uri (5%), Lucky Wheel, streak-uri, convoy (top striker, min 2 atacatori, max 3/zi) și `.craft goldbar` (1/zi).\n\n"
         "🏭 **Fronts:** nivel maxim **25** (în loc de 100), cost +20% pe nivel, bonus ×1.25 la Lv10 și Lv25.\n"
         "🚗 Mașini, arme, heist-uri, teritorii, specialiști și bursă au **prețuri noi**, pe aceeași scară.\n"
         "🏴 **Swiss Laundering:** +10%/nivel (era +25%).\n"
         "🚛 **Convoy:** fiecare primește ~2h din **propriul** venit, nu mai depinde de cei bogați."),
        ("📰 Vice Syndicate 2.0 — Ce e nou",
         "Jocul a devenit mult mai interactiv. Pe scurt:\n\n"
         "🚨 **Raiduri LSPD** — Heat-ul are acum și riscuri\n"
         "🎭 **Heist-uri cu abordări**, **evenimente pe parcurs** și **heist-uri co-op**\n"
         "🏁 **Curse de stradă** cu NITRO (vs jucători sau NPC)\n"
         "🎰 **Cazino:** Lucky Wheel, Blackjack, Ruletă, Coinflip\n"
         "🛡️ **Rob cu apărare**, fereastră de **răzbunare** și **recompense (bounty)**\n"
         "🚛 **Convoy 2.0** — scalat, cu butoane și bară de HP live\n"
         "📦 **Drop-uri cu buton de claim** + șansă de **5% la +1 Gold Bar**\n"
         "📈 **Bursa reacționează la evenimente** + grafic de 24h\n"
         "📋 **3 contracte zilnice** + **streak**\n"
         "🔔 **Notificări în DM** · 🎯 **Obiective pe HUD**\n"
         "⏫ **Upgrade maxim dintr-un click** la fronts, mașini și arme\n\n"
         "Folosește ◀️ ▶️ ca să citești fiecare secțiune. 🌐 schimbă limba."),
        ("🚨 Raiduri LSPD & Heat",
         "Heat-ul (stelele) încă îți dă **+8% venit pe stea**, dar acum vine cu risc.\n\n"
         "• De la **3★** în sus poate veni un **raid LSPD**. Cu cât ai mai multe stele, cu atât e mai probabil (maxim unul la 3 ore).\n"
         "• Primești o alertă cu **3 rute de fugă**: 🕳️ Tunel · 🏢 Acoperiș · 🚗 Mașină. Ai **5 minute** să alegi.\n"
         "• Un mesaj de la scanner îți spune ce rută e **sigur greșită**. Cu **Imani** în crew afli exact ruta bună.\n"
         "• ✅ Rută bună → scapi și pierzi **1★**.\n"
         "• ❌ Rută greșită → poliția confiscă **15%** din Safe + cash.\n"
         "• ⏰ Fără răspuns → confiscă **25%**.\n"
         "• Pierderea e plafonată la **6 ore de venit**. Raidurile vin doar dacă ai jucat în ultimele 24h.\n\n"
         "💡 Pornește `.vs notify` → *LSPD raids* ca să primești alerta în DM și să fugi direct de acolo."),
        ("🎭 Heist-uri: abordări, evenimente, co-op",
         "**Abordare** — în `.vs` → Empire apasă butonul **Approach** ca să schimbi planul:\n"
         "🎯 Standard (fără modificări) · 🤫 Silent (+10% șanse, −15% plată, heat la jumătate) · "
         "💥 Aggressive (−10% șanse, +30% plată, +60% heat, 25% mai rapid) · "
         "🎭 Big Con (+5% șanse, +15% plată, −20% heat, 25% mai lent, necesită **Lester**).\n\n"
         "**Eveniment pe parcurs** — la jumătatea heist-ului apare o decizie (paznic, seif cu time-lock, scanner de poliție). "
         "Apasă **⚠️ Heist Event!** în `.vs` (sau răspunde în DM). Fiecare opțiune schimbă șansele, plata sau heat-ul, iar unele sunt pariuri. "
         "Dacă nu răspunzi, primești doar −5% șanse.\n\n"
         "**Co-op** — `.heist host <id>` deschide un lobby. Ceilalți apasă **Join** (2–4 jucători), iar host-ul apasă **Start**. "
         "Crew power-ul se adună, plata are bonus +15% pentru fiecare membru în plus și se împarte egal. "
         "Merge **în paralel** cu heist-ul tău solo. `.heist` arată lista, `.heist status` arată heist-ul tău co-op."),
        ("🏁 Curse & 🎰 Cazino",
         "**Curse de stradă**\n"
         "• `.race @jucător 100k` — provocare 1v1, câștigătorul ia tot potul.\n"
         "• `.race` sau `.race 50k` — cursă contra unui NPC (câștig ×1.9 din pariu; fără pariu primești o recompensă mică).\n"
         "• Contează viteza mașinii + tuning-ul. Fiecare are **un singur NITRO 🔥**: apasă-l când apare **🟢 NITRO WINDOW** pentru +22%, altfel primești doar +8%.\n\n"
         "**Cazino** (pariul maxim = cel mai mare dintre $10K și 6h de venit)\n"
         "• `.wheel` — Lucky Wheel gratuit o dată la 24h (cash, piese, Overdrive, Gold Bar…)\n"
         "• `.blackjack 50k` — Hit / Stand / Double, blackjack plătește 3:2\n"
         "• `.roulette 50k red` — red/black/odd/even/low/high/green sau un număr 0–36\n"
         "• `.coinflip @jucător 50k` — duel 50/50\n"
         "Câștigurile din cazino și curse nu cresc Lifetime Earnings (ca să nu poată fi umflat prestige-ul)."),
        ("🛡️ Rob, răzbunare & bounty",
         "• `.rob @jucător` nu se mai rezolvă instant: victima primește ping și are **90 de secunde** să apese **🛡️ Defend!** "
         "(crew power-ul ei contează ×1.6). Dacă nu apasă, se aplică șansele normale.\n"
         "• Dacă apărarea reușește, victima primește jumătate din amenda hoțului.\n"
         "• Dacă ești jefuit, ai **30 de minute de răzbunare**: `.rob` pe hoț ignoră cooldown-ul și are +20% șanse.\n"
         "• `.bounty @jucător 1m` — pui bani pe capul cuiva. Primul care îl jefuiește cu succes ia tot potul. `.bounty` arată lista.\n\n"
         "💡 `.vs notify` → *Someone is robbing you* te anunță în DM."),
        ("🚛 Convoy 2.0 & 📦 Drop-uri",
         "**Armored Convoy**\n"
         "• HP-ul se **scalează** după jucătorii activi, iar fiecare primește **~2h din propriul venit** (×0.25–×2 după damage).\n"
         "• Un **singur mesaj live** cu bara de HP și butoane: 🔫 Pistol (gratis) · 🎯 Sniper (25 Ammo, ×2) · 🚀 RPG (60 Ammo + 40 Scrap, ×4, cooldown 3 min).\n"
         "• La **50% HP** sosește **escorta Merryweather** pentru 2 minute. În timpul ei damage-ul depinde de **armura** mașinii tale.\n"
         "• `.attack`, `.attack sniper`, `.attack rpg` merg în continuare. Top striker-ul primește și 1 Gold Bar (minim 2 atacatori, max 3/zi).\n\n"
         "**Drop-uri**\n"
         "• Primul care apasă **📦 Claim Drop** pe mesajul drop-ului (sau scrie `.claim`) ia tot crate-ul.\n"
         "• Fiecare drop are o șansă fixă de **5%** să conțină și **+1 Gold Bar** 🪙."),
        ("📈 Bursă · 📋 Contracte · 🔔 Notificări",
         "**Bursa** — evenimentele mișcă prețurile pentru o oră: convoy distrus → MERRY −10% · curse → PEG +5% · "
         "heist la bancă → MAZE −3% (se cumulează până la 3) · raid → MERRY +5% · rob → LIFE +3% · drop → CLUCK +2%. "
         "`.stocks MAZE` arată graficul pe 24h. Poziția maximă pe un ticker = cel mai mare dintre $10M și 12h de venit.\n\n"
         "**Contracte** — `.contracts` îți dă **3 obiective noi zilnic** (heist-uri, upgrade-uri, curse, cazino, convoy…). "
         "Fiecare plătește cash + piese. Toate 3 = **streak**: ziua 3 → +1 Gold Bar, ziua 7 → +2, ziua 14 → +3, apoi +2 la fiecare 7 zile.\n\n"
         "**Notificări** — `.vs notify` (sau `.vsnotify`): heist terminat, evenimente, Safe plin, rob, raid, provocări.\n\n"
         "**HUD** — bară de progres spre următorul rang + **Next goals** (ce să cumperi și în cât timp îți permiți).\n\n"
         "**⏫ Upgrade maxim** — în **Fronts**: *Max Upgrade All* cumpără cele mai ieftine niveluri până se termină cash-ul, iar *Select Mode: MAX* "
         "face ca dropdown-ul să cumpere toate nivelurile pe care ți le permiți la un singur front. În **Garage/Armory**, *Tune Max* / *Mk II Max* "
         "folosesc tot Scrap-ul/Ammo-ul disponibil. Nu cumpără niciodată un nivel pe care nu-l poți plăti integral."),
    ],
    "en": [
        ("🏁 SEASON 1 — New Economy",
         "**The economy was rebuilt from scratch.** No more quadrillions: you'll only see K / M / B.\n\n"
         "🔄 **Everyone starts fresh.** Players from before carry the 🎖️ **VETERAN** tag (HUD, leaderboard, `.achievements`).\n\n"
         "👑 **Prestige Level** — each Kingpin Prestige gives **+1 level** of permanent income: +15%/level up to Lv10, "
         "+5%/level up to Lv50, then +1%. Requirement: **$5M × 2^level** (Lv5 $160M · Lv10 $5.12B · max $50B).\n"
         "🪙 **Gold Bars** are now **pure Black Market currency** (no income). You get them from prestige (more if you overshoot the requirement), "
         "drops (5%), Lucky Wheel, streaks, convoy (top striker, 2+ strikers, max 3/day) and `.craft goldbar` (1/day).\n\n"
         "🏭 **Fronts:** max level **25** (instead of 100), +20% cost per level, ×1.25 bonus at Lv10 and Lv25.\n"
         "🚗 Rides, weapons, heists, turf, specialists and stocks have **new prices** on the same scale.\n"
         "🏴 **Swiss Laundering:** +10%/level (was +25%).\n"
         "🚛 **Convoy:** everyone earns ~2h of **their own** income — rich players no longer inflate it."),
        ("📰 Vice Syndicate 2.0 — What's New",
         "The game just got a lot more interactive. In short:\n\n"
         "🚨 **LSPD Raids** — Heat now has a downside\n"
         "🎭 **Heist approaches**, **mid-heist decisions** and **co-op heists**\n"
         "🏁 **Street races** with NITRO (vs players or NPCs)\n"
         "🎰 **Casino:** Lucky Wheel, Blackjack, Roulette, Coinflip\n"
         "🛡️ **Robbery defense**, **revenge** window & **bounties**\n"
         "🚛 **Convoy 2.0** — scaled, live HP bar with buttons\n"
         "📦 **One-click drops** + a **5% chance of +1 Gold Bar**\n"
         "📈 **Event-driven stock market** + 24h charts\n"
         "📋 **3 rotating daily contracts** + **streaks**\n"
         "🔔 **DM notifications** · 🎯 **Goals on the HUD**\n"
         "⏫ **One-click max upgrades** for fronts, rides & weapons\n\n"
         "Use ◀️ ▶️ to read each section. 🌐 switches language."),
        ("🚨 LSPD Raids & Heat",
         "Wanted Stars still give **+8% income per star**, but now they come with risk.\n\n"
         "• At **3★+** an **LSPD raid** can hit you. More stars means more raids (at most one every 3h).\n"
         "• You get an alert with **3 escape routes**: 🕳️ Tunnel · 🏢 Rooftops · 🚗 Car. You have **5 minutes**.\n"
         "• A scanner tip tells you one route that's **definitely wrong**. With **Imani** you get the exact safe route.\n"
         "• ✅ Right route → you escape and lose **1★**.\n"
         "• ❌ Wrong route → cops seize **15%** of Safe + cash.\n"
         "• ⏰ No answer → they seize **25%**.\n"
         "• Losses are capped at **6h of income**. Only players active in the last 24h get raided.\n\n"
         "💡 Turn on `.vs notify` → *LSPD raids* to get the alert in your DMs and escape right there."),
        ("🎭 Heists: approaches, events, co-op",
         "**Approach** — in `.vs` → Empire, press **Approach** to cycle plans:\n"
         "🎯 Standard (no modifiers) · 🤫 Silent (+10% odds, −15% payout, half Heat) · "
         "💥 Aggressive (−10% odds, +30% payout, +60% Heat, 25% faster) · "
         "🎭 Big Con (+5% odds, +15% payout, −20% Heat, 25% slower, needs **Lester**).\n\n"
         "**Mid-heist event** — halfway through, your crew needs a call (guard, vault time-lock, police scanner). "
         "Press **⚠️ Heist Event!** in `.vs` (or answer in DM). Each option changes odds, payout or Heat, and some are gambles. "
         "If you don't answer, it only costs −5% odds.\n\n"
         "**Co-op** — `.heist host <id>` opens a lobby. Others press **Join** (2–4 players), then the host presses **Start**. "
         "Crew Power adds up, the payout gets +15% per extra member and is split evenly. "
         "It runs **alongside** your solo heist. `.heist` lists heists, `.heist status` shows your co-op job."),
        ("🏁 Races & 🎰 Casino",
         "**Street races**\n"
         "• `.race @player 100k` — 1v1 challenge, the winner takes the whole pot.\n"
         "• `.race` or `.race 50k` — race an NPC (×1.9 payout on a wager; a small reward without one).\n"
         "• Your ride's Speed + tuning matter. Everyone gets **one NITRO 🔥**: hit it during **🟢 NITRO WINDOW** for +22%, otherwise it's only +8%.\n\n"
         "**Casino** (max bet = $10K or 6h of income, whichever is higher)\n"
         "• `.wheel` — free Lucky Wheel every 24h (cash, parts, Overdrive, Gold Bar…)\n"
         "• `.blackjack 50k` — Hit / Stand / Double, blackjack pays 3:2\n"
         "• `.roulette 50k red` — red/black/odd/even/low/high/green or a number 0–36\n"
         "• `.coinflip @player 50k` — 50/50 duel\n"
         "Casino and race winnings don't count toward Lifetime Earnings, so prestige can't be farmed."),
        ("🛡️ Robbery, revenge & bounties",
         "• `.rob @player` is no longer instant: the target is pinged and has **90 seconds** to press **🛡️ Defend!** "
         "(their Crew Power counts ×1.6). If they don't, normal odds apply.\n"
         "• If the defense holds, the target gets half of the robber's fine.\n"
         "• If you get robbed, you have a **30-minute revenge window**: `.rob` on the robber ignores your cooldown and gets +20% odds.\n"
         "• `.bounty @player 1m` — put a price on someone's head. The first successful robber takes the whole pot. `.bounty` shows the list.\n\n"
         "💡 `.vs notify` → *Someone is robbing you* pings your DMs."),
        ("🚛 Convoy 2.0 & 📦 Drops",
         "**Armored Convoy**\n"
         "• HP **scales** with the server's active players, and everyone earns **~2h of their own income** (×0.25–×2 by damage).\n"
         "• **One live message** with an HP bar and buttons: 🔫 Pistol (free) · 🎯 Sniper (25 Ammo, ×2) · 🚀 RPG (60 Ammo + 40 Scrap, ×4, 3-min cooldown).\n"
         "• At **50% HP** a **Merryweather escort** arrives for 2 minutes. During it, damage depends on your ride's **Armor**.\n"
         "• `.attack`, `.attack sniper`, `.attack rpg` still work. The top striker gets 1 Gold Bar (2+ strikers, max 3/day).\n\n"
         "**Drops**\n"
         "• The first player to press **📦 Claim Drop** on the drop message (or run `.claim`) takes the whole crate.\n"
         "• Every drop has a fixed **5%** chance to also hold **+1 Gold Bar** 🪙."),
        ("📈 Stocks · 📋 Contracts · 🔔 Notifications",
         "**Stocks** — events move prices for an hour: convoy destroyed → MERRY −10% · races → PEG +5% · "
         "bank heist → MAZE −3% (stacks up to 3) · raid → MERRY +5% · robbery → LIFE +3% · drop → CLUCK +2%. "
         "`.stocks MAZE` shows a 24h chart. Max position per ticker = $10M or 12h of income, whichever is higher.\n\n"
         "**Contracts** — `.contracts` gives you **3 new objectives daily** (heists, upgrades, races, casino, convoy…). "
         "Each pays cash + parts. Finishing all 3 builds a **streak**: day 3 → +1 Gold Bar, day 7 → +2, day 14 → +3, then +2 every 7 days.\n\n"
         "**Notifications** — `.vs notify` (or `.vsnotify`): heist done, heist events, Safe full, robbery, raids, challenges.\n\n"
         "**HUD** — progress bar to your next rank + **Next goals** (what to buy next and when you can afford it).\n\n"
         "**⏫ Max upgrades** — in **Fronts**, *Max Upgrade All* buys the cheapest next levels until your cash runs out, and *Select Mode: MAX* "
         "makes the dropdown buy every level you can afford for one front. In **Garage/Armory**, *Tune Max* / *Mk II Max* spend all your Scrap/Ammo. "
         "They never buy a level you can't fully pay for."),
    ],
}


# =====================================================================
# MAIN REDBOT COG
# =====================================================================

class _TaskRLock:
    """Re-entrant asyncio lock: the task that holds it may enter it again (nested helpers)."""

    def __init__(self):
        self._lock = asyncio.Lock()
        self._owner: Optional[asyncio.Task] = None
        self._depth = 0

    async def __aenter__(self):
        task = asyncio.current_task()
        if self._owner is task and task is not None:
            self._depth += 1
            return self
        await self._lock.acquire()
        self._owner = task
        self._depth = 1
        return self

    async def __aexit__(self, exc_type, exc, tb):
        self._depth -= 1
        if self._depth == 0:
            self._owner = None
            self._lock.release()
        return False


class ViceSyndicate(commands.Cog):
    """GTA-inspired deep idle crime syndicate with real vehicle & weapon renders."""

    def __init__(self, bot):
        self.bot = bot
        self.config = Config.get_conf(self, identifier=984412091, force_registration=True)
        self.config.register_member(state_json="")
        self.config.register_global(economy_version=0)
        self.config.register_guild(
            drop_channel_id=1334609590221803584,
            auto_drops=True,
            turf_json="{}",
            convoy_json="{}",
            crews_json="{}",
            happy_hour_start=0.0,
            happy_hour_end=0.0,
            market_json="[]",
            bounties_json="{}",
            coop_json="{}",
            raids_enabled=True,
        )
        cache_dir = cog_data_path(self) / "assets" / "cache"
        self.renderer = AssetRenderer(cache_dir)
        self.session: Optional[aiohttp.ClientSession] = None
        self.active_drops: Dict[int, Dict[str, Any]] = {}
        self.next_drop_at: Dict[int, float] = {}
        self.next_convoy_at: Dict[int, float] = {}
        self._drop_loop_task: Optional[asyncio.Task] = None
        self._locks: Dict[Tuple[Any, ...], _TaskRLock] = defaultdict(_TaskRLock)
        # 2.0 runtime state
        self._watch_task: Optional[asyncio.Task] = None
        self.pending_robs: set = set()
        self.active_racers: set = set()
        self.active_tables: set = set()
        self.coop_lobbies: Dict[int, Dict[str, Dict[str, Any]]] = {}
        self._convoy_render_tasks: Dict[int, asyncio.Task] = {}
        self._convoy_dirty: set = set()
        self._convoy_last_bump: Dict[int, float] = {}
        self._season_announce: List[int] = []
        self._season_task: Optional[asyncio.Task] = None
        self.renamed_commands: Dict[str, str] = {}
        self.convoy_view = ConvoyView(self)
        self.drop_view = DropView(self)

    async def cog_load(self):
        # Runs BEFORE discord.py registers our commands -> safe place to dodge name clashes with other cogs
        self._rename_conflicting_commands()
        # Season 1: one-time full wipe of the old (Qa-scale) economy, BEFORE any loop can touch player data
        await self._season1_migrate()
        self.session = aiohttp.ClientSession()
        # Persistent buttons (convoy attacks, drop claim) keep working after bot restarts
        self.bot.add_view(self.convoy_view)
        self.bot.add_view(self.drop_view)
        if self._drop_loop_task is None or self._drop_loop_task.done():
            self._drop_loop_task = asyncio.create_task(self._auto_drop_loop())
        if self._watch_task is None or self._watch_task.done():
            self._watch_task = asyncio.create_task(self._watch_loop())
        if self._season_announce and (self._season_task is None or self._season_task.done()):
            self._season_task = asyncio.create_task(self._season1_announce())

    async def _season1_migrate(self):
        """One-time (global flag) Season 1 launch: wipes every save to the new compact economy, gives VETERAN to
        everyone who had progress, and clears server state that used old-scale prices. Runs once, ever."""
        if int(await self.config.economy_version()) >= ECONOMY_VERSION:
            return
        all_members = await self.config.all_members()
        wiped = veterans = 0
        guilds_with_players = []
        for gid, members in all_members.items():
            had_player = False
            for uid, mdata in members.items():
                raw = mdata.get("state_json")
                if not raw:
                    continue
                try:
                    data = json.loads(raw)
                except Exception:
                    data = {}
                if int(data.get("economy_version", 0) or 0) >= ECONOMY_VERSION:
                    continue
                fresh = season1_wipe(data)
                await self.config.member_from_ids(int(gid), int(uid)).state_json.set(json.dumps(fresh))
                wiped += 1
                veterans += 1 if fresh.get("veteran") else 0
                had_player = True
            if had_player:
                guilds_with_players.append(int(gid))
        all_guilds = await self.config.all_guilds()
        for gid in set(int(g) for g in all_guilds) | set(int(g) for g in all_members):
            g = self.config.guild_from_id(gid)
            await g.turf_json.set("{}")
            await g.bounties_json.set("{}")
            await g.convoy_json.set("{}")
            await g.coop_json.set("{}")
            await g.market_json.set("[]")
        await self.config.economy_version.set(ECONOMY_VERSION)
        self._season_announce = guilds_with_players
        log.warning("Vice Syndicate Season 1: wiped %s saves (%s veterans) in %s servers", wiped, veterans, len(guilds_with_players))

    async def _season1_announce(self):
        await self.bot.wait_until_ready()
        for gid in list(self._season_announce):
            guild = self.bot.get_guild(gid)
            if guild is None:
                continue
            ch = await self._resolve_drop_channel(guild)
            if ch is None:
                continue
            try:
                await ch.send(embed=discord.Embed(
                    title="🏁 VICE SYNDICATE — SEASON 1 HAS STARTED!",
                    description=(
                        "The economy was rebuilt from scratch — no more quadrillions. **Everyone starts fresh.**\n\n"
                        "🎖️ Everyone who played before now carries the **VETERAN** tag.\n"
                        "👑 New **Prestige Levels** give permanent income · 🪙 **Gold Bars** are now Black Market currency.\n"
                        "🏭 Fronts go up to **Lv25** · prices and rewards were rescaled.\n\n"
                        "Run **`.vs`** to start your new empire and **`.news`** for the full patch notes."
                    ),
                    color=discord.Color.from_rgb(255, 75, 145),
                ))
            except Exception:
                log.exception("Vice Syndicate: Season 1 announcement failed in %s", gid)
        self._season_announce = []

    async def cog_unload(self):
        for task in (self._drop_loop_task, self._watch_task, self._season_task, *self._convoy_render_tasks.values()):
            if task and not task.done():
                task.cancel()
        self.convoy_view.stop()
        self.drop_view.stop()
        if self.session and not self.session.closed:
            await self.session.close()

    def _get_session(self) -> aiohttp.ClientSession:
        if self.session is None or self.session.closed:
            self.session = aiohttp.ClientSession()
        return self.session

    # -----------------------------------------------------------------
    # CONCURRENCY LOCKS
    # Lock order (always): guild-level lock (turf / convoy / crews) -> player locks (sorted by user id).
    # -----------------------------------------------------------------

    def player_lock(self, guild_id: int, user_id: int) -> _TaskRLock:
        return self._locks[("player", int(guild_id), int(user_id))]

    def guild_lock(self, kind: str, guild_id: int) -> _TaskRLock:
        return self._locks[(kind, int(guild_id))]

    @contextlib.asynccontextmanager
    async def players_lock(self, guild_id: int, *user_ids: int):
        """Locks several players at once in a fixed order (prevents deadlocks in .rob / .takeover)."""
        async with contextlib.AsyncExitStack() as stack:
            for uid in sorted(set(int(u) for u in user_ids)):
                await stack.enter_async_context(self.player_lock(guild_id, uid))
            yield

    # -----------------------------------------------------------------
    # PERSISTENCE (keyed by IDs, so it works for uncached members / members who left)
    # -----------------------------------------------------------------

    async def load_player(self, guild_id: int, user_id: int) -> Dict[str, Any]:
        raw = await self.config.member_from_ids(int(guild_id), int(user_id)).state_json()
        if not raw:
            data = default_player()
            await self.save_player(guild_id, user_id, data)
            return data
        try:
            data = json.loads(raw)
        except Exception:
            log.exception("Corrupt Vice Syndicate save for %s in guild %s, resetting it", user_id, guild_id)
            data = default_player()
        if int(data.get("economy_version", 0) or 0) < ECONOMY_VERSION:
            # Season 1: full wipe (bulk migration in cog_load normally already did this)
            base = season1_wipe(data)
            await self.save_player(guild_id, user_id, base)
            return base
        base = default_player()
        base.update(data)

        # Migration: the old Ops "Buy 1 MAZE Share" button charged $120 and stored shares under an
        # unused "portfolio" key. Refund what was paid and drop the dead key.
        legacy = base.pop("portfolio", None)
        if isinstance(legacy, dict):
            legacy_shares = sum(int(v) for v in legacy.values() if isinstance(v, (int, float)))
            base["cash"] = float(base.get("cash", 0.0)) + legacy_shares * LEGACY_MAZE_BUTTON_PRICE
        return base

    async def save_player(self, guild_id: int, user_id: int, data: Dict[str, Any]):
        await self.config.member_from_ids(int(guild_id), int(user_id)).state_json.set(json.dumps(data))

    async def get_guild_turf(self, guild_id: int) -> Dict[str, Any]:
        raw = await self.config.guild_from_id(int(guild_id)).turf_json()
        try:
            return json.loads(raw) if raw else {}
        except Exception:
            return {}

    async def save_guild_turf(self, guild_id: int, turf: Dict[str, Any]):
        await self.config.guild_from_id(int(guild_id)).turf_json.set(json.dumps(turf))

    async def get_turf_bonus(self, guild_id: int, user_id: int) -> float:
        turf = await self.get_guild_turf(guild_id)
        bonus = 0.0
        for tid, info in turf.items():
            if int(info.get("owner_id", 0)) == int(user_id) and tid in TURF_MAP:
                bonus += float(TURF_MAP[tid]["bonus"])
        return bonus

    async def get_crew_bonus(self, guild_id: int, user_id: int) -> float:
        crews = await self._get_crews(guild_id)
        for c_data in crews.values():
            members = [int(m) for m in c_data.get("members", [])]
            if int(user_id) in members:
                return min(0.20, 0.05 * len(members))
        return 0.0

    async def tick_and_load(self, guild_id: int, user_id: int) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
        async with self.player_lock(guild_id, user_id):
            p = await self.load_player(guild_id, user_id)
            heist_report, info = advance_idle_state(p)

            passive = float(info["passive_cash"])
            heist_cash = float(info["heist_cash"])
            if passive > 0 or heist_cash > 0:
                bonus = await self.get_turf_bonus(guild_id, user_id) + await self.get_crew_bonus(guild_id, user_id)
                # Happy Hour doubles passive income ONLY for the part of the window that overlapped it
                gconf = self.config.guild_from_id(int(guild_id))
                hh_start = float(await gconf.happy_hour_start())
                hh_end = float(await gconf.happy_hour_end())
                w_start, w_end = float(info["window_start"]), float(info["window_end"])
                hh_frac = 0.0
                if w_end > w_start:
                    hh_frac = interval_overlap(w_start, w_end, hh_start, hh_end) / (w_end - w_start)
                extra = (passive + heist_cash) * bonus + passive * (1.0 + bonus) * hh_frac
                if extra > 0:
                    p["vault_cash"] = float(p.get("vault_cash", 0.0)) + round(extra, 2)

            if heist_report is not None:
                # Kept until the dashboard shows it, even if the heist resolved during another command
                p["pending_heist_report"] = heist_report

            now = float(info["window_end"])
            # LSPD raid nobody answered (bot restart / ignored alert) -> resolve as "no response"
            raid = p.get("raid")
            if isinstance(raid, dict) and now > float(raid.get("deadline", 0)) + 5.0:
                add_note(p, apply_raid_outcome(p, None))

            # Refund stakes from races / casino games that never finished (e.g. bot restarted mid-game)
            for eid, entry in list(p.get("escrow", {}).items()):
                if now > float(entry.get("until", 0)):
                    amt = float(entry.get("amount", 0.0))
                    p["escrow"].pop(eid, None)
                    p["cash"] = float(p.get("cash", 0.0)) + amt
                    add_note(p, f"↩️ Refunded **{fmt_money(amt)}** from an unfinished {entry.get('kind', 'game')}.")

            await self.save_player(guild_id, user_id, p)

        if info.get("heist_success") and info.get("heist_id") in BANK_HEISTS:
            await self._add_market_event(guild_id, "bankheist")
        return p, heist_report

    async def build_tab_payload(
        self,
        user: discord.abc.User,
        p: Dict[str, Any],
        tab: str,
        sel_veh: str,
        sel_wep: str,
        note: str = "",
        heist_report: Optional[Dict[str, Any]] = None,
    ) -> Tuple[discord.Embed, Optional[discord.File]]:
        stats = compute_stats(p)
        session = self._get_session()

        banner_lines = []
        if heist_report:
            h_tag = f" · {heist_report['approach']}" if heist_report.get("approach") else ""
            if heist_report["success"]:
                banner_lines.append(
                    f"**Heist Complete ({heist_report['name']}{h_tag}):** +{fmt_money(heist_report['cash'])}, +{heist_report['scrap']} Scrap, +{heist_report['ammo']} Ammo banked in Safe!"
                )
            else:
                banner_lines.append(
                    f"**Heist Blown ({heist_report['name']}{h_tag}):** Crew escaped with {fmt_money(heist_report['cash'])} salvage."
                )
        if note:
            banner_lines.append(note)
        desc_prefix = ("\n".join(banner_lines) + "\n\n") if banner_lines else ""

        if tab == "empire":
            buf = await self.renderer.render_empire_hud(session, user.display_name, p, stats)
            file = discord.File(buf, filename="empire_hud.png")
            embed = discord.Embed(
                title=f"Vice Syndicate — {user.display_name}'s Empire",
                description=desc_prefix
                + "Your fronts and crew operate **24/7 while you're offline**. Check in anytime to collect your Safe, upgrade fronts, or launch a multi-hour heist.\n\n"
                + next_goal_text(p, stats)
                + "\n📰 New features: **`.news`** (sent to your DMs)",
                color=discord.Color.from_rgb(255, 75, 145),
            )
            embed.set_image(url="attachment://empire_hud.png")
            return embed, file

        elif tab == "fronts":
            lines = []
            for f in FRONTS:
                lv = p.get("fronts", {}).get(f["id"], 0)
                cost = front_upgrade_cost(f["id"], lv)
                raw_c, f_scrap, f_ammo = front_output(f, lv, p.get("specialists", []))
                hourly = raw_c * stats["global_mult"]
                extra = []
                if f["scrap_hr"]:
                    extra.append(f"+{fmt_num(f_scrap)}/hr Scrap")
                if f["ammo_hr"]:
                    extra.append(f"+{fmt_num(f_ammo)}/hr Ammo")
                if f["global_mult_per_lv"]:
                    extra.append(f"+{int(f['global_mult_per_lv'] * lv * 100)}% Global")
                extra_txt = f" ({', '.join(extra)})" if extra else ""
                lines.append(
                    f"**{f['name']}** — `Lv.{lv}` • **{fmt_money(hourly)}/hr**{extra_txt}\n"
                    f"└ Next Upgrade: **{fmt_money(cost)}** • *{f['desc']}*"
                )
            embed = discord.Embed(
                title="Criminal Fronts & Passive Operations",
                description=desc_prefix
                + f"Wallet: **{fmt_money(p['cash'])}**  |  Total Output: **{fmt_money(stats['cash_hr'])}/hr** • **{fmt_num(stats['scrap_hr'])} Scrap/hr** • **{fmt_num(stats['ammo_hr'])} Ammo/hr**\n\n"
                + "\n".join(lines),
                color=discord.Color.from_rgb(0, 212, 255),
            )
            return embed, None

        elif tab == "garage":
            v = VEHICLE_MAP.get(sel_veh, VEHICLES[0])
            owned = v["id"] in p.get("owned_vehicles", [])
            equipped = p.get("equipped_vehicle") == v["id"]
            upg = min(MAX_GEAR_UPGRADE, int(p.get("vehicle_upgrades", {}).get(v["id"], 0)))
            buf = await self.renderer.render_showcase_card(session, "vehicle", v, owned, equipped, upg)
            file = discord.File(buf, filename="vehicle_card.png")
            embed = discord.Embed(
                title="Syndicate Garage & Chop Shop Tuning",
                description=desc_prefix
                + f"Wallet: **{fmt_money(p['cash'])}**  |  Scrap Parts: **{fmt_num(p['scrap'])}**  |  Owned Rides: **{len(p.get('owned_vehicles', []))}/{len(VEHICLES)}**",
                color=discord.Color.from_rgb(0, 212, 255),
            )
            embed.set_image(url="attachment://vehicle_card.png")
            return embed, file

        elif tab == "armory":
            w = WEAPON_MAP.get(sel_wep, WEAPONS[0])
            owned = w["id"] in p.get("owned_weapons", [])
            equipped = p.get("equipped_weapon") == w["id"]
            upg = min(MAX_GEAR_UPGRADE, int(p.get("weapon_upgrades", {}).get(w["id"], 0)))
            buf = await self.renderer.render_showcase_card(session, "weapon", w, owned, equipped, upg)
            file = discord.File(buf, filename="weapon_card.png")
            embed = discord.Embed(
                title="Underground Bunker Armory",
                description=desc_prefix
                + f"Wallet: **{fmt_money(p['cash'])}**  |  Ammo Crates: **{fmt_num(p['ammo'])}**  |  Unlocked Weapons: **{len(p.get('owned_weapons', []))}/{len(WEAPONS)}**",
                color=discord.Color.from_rgb(245, 185, 66),
            )
            embed.set_image(url="attachment://weapon_card.png")
            return embed, file

        if tab == "ops":
            od = "ACTIVE" if float(p.get("overdrive_until", 0.0)) > time.time() else "Off"
            t_str = str(p.get("syndicate_tag", "")).strip() or "None"
            desc = (
                f"{desc_prefix}• **Overdrive:** `{od}` • **Scrap/Ammo:** `{fmt_num(p.get('scrap', 0.0))}` / `{fmt_num(p.get('ammo', 0.0))}`\n"
                f"• **Prestige Lv:** `{int(p.get('prestige_level', 0))}` • **Gold Bars:** `{int(p.get('gold_bars', 0))}` • **Tag:** `{t_str}` (`.vstag <tag>`)\n"
                "• **More:** `.crew`, `.contracts`, `.run`, `.achievements`, `.stocks`, `.turf`, `.convoy`, `.bm`, `.craft`\n"
                "• **2.0:** `.race`, `.wheel`, `.blackjack`, `.roulette`, `.coinflip`, `.heist`, `.bounty`, `.vs notify`, `.news`"
            )
            return discord.Embed(title="⚡ Syndicate Operations Hub", description=desc, color=discord.Color.gold()), None
        return discord.Embed(title="Vice Syndicate"), None

    # -----------------------------------------------------------------
    # ACTIONS
    # -----------------------------------------------------------------

    async def collect_vault(self, interaction: discord.Interaction, view: ViceDashboardView):
        gid, uid = interaction.guild.id, interaction.user.id
        async with self.player_lock(gid, uid):
            p, _ = await self.tick_and_load(gid, uid)
            vc = float(p.get("vault_cash", 0.0))
            vs = float(p.get("vault_scrap", 0.0))
            va = float(p.get("vault_ammo", 0.0))

            if vc < 1 and vs < 1 and va < 1:
                return await interaction.response.send_message("Your offline safe is currently empty—check back later!", ephemeral=True)

            p["cash"] = float(p.get("cash", 0.0)) + vc
            p["lifetime_cash"] = float(p.get("lifetime_cash", 0.0)) + vc
            p["scrap"] = float(p.get("scrap", 0.0)) + vs
            p["ammo"] = float(p.get("ammo", 0.0)) + va
            p["vault_cash"] = 0.0
            p["vault_scrap"] = 0.0
            p["vault_ammo"] = 0.0
            bump_contract(p, "collect")
            await self.save_player(gid, uid, p)

        note = f"Collected **{fmt_money(vc)}**, **{fmt_num(vs)} Scrap**, and **{fmt_num(va)} Ammo** from your Safe!"
        await view.refresh(interaction, note=note)

    async def upgrade_front(self, interaction: discord.Interaction, view: ViceDashboardView, fid: str):
        gid, uid = interaction.guild.id, interaction.user.id
        async with self.player_lock(gid, uid):
            p, _ = await self.tick_and_load(gid, uid)
            lv = int(p.get("fronts", {}).get(fid, 0))
            if lv >= MAX_FRONT_LEVEL:
                return await interaction.response.send_message(
                    f"**{FRONT_MAP[fid]['name']}** is already at max level (**Lvl {MAX_FRONT_LEVEL}/{MAX_FRONT_LEVEL}**).",
                    ephemeral=True,
                )
            cost = front_upgrade_cost(fid, lv)
            if p["cash"] < cost:
                return await interaction.response.send_message(
                    f"Need **{fmt_money(cost)}** to upgrade **{FRONT_MAP[fid]['name']}** (you have {fmt_money(p['cash'])}).",
                    ephemeral=True,
                )
            p["cash"] -= cost
            p.setdefault("fronts", {})[fid] = lv + 1
            bump_contract(p, "upgrade_front")
            await self.save_player(gid, uid, p)
        await view.refresh(interaction, note=f"Upgraded **{FRONT_MAP[fid]['name']}** to **Lv.{lv + 1}**!")

    async def upgrade_front_max(self, interaction: discord.Interaction, view: ViceDashboardView, fid: Optional[str]):
        """fid=None: spend cash on the cheapest next levels across ALL fronts. fid=<id>: as many levels of that front.
        Only buys levels whose exact cost is covered — never more than you can afford."""
        gid, uid = interaction.guild.id, interaction.user.id
        async with self.player_lock(gid, uid):
            p, _ = await self.tick_and_load(gid, uid)
            fronts = p.setdefault("fronts", {})
            cash = float(p.get("cash", 0.0))
            if fid is not None and int(fronts.get(fid, 0)) >= MAX_FRONT_LEVEL:
                return await interaction.response.send_message(
                    f"**{FRONT_MAP[fid]['name']}** is already at max level (**Lvl {MAX_FRONT_LEVEL}/{MAX_FRONT_LEVEL}**).", ephemeral=True)
            added, spent, n = plan_front_max(fronts, cash, fid)
            vault = float(p.get("vault_cash", 0.0))
            safe_tip = f" 💡 Your Safe holds **{fmt_money(vault)}** — collect it to afford more." if vault >= 1 else ""
            if n == 0:
                if fid is not None:
                    need = front_upgrade_cost(fid, int(fronts.get(fid, 0)))
                    msg = f"Need **{fmt_money(need)}** for the next **{FRONT_MAP[fid]['name']}** level (you have {fmt_money(cash)})."
                else:
                    upg = [f["id"] for f in FRONTS if int(fronts.get(f["id"], 0)) < MAX_FRONT_LEVEL]
                    if not upg:
                        msg = f"All Criminal Fronts are already at the max level (**Lvl {MAX_FRONT_LEVEL}/{MAX_FRONT_LEVEL}**)."
                    else:
                        need = min(front_upgrade_cost(x, int(fronts.get(x, 0))) for x in upg)
                        msg = f"Not enough cash for any upgrade — the cheapest costs **{fmt_money(need)}** (you have {fmt_money(cash)})."
                return await interaction.response.send_message(msg + safe_tip, ephemeral=True)
            p["cash"] = cash - spent
            for k, v in added.items():
                fronts[k] = int(fronts.get(k, 0)) + v
            bump_contract(p, "upgrade_front", n)
            await self.save_player(gid, uid, p)
            if fid is not None:
                detail = f"**{FRONT_MAP[fid]['name']}** → **Lv.{fronts[fid]}** (+{n})"
            else:
                parts = [f"{FRONT_MAP[k]['name']} +{v}" for k, v in sorted(added.items(), key=lambda kv: -kv[1])]
                detail = f"**{n} levels** across **{len(added)} front(s)**: " + ", ".join(parts[:6]) + (" …" if len(parts) > 6 else "")
        await view.refresh(interaction, note=f"⏫ Max upgrade: {detail} for **{fmt_money(spent)}** (cash left: {fmt_money(p['cash'])}).{safe_tip}")

    async def upgrade_gear_max(self, interaction: discord.Interaction, view: ViceDashboardView, kind: str):
        """Tunes the selected ride (Scrap) or Mk II-mods the selected weapon (Ammo) as many levels as affordable."""
        gid, uid = interaction.guild.id, interaction.user.id
        if kind == "vehicle":
            item_id, owned_key, upg_key, res_key, res_name = view.selected_vehicle, "owned_vehicles", "vehicle_upgrades", "scrap", "Scrap"
            item_name = VEHICLE_MAP[item_id]["name"]
        else:
            item_id, owned_key, upg_key, res_key, res_name = view.selected_weapon, "owned_weapons", "weapon_upgrades", "ammo", "Ammo"
            item_name = WEAPON_MAP[item_id]["name"]
        async with self.player_lock(gid, uid):
            p, _ = await self.tick_and_load(gid, uid)
            if item_id not in p.get(owned_key, []):
                return await interaction.response.send_message(f"You don't own **{item_name}**.", ephemeral=True)
            upg = min(MAX_GEAR_UPGRADE, int(p.setdefault(upg_key, {}).get(item_id, 0)))
            if upg >= MAX_GEAR_UPGRADE:
                return await interaction.response.send_message(
                    f"**{item_name}** is already maxed (**+{MAX_GEAR_UPGRADE}/{MAX_GEAR_UPGRADE}**).", ephemeral=True)
            n, left, spent = plan_gear_max(upg, float(p.get(res_key, 0.0)))
            if n == 0:
                return await interaction.response.send_message(
                    f"Need **{10 * (upg + 1)} {res_name}** for the next level (you have {fmt_num(p.get(res_key, 0.0))}).", ephemeral=True)
            p[res_key] = left
            p[upg_key][item_id] = upg + n
            bump_contract(p, "tune", n)
            await self.save_player(gid, uid, p)
        label = "Tuned" if kind == "vehicle" else "Mk II-modded"
        await view.refresh(interaction, note=f"⏫ {label} **{item_name}** +{n} levels → **+{upg + n}/{MAX_GEAR_UPGRADE}** for **{spent} {res_name}**.")

    async def buy_or_equip_vehicle(self, interaction: discord.Interaction, view: ViceDashboardView, vid: str):
        gid, uid = interaction.guild.id, interaction.user.id
        v = VEHICLE_MAP[vid]
        async with self.player_lock(gid, uid):
            p, _ = await self.tick_and_load(gid, uid)
            owned = p.setdefault("owned_vehicles", ["blista"])
            if vid not in owned:
                if p["cash"] < v["cost"]:
                    return await interaction.response.send_message(
                        f"Need **{fmt_money(v['cost'])}** to buy **{v['name']}**.", ephemeral=True
                    )
                p["cash"] -= v["cost"]
                owned.append(vid)
                p.setdefault("vehicle_upgrades", {})[vid] = 0
                p["equipped_vehicle"] = vid
                note = f"Purchased & parked **{v['name']}** in your Garage!"
            else:
                p["equipped_vehicle"] = vid
                note = f"Set **{v['name']}** as your active Flagship Ride!"
            await self.save_player(gid, uid, p)
        await view.refresh(interaction, note=note)

    async def upgrade_vehicle(self, interaction: discord.Interaction, view: ViceDashboardView, vid: str):
        gid, uid = interaction.guild.id, interaction.user.id
        async with self.player_lock(gid, uid):
            p, _ = await self.tick_and_load(gid, uid)
            if vid not in p.get("owned_vehicles", []):
                return await interaction.response.send_message("You don't own that vehicle.", ephemeral=True)
            upg = min(MAX_GEAR_UPGRADE, int(p.setdefault("vehicle_upgrades", {}).get(vid, 0)))
            if upg >= MAX_GEAR_UPGRADE:
                return await interaction.response.send_message(
                    f"**{VEHICLE_MAP[vid]['name']}** is already at max tuning (**+{MAX_GEAR_UPGRADE}/{MAX_GEAR_UPGRADE}**).",
                    ephemeral=True,
                )
            scrap_cost = 10 * (upg + 1)
            cur_scrap = float(p.get("scrap", 0.0))
            shown_scrap = round(cur_scrap) if cur_scrap < 1000 else int(cur_scrap)
            if shown_scrap < scrap_cost:
                return await interaction.response.send_message(
                    f"Need **{scrap_cost} Scrap Parts** to tune this ride (you have {shown_scrap}).", ephemeral=True
                )
            p["scrap"] = max(0.0, cur_scrap - scrap_cost)
            p["vehicle_upgrades"][vid] = upg + 1
            bump_contract(p, "tune")
            await self.save_player(gid, uid, p)
        await view.refresh(interaction, note=f"Tuned **{VEHICLE_MAP[vid]['name']}** to **+{upg + 1}/{MAX_GEAR_UPGRADE}**!")

    async def buy_or_equip_weapon(self, interaction: discord.Interaction, view: ViceDashboardView, wid: str):
        gid, uid = interaction.guild.id, interaction.user.id
        w = WEAPON_MAP[wid]
        async with self.player_lock(gid, uid):
            p, _ = await self.tick_and_load(gid, uid)
            owned = p.setdefault("owned_weapons", ["weapon_pistol"])
            if wid not in owned:
                if p["cash"] < w["cost"]:
                    return await interaction.response.send_message(
                        f"Need **{fmt_money(w['cost'])}** to buy **{w['name']}**.", ephemeral=True
                    )
                p["cash"] -= w["cost"]
                owned.append(wid)
                p.setdefault("weapon_upgrades", {})[wid] = 0
                p["equipped_weapon"] = wid
                note = f"Acquired & equipped **{w['name']}**!"
            else:
                p["equipped_weapon"] = wid
                note = f"Equipped **{w['name']}** as your primary loadout!"
            await self.save_player(gid, uid, p)
        await view.refresh(interaction, note=note)

    async def upgrade_weapon(self, interaction: discord.Interaction, view: ViceDashboardView, wid: str):
        gid, uid = interaction.guild.id, interaction.user.id
        async with self.player_lock(gid, uid):
            p, _ = await self.tick_and_load(gid, uid)
            if wid not in p.get("owned_weapons", []):
                return await interaction.response.send_message("You don't own that weapon.", ephemeral=True)
            upg = min(MAX_GEAR_UPGRADE, int(p.setdefault("weapon_upgrades", {}).get(wid, 0)))
            if upg >= MAX_GEAR_UPGRADE:
                return await interaction.response.send_message(
                    f"**{WEAPON_MAP[wid]['name']}** is already at max Mk II tier (**+{MAX_GEAR_UPGRADE}/{MAX_GEAR_UPGRADE}**).",
                    ephemeral=True,
                )
            ammo_cost = 10 * (upg + 1)
            cur_ammo = float(p.get("ammo", 0.0))
            shown_ammo = round(cur_ammo) if cur_ammo < 1000 else int(cur_ammo)
            if shown_ammo < ammo_cost:
                return await interaction.response.send_message(
                    f"Need **{ammo_cost} Ammo Crates** to upgrade this weapon (you have {shown_ammo}).", ephemeral=True
                )
            p["ammo"] = max(0.0, cur_ammo - ammo_cost)
            p["weapon_upgrades"][wid] = upg + 1
            bump_contract(p, "tune")
            await self.save_player(gid, uid, p)
        await view.refresh(interaction, note=f"Upgraded **{WEAPON_MAP[wid]['name']}** to **Mk II +{upg + 1}/{MAX_GEAR_UPGRADE}**!")

    async def start_heist(self, interaction: discord.Interaction, view: ViceDashboardView, hid: str):
        gid, uid = interaction.guild.id, interaction.user.id
        h = HEIST_MAP[hid]
        async with self.player_lock(gid, uid):
            p, _ = await self.tick_and_load(gid, uid)
            if p.get("active_heist"):
                return await interaction.response.send_message(
                    "Your crew is already out on a heist! They'll deposit the loot automatically when finished.", ephemeral=True
                )
            stats = compute_stats(p)
            approach = view.heist_approach if approach_available(view.heist_approach, p.get("specialists", [])) else "standard"
            appr = HEIST_APPROACHES[approach]
            duration_sec = h["hours"] * 3600.0 * stats["heist_time_mult"] * appr["time"]
            now = time.time()
            event_id = random.choice(list(HEIST_EVENTS.keys()))
            p["active_heist"] = {
                "id": hid,
                "start_time": now,
                "end_time": now + duration_sec,
                "approach": approach,
                # Mid-heist decision: unlocks halfway through; unanswered = small default penalty
                "event": {"id": event_id, "at": now + duration_sec * 0.5, "choice": None, "effect": None, "notified": False},
            }
            await self.save_player(gid, uid, p)
        await view.refresh(
            interaction,
            note=(
                f"Dispatched crew on **{h['name']}** with **{appr['emoji']} {appr['name']}** ({fmt_duration(duration_sec)}). "
                f"Loot auto-banks when done! ⚠️ A **Heist Event** unlocks <t:{int(now + duration_sec * 0.5)}:R> — answer it from `.vs` (or DM via `.vs notify`)."
            ),
        )

    async def hire_specialist(self, interaction: discord.Interaction, view: ViceDashboardView, sid: str):
        gid, uid = interaction.guild.id, interaction.user.id
        s = SPEC_MAP[sid]
        async with self.player_lock(gid, uid):
            p, _ = await self.tick_and_load(gid, uid)
            hired = p.setdefault("specialists", [])
            if sid in hired:
                return await interaction.response.send_message(f"**{s['name']}** is already on your permanent payroll.", ephemeral=True)
            if p["cash"] < s["cost"]:
                return await interaction.response.send_message(
                    f"Need **{fmt_money(s['cost'])}** to recruit **{s['name']}**.", ephemeral=True
                )
            p["cash"] -= s["cost"]
            hired.append(sid)
            await self.save_player(gid, uid, p)
        await view.refresh(interaction, note=f"Recruited **{s['name']}** ({s['role']}) permanently!")

    async def bribe_cops(self, interaction: discord.Interaction, view: ViceDashboardView):
        gid, uid = interaction.guild.id, interaction.user.id
        async with self.player_lock(gid, uid):
            p, _ = await self.tick_and_load(gid, uid)
            if p.get("heat", 0.0) <= 0.05:
                return await interaction.response.send_message("Your Wanted Level is already clear.", ephemeral=True)
            stats = compute_stats(p)
            cost = max(500.0, stats["cash_hr"] * 0.25)
            if p["cash"] < cost:
                return await interaction.response.send_message(f"Need **{fmt_money(cost)}** to bribe LSPD.", ephemeral=True)
            p["cash"] -= cost
            p["heat"] = max(0.0, float(p["heat"]) - 1.0)
            await self.save_player(gid, uid, p)
        await view.refresh(interaction, note=f"Paid **{fmt_money(cost)}** to LSPD—dropped 1 Wanted Star.")

    # Fields that survive a Kingpin Prestige (perks bought with Gold Bars, cosmetics, anti-exploit cooldowns)
    PRESTIGE_KEEP_KEYS = (
        "black_market", "syndicate_tag", "contracts", "contract_streak", "last_rob_at", "last_run_at", "heists_completed",
        "notify", "notified", "coop_id", "last_wheel_at", "last_race_at", "last_npc_race_at", "last_raid_at",
        "prestige_level", "gold_bars", "goldbar_crafts", "convoy_gold", "economy_version", "veteran",
    )

    async def do_prestige(self, interaction: discord.Interaction, view: ViceDashboardView):
        gid, uid = interaction.guild.id, interaction.user.id
        async with self.player_lock(gid, uid):
            p, _ = await self.tick_and_load(gid, uid)
            level = int(p.get("prestige_level", 0))
            req = prestige_requirement(level)
            lt = float(p.get("lifetime_cash", 0.0))
            cur_bonus = int(round(prestige_income_bonus(level) * 100))
            nxt_bonus = int(round(prestige_income_bonus(level + 1) * 100))
            if lt < req:
                remaining = max(0.0, req - lt)
                pct = min(100, int(round((lt / req) * 100)))
                return await interaction.response.send_message(
                    f"Reach **{fmt_money(req)}** Lifetime Earnings (this run) to prestige to **Prestige Lv {level + 1}** "
                    f"(`+{cur_bonus}%` → `+{nxt_bonus}%` permanent income).\n"
                    f"📊 **Progress:** `{fmt_money(lt)} / {fmt_money(req)}` (`{pct}%`) — **`{fmt_money(remaining)}`** more needed!",
                    ephemeral=True,
                )
            bonus_bars = prestige_bonus_bars(lt, req)
            now = time.time()
            if now - float(getattr(view, "prestige_armed_at", 0.0)) > 20.0:
                view.prestige_armed_at = now
                return await interaction.response.send_message(
                    f"⚠️ **WARNING — KINGPIN PRESTIGE RESETS YOUR EMPIRE!**\n"
                    f"Resets your **Cash, Safe, Fronts, Vehicles, Weapons, Specialists, Stocks and active Heist** to starter gear.\n"
                    f"🏅 **You get:** **Prestige Lv {level} → {level + 1}** (`+{cur_bonus}%` → `+{nxt_bonus}%` income) "
                    f"and **+{bonus_bars} Gold Bar{'s' if bonus_bars != 1 else ''}** (more if you earn more over the requirement).\n"
                    f"✅ **Kept:** Prestige Level, Gold Bars, Black Market perks, tag, heist count, contract streak.\n"
                    f"📊 Next requirement after this: `{fmt_money(prestige_requirement(level + 1))}`\n\n"
                    f"👉 Click **Kingpin Prestige** again within **20 seconds** to confirm.",
                    ephemeral=True,
                )
            view.prestige_armed_at = 0.0

            fresh = default_player()
            for key in self.PRESTIGE_KEEP_KEYS:
                if key in p:
                    fresh[key] = p[key]
            fresh["prestige_level"] = level + 1
            fresh["gold_bars"] = int(p.get("gold_bars", 0)) + bonus_bars
            fresh["economy_version"] = ECONOMY_VERSION
            await self.save_player(gid, uid, fresh)
        view.selected_vehicle = "blista"
        view.selected_weapon = "weapon_pistol"
        await view.refresh(
            interaction,
            note=f"**NEW IDENTITY!** Reached **Prestige Lv {level + 1}** (`+{nxt_bonus}%` permanent income) "
                 f"and earned **+{bonus_bars} Gold Bar{'s' if bonus_bars != 1 else ''}**!",
        )

    async def show_leaderboard(self, interaction: discord.Interaction):
        all_members = await self.config.all_members(interaction.guild)
        rows = []
        for uid, mdata in all_members.items():
            raw = mdata.get("state_json")
            if not raw:
                continue
            try:
                pdata = json.loads(raw)
            except Exception:
                continue
            member = interaction.guild.get_member(uid)
            name = member.display_name if member else f"User {uid}"
            veh = VEHICLE_MAP.get(pdata.get("equipped_vehicle", "blista"), VEHICLES[0])["name"]
            rows.append((int(pdata.get("prestige_level", 0)), float(pdata.get("lifetime_cash", 0.0)), name, veh, bool(pdata.get("veteran"))))

        rows.sort(key=lambda x: (x[0], x[1]), reverse=True)
        top = rows[:10]
        if not top:
            return await interaction.response.send_message("No syndicates active in this server yet!", ephemeral=True)

        desc = []
        for idx, (plv, lt, name, veh, vet) in enumerate(top, 1):
            p_str = f"Prestige Lv {plv} • " if plv else ""
            v_str = " 🎖️" if vet else ""
            desc.append(f"**#{idx} {name}**{v_str} — {p_str}{fmt_money(lt)} this run *(Ride: {veh})*")

        embed = discord.Embed(
            title=f"{interaction.guild.name} — Underworld Turf Leaderboard",
            description="\n".join(desc),
            color=discord.Color.gold(),
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    # -----------------------------------------------------------------
    # ROBBERY & CLAIMABLE DROPS
    # -----------------------------------------------------------------

    ROB_COOLDOWN_SECONDS = 2 * 3600  # 2-hour time lock per player

    def _random_drop_delay(self) -> float:
        # Spawn once every 1 hour (3600s)
        return 3600.0

    def _create_drop_payload(self, guild_id: int) -> Dict[str, Any]:
        now = time.time()
        drop_kinds = [
            ("SMUGGLER CASH CRATE", 2500.0, 12.0, 8.0),
            ("MERRYWEATHER SUPPLY DROP", 4000.0, 20.0, 18.0),
            ("CARTEL STASH DROP", 6500.0, 15.0, 12.0),
        ]
        title, base_cash, base_scrap, base_ammo = random.choice(drop_kinds)
        return {
            "id": f"drop_{int(now)}_{random.randint(100, 999)}",
            "guild_id": guild_id,
            "title": title,
            "base_cash": base_cash,
            "base_scrap": base_scrap,
            "base_ammo": base_ammo,
            "spawned_at": now,
            "expires_at": now + 900.0,
            "claimed_by": None,
            "channel_id": None,
            "message_id": None,
        }

    async def _delete_drop_message(self, guild: Optional[discord.Guild], drop: Dict[str, Any]):
        ch_id = drop.get("channel_id")
        msg_id = drop.get("message_id")
        if not ch_id or not msg_id:
            return
        ch = (guild.get_channel(int(ch_id)) if guild else None) or self.bot.get_channel(int(ch_id))
        if isinstance(ch, discord.abc.Messageable):
            try:
                msg = await ch.fetch_message(int(msg_id))
                await msg.delete()
            except Exception:
                pass

    async def _cleanup_expired_drops(self, now: Optional[float] = None):
        current = now if now is not None else time.time()
        expired_guilds = [
            gid for gid, d in self.active_drops.items()
            if current > float(d.get("expires_at", 0))
        ]
        for gid in expired_guilds:
            drop = self.active_drops.pop(gid, None)
            if drop and drop.get("claimed_by") is None:
                await self._delete_drop_message(self.bot.get_guild(gid), drop)

    async def _auto_drop_loop(self):
        await self.bot.wait_until_ready()
        while True:
            try:
                now = time.time()
                await self._cleanup_expired_drops(now)
                for guild in list(self.bot.guilds):
                    try:
                        await self._check_convoy_escape(guild, now)
                        await self._auto_events_for_guild(guild, now)
                    except asyncio.CancelledError:
                        raise
                    except Exception:
                        log.exception("Vice Syndicate auto-event tick failed for guild %s", guild.id)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Vice Syndicate auto-event loop error")
            await asyncio.sleep(30)

    async def _auto_events_for_guild(self, guild: discord.Guild, now: float):
        if not await self.config.guild(guild).auto_drops():
            return
        # Don't spawn invisible events: without a reachable drop channel nobody would see them
        if await self._resolve_drop_channel(guild) is None:
            return

        # --- Contraband Drop (every 1h, skipped while one is still on the board) ---
        next_t = self.next_drop_at.get(guild.id)
        if next_t is None:
            self.next_drop_at[guild.id] = now + self._random_drop_delay()
        elif now >= next_t:
            existing = self.active_drops.get(guild.id)
            if not (existing and now <= float(existing.get("expires_at", 0))):
                drop = self._create_drop_payload(guild.id)
                self.active_drops[guild.id] = drop
                await self._post_drop_announcement(guild, drop)
            self.next_drop_at[guild.id] = now + self._random_drop_delay()

        # --- Armored Convoy (every 1h, staggered 30m from drops; independent of the drop above) ---
        c_next = self.next_convoy_at.get(guild.id)
        if c_next is None:
            base_drop = self.next_drop_at.get(guild.id, now + 3600.0)
            stagger = base_drop - 1800.0
            self.next_convoy_at[guild.id] = stagger if stagger > now else (base_drop + 1800.0)
        elif now >= c_next:
            self.next_convoy_at[guild.id] = now + 3600.0
            await self._spawn_convoy_event(guild, replace=False)

    async def _resolve_drop_channel(
        self, guild: discord.Guild, fallback: Optional[discord.abc.Messageable] = None
    ) -> Optional[discord.abc.Messageable]:
        configured_id = await self.config.guild(guild).drop_channel_id()
        if configured_id:
            # Only channels of THIS server. (bot.get_channel would also find a channel on another server the bot
            # is in, which made other servers post their drops/convoys here.)
            ch = guild.get_channel(int(configured_id))
            if isinstance(ch, discord.abc.Messageable) and getattr(getattr(ch, "guild", None), "id", None) == guild.id:
                return ch
        return fallback

    async def _post_drop_announcement(
        self,
        guild: discord.Guild,
        drop: Dict[str, Any],
        fallback_channel: Optional[discord.abc.Messageable] = None,
    ):
        target_ch = await self._resolve_drop_channel(guild, fallback=fallback_channel)
        if not target_ch:
            return
        desc = chr(10).join([
            "A contraband drop just hit Los Santos! **First player to press 📦 Claim Drop (or run `.claim`) takes the whole crate.**",
            "",
            f"• **Cash:** Scaling payout (starts at `{fmt_money(drop['base_cash'])}`)",
            f"• **Contraband:** `+{int(drop['base_scrap'])} Scrap` & `+{int(drop['base_ammo'])} Ammo`",
            f"• **🪙 Bonus:** `{int(DROP_GOLD_CHANCE * 100)}%` chance of **+1 Gold Bar**",
            f"• **Expires:** <t:{int(drop['expires_at'])}:R>",
        ])
        embed = discord.Embed(
            title=f"📦 {drop['title']} — LIVE DROP!",
            description=desc,
            color=discord.Color.from_rgb(0, 168, 255),
        )
        sent = await target_ch.send(embed=embed, view=self.drop_view)
        drop["channel_id"] = getattr(target_ch, "id", None)
        drop["message_id"] = getattr(sent, "id", None)

    @commands.command(name="rob")
    @commands.guild_only()
    async def rob_cmd(self, ctx: commands.Context, target: discord.Member):
        """Rob another player's liquid cash — they get 90s to press Defend!"""
        if target.bot or target.id == ctx.author.id:
            return await ctx.send("Pick another real syndicate player in this server to rob.")
        gid, a, b = ctx.guild.id, ctx.author.id, target.id
        if (gid, b) in self.pending_robs or (gid, a) in self.pending_robs:
            return await ctx.send("A stickup involving one of you is already in progress!")

        async with self.players_lock(gid, a, b):
            attacker, _ = await self.tick_and_load(gid, a)
            victim, _ = await self.tick_and_load(gid, b)

            now = time.time()
            revenge = attacker.get("revenge") or {}
            is_revenge = int(revenge.get("target", 0)) == b and float(revenge.get("until", 0.0)) > now
            last_rob = float(attacker.get("last_rob_at", 0.0))
            elapsed = now - last_rob
            if elapsed < self.ROB_COOLDOWN_SECONDS and not is_revenge:
                rem = self.ROB_COOLDOWN_SECONDS - elapsed
                return await ctx.send(
                    f"⏳ **Crew Cooling Off:** You can't run another `.rob` for **{fmt_duration(rem)}**."
                )

            victim_cash = float(victim.get("cash", 0.0))
            if victim_cash < 250.0:
                return await ctx.send(f"**{target.display_name}** is broke right now (under `$250` liquid cash)—not worth the heat.")

            attacker["last_rob_at"] = now
            if is_revenge:
                attacker.pop("revenge", None)
            await self.save_player(gid, a, attacker)
            victim_notify = bool((victim.get("notify") or {}).get("robbed"))

        self.pending_robs.update({(gid, a), (gid, b)})
        try:
            view = RobDefenseView(b, 90.0)
            rev_txt = "\n🔥 **REVENGE HIT** — cooldown ignored, +20% odds!" if is_revenge else ""
            warn = await ctx.send(
                content=target.mention,
                embed=discord.Embed(
                    title="🚨 STICKUP IN PROGRESS",
                    description=f"**{ctx.author.display_name}** is casing **{target.display_name}**'s stash!{rev_txt}\n"
                                f"{target.display_name}, press **🛡️ Defend!** within **90 seconds** to fight back (your Crew Power ×1.6).",
                    color=discord.Color.from_rgb(255, 92, 155),
                ),
                view=view,
                allowed_mentions=self._only_user(b),
            )
            if victim_notify:
                await self._dm(b, content=f"🚨 **{ctx.author.display_name}** is robbing you in **{ctx.guild.name}**! Defend now: {warn.jump_url}")
            await view.wait()
            defended = view.defended
            try:
                await warn.edit(view=None)
            except Exception:
                pass

            async with self.players_lock(gid, a, b):
                attacker, _ = await self.tick_and_load(gid, a)
                victim, _ = await self.tick_and_load(gid, b)
                now = time.time()
                atk_power = max(1.0, float(compute_stats(attacker)["crew_power"]))
                vic_power = max(1.0, float(compute_stats(victim)["crew_power"]))
                eff_vic_power = vic_power * (1.6 if defended else 1.0)
                success_chance = min(0.80, max(0.15, 0.45 * ((atk_power / eff_vic_power) ** 0.65)))
                if is_revenge:
                    success_chance = min(0.90, success_chance + 0.20)
                cur_cash = float(victim.get("cash", 0.0))
                odds_txt = f"`{int(atk_power):,}` vs `{int(eff_vic_power):,}`{' (defending)' if defended else ''} · {int(round(success_chance * 100))}% odds"
                bounty_won = 0.0

                if cur_cash < 100.0:
                    attacker["heat"] = min(5.0, float(attacker.get("heat", 0.0)) + 0.10)
                    await self.save_player(gid, a, attacker)
                    title, color = "💨 EMPTY WALLET", discord.Color.dark_grey()
                    desc = f"**{target.display_name}** emptied their wallet before **{ctx.author.display_name}** got there. Nothing to steal!"
                elif random.random() <= success_chance:
                    steal_pct = random.uniform(0.08, 0.18)
                    stolen = min(cur_cash, max(100.0, round(victim_cash * steal_pct, 2)))
                    victim["cash"] = max(0.0, cur_cash - stolen)
                    attacker["cash"] = float(attacker.get("cash", 0.0)) + stolen
                    attacker["lifetime_cash"] = float(attacker.get("lifetime_cash", 0.0)) + stolen
                    attacker["heat"] = min(5.0, float(attacker.get("heat", 0.0)) + 0.35)
                    victim["revenge"] = {"target": a, "until": now + 1800.0}
                    add_note(victim, f"💸 **{ctx.author.display_name}** robbed you for **{fmt_money(stolen)}**! "
                                     f"Revenge window open for 30 min: `.rob @{ctx.author.display_name}` (no cooldown, +20% odds).")
                    bounty_won = await self._claim_bounty(gid, b)
                    if bounty_won > 0:
                        attacker["cash"] = float(attacker["cash"]) + bounty_won
                    await self.save_player(gid, a, attacker)
                    await self.save_player(gid, b, victim)
                    title, color = "💸 SCORE! Stickup Successful", discord.Color.from_rgb(241, 149, 172)
                    desc = chr(10).join([
                        f"**{ctx.author.display_name}** hit **{target.display_name}** and walked away with **{fmt_money(stolen)}**!",
                        f"• **Crew Power:** {odds_txt}",
                        f"• **Heat Gained:** `+0.35★` (Next `.rob` in **{fmt_duration(self.ROB_COOLDOWN_SECONDS)}**)",
                        *([f"• 🎯 **BOUNTY CLAIMED:** `+{fmt_money(bounty_won)}`"] if bounty_won > 0 else []),
                        f"• {target.display_name} has a **30-min revenge window**.",
                    ])
                else:
                    atk_cash = float(attacker.get("cash", 0.0))
                    fine = min(atk_cash, max(100.0, round(atk_cash * 0.05, 2)))
                    attacker["cash"] = max(0.0, atk_cash - fine)
                    attacker["heat"] = min(5.0, float(attacker.get("heat", 0.0)) + 0.25)
                    reward = round(fine * 0.5, 2) if defended else 0.0
                    if reward > 0:
                        victim["cash"] = float(victim.get("cash", 0.0)) + reward
                        await self.save_player(gid, b, victim)
                    await self.save_player(gid, a, attacker)
                    title, color = "🚨 BUSTED! Job Gone Sideways", discord.Color.from_rgb(178, 139, 192)
                    desc = chr(10).join([
                        f"**{ctx.author.display_name}** tried to hit **{target.display_name}** and got "
                        f"{'fought off' if defended else 'intercepted'}!",
                        f"• **Bail / Bribe Paid:** `{fmt_money(fine)}`",
                        *([f"• 🛡️ **{target.display_name}** collected `{fmt_money(reward)}` for defending!"] if reward > 0 else []),
                        f"• **Crew Power:** {odds_txt}",
                        f"• **Heat Gained:** `+0.25★` (Next `.rob` in **{fmt_duration(self.ROB_COOLDOWN_SECONDS)}**)",
                    ])
            await ctx.send(embed=discord.Embed(title=title, description=desc, color=color))
            if title.startswith("💸"):
                await self._add_market_event(gid, "rob")
        finally:
            self.pending_robs.discard((gid, a))
            self.pending_robs.discard((gid, b))

    @commands.command(name="spawndrop", aliases=["drop"])
    @commands.guild_only()
    @commands.admin_or_permissions(manage_guild=True)
    async def spawndrop_cmd(self, ctx: commands.Context):
        """Spawn a first-to-claim contraband drop in the configured drop channel."""
        await self._cleanup_expired_drops()
        prev = self.active_drops.pop(ctx.guild.id, None)
        if prev and prev.get("claimed_by") is None:
            await self._delete_drop_message(ctx.guild, prev)

        drop = self._create_drop_payload(ctx.guild.id)
        self.active_drops[ctx.guild.id] = drop
        await self._post_drop_announcement(ctx.guild, drop, fallback_channel=ctx.channel)
        target_ch = await self._resolve_drop_channel(ctx.guild, fallback=ctx.channel)
        if target_ch and getattr(target_ch, "id", None) != ctx.channel.id:
            await ctx.send(f"📦 Drop deployed in {target_ch.mention}!")

    @commands.command(name="claim", aliases=["grabdrop", "cdrop"])
    @commands.guild_only()
    async def claim_cmd(self, ctx: commands.Context):
        """Claim the active contraband drop before anyone else does (or press the 📦 button)!"""
        await self.try_claim_drop(ctx.guild, ctx.author, ctx=ctx)

    # -----------------------------------------------------------------
    # COMMANDS
    # -----------------------------------------------------------------

    @commands.group(name="vicesyndicate", aliases=["vs", "empire", "syndicate"], invoke_without_command=True)
    @commands.guild_only()
    async def empire_cmd(self, ctx: commands.Context):
        """Open your Vice Syndicate idle empire dashboard."""
        async with self.player_lock(ctx.guild.id, ctx.author.id):
            p, _ = await self.tick_and_load(ctx.guild.id, ctx.author.id)
            heist_report = p.pop("pending_heist_report", None)
            queued = p.pop("pending_notes", None)
            if heist_report is not None or queued:
                await self.save_player(ctx.guild.id, ctx.author.id, p)
        view = ViceDashboardView(self, ctx.author, p)
        embed, file = await self.build_tab_payload(
            ctx.author, p, "empire", view.selected_vehicle, view.selected_weapon, "\n".join(queued or []), heist_report
        )
        if file:
            view.message = await ctx.send(embed=embed, file=file, view=view)
        else:
            view.message = await ctx.send(embed=embed, view=view)

    @empire_cmd.command(name="restore")
    @commands.guild_only()
    @commands.admin_or_permissions(manage_guild=True)
    async def vs_restore_cmd(self, ctx: commands.Context, user_id: Optional[int] = None):
        """Restore a player's empire save using verified catalog IDs from this cog (`.vs restore <user_id>`)."""
        if user_id is None:
            return await ctx.send("Usage: `.vs restore <user_id>` — pick the player explicitly.")
        target_id = int(user_id)
        async with self.player_lock(ctx.guild.id, target_id):
            st, _ = await self.tick_and_load(ctx.guild.id, target_id)

            lifetime = max(float(st.get("lifetime_cash", 0.0)), 80_000_000.0)
            st["cash"] = max(float(st.get("cash", 0.0)), round(lifetime * 0.35, 2))
            st["lifetime_cash"] = lifetime
            st["scrap"] = max(float(st.get("scrap", 0.0)), 250.0)
            st["ammo"] = max(float(st.get("ammo", 0.0)), 250.0)

            # Populate fronts dynamically using valid FRONT_MAP keys
            valid_fronts = {}
            for idx, f in enumerate(FRONTS):
                fid = f["id"]
                if idx < 5:
                    valid_fronts[fid] = min(MAX_FRONT_LEVEL, 20)
                elif idx < 8:
                    valid_fronts[fid] = min(MAX_FRONT_LEVEL, 16)
                else:
                    valid_fronts[fid] = min(MAX_FRONT_LEVEL, 12)
            st["fronts"] = valid_fronts

            # Populate vehicles dynamically using valid VEHICLES list (up to top mid-late tier)
            veh_slice = VEHICLES[: min(len(VEHICLES), 10)]
            st["owned_vehicles"] = [v["id"] for v in veh_slice]
            top_v = veh_slice[-1]["id"]
            st["equipped_vehicle"] = top_v
            st["vehicle_upgrades"] = {
                v["id"]: min(MAX_GEAR_UPGRADE, 6 + idx)
                for idx, v in enumerate(veh_slice[-3:])
            }

            # Populate weapons dynamically using valid WEAPONS list
            wep_slice = WEAPONS[: min(len(WEAPONS), 9)]
            st["owned_weapons"] = [w["id"] for w in wep_slice]
            top_w = wep_slice[-1]["id"]
            st["equipped_weapon"] = top_w
            st["weapon_upgrades"] = {
                w["id"]: min(MAX_GEAR_UPGRADE, 6 + idx)
                for idx, w in enumerate(wep_slice[-3:])
            }

            st["specialists"] = [s["id"] for s in SPECIALISTS]
            await self.save_player(ctx.guild.id, target_id, st)

        member = ctx.guild.get_member(target_id)
        label = member.display_name if member else f"User `{target_id}`"
        await ctx.send(
            f"✅ Restored **{label}** (`{target_id}`) with valid catalog IDs! "
            f"(Cash: `{fmt_money(st['cash'])}`, Gold Bars: `{st.get('gold_bars', 0)}`, "
            f"Ride: `{VEHICLE_MAP[top_v]['name']}`, Weapon: `{WEAPON_MAP[top_w]['name']}`)"
        )

    @empire_cmd.command(name="setprestige")
    @commands.guild_only()
    @commands.admin_or_permissions(manage_guild=True)
    async def vs_setprestige_cmd(self, ctx: commands.Context, level: int = 1, user_id: Optional[int] = None):
        """Set a player's Prestige Level (permanent income bonus)."""
        target_id = int(user_id) if user_id is not None else ctx.author.id
        lvl = max(0, int(level))
        async with self.player_lock(ctx.guild.id, target_id):
            st, _ = await self.tick_and_load(ctx.guild.id, target_id)
            st["prestige_level"] = lvl
            await self.save_player(ctx.guild.id, target_id, st)
        member = ctx.guild.get_member(target_id)
        label = member.display_name if member else f"User `{target_id}`"
        await ctx.send(f"✅ Set **{label}**'s Prestige Level to **{lvl}** (`+{int(round(prestige_income_bonus(lvl) * 100))}%` income).")

    @empire_cmd.command(name="setgold")
    @commands.guild_only()
    @commands.admin_or_permissions(manage_guild=True)
    async def vs_setgold_cmd(self, ctx: commands.Context, amount: int, user_id: Optional[int] = None):
        """Set a player's Gold Bars (Black Market currency)."""
        target_id = int(user_id) if user_id is not None else ctx.author.id
        val = max(0, int(amount))
        async with self.player_lock(ctx.guild.id, target_id):
            st, _ = await self.tick_and_load(ctx.guild.id, target_id)
            st["gold_bars"] = val
            await self.save_player(ctx.guild.id, target_id, st)
        member = ctx.guild.get_member(target_id)
        label = member.display_name if member else f"User `{target_id}`"
        await ctx.send(f"✅ Set **{label}**'s Gold Bars to **{val}**.")

    @empire_cmd.command(name="setcash")
    @commands.guild_only()
    @commands.admin_or_permissions(manage_guild=True)
    async def vs_setcash_cmd(self, ctx: commands.Context, amount: float, user_id: Optional[int] = None):
        """Set a player's liquid cash cleanly."""
        if not math.isfinite(float(amount)):
            return await ctx.send("Amount must be a normal number.")
        target_id = int(user_id) if user_id is not None else ctx.author.id
        val = max(0.0, round(float(amount), 2))
        async with self.player_lock(ctx.guild.id, target_id):
            st, _ = await self.tick_and_load(ctx.guild.id, target_id)
            st["cash"] = val
            if float(st.get("lifetime_cash", 0.0)) < val:
                st["lifetime_cash"] = val
            await self.save_player(ctx.guild.id, target_id, st)
        member = ctx.guild.get_member(target_id)
        label = member.display_name if member else f"User `{target_id}`"
        await ctx.send(f"✅ Set **{label}**'s cash to **{fmt_money(val)}**.")

    @empire_cmd.command(name="admin", aliases=["settings", "config"])
    @commands.guild_only()
    @commands.admin_or_permissions(manage_guild=True)
    async def vs_admin_cmd(self, ctx: commands.Context):
        """Open the Vice Syndicate server admin panel to configure the drop channel."""
        view = ViceAdminView(self, ctx.author)
        embed = await view.build_embed(ctx.guild)
        view.message = await ctx.send(embed=embed, view=view)

    # =====================================================================
    # ENDGAME MULTIPLAYER: TURF DISTRICTS & ARMORED CONVOY RAID BOSS
    # =====================================================================

    async def _get_convoy(self, guild_id: int) -> Dict[str, Any]:
        raw = await self.config.guild_from_id(int(guild_id)).convoy_json()
        try:
            return json.loads(raw) if raw else {}
        except Exception:
            return {}

    async def _save_convoy(self, guild_id: int, convoy: Dict[str, Any]):
        await self.config.guild_from_id(int(guild_id)).convoy_json.set(json.dumps(convoy))

    async def _spawn_convoy_event(self, guild: discord.Guild, fallback_channel: Optional[discord.abc.Messageable] = None,
                                  replace: bool = True):
        # One spawn at a time per server (auto-loop + admin button + .spawnconvoy can't overlap anymore)
        async with self.guild_lock("convoy_spawn", guild.id):
            await self._spawn_convoy_locked(guild, fallback_channel, replace)

    async def _spawn_convoy_locked(self, guild: discord.Guild, fallback_channel: Optional[discord.abc.Messageable], replace: bool):
        if not replace:
            cur = await self._get_convoy(guild.id)
            if cur and not cur.get("finalized") and float(cur.get("hp", 0)) > 0 and time.time() <= float(cur.get("expires_at", 0)):
                return  # a live convoy is already running
        target_ch = await self._resolve_drop_channel(guild, fallback=fallback_channel)
        if not target_ch:
            return
        convoy = await self._build_convoy(guild)
        async with self.guild_lock("convoy", guild.id):
            old = await self._get_convoy(guild.id)
            await self._save_convoy(guild.id, convoy)
        if old and not old.get("finalized") and float(old.get("hp", 0)) > 0:
            await self._finalize_convoy_message(old, "🚛 CONVOY REROUTED", "This convoy was replaced by a new one.", discord.Color.dark_grey())
        try:
            sent = await target_ch.send(
                content="🚛 **ARMORED CONVOY RAID BOSS SPAWNED!**",
                embed=self._convoy_embed(guild, convoy),
                file=self._convoy_file(convoy),
                view=self.convoy_view,
            )
        except Exception:
            log.exception("Vice Syndicate: could not post convoy message")
            return
        async with self.guild_lock("convoy", guild.id):
            cur = await self._get_convoy(guild.id)
            if cur and cur.get("expires_at") == convoy["expires_at"]:
                cur["channel_id"] = getattr(target_ch, "id", None)
                cur["message_id"] = sent.id
                await self._save_convoy(guild.id, cur)

    @commands.command(name="turf", aliases=["districts"])
    @commands.guild_only()
    async def turf_cmd(self, ctx: commands.Context):
        """View controllable Los Santos Turf Districts and live income bonuses."""
        turf = await self.get_guild_turf(ctx.guild.id)
        lines = []
        for t in TURF_DISTRICTS:
            tid = t["id"]
            info = turf.get(tid)
            bonus_pct = int(round(t["bonus"] * 100))
            if info and info.get("owner_id"):
                oid = int(info["owner_id"])
                member = ctx.guild.get_member(oid)
                owner_name = member.display_name if member else f"User {oid}"
                cur_val = float(info.get("value", t["base_cost"]))
                takeover_cost = round(cur_val * 1.25, 2)
                lines.append(
                    f"👑 **{t['name']}** (`{tid}`) — **+{bonus_pct}% Cash**\n"
                    f"└ Held by **{owner_name}** • Req Power: `{t['req_power']:,}` • Takeover Cost: `{fmt_money(takeover_cost)}`"
                )
            else:
                lines.append(
                    f"🏳️ **{t['name']}** (`{tid}`) — **+{bonus_pct}% Cash**\n"
                    f"└ *Unclaimed* • Req Power: `{t['req_power']:,}` • Claim Cost: `{fmt_money(t['base_cost'])}`"
                )
        lines.append("\nRun **`.takeover <district_id>`** (e.g. `.takeover del_perro`) to claim or seize a district!")
        embed = discord.Embed(
            title="🗺️ LOS SANTOS TURF CONTROL",
            description=chr(10).join(lines),
            color=discord.Color.from_rgb(0, 212, 255),
        )
        await ctx.send(embed=embed)

    @commands.command(name="takeover", aliases=["claimturf"])
    @commands.guild_only()
    async def takeover_cmd(self, ctx: commands.Context, district_id: str):
        """Claim an unclaimed Turf District or launch a Hostile Takeover against its holder."""
        tid = district_id.strip().lower()
        if tid not in TURF_MAP:
            valid_ids = ", ".join(f"`{t['id']}`" for t in TURF_DISTRICTS)
            return await ctx.send(f"Unknown district. Choose from: {valid_ids}")

        t = TURF_MAP[tid]
        async with self.guild_lock("turf", ctx.guild.id):
            turf = await self.get_guild_turf(ctx.guild.id)
            existing = turf.get(tid)
            owner_id_locked = int(existing.get("owner_id", 0)) if existing else 0
            lock_ids = [ctx.author.id] + ([owner_id_locked] if owner_id_locked else [])
            async with self.players_lock(ctx.guild.id, *lock_ids):
                attacker, _ = await self.tick_and_load(ctx.guild.id, ctx.author.id)
                atk_stats = compute_stats(attacker)
                atk_power = int(atk_stats["crew_power"])

                if atk_power < int(t["req_power"]):
                    return await ctx.send(
                        f"Need at least **{t['req_power']:,} Crew Power** to contest **{t['name']}** (you have `{atk_power:,}`)."
                    )

                if not existing or not existing.get("owner_id"):
                    cost = float(t["base_cost"])
                    if float(attacker.get("cash", 0.0)) < cost:
                        return await ctx.send(f"Need **{fmt_money(cost)}** to claim **{t['name']}**.")
                    attacker["cash"] = float(attacker["cash"]) - cost
                    turf[tid] = {"owner_id": ctx.author.id, "value": cost, "claimed_at": time.time()}
                    await self.save_player(ctx.guild.id, ctx.author.id, attacker)
                    await self.save_guild_turf(ctx.guild.id, turf)
                    return await ctx.send(
                        f"👑 **{ctx.author.display_name}** claimed **{t['name']}** for `{fmt_money(cost)}` "
                        f"(**+{int(round(t['bonus'] * 100))}%** passive cash bonus)!"
                    )

                owner_id = int(existing["owner_id"])
                if owner_id == ctx.author.id:
                    return await ctx.send(f"You already control **{t['name']}**!")

                cur_val = float(existing.get("value", t["base_cost"]))
                takeover_cost = round(cur_val * 1.25, 2)
                if float(attacker.get("cash", 0.0)) < takeover_cost:
                    return await ctx.send(f"Need **{fmt_money(takeover_cost)}** to launch a Hostile Takeover of **{t['name']}**.")

                defender, _ = await self.tick_and_load(ctx.guild.id, owner_id)
                def_stats = compute_stats(defender)
                def_power = max(1.0, float(def_stats["crew_power"]))

                attacker["cash"] = float(attacker["cash"]) - takeover_cost
                odds = min(0.85, max(0.20, 0.50 * ((atk_power / def_power) ** 0.70)))
                owner_member = ctx.guild.get_member(owner_id)
                owner_name = owner_member.display_name if owner_member else f"User {owner_id}"

                if random.random() <= odds:
                    payout_to_old = round(takeover_cost * 0.50, 2)
                    defender["cash"] = float(defender.get("cash", 0.0)) + payout_to_old
                    turf[tid] = {"owner_id": ctx.author.id, "value": takeover_cost, "claimed_at": time.time()}
                    await self.save_player(ctx.guild.id, ctx.author.id, attacker)
                    await self.save_player(ctx.guild.id, owner_id, defender)
                    await self.save_guild_turf(ctx.guild.id, turf)
                    await ctx.send(
                        f"🔥 **HOSTILE TAKEOVER!** **{ctx.author.display_name}** seized **{t['name']}** from **{owner_name}** "
                        f"(`{atk_power:,}` vs `{int(def_power):,}` Power • {int(round(odds * 100))}% odds)! "
                        f"**{owner_name}** received `{fmt_money(payout_to_old)}` in buyout compensation."
                    )
                else:
                    await self.save_player(ctx.guild.id, ctx.author.id, attacker)
                    await ctx.send(
                        f"🛡️ **TAKEOVER REPELLED!** **{owner_name}** defended **{t['name']}** against **{ctx.author.display_name}** "
                        f"(`{atk_power:,}` vs `{int(def_power):,}` Power • {int(round(odds * 100))}% odds)!"
                    )

    @commands.command(name="spawnconvoy")
    @commands.guild_only()
    @commands.admin_or_permissions(manage_guild=True)
    async def spawnconvoy_cmd(self, ctx: commands.Context):
        """Spawn a server-wide Merryweather Gold Convoy Raid Boss."""
        await self._spawn_convoy_event(ctx.guild, fallback_channel=ctx.channel)
        target_ch = await self._resolve_drop_channel(ctx.guild, fallback=ctx.channel)
        if target_ch and getattr(target_ch, "id", None) != ctx.channel.id:
            await ctx.send(f"🚛 Armored Convoy deployed in {target_ch.mention}!")

    @commands.command(name="convoy")
    @commands.guild_only()
    async def convoy_cmd(self, ctx: commands.Context):
        """Convoy status — in the convoy's channel it moves the live panel back to the bottom."""
        now = time.time()
        convoy = await self._get_convoy(ctx.guild.id)
        if not convoy or now > float(convoy.get("expires_at", 0)) or float(convoy.get("hp", 0)) <= 0:
            next_t = self.next_convoy_at.get(ctx.guild.id)
            eta = f" Next convoy expected <t:{int(next_t)}:R>." if next_t else ""
            return await ctx.send(f"No active Armored Convoy in Los Santos right now.{eta}")
        if convoy.get("channel_id") and int(convoy["channel_id"]) == ctx.channel.id:
            if await self._bump_convoy_panel(ctx.guild, force=True):
                msg = getattr(ctx, "message", None)
                if msg is not None and getattr(getattr(msg, "author", None), "id", None) == ctx.author.id:
                    try:
                        await msg.delete()
                    except Exception:
                        pass
                return

        dmg_map = convoy.get("damage", {})
        sorted_dmg = sorted(dmg_map.items(), key=lambda x: float(x[1]), reverse=True)[:5]
        top_lines = []
        for idx, (uid_str, dmg) in enumerate(sorted_dmg, 1):
            m = ctx.guild.get_member(int(uid_str))
            uname = m.display_name if m else f"User {uid_str}"
            top_lines.append(f"`#{idx}` **{uname}** — `{int(dmg):,}` DMG")

        desc = chr(10).join([
            f"• **Remaining Armor HP:** `{int(convoy['hp']):,} / {int(convoy['max_hp']):,}`",
            f"• **Bounty:** ~2h of YOUR income each (×0.25–×2 by damage) + `{int(convoy['scrap_pot'])} Scrap` + `{int(convoy['ammo_pot'])} Ammo` + **1 Gold Bar** (top striker)",
            f"• **Escapes:** <t:{int(convoy['expires_at'])}:R>",
            "",
            "**Top Strikers:**",
            *(top_lines if top_lines else ["*No strikes yet — run `.attack`!*"]),
            "",
            "Attack with the buttons on the live convoy message, or `.attack` / `.attack sniper` / `.attack rpg`.",
        ])
        embed = discord.Embed(
            title=f"🚛 {convoy['name']}",
            description=desc,
            color=discord.Color.from_rgb(245, 185, 66),
        )
        await ctx.send(embed=embed)

    @commands.command(name="attack", aliases=["raidconvoy", "strike"])
    @commands.guild_only()
    async def attack_convoy_cmd(self, ctx: commands.Context, kind: str = "pistol"):
        """Strike the convoy: `.attack` (pistol) · `.attack sniper` (25 Ammo, ×2) · `.attack rpg` (60 Ammo + 40 Scrap, ×4)."""
        text, embed = await self._convoy_strike(ctx.guild, ctx.author, (kind or "pistol").strip().lower())
        if embed is not None:
            return await ctx.send(content=text, embed=embed)
        await ctx.send(text, delete_after=15)
        # Also remove the player's own ".attack" message so the live panel stays near the bottom
        # (only if it really is their command message — not the dashboard when used from the Ops tab).
        msg = getattr(ctx, "message", None)
        if msg is not None and getattr(getattr(msg, "author", None), "id", None) == ctx.author.id:
            try:
                await msg.delete(delay=15)
            except Exception:
                pass

    # =====================================================================
    # GOLD BAR BLACK MARKET, CONTRABAND CRAFTING & STOCK EXCHANGE
    # =====================================================================

    @commands.command(name="blackmarket", aliases=["bm", "perks"])
    @commands.guild_only()
    async def blackmarket_cmd(self, ctx: commands.Context, perk_id: Optional[str] = None):
        """Spend Prestige Gold Bars on permanent perks (.bm or .bm <perk_id>)."""
        async with self.player_lock(ctx.guild.id, ctx.author.id):
            p, _ = await self.tick_and_load(ctx.guild.id, ctx.author.id)
            bm = p.setdefault("black_market", {})
            gold = int(p.get("gold_bars", 0))

            if not perk_id:
                lines = [f"**Your Gold Bars:** `{gold}` (Spent Gold Bars keep their perk forever!)", ""]
                for b in BLACK_MARKET_PERKS:
                    lv = int(bm.get(b["id"], 0))
                    cost = b["base_cost"] * (lv + 1)
                    status = "**MAXED**" if lv >= b["max_lv"] else f"Next: `{cost} Gold Bar(s)`"
                    lines.append(f"• **{b['name']}** (`{b['id']}`) — `Lvl {lv}/{b['max_lv']}` • {status}\n  └ *{b['desc']}*")
                lines.append("\nRun **`.bm <perk_id>`** (e.g. `.bm swiss_launder`) to buy an upgrade!")
                embed = discord.Embed(
                    title="🏴 GOLD BAR BLACK MARKET",
                    description=chr(10).join(lines),
                    color=discord.Color.from_rgb(245, 185, 66),
                )
                return await ctx.send(embed=embed)

            pid = perk_id.strip().lower()
            if pid not in BM_MAP:
                valid_perks = ", ".join(f"`{b['id']}`" for b in BLACK_MARKET_PERKS)
                return await ctx.send(f"Unknown perk. Choose from: {valid_perks}")

            b = BM_MAP[pid]
            lv = int(bm.get(pid, 0))
            if lv >= b["max_lv"]:
                return await ctx.send(f"**{b['name']}** is already maxed out (`Lvl {lv}/{b['max_lv']}`)!")

            cost = b["base_cost"] * (lv + 1)
            if gold < cost:
                return await ctx.send(f"Need **{cost} Gold Bar(s)** for **{b['name']}** (you have `{gold}`).")

            p["gold_bars"] = gold - cost
            bm[pid] = lv + 1
            await self.save_player(ctx.guild.id, ctx.author.id, p)
            await ctx.send(f"🏴 Upgraded **{b['name']}** to **`Lvl {lv + 1}/{b['max_lv']}`** for `{cost} Gold Bar(s)`!")

    @commands.command(name="craft", aliases=["forge", "refine"])
    @commands.guild_only()
    async def craft_cmd(self, ctx: commands.Context, recipe: Optional[str] = None):
        """Craft high-tier items from Scrap & Ammo (.craft or .craft <recipe>)."""
        async with self.player_lock(ctx.guild.id, ctx.author.id):
            p, _ = await self.tick_and_load(ctx.guild.id, ctx.author.id)
            scrap = float(p.get("scrap", 0.0))
            ammo = float(p.get("ammo", 0.0))

            if not recipe:
                desc = chr(10).join([
                    f"**Your Stockpile:** `{fmt_num(scrap)} Scrap` • `{fmt_num(ammo)} Ammo`",
                    "",
                    "• **`scrubber`** — Wipe all Wanted Stars to `0.0★` *(Cost: `50 Scrap` + `50 Ammo`)*",
                    "• **`overdrive`** — `2×` Global Cash Income for 2 hours *(Cost: `250 Scrap` + `250 Ammo`)*",
                    "• **`bond`** — Instant Cash Payout equal to `3 hours` of your current empire income *(Cost: `600 Scrap` + `600 Ammo`)*",
                    "• **`goldbar`** — Forge `1` Gold Bar, **once per day** *(Cost: `5,000 Scrap` + `5,000 Ammo`)*",
                    "",
                    "Run **`.craft <recipe>`** (e.g. `.craft overdrive`) to forge!",
                ])
                return await ctx.send(embed=discord.Embed(title="⚒️ SYNDICATE CONTRABAND FOUNDRY", description=desc, color=discord.Color.from_rgb(0, 212, 255)))

            r = recipe.strip().lower()
            if r == "scrubber":
                if scrap < 50 or ammo < 50:
                    return await ctx.send("Need `50 Scrap` and `50 Ammo` to craft a **Heat Scrubber**.")
                p["scrap"] = scrap - 50
                p["ammo"] = ammo - 50
                p["heat"] = 0.0
                bump_contract(p, "craft")
                await self.save_player(ctx.guild.id, ctx.author.id, p)
                return await ctx.send("🧼 Crafted **Heat Scrubber** — Wanted Level wiped to `0.0★`!")

            if r == "overdrive":
                if scrap < 250 or ammo < 250:
                    return await ctx.send("Need `250 Scrap` and `250 Ammo` to craft an **Empire Overdrive**.")
                p["scrap"] = scrap - 250
                p["ammo"] = ammo - 250
                p["overdrive_until"] = max(time.time(), float(p.get("overdrive_until", 0.0))) + 7200.0
                bump_contract(p, "craft")
                await self.save_player(ctx.guild.id, ctx.author.id, p)
                return await ctx.send(f"⚡ **EMPIRE OVERDRIVE ACTIVATED!** `2×` global cash income until <t:{int(p['overdrive_until'])}:R>!")

            if r == "bond":
                if scrap < 600 or ammo < 600:
                    return await ctx.send("Need `600 Scrap` and `600 Ammo` to forge a **Bearer Cash Bond**.")
                stats = compute_stats(p)
                payout = max(25_000.0, round(stats["cash_hr"] * 3.0, 2))
                p["scrap"] = scrap - 600
                p["ammo"] = ammo - 600
                p["cash"] = float(p.get("cash", 0.0)) + payout
                p["lifetime_cash"] = float(p.get("lifetime_cash", 0.0)) + payout
                bump_contract(p, "craft")
                await self.save_player(ctx.guild.id, ctx.author.id, p)
                return await ctx.send(f"💵 Cashed in **Bearer Bond** for **`+{fmt_money(payout)}`**!")

            if r == "goldbar":
                crafts = daily_counter(p, "goldbar_crafts")
                if crafts["count"] >= GOLDBAR_CRAFTS_PER_DAY:
                    return await ctx.send(f"🪙 You already forged a Gold Bar today — next one <t:{(crafts['day'] + 1) * 86400}:R>.")
                if scrap < 5000 or ammo < 5000:
                    return await ctx.send("Need `5,000 Scrap` and `5,000 Ammo` to forge a **Gold Bar**.")
                p["scrap"] = scrap - 5000
                p["ammo"] = ammo - 5000
                p["gold_bars"] = int(p.get("gold_bars", 0)) + 1
                crafts["count"] += 1
                bump_contract(p, "craft")
                await self.save_player(ctx.guild.id, ctx.author.id, p)
                return await ctx.send(f"🪙 Forged **+1 Gold Bar** (Total: **{p['gold_bars']}**)!")

            await ctx.send("Unknown recipe. Choose `scrubber`, `overdrive`, `bond`, or `goldbar`.")

    def _current_stock_prices(self) -> Dict[str, float]:
        """Base prices (no market events). Use get_stock_prices(guild_id) for live, event-adjusted prices."""
        bucket = int(time.time() // 900)
        return {sym: self._price_at_bucket(sym, bucket) for sym in STOCK_TICKERS}

    @commands.command(name="stocks", aliases=["market", "bawsaq"])
    @commands.guild_only()
    async def stocks_cmd(self, ctx: commands.Context, ticker: Optional[str] = None):
        """BAWSAQ prices & your portfolio. `.stocks <TICKER>` shows a 24h chart."""
        async with self.player_lock(ctx.guild.id, ctx.author.id):
            p, _ = await self.tick_and_load(ctx.guild.id, ctx.author.id)
        prices, events = await self.get_stock_prices(ctx.guild.id)
        port = p.get("stocks", {})
        cap = self._position_cap(p)
        bucket = int(time.time() // 900)
        next_refresh = (bucket + 1) * 900

        sym = (ticker or "").strip().upper()
        if sym:
            if sym not in STOCK_TICKERS:
                return await ctx.send(f"Unknown ticker. Valid: {', '.join(STOCK_TICKERS.keys())}")
            points = [self._price_at_bucket(sym, k) for k in range(bucket - 95, bucket)] + [prices[sym]]
            held = int(port.get(sym, 0))
            sym_events = [e for e in events if e.get("sym") == sym]
            lines = [
                f"**{STOCK_TICKERS[sym]['name']}** — **`{fmt_money(prices[sym])}`** / share",
                f"You own: `{held:,}` (`{fmt_money(held * prices[sym])}`) · Max position: `{fmt_money(cap)}`",
                f"Next market tick: <t:{next_refresh}:R>",
            ]
            for e in sym_events:
                lines.append(f"📰 **{(float(e['mult']) - 1) * 100:+.0f}%** — {e['reason']} (ends <t:{int(e['until'])}:R>)")
            embed = discord.Embed(title=f"📈 {sym} · BAWSAQ", description="\n".join(lines), color=discord.Color.from_rgb(0, 168, 255))
            embed.set_image(url="attachment://stock_chart.png")
            file = discord.File(self.renderer.render_stock_chart(sym, points), filename="stock_chart.png")
            return await ctx.send(embed=embed, file=file)

        lines = [f"Next market tick: <t:{next_refresh}:R> · Max position per ticker: `{fmt_money(cap)}`", ""]
        for s_sym, info in STOCK_TICKERS.items():
            pr = prices[s_sym]
            held = int(port.get(s_sym, 0))
            val_str = f" • You own: `{held:,}` (`{fmt_money(held * pr)}`)" if held > 0 else ""
            lines.append(f"• **`{s_sym}`** ({info['name']}) — **`{fmt_money(pr)}`** / share{val_str}")
        if events:
            lines += ["", "**📰 Market news:**"]
            for e in sorted(events, key=lambda x: float(x["until"])):
                lines.append(f"• `{e['sym']}` **{(float(e['mult']) - 1) * 100:+.0f}%** — {e['reason']} (ends <t:{int(e['until'])}:R>)")
        lines.append("\nUse **`.buyshares <TICKER> <amount>`**, **`.sellshares <TICKER> <amount>`** and **`.stocks <TICKER>`** for a chart!")
        await ctx.send(embed=discord.Embed(title="📈 BAWSAQ UNDERGROUND EXCHANGE", description=chr(10).join(lines), color=discord.Color.from_rgb(0, 168, 255)))

    @commands.command(name="buyshares", aliases=["buystock"])
    @commands.guild_only()
    async def buyshares_cmd(self, ctx: commands.Context, ticker: str, shares: int):
        """Buy shares on the BAWSAQ Underground Exchange."""
        sym = ticker.strip().upper()
        if sym not in STOCK_TICKERS:
            return await ctx.send(f"Unknown ticker. Valid: {', '.join(STOCK_TICKERS.keys())}")
        qty = max(1, int(shares))
        prices, _ = await self.get_stock_prices(ctx.guild.id)
        price = prices[sym]
        async with self.player_lock(ctx.guild.id, ctx.author.id):
            p, _ = await self.tick_and_load(ctx.guild.id, ctx.author.id)
            port = p.setdefault("stocks", {})
            held = int(port.get(sym, 0))
            cap = self._position_cap(p)
            room = int(cap // price) - held
            if room <= 0:
                return await ctx.send(f"📛 Position limit reached for `{sym}` (max `{fmt_money(cap)}` per ticker — grows with your income).")
            if qty > room:
                return await ctx.send(f"📛 You can buy at most **`{room:,}`** more `{sym}` shares (position limit `{fmt_money(cap)}`).")
            total_cost = round(price * qty, 2)
            if float(p.get("cash", 0.0)) < total_cost:
                return await ctx.send(f"Need **{fmt_money(total_cost)}** to buy `{qty:,}` shares of `{sym}`.")
            p["cash"] = float(p["cash"]) - total_cost
            port[sym] = held + qty
            await self.save_player(ctx.guild.id, ctx.author.id, p)
            await ctx.send(f"📈 Bought **`{qty:,}` shares of `{sym}`** at `{fmt_money(price)}` each (`{fmt_money(total_cost)}`).")

    @commands.command(name="sellshares", aliases=["sellstock"])
    @commands.guild_only()
    async def sellshares_cmd(self, ctx: commands.Context, ticker: str, shares: int):
        """Sell shares on the BAWSAQ Underground Exchange."""
        sym = ticker.strip().upper()
        if sym not in STOCK_TICKERS:
            return await ctx.send(f"Unknown ticker. Valid: {', '.join(STOCK_TICKERS.keys())}")
        prices, _ = await self.get_stock_prices(ctx.guild.id)
        price = prices[sym]
        async with self.player_lock(ctx.guild.id, ctx.author.id):
            p, _ = await self.tick_and_load(ctx.guild.id, ctx.author.id)
            port = p.setdefault("stocks", {})
            held = int(port.get(sym, 0))
            qty = min(held, max(1, int(shares)))
            if held <= 0:
                return await ctx.send(f"You don't own any shares of `{sym}`.")
            payout = round(price * qty, 2)
            port[sym] = held - qty
            p["cash"] = float(p.get("cash", 0.0)) + payout
            p["lifetime_cash"] = float(p.get("lifetime_cash", 0.0)) + payout
            await self.save_player(ctx.guild.id, ctx.author.id, p)
            await ctx.send(f"💰 Sold **`{qty:,}` shares of `{sym}`** for **`+{fmt_money(payout)}`**!")

    HELP_PAGES = [
        ("core", "🏙️ Getting Started & Dashboard"),
        ("upgrades", "⏫ Fronts, Garage & Armory"),
        ("heists", "🎭 Heists, Specialists & Co-op"),
        ("heat", "🚨 Heat & LSPD Raids"),
        ("ops", "⚡ Ops Tab & Daily Activities"),
        ("pvp", "🛡️ PvP, Turf, Crews & Convoy"),
        ("casino", "🎰 Races & Casino"),
        ("endgame", "👑 Prestige, Black Market & Stocks"),
        ("commands", "📜 All Commands & Notifications"),
    ]

    def _build_help_embed(self, page: str, is_admin: bool = False) -> discord.Embed:
        nl = chr(10)
        pink, cyan, gold = discord.Color.from_rgb(255, 75, 145), discord.Color.from_rgb(0, 212, 255), discord.Color.gold()
        if page == "upgrades":
            desc = nl.join([
                "**🏭 Criminal Fronts (`.vs` → Fronts)** — 16 businesses, each up to `Lvl 25`. Every level costs 20% more; "
                "levels **10 and 25** multiply that front's cash ×1.25.",
                "• **Dropdown** — pick a front to upgrade it. Each option shows cost & exact income gain.",
                "• **+1 Cheapest Front** — buys the single cheapest next level.",
                "• **⏫ Max Upgrade All** — keeps buying the cheapest next level across all fronts **until your cash runs out**. "
                "The button shows how many levels & how much it will cost.",
                "• **🔁 Select Mode** — switch the dropdown between **+1 level** and **MAX levels** "
                "(MAX = buy every level of that one front you can afford).",
                "• Max upgrades only use **liquid cash** and never buy a level you can't fully pay for. Collect your Safe first to spend it.",
                "",
                "**🚗 Garage** — buy rides with cash. Speed + Armor add Crew Power, and each ride gives a passive cash bonus. "
                "**Tune** costs Scrap (`10 × next level`, up to `+30`): **Tune Ride** = +1, **⏫ Tune Max** = every level your Scrap covers.",
                "**🔫 Armory** — buy weapons with cash. Firepower adds Crew Power, and each weapon gives a heist payout bonus. "
                "**Mk II** mods cost Ammo the same way: **Mk II Mod** = +1, **⏫ Mk II Max** = all you can afford.",
                "**♻️ Sell (50%)** — sell any owned non-starter ride/weapon for 50% of its price + 50% of the Scrap/Ammo spent tuning it.",
            ])
            return discord.Embed(title="Vice Syndicate Guide — Fronts, Garage & Armory", description=desc, color=cyan)
        if page == "heists":
            desc = nl.join([
                "**Solo heists (`.vs` → Empire → dropdown)** — your crew works in the background (1h–48h). "
                "Odds depend on **Crew Power** vs the heist's requirement. Loot lands in your **Safe**.",
                "**Approach button** — cycles your plan before dispatching:",
                "• 🎯 **Standard** — no modifiers",
                "• 🤫 **Silent** — +10% odds, −15% payout, half Heat",
                "• 💥 **Aggressive** — −10% odds, +30% payout, +60% Heat, 25% faster",
                "• 🎭 **Big Con** — +5% odds, +15% payout, −20% Heat, 25% slower (needs **Lester**)",
                "**⚠️ Heist Event** — halfway through, a decision unlocks (guard / vault time-lock / police scanner). "
                "Answer it from the dashboard button or your DMs. Some options are gambles. Ignoring it costs −5% odds.",
                "",
                "**Co-op heists** — `.heist` lists heists, `.heist host <id>` opens a lobby. Others press **Join** (2–4 players), and the host presses **Start**. "
                "Crew Power is pooled, the payout gets +15% per extra member and is split evenly. Runs **alongside** your solo heist. `.heist status` shows progress.",
                "",
                "**Specialists (permanent hires)** — Lester (+30% heist payout, −20% time), Paige (+50% Scrap/Ammo), "
                "Agent 14 (+25% cash), Pavel (+24h vault, −40% Heat), Franklin (+45% cash, +15% Crew Power), "
                "Imani (−35% Heat, +10% heist odds, reveals raid routes), Tony (+65% cash), Ron (+100% Scrap/Ammo, +24h vault).",
            ])
            return discord.Embed(title="Vice Syndicate Guide — Heists", description=desc, color=discord.Color.from_rgb(178, 139, 192))
        if page == "heat":
            desc = nl.join([
                "**Wanted Stars (0–5★)** — fronts, heists, robberies and races raise Heat. Nightclub, Shell Corp and the relay/exchange fronts lower it. "
                "Every star gives **+8% cash** (notoriety), but…",
                "",
                "**🚨 LSPD Raids** — at **3★+** a raid can hit you (more stars = more often, max one per 3h, only if you played in the last 24h).",
                "• You get an alert with 3 routes: 🕳️ Tunnel · 🏢 Rooftops · 🚗 Car — **5 minutes** to choose.",
                "• The scanner tip rules out one wrong route. **Imani** reveals the safe one.",
                "• ✅ Right route → escape, −1★.",
                "• ❌ Wrong → lose 15% of Safe+cash.",
                "• ⏰ No answer → lose 25%.",
                "• Losses are capped at 6h of income.",
                "",
                "**Lowering Heat:** **Bribe Cops** (Empire tab, −1★ for 25% of your hourly income) · **Heat Scrubber** (Ops / `.craft scrubber`, 50 Scrap + 50 Ammo → 0★) · "
                "Lucky Wheel prize · escaping a raid.",
                "💡 `.vs notify` → *LSPD raids* sends the alert to your DMs so you can escape right there.",
            ])
            return discord.Embed(title="Vice Syndicate Guide — Heat & Raids", description=desc, color=discord.Color.from_rgb(255, 72, 72))
        if page == "ops":
            desc = nl.join([
                "**Ops tab (`.vs` → Ops)** — one-click shortcuts:",
                "• **Overdrive (2x 2h)** — 250 Scrap + 250 Ammo → 2× passive cash for 2 hours.",
                "• **Heat Scrubber** — 50 Scrap + 50 Ammo → Heat back to 0★.",
                "• **BM: +25% Cash** — spend Gold Bars on Swiss Laundering (max Lvl 20).",
                "• **Buy 1 MAZE Share** — at the live (event-adjusted) price.",
                "• **Attack Convoy** — Pistol strike on the active convoy.",
                "• **Smuggle Run** — `.run`, 15-min cooldown cash run.",
                "• **Claim Contracts** — claim finished daily objectives.",
                "• **Lucky Wheel** — free daily spin (`.wheel`).",
                "• **NPC Street Race** — quick race (`.race`).",
                "",
                "**📋 Daily Contracts (`.contracts` / `.contracts claim`)** — 3 new random objectives every day (UTC). "
                "Each pays cash + 100 Scrap/Ammo. Finishing all 3 grows your **streak**: day 3 → +1 Gold Bar, day 7 → +2, day 14 → +3, then +2 every 7 days.",
                "**⚒️ Foundry (`.craft`)** — `scrubber`, `overdrive`, `bond` (3h of income), `goldbar` (5,000 Scrap + 5,000 Ammo).",
                "**📦 Drops** — every hour a crate drops. The first to press **📦 Claim Drop** (or `.claim`) takes it, "
                "with a fixed **5%** chance of a bonus **+1 Gold Bar**.",
                "**Other:** `.achievements`, `.vstag <tag>` (HUD tag), `.crew`.",
            ])
            return discord.Embed(title="Vice Syndicate Guide — Ops & Daily Activities", description=desc, color=gold)
        if page == "pvp":
            desc = nl.join([
                "**🔫 Robbery (`.rob @user`, 2h cooldown)** — the target gets **90s to press 🛡️ Defend!** (their Crew Power ×1.6). "
                "Success steals 8–18% of their cash. A failed rob costs you a fine, and a defender who holds gets half of it.",
                "• Getting robbed opens a **30-min revenge window**: `.rob` the robber with no cooldown and +20% odds.",
                "• **Bounties:** `.bounty @user <amount>` (min $10K) — the first successful robber takes the pot. `.bounty` shows the hit list.",
                "",
                "**🗺️ Turf (`.turf` / `.takeover <id>`)** — 8 districts give +10% to +40% Safe cash. Hostile takeovers pay the old owner 50%.",
                "**🏴 Crews (`.crew create/join/leave`)** — up to 5 members, +5% Safe cash per member (max +20%).",
                "",
                "**🚛 Armored Convoy (`.convoy`)** — spawns hourly (30 min after drops). HP & bounty scale with active players. "
                "Hit it from the live message buttons or `.attack [pistol|sniper|rpg]`:",
                "• 🔫 **Pistol** — free",
                "• 🎯 **Sniper** — 25 Ammo, ×2",
                "• 🚀 **RPG** — 60 Ammo + 40 Scrap, ×4, own 3-min cooldown",
                "• All attacks share a 1-min cooldown. At 50% HP an **escort** arrives for 2 min, and damage then depends on your ride's Armor.",
                "• **Reward:** ~2h of **your own** income (×0.25–×2 by damage share) + Scrap/Ammo split by damage. "
                "The top striker also gets 1 Gold Bar (needs 2+ strikers, max 3/day).",
                "• Button hits update the panel directly (see **Recent hits**). If chat buries it, it moves back down by itself, "
                "or type `.convoy` in that channel to bring it to the bottom.",
            ])
            return discord.Embed(title="Vice Syndicate Guide — PvP, Turf, Crews & Convoy", description=desc, color=discord.Color.teal())
        if page == "casino":
            desc = nl.join([
                "**🏁 Street Races** — `.race` / `.race 50k` vs an NPC (2-min cooldown, ×1.9 on a win) · `.race @user 100k` PvP (winner takes the pot).",
                "Your ride's **Speed + tuning** matter. Everyone gets **one 🔥 NITRO**: press it while **🟢 NITRO WINDOW** shows for +22%, otherwise +8%.",
                "",
                "**🎰 Diamond Casino** (max bet = $10K or 6h of income, whichever is higher):",
                "• `.wheel` — free Lucky Wheel every 24h: cash, parts, Overdrive, Heat wipe, Gold Bar…",
                "• `.blackjack <bet>` (`.bj`) — Hit / Stand / Double. Blackjack pays 3:2, and the dealer stands on 17.",
                "• `.roulette <bet> <red|black|odd|even|low|high|green|0-36>` — 2× on even-money bets, 36× on a single number.",
                "• `.coinflip @user <bet>` (`.cf`) — 50/50 duel.",
                "",
                "Race & casino winnings don't count toward Lifetime Earnings (prestige can't be farmed). "
                "Stakes from interrupted games are refunded automatically.",
            ])
            return discord.Embed(title="Vice Syndicate Guide — Races & Casino", description=desc, color=discord.Color.from_rgb(0, 168, 120))
        if page == "endgame":
            desc = nl.join([
                "**👑 Kingpin Prestige** (Empire tab) — resets cash, Safe, fronts, gear, specialists, stocks & active heist for "
                "**+1 Prestige Level** and bonus **Gold Bars** (1 at the exact requirement, +1 for every doubling over it, max 10).",
                "• **Requirement:** `$5M × 2^level` Lifetime Earnings this run (Lv0 $5M · Lv5 $160M · Lv10 $5.12B · capped at $50B).",
                "• **Prestige bonus:** +15% income per level up to Lv10, +5% per level to Lv50, then +1% (heist payout: 2/3 of that).",
                "• **Gold Bars** are pure currency now (no income). Sources: prestige, drops (5%), Lucky Wheel, contract streaks, "
                "convoy top striker (2+ strikers, max 3/day), `.craft goldbar` (1/day).",
                "Prestige **keeps:** Prestige Level, Gold Bars, Black Market perks, tag, heist count, contract streak, notification settings.",
                "",
                "**🏴 Black Market (`.bm` / `.bm <perk>`)** — spend Gold Bars on permanent perks:",
                "• `swiss_launder` — +10% cash per level (max 20)",
                "• `offshore_vault` — +12h vault cap per level (max 10)",
                "• `bribed_dispatch` — −6% heist time per level (max 8)",
                "• `apex_tactician` — +12% Crew Power per level (max 15)",
                "",
                "**📈 BAWSAQ (`.stocks`, `.stocks <TICKER>` for a 24h chart)** — prices change every 15 min. "
                "`.buyshares <TICKER> <qty>` / `.sellshares <TICKER> <qty>`. Max position per ticker = $10M or 12h of income.",
                "**Market news moves prices for 1h:**",
                "• Convoy destroyed → MERRY −10%",
                "• Races → PEG +5%",
                "• Bank heists → MAZE −3% (stacks ×3)",
                "• Raids → MERRY +5%",
                "• Robberies → LIFE +3%",
                "• Drops → CLUCK +2%",
            ])
            return discord.Embed(title="Vice Syndicate Guide — Endgame", description=desc, color=gold)
        if page == "commands":
            desc = nl.join([
                "**Empire:** `.vs` (`.empire`) · `.vs help` / `.vshelp` · `.news` · `.vs notify` / `.vsnotify`",
                "**Heists:** `.heist` · `.heist host <id>` · `.heist status`",
                "**Daily:** `.contracts [claim]` · `.wheel` · `.run` · `.craft [recipe]` · `.claim`",
                "**PvP:** `.rob @user` · `.bounty [@user amount]` · `.race [@user] [wager]` · `.coinflip @user <bet>`",
                "**Casino:** `.blackjack <bet>` · `.roulette <bet> <choice>`",
                "**World:** `.convoy` · `.attack [pistol|sniper|rpg]` · `.turf` · `.takeover <id>` · `.crew` · leaderboard: Empire tab → **Server Turf Ranks**",
                "**Economy:** `.stocks [TICKER]` · `.buyshares` · `.sellshares` · `.bm [perk]` · `.achievements` · `.vstag <tag>`",
                "",
                "**🔔 DM notifications (`.vs notify`)** — toggle: heist finished · heist events (answer in DM) · Safe full · "
                "someone robbing you · LSPD raids (escape in DM) · race/coinflip challenges. All off by default.",
                "**Amounts** accept shortcuts: `50k`, `1.5m`, `2b`.",
            ])
            renamed = getattr(self, "renamed_commands", {})
            if renamed:
                desc += nl + nl + "**Renamed on this server (name clash with another plugin):** " + ", ".join(
                    f"`.{o}` → `.{n}`" for o, n in renamed.items())
            return discord.Embed(title="Vice Syndicate Guide — All Commands", description=desc, color=discord.Color.blurple())
        if page == "admin" and is_admin:
            desc = nl.join([
                "**Master Admin UI (`.vs admin`):**",
                "• Pick the drop channel and select any player.",
                "• Edit currencies, prestige, heat, Safe and all fronts (numbers like `2,500,000` accepted).",
                "• Unlock & max all gear, clear cooldowns & finish heists.",
                "• Toggle auto drops/convoys and **LSPD raids**, spawn a drop + convoy now.",
                "• Start **Happy Hour** (2× passive cash for 1h, extends if pressed again), or wipe a save (double-click confirm).",
                "",
                "**Quick commands:** `.spawndrop`, `.spawnconvoy`, `.vs setcash <amount> [user_id]`, "
                "`.vs setprestige <level> [user_id]`, `.vs setgold <amount> [user_id]`, `.vs restore <user_id>`.",
            ])
            return discord.Embed(title="Vice Syndicate Guide — Admin", description=desc, color=discord.Color.red())
        desc = nl.join([
            "**Vice Syndicate** is an idle crime empire: your businesses earn money **24/7, even while you're offline**.",
            "",
            "**`.vs` dashboard tabs:**",
            "• **💵 Green button** — collect your **Safe** (offline earnings, Scrap & Ammo). It fills for 24h by default, "
            "longer with Pavel/Ron/Offshore Vault.",
            "• **Empire** — your HUD (rank progress bar, Heat, active heist), heist dropdown + **Approach**, specialists, "
            "Bribe Cops, Turf Ranks, Prestige.",
            "• **Fronts** — buy & upgrade businesses, including **⏫ Max Upgrade** (see *Fronts, Garage & Armory*).",
            "• **Garage / Armory** — buy, equip, tune (+1 or **⏫ Max**) and sell rides & weapons.",
            "• **Ops** — shortcuts: Overdrive, Scrubber, Black Market, stocks, convoy, races, wheel, contracts.",
            "",
            "**🎯 Next goals** under the HUD tell you what to buy next and how long until you can afford it.",
            "**Crew Power** = ride Speed + Armor + weapon Firepower (+ boosts). It drives heists, robberies, turf and convoy damage.",
            "**Ranks** come from Lifetime Earnings (this run) — from *Street Hustler* ($0) up to *Vice Architect* ($100B).",
            "**🏁 Season 1:** the economy was rebuilt (K/M/B instead of Qa). Players from before carry the 🎖️ **VETERAN** tag.",
            "",
            "📰 New here or coming back? **`.news`** DMs you everything that changed (RO/EN). Use the dropdown below for each topic.",
        ])
        return discord.Embed(title="Vice Syndicate Guide — Getting Started", description=desc, color=pink)

    @commands.command(name="vshelp", aliases=["vicehelp", "vsguide"])
    @commands.guild_only()
    async def vshelp_cmd(self, ctx: commands.Context):
        """Open the full Vice Syndicate guide."""
        await self._send_help(ctx)

    async def _send_help(self, ctx: commands.Context):
        is_admin = bool(ctx.author.guild_permissions.manage_guild or await self.bot.is_owner(ctx.author))
        cog = self
        uid = ctx.author.id

        class HelpSelect(discord.ui.Select):
            def __init__(self):
                opts = [discord.SelectOption(label=label, value=key) for key, label in cog.HELP_PAGES]
                if is_admin:
                    opts.append(discord.SelectOption(label="🛠️ Admin Controls", value="admin"))
                super().__init__(placeholder="Select a guide section...", min_values=1, max_values=1, options=opts)

            async def callback(self, interaction: discord.Interaction):
                if interaction.user.id != uid:
                    return await interaction.response.send_message("Run `.vs help` to open your own guide.", ephemeral=True)
                await interaction.response.edit_message(embed=cog._build_help_embed(self.values[0], is_admin=is_admin), view=self.view)

        class HelpView(discord.ui.View):
            async def on_timeout(self):
                for item in self.children:
                    item.disabled = True
                if getattr(self, "message", None) is not None:
                    try:
                        await self.message.edit(view=self)
                    except Exception:
                        pass

        view = HelpView(timeout=600)
        view.add_item(HelpSelect())
        view.message = await ctx.send(embed=self._build_help_embed("core", is_admin=is_admin), view=view)

    @empire_cmd.command(name="help")
    @commands.guild_only()
    async def vs_sub_help_cmd(self, ctx: commands.Context):
        """Open the full Vice Syndicate guide."""
        await self._send_help(ctx)

    async def _get_crews(self, guild_id: int) -> dict:
        raw = await self.config.guild_from_id(int(guild_id)).crews_json()
        try:
            return json.loads(raw) if raw else {}
        except Exception:
            return {}

    async def _save_crews(self, guild_id: int, crews: dict):
        await self.config.guild_from_id(int(guild_id)).crews_json.set(json.dumps(crews))

    @commands.command(name="crew", aliases=["faction", "cartel"])
    @commands.guild_only()
    async def crew_cmd(self, ctx: commands.Context, action: Optional[str] = None, *, name: Optional[str] = None):
        no_ping = discord.AllowedMentions.none()
        async with self.guild_lock("crews", ctx.guild.id):
            crews = await self._get_crews(ctx.guild.id)
            act, uid = (action or "").strip().lower(), ctx.author.id
            if act == "create" and name:
                raw_name = name.strip()[:24]
                cname = discord.utils.escape_markdown(raw_name)
                if not raw_name:
                    return await ctx.send("Give your crew a name: `.crew create <name>`.")
                if any(uid in c.get("members", []) for c in crews.values()):
                    return await ctx.send("Leave your current crew first with `.crew leave`.")
                cid = raw_name.lower().replace(" ", "_")
                if cid in crews:
                    return await ctx.send("Crew name already taken.")
                crews[cid] = {"name": cname, "leader": uid, "members": [uid]}
                await self._save_crews(ctx.guild.id, crews)
                return await ctx.send(f"🏴 Founded Crew **{cname}**!", allowed_mentions=no_ping)
            if act == "join" and name:
                tkey = name.strip().lower().replace(" ", "_")
                if tkey not in crews:
                    return await ctx.send("Crew not found.")
                if any(uid in c.get("members", []) for c in crews.values()):
                    return await ctx.send("Already in a crew.")
                if len(crews[tkey].get("members", [])) >= 5:
                    return await ctx.send("Crew full (max 5).")
                crews[tkey].setdefault("members", []).append(uid)
                await self._save_crews(ctx.guild.id, crews)
                return await ctx.send(f"🤝 Joined **{crews[tkey]['name']}**!", allowed_mentions=no_ping)
            if act == "leave":
                for cid, c in list(crews.items()):
                    if uid in c.get("members", []):
                        c["members"].remove(uid)
                        if not c["members"]:
                            del crews[cid]
                        elif c.get("leader") == uid:
                            c["leader"] = c["members"][0]  # hand leadership to the next member
                        await self._save_crews(ctx.guild.id, crews)
                        return await ctx.send("Left crew.")
                return await ctx.send("Not in a crew.")
        lines = []
        for c in crews.values():
            names = ", ".join(
                (ctx.guild.get_member(m).display_name if ctx.guild.get_member(m) else str(m)) for m in c.get("members", [])
            )
            lines.append(f"🏴 **{c['name']}** (`+{min(20, len(c.get('members', [])) * 5)}%` Cash) — {names}")
        desc = chr(10).join(lines) or "*No crews yet. Use `.crew create <name>`!*"
        if len(desc) > 4000:
            desc = desc[:3990] + "…"
        await ctx.send(embed=discord.Embed(title="🏴 SYNDICATE CREWS", description=desc, color=discord.Color.gold()))

    @commands.command(name="contracts", aliases=["bounties", "daily"])
    @commands.guild_only()
    async def contracts_cmd(self, ctx: commands.Context, action: Optional[str] = None):
        """3 rotating daily contracts + streak rewards: `.contracts` / `.contracts claim`."""
        events_on = await self.config.guild(ctx.guild).auto_drops()
        gid, uid = ctx.guild.id, ctx.author.id
        async with self.player_lock(gid, uid):
            p, _ = await self.tick_and_load(gid, uid)
            cs = ensure_contracts(p, uid, events_on)
            prog, objs, claimed = cs["progress"], cs["objectives"], cs["claimed"]
            streak = p.get("contract_streak") or {"count": 0, "last_day": -1}
            stats = compute_stats(p)
            obj_cash = max(5_000.0, stats["cash_hr"] * 1.5)
            claim_lines: List[str] = []
            if (action or "").strip().lower() == "claim":
                for o in objs:
                    k = o["key"]
                    if int(prog.get(k, 0)) >= int(o["target"]) and k not in claimed:
                        p["cash"] = float(p.get("cash", 0.0)) + obj_cash
                        p["lifetime_cash"] = float(p.get("lifetime_cash", 0.0)) + obj_cash
                        p["scrap"] = float(p.get("scrap", 0.0)) + 100
                        p["ammo"] = float(p.get("ammo", 0.0)) + 100
                        claimed.append(k)
                        claim_lines.append(f"✅ {CONTRACT_POOL[k]['label'].format(n=o['target'])} → `+{fmt_money(obj_cash)}`, `+100 Scrap`, `+100 Ammo`")
                if len(claimed) >= len(objs) and not cs.get("streak_counted"):
                    day = cs["day"]
                    last = int(streak.get("last_day", -1))
                    count = int(streak.get("count", 0)) + 1 if last == day - 1 else (int(streak.get("count", 0)) if last == day else 1)
                    streak = {"count": count, "last_day": day}
                    p["contract_streak"] = streak
                    cs["streak_counted"] = True
                    p["scrap"] = float(p.get("scrap", 0.0)) + 300
                    p["ammo"] = float(p.get("ammo", 0.0)) + 300
                    gb = contract_streak_reward(count)
                    p["gold_bars"] = int(p.get("gold_bars", 0)) + gb
                    claim_lines.append(f"🔥 **All 3 done — streak day {count}!** `+300 Scrap`, `+300 Ammo`"
                                       + (f", **+{gb} Gold Bar{'s' if gb > 1 else ''}** 🪙" if gb else ""))
            await self.save_player(gid, uid, p)

        day = cs["day"]
        live_streak = int(streak.get("count", 0)) if int(streak.get("last_day", -1)) >= day - 1 else 0
        nxt = next((d for d in range(live_streak + 1, live_streak + 30) if contract_streak_reward(d)), None)
        lines = []
        if claim_lines:
            lines += claim_lines + [""]
        elif (action or "").strip().lower() == "claim":
            lines += ["Nothing ready to claim yet — finish an objective first.", ""]
        for o in objs:
            k, target = o["key"], int(o["target"])
            cur = min(target, int(prog.get(k, 0)))
            icon = "💰" if k in claimed else ("🟢" if cur >= target else "⏳")
            lines.append(f"{icon} {CONTRACT_POOL[k]['label'].format(n=target)} — `{cur}/{target}`")
        lines += [
            "",
            f"**Reward each:** `{fmt_money(obj_cash)}` + `100 Scrap` + `100 Ammo` · **All 3:** streak day + `300 Scrap/Ammo`",
            f"🔥 **Streak:** `{live_streak}` day(s)" + (f" · next Gold Bar milestone: **day {nxt}** (+{contract_streak_reward(nxt)} 🪙)" if nxt else ""),
            f"🔄 New contracts <t:{(day + 1) * 86400}:R> · claim with **`.contracts claim`**",
        ]
        await ctx.send(embed=discord.Embed(title="📋 DAILY SYNDICATE CONTRACTS", description="\n".join(lines), color=discord.Color.teal()))

    @commands.command(name="run", aliases=["smuggle", "delivery"])
    @commands.guild_only()
    async def smuggle_run_cmd(self, ctx: commands.Context):
        async with self.player_lock(ctx.guild.id, ctx.author.id):
            p, _ = await self.tick_and_load(ctx.guild.id, ctx.author.id)
            now, last = time.time(), float(p.get("last_run_at", 0.0))
            if now - last < 900.0:
                return await ctx.send(f"⏳ Next run in **{fmt_duration(900.0 - (now - last))}**.")
            p["last_run_at"] = now
            bump_contract(p, "smuggle")
            stats = compute_stats(p)
            haul = max(500.0, stats["cash_hr"] * 0.45)
            odds = min(0.92, max(0.45, 0.55 + (stats["crew_power"] / 15000.0)))
            if random.random() <= odds:
                pay = round(haul * random.uniform(1.4, 2.2), 2)
                p["cash"] = float(p.get("cash", 0.0)) + pay
                p["lifetime_cash"] = float(p.get("lifetime_cash", 0.0)) + pay
                await self.save_player(ctx.guild.id, ctx.author.id, p)
                await ctx.send(f"🏎️ **ESCAPED!** Smuggled **`+{fmt_money(pay)}`**!")
            else:
                loss = round(min(float(p.get("cash", 0.0)) * 0.05, haul * 0.25), 2)
                p["cash"] = max(0.0, float(p.get("cash", 0.0)) - loss)
                await self.save_player(ctx.guild.id, ctx.author.id, p)
                await ctx.send(f"🚨 **INTERCEPTED!** Lost **`{fmt_money(loss)}`**.")

    @commands.command(name="achievements", aliases=["milestones", "badges"])
    @commands.guild_only()
    async def achievements_cmd(self, ctx: commands.Context):
        p, _ = await self.tick_and_load(ctx.guild.id, ctx.author.id)
        lt, h, kp = float(p.get("lifetime_cash", 0.0)), int(p.get("heists_completed", 0)), int(p.get("prestige_level", 0))
        lines = [
            f"{'🏆' if lt >= 1_000_000 else '🔒'} **High Roller** — `$1M` lifetime (`{fmt_money(lt)}`)",
            f"{'🏆' if lt >= 100_000_000 else '🔒'} **Cartel Mogul** — `$100M` lifetime (`{fmt_money(lt)}`)",
            f"{'🏆' if h >= 10 else '🔒'} **Career Heist Crew** — `10` heists (`{h}/10`)",
            f"{'🏆' if kp >= 5 else '🔒'} **Seasoned Kingpin** — Prestige `Lv 5` (`{kp}/5`)",
            *(["🎖️ **Veteran** — played before Season 1"] if p.get("veteran") else []),
        ]
        await ctx.send(embed=discord.Embed(title="🏆 ACHIEVEMENTS", description=chr(10).join(lines), color=discord.Color.purple()))

    @commands.command(name="vstag", aliases=["settag"])
    @commands.guild_only()
    async def vstag_cmd(self, ctx: commands.Context, *, tag: str = ""):
        async with self.player_lock(ctx.guild.id, ctx.author.id):
            p, _ = await self.tick_and_load(ctx.guild.id, ctx.author.id)
            clean = tag.strip().replace("`", "")[:10]
            p["syndicate_tag"] = clean
            await self.save_player(ctx.guild.id, ctx.author.id, p)
            await ctx.send(
                f"🏷️ Tag set to **`[{clean.upper()}]`**!" if clean else "🏷️ Tag cleared.",
                allowed_mentions=discord.AllowedMentions.none(),
            )

    # =====================================================================
    # 2.0 SHARED HELPERS
    # =====================================================================

    async def _patch_player(self, guild_id: int, user_id: int, fn) -> Dict[str, Any]:
        """Load -> fn(p) -> save, WITHOUT ticking (keeps the offline window intact). fn returns False to skip saving."""
        async with self.player_lock(guild_id, user_id):
            p = await self.load_player(guild_id, user_id)
            changed = fn(p)
            if changed is not False:
                await self.save_player(guild_id, user_id, p)
            return p

    async def _dm(self, user_id: int, **kwargs) -> Optional[discord.Message]:
        try:
            user = self.bot.get_user(int(user_id)) or await self.bot.fetch_user(int(user_id))
            return await user.send(**kwargs)
        except Exception:
            return None

    def _name(self, guild: Optional[discord.Guild], user_id: int) -> str:
        m = guild.get_member(int(user_id)) if guild else None
        return m.display_name if m else f"User {user_id}"

    @staticmethod
    def _only_user(user_id: int) -> discord.AllowedMentions:
        return discord.AllowedMentions(everyone=False, roles=False, users=[discord.Object(id=int(user_id))])

    def _rename_conflicting_commands(self):
        """If another cog already owns one of our command names/aliases, rename ours to vs<name> instead of failing to load."""
        self.renamed_commands = {}
        for cmd in self.__cog_commands__:
            if cmd.parent is not None:
                continue
            existing = self.bot.get_command(cmd.name)
            if existing is not None and getattr(existing, "cog", None) is not self and existing.cog_name != self.qualified_name:
                new_name = f"vs{cmd.name}"
                log.warning("Vice Syndicate: command '%s' already exists, registering as '%s'", cmd.name, new_name)
                self.renamed_commands[cmd.name] = new_name
                cmd.name = new_name
            safe_aliases = []
            for alias in cmd.aliases:
                other = self.bot.get_command(alias)
                if other is None or other.cog_name == self.qualified_name:
                    safe_aliases.append(alias)
                else:
                    log.warning("Vice Syndicate: alias '%s' already taken, dropping it", alias)
            cmd.aliases = safe_aliases

    # =====================================================================
    # 2.0 STOCK MARKET EVENTS
    # =====================================================================

    @staticmethod
    def _price_at_bucket(sym: str, bucket: int) -> float:
        info = STOCK_TICKERS[sym]
        rng = random.Random(f"vs_stock_{sym}_{bucket}")
        swing = rng.uniform(-info["vol"], info["vol"])
        prev_rng = random.Random(f"vs_stock_{sym}_{bucket - 1}")
        prev_swing = prev_rng.uniform(-info["vol"], info["vol"])
        return round(info["base"] * (1.0 + swing) * (1.0 + prev_swing * 0.5), 2)

    async def _get_market_events(self, guild_id: int) -> List[Dict[str, Any]]:
        raw = await self.config.guild_from_id(int(guild_id)).market_json()
        try:
            evs = json.loads(raw) if raw else []
        except Exception:
            evs = []
        now = time.time()
        return [e for e in evs if isinstance(e, dict) and float(e.get("until", 0)) > now]

    async def _add_market_event(self, guild_id: int, key: str):
        rule = MARKET_EVENT_RULES.get(key)
        if not rule:
            return
        sym, mult, dur, headline, stack = rule
        try:
            async with self.guild_lock("market", guild_id):  # leaf lock: never waits on player locks
                evs = await self._get_market_events(guild_id)
                now = time.time()
                same = [e for e in evs if e.get("key") == key]
                if len(same) >= stack:
                    min(same, key=lambda e: float(e["until"]))["until"] = now + dur
                else:
                    evs.append({"key": key, "sym": sym, "mult": mult, "until": now + dur, "reason": headline})
                await self.config.guild_from_id(int(guild_id)).market_json.set(json.dumps(evs))
        except Exception:
            log.exception("Vice Syndicate: failed to add market event %s", key)

    async def get_stock_prices(self, guild_id: int) -> Tuple[Dict[str, float], List[Dict[str, Any]]]:
        prices = self._current_stock_prices()
        events = await self._get_market_events(guild_id)
        lo, hi = MARKET_FACTOR_BOUNDS
        for sym in prices:
            factor = 1.0
            for e in events:
                if e.get("sym") == sym:
                    factor *= float(e.get("mult", 1.0))
            prices[sym] = round(prices[sym] * max(lo, min(hi, factor)), 2)
        return prices, events

    def _position_cap(self, p: Dict[str, Any]) -> float:
        return max(1_000_000.0, compute_stats(p)["cash_hr"] * 12.0)

    # =====================================================================
    # 2.0 HEIST EVENTS (mid-heist decisions)
    # =====================================================================

    async def open_heist_event(self, interaction: discord.Interaction, guild_id: int):
        uid = interaction.user.id
        p = await self.load_player(guild_id, uid)
        active = p.get("active_heist")
        ev = active.get("event") if isinstance(active, dict) else None
        now = time.time()
        if not isinstance(ev, dict) or ev.get("id") not in HEIST_EVENTS or now >= float(active.get("end_time", 0)):
            return await interaction.response.send_message("No heist event is waiting for you right now.", ephemeral=True)
        if ev.get("choice"):
            return await interaction.response.send_message("You already made the call on this heist.", ephemeral=True)
        if now < float(ev.get("at", 0)):
            return await interaction.response.send_message(f"Your crew isn't there yet — the event unlocks <t:{int(ev['at'])}:R>.", ephemeral=True)
        end = float(active["end_time"])
        view = HeistEventView(self, guild_id, uid, end, ev["id"], end - now)
        await interaction.response.send_message(embed=heist_event_embed(active), view=view, ephemeral=True)

    async def answer_heist_event(self, interaction: discord.Interaction, view: "HeistEventView", option_id: str):
        gid, uid = view.guild_id, view.user_id
        async with self.player_lock(gid, uid):
            p, _ = await self.tick_and_load(gid, uid)
            active = p.get("active_heist")
            ev = active.get("event") if isinstance(active, dict) else None
            if not isinstance(active, dict) or abs(float(active.get("end_time", 0)) - float(view.end_key)) > 1e-6 \
                    or not isinstance(ev, dict) or ev.get("id") != view.event_id:
                text = "⏰ That heist is already over."
            elif ev.get("choice"):
                text = "You already made the call on this heist."
            else:
                eff, text = resolve_event_option(ev["id"], option_id, p.get("specialists", []))
                ev["choice"] = option_id
                ev["effect"] = eff
                await self.save_player(gid, uid, p)
        view.stop()
        await interaction.response.edit_message(
            embed=discord.Embed(title="🎬 Heist decision", description=text, color=discord.Color.from_rgb(255, 92, 155)),
            view=None,
        )

    # =====================================================================
    # 2.0 LSPD RAIDS
    # =====================================================================

    def _raid_embed(self, raid: Dict[str, Any], guild_name: str) -> discord.Embed:
        lines = [
            "**LSPD is kicking in your door!** Pick an escape route before they breach.",
            "",
        ]
        for rid in raid.get("excluded", []):
            lines.append(f"📻 Scanner: *{RAID_ROUTES[rid]['hint']}*")
        if len(raid.get("excluded", [])) >= 2:
            lines.append("💻 **Imani** hacked the dispatch feed — only one route is left clear!")
        lines += [
            "",
            f"✅ Right route: escape & **−1★** · ❌ Wrong: lose **{int(RAID_LOSS_WRONG * 100)}%** · ⏰ No answer: lose **{int(RAID_LOSS_TIMEOUT * 100)}%**",
            f"(Safe first, then wallet · capped at {int(RAID_LOSS_CAP_HOURS)}h of income) · Server: **{guild_name}**",
            f"⏳ Breach <t:{int(raid['deadline'])}:R>",
        ]
        return discord.Embed(title="🚨 LSPD RAID INCOMING", description="\n".join(lines), color=discord.Color.from_rgb(255, 72, 72))

    async def _start_raid(self, guild: discord.Guild, user_id: int) -> bool:
        gid, now = guild.id, time.time()
        raid_id = f"raid_{int(now)}_{random.randint(100, 999)}"
        correct = random.choice(list(RAID_ROUTES.keys()))
        holder: Dict[str, Any] = {}

        def patch(p):
            if p.get("raid"):
                return False
            wrong = [r for r in RAID_ROUTES if r != correct]
            excluded = wrong if "imani" in p.get("specialists", []) else [random.choice(wrong)]
            p["raid"] = {"id": raid_id, "start": now, "deadline": now + RAID_WINDOW, "correct": correct, "excluded": excluded}
            p["last_raid_at"] = now
            holder["p"] = copy.deepcopy(p)
            return True

        await self._patch_player(gid, user_id, patch)
        if "p" not in holder:
            return False
        p = holder["p"]
        view = RaidView(self, gid, user_id, raid_id, RAID_WINDOW)
        embed = self._raid_embed(p["raid"], guild.name)
        msg = None
        if (p.get("notify") or {}).get("raid"):
            msg = await self._dm(user_id, embed=embed, view=view)
        if msg is None:
            ch = await self._resolve_drop_channel(guild)
            if ch is not None:
                try:
                    msg = await ch.send(content=f"<@{user_id}>", embed=embed, view=view, allowed_mentions=self._only_user(user_id))
                except Exception:
                    msg = None
        if msg is None:
            # Nobody could be warned -> cancel quietly (never punish an alert the player couldn't see)
            await self._patch_player(gid, user_id, lambda q: (q.pop("raid", None) is not None) if (q.get("raid") or {}).get("id") == raid_id else False)
            view.stop()
            return False
        view.message = msg
        await self._add_market_event(gid, "raid")
        return True

    async def resolve_raid(self, guild_id: int, user_id: int, raid_id: str, route: Optional[str]) -> Optional[str]:
        async with self.player_lock(guild_id, user_id):
            p, _ = await self.tick_and_load(guild_id, user_id)
            raid = p.get("raid")
            if not isinstance(raid, dict) or raid.get("id") != raid_id:
                return None
            text = apply_raid_outcome(p, route)
            await self.save_player(guild_id, user_id, p)
            return text

    # =====================================================================
    # 2.0 BACKGROUND WATCHER: DM notifications, raids, co-op payouts
    # =====================================================================

    async def _watch_loop(self):
        await self.bot.wait_until_ready()
        while True:
            try:
                for guild in list(self.bot.guilds):
                    try:
                        await self._watch_guild(guild)
                    except asyncio.CancelledError:
                        raise
                    except Exception:
                        log.exception("Vice Syndicate watcher failed for guild %s", guild.id)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Vice Syndicate watcher loop error")
            await asyncio.sleep(60)

    async def _watch_guild(self, guild: discord.Guild):
        now = time.time()
        await self._resolve_finished_coops(guild, now)
        raids_on = await self.config.guild(guild).raids_enabled()
        all_members = await self.config.all_members(guild)
        for uid, mdata in all_members.items():
            raw = mdata.get("state_json")
            if not raw:
                continue
            try:
                p = json.loads(raw)
            except Exception:
                continue
            try:
                await self._watch_player(guild, int(uid), p, now, raids_on)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Vice Syndicate watcher failed for player %s", uid)

    async def _mark_notified(self, gid: int, uid: int, key: str, value: Any):
        def patch(q):
            q.setdefault("notified", {})[key] = value
            return True
        await self._patch_player(gid, uid, patch)

    async def _watch_player(self, guild: discord.Guild, uid: int, p: Dict[str, Any], now: float, raids_on: bool = True):
        gid = guild.id
        notify = p.get("notify") or {}
        marks = p.get("notified") or {}
        active = p.get("active_heist") if isinstance(p.get("active_heist"), dict) else None
        last_tick = float(p.get("last_tick", now))

        # 1) Heist finished
        if notify.get("heist_done") and active and now >= float(active.get("end_time", 0)):
            end = float(active["end_time"])
            if marks.get("heist_end") != end:
                h = HEIST_MAP.get(active.get("id"), {"name": "Your heist"})
                await self._dm(uid, content=f"🏁 **{h['name']}** in **{guild.name}** is finished — open `.vs` to see how it went!")
                await self._mark_notified(gid, uid, "heist_end", end)

        # 2) Mid-heist event is ready
        ev = active.get("event") if active else None
        if (notify.get("heist_event") and isinstance(ev, dict) and ev.get("id") in HEIST_EVENTS and not ev.get("choice")
                and not ev.get("notified") and float(ev.get("at", 0)) <= now < float(active.get("end_time", 0))):
            end = float(active["end_time"])
            view = HeistEventView(self, gid, uid, end, ev["id"], end - now)
            msg = await self._dm(uid, content=f"⚠️ Your crew in **{guild.name}** needs a decision!", embed=heist_event_embed(active), view=view)
            if msg is None:
                view.stop()

            def patch(q):
                a = q.get("active_heist")
                if isinstance(a, dict) and float(a.get("end_time", 0)) == end and isinstance(a.get("event"), dict):
                    a["event"]["notified"] = True
                    return True
                return False
            await self._patch_player(gid, uid, patch)

        # 3) Safe full (offline time reached the vault cap)
        if notify.get("safe_full"):
            cap = compute_stats(p)["cap_hours"] * 3600.0
            if now - last_tick >= cap and marks.get("safe_full") != last_tick:
                await self._dm(uid, content=f"🔐 Your Safe in **{guild.name}** is **full** — income stops piling up until you open `.vs`!")
                await self._mark_notified(gid, uid, "safe_full", last_tick)

        # 4) LSPD raid roll (projection only — never ticks the real save)
        if (raids_on and not p.get("raid") and now - last_tick <= RAID_ACTIVE_WINDOW
                and now - float(p.get("last_raid_at", 0.0)) >= RAID_COOLDOWN):
            proj = copy.deepcopy(p)
            advance_idle_state(proj, now)
            chance = raid_chance_per_check(float(proj.get("heat", 0.0)))
            if chance > 0 and random.random() < chance:
                await self._start_raid(guild, uid)

    # =====================================================================
    # 2.0 CO-OP HEISTS
    # =====================================================================

    async def _get_coops(self, guild_id: int) -> Dict[str, Any]:
        raw = await self.config.guild_from_id(int(guild_id)).coop_json()
        try:
            data = json.loads(raw) if raw else {}
        except Exception:
            data = {}
        return data if isinstance(data, dict) else {}

    async def _save_coops(self, guild_id: int, data: Dict[str, Any]):
        await self.config.guild_from_id(int(guild_id)).coop_json.set(json.dumps(data))

    async def _in_active_coop(self, guild_id: int, user_id: int) -> bool:
        p = await self.load_player(guild_id, user_id)
        cid = p.get("coop_id")
        if not cid:
            return False
        if cid in await self._get_coops(guild_id):
            return True
        # Stale marker (e.g. crash during payout) -> clean it up
        await self._patch_player(guild_id, user_id, lambda q: (q.pop("coop_id", None) is not None) if q.get("coop_id") == cid else False)
        return False

    def _lobby_of(self, guild_id: int, user_id: int) -> Optional[Dict[str, Any]]:
        for lobby in self.coop_lobbies.get(guild_id, {}).values():
            if user_id in lobby["members"]:
                return lobby
        return None

    async def _coop_projection(self, guild_id: int, heist_id: str, members: List[int], host: int) -> Dict[str, float]:
        h = HEIST_MAP[heist_id]
        stats = [compute_stats(await self.load_player(guild_id, m)) for m in members]
        n = len(members)
        combined = sum(int(st["crew_power"]) for st in stats)
        req = h["req_power"] * (1.0 + 0.5 * (n - 1))
        chance = min(0.95, max(0.02, ((combined / max(1.0, req)) ** 0.75) * 0.80))
        bonus = 1.0 + 0.15 * (n - 1)
        avg_mult = sum(st["heist_payout_mult"] for st in stats) / max(1, n)
        host_stats = stats[members.index(host)] if host in members else stats[0]
        return {
            "combined": combined,
            "req": req,
            "chance": chance,
            "share": h["cash"] * avg_mult * bonus / max(1, n),
            "scrap": round(h["scrap"] * bonus / max(1, n)),
            "ammo": round(h["ammo"] * bonus / max(1, n)),
            "duration": h["hours"] * 3600.0 * host_stats["heist_time_mult"],
            "heat": h["heat"],
        }

    async def _coop_lobby_embed(self, guild: discord.Guild, lobby: Dict[str, Any]) -> discord.Embed:
        h = HEIST_MAP[lobby["heist_id"]]
        proj = await self._coop_projection(guild.id, lobby["heist_id"], lobby["members"], lobby["host"])
        names = [("👑 " if m == lobby["host"] else "• ") + self._name(guild, m) for m in lobby["members"]]
        desc = "\n".join([
            f"**{self._name(guild, lobby['host'])}** is planning **{h['name']}** and needs a crew!",
            "",
            f"**Crew ({len(lobby['members'])}/{COOP_MAX_MEMBERS}):**",
            *names,
            "",
            f"• **Combined Power:** `{int(proj['combined']):,}` vs `{int(proj['req']):,}` required",
            f"• **Success Chance:** `{int(round(proj['chance'] * 100))}%`",
            f"• **Payout per member:** `{fmt_money(proj['share'])}` + `{proj['scrap']} Scrap` + `{proj['ammo']} Ammo`",
            f"• **Duration:** `{fmt_duration(proj['duration'])}` · runs alongside your solo heist",
            "",
            "Press **🤝 Join Crew** to hop in (2–4 players). The host presses **🚀 Start Heist**.",
            f"Lobby closes <t:{int(lobby['created'] + COOP_LOBBY_SECONDS)}:R>.",
        ])
        return discord.Embed(title="🎭 CO-OP HEIST LOBBY", description=desc, color=discord.Color.from_rgb(178, 139, 192))

    @commands.group(name="heist", aliases=["coop"], invoke_without_command=True)
    @commands.guild_only()
    async def heist_group(self, ctx: commands.Context):
        """Co-op heists: `.heist host <id>`, `.heist status`."""
        lines = [f"`{h['id']}` — **{h['name']}** · `{fmt_duration(h['hours'] * 3600)}` · Power `{h['req_power']:,}`" for h in HEISTS]
        lines += ["", "**`.heist host <id>`** — open a co-op lobby (2–4 players) · **`.heist status`** — your current co-op job",
                  "Solo heists stay in `.vs` → Empire (with Approaches & Heist Events)."]
        await ctx.send(embed=discord.Embed(title="🎭 CO-OP HEISTS", description="\n".join(lines), color=discord.Color.from_rgb(178, 139, 192)))

    @heist_group.command(name="host")
    @commands.guild_only()
    async def heist_host_cmd(self, ctx: commands.Context, heist_id: str):
        """Open a co-op heist lobby."""
        hid = heist_id.strip().lower()
        if hid not in HEIST_MAP:
            return await ctx.send("Unknown heist id. Run `.heist` to see the list.")
        gid, uid = ctx.guild.id, ctx.author.id
        if await self._in_active_coop(gid, uid):
            return await ctx.send("You're already on a co-op heist — check `.heist status`.")
        if self._lobby_of(gid, uid):
            return await ctx.send("You're already in a co-op lobby.")
        now = time.time()
        lobby = {"id": f"coop_{int(now)}_{random.randint(100, 999)}", "heist_id": hid, "host": uid, "members": [uid],
                 "channel_id": ctx.channel.id, "created": now}
        self.coop_lobbies.setdefault(gid, {})[lobby["id"]] = lobby
        view = CoopLobbyView(self, gid, lobby["id"])
        view.message = await ctx.send(embed=await self._coop_lobby_embed(ctx.guild, lobby), view=view)

    @heist_group.command(name="status")
    @commands.guild_only()
    async def heist_status_cmd(self, ctx: commands.Context):
        """Show your active co-op heist."""
        p = await self.load_player(ctx.guild.id, ctx.author.id)
        rec = (await self._get_coops(ctx.guild.id)).get(p.get("coop_id") or "")
        if not rec:
            lobby = self._lobby_of(ctx.guild.id, ctx.author.id)
            if lobby:
                return await ctx.send(f"You're in a lobby for **{HEIST_MAP[lobby['heist_id']]['name']}** — waiting for the host to start.")
            return await ctx.send("You're not on a co-op heist. Start one with `.heist host <id>`.")
        h = HEIST_MAP[rec["heist_id"]]
        crew = ", ".join(self._name(ctx.guild, m) for m in rec["members"])
        await ctx.send(embed=discord.Embed(
            title=f"🎭 {h['name']} (Co-op)",
            description=f"**Crew:** {crew}\n**Success Chance:** `{int(round(rec['chance'] * 100))}%`\n"
                        f"**Payout each:** `{fmt_money(rec['share'])}`\n**Finishes:** <t:{int(rec['end'])}:R>",
            color=discord.Color.from_rgb(178, 139, 192),
        ))

    async def coop_lobby_action(self, interaction: discord.Interaction, view: "CoopLobbyView", action: str):
        gid = view.guild_id
        lobby = self.coop_lobbies.get(gid, {}).get(view.lobby_id)
        if not lobby:
            return await interaction.response.send_message("This lobby is closed.", ephemeral=True)
        uid = interaction.user.id
        guild = interaction.guild or self.bot.get_guild(gid)
        if action == "join":
            if uid in lobby["members"]:
                return await interaction.response.send_message("You're already in this crew.", ephemeral=True)
            if len(lobby["members"]) >= COOP_MAX_MEMBERS:
                return await interaction.response.send_message("The crew is full.", ephemeral=True)
            if self._lobby_of(gid, uid):
                return await interaction.response.send_message("You're already in another lobby.", ephemeral=True)
            if await self._in_active_coop(gid, uid):
                return await interaction.response.send_message("You're already on a co-op heist.", ephemeral=True)
            lobby["members"].append(uid)
        elif action == "leave":
            if uid not in lobby["members"]:
                return await interaction.response.send_message("You're not in this crew.", ephemeral=True)
            if uid == lobby["host"]:
                return await interaction.response.send_message("You're the host — use **Cancel** to close the lobby.", ephemeral=True)
            lobby["members"].remove(uid)
        elif action == "cancel":
            if uid != lobby["host"]:
                return await interaction.response.send_message("Only the host can cancel.", ephemeral=True)
            self.coop_lobbies.get(gid, {}).pop(view.lobby_id, None)
            view.stop()
            return await interaction.response.edit_message(
                embed=discord.Embed(title="🎭 CO-OP HEIST", description="Lobby cancelled by the host.", color=discord.Color.dark_grey()),
                view=None,
            )
        elif action == "start":
            if uid != lobby["host"]:
                return await interaction.response.send_message("Only the host can start the heist.", ephemeral=True)
            if len(lobby["members"]) < 2:
                return await interaction.response.send_message("You need at least **2** crew members for a co-op heist.", ephemeral=True)
            await interaction.response.defer()
            err = await self._start_coop(guild, lobby)
            if err:
                return await interaction.followup.send(err, ephemeral=True)
            self.coop_lobbies.get(gid, {}).pop(view.lobby_id, None)
            view.stop()
            rec = (await self._get_coops(gid)).get(lobby["id"], {})
            h = HEIST_MAP[lobby["heist_id"]]
            crew = ", ".join(self._name(guild, m) for m in lobby["members"])
            return await interaction.edit_original_response(
                embed=discord.Embed(
                    title=f"🚀 CO-OP HEIST STARTED — {h['name']}",
                    description=f"**Crew:** {crew}\n**Success Chance:** `{int(round(rec.get('chance', 0) * 100))}%`\n"
                                f"**Payout each:** `{fmt_money(rec.get('share', 0))}`\n**Finishes:** <t:{int(rec.get('end', time.time()))}:R>\n"
                                "Loot lands in everyone's Safe automatically.",
                    color=discord.Color.from_rgb(88, 235, 145),
                ),
                view=None,
            )
        await interaction.response.edit_message(embed=await self._coop_lobby_embed(guild, lobby), view=view)

    async def coop_lobby_expire(self, view: "CoopLobbyView"):
        lobby = self.coop_lobbies.get(view.guild_id, {}).pop(view.lobby_id, None)
        if lobby and view.message is not None:
            try:
                await view.message.edit(
                    embed=discord.Embed(title="🎭 CO-OP HEIST", description="⌛ Lobby expired before the heist started.", color=discord.Color.dark_grey()),
                    view=None,
                )
            except Exception:
                pass

    async def _start_coop(self, guild: discord.Guild, lobby: Dict[str, Any]) -> Optional[str]:
        gid, members = guild.id, list(lobby["members"])
        async with self.players_lock(gid, *members):
            for m in members:
                if await self._in_active_coop(gid, m):
                    return f"**{self._name(guild, m)}** is already on another co-op heist."
            proj = await self._coop_projection(gid, lobby["heist_id"], members, lobby["host"])
            now = time.time()
            for m in members:
                p, _ = await self.tick_and_load(gid, m)
                p["coop_id"] = lobby["id"]
                await self.save_player(gid, m, p)
            record = {
                "id": lobby["id"], "heist_id": lobby["heist_id"], "members": members, "host": lobby["host"],
                "start": now, "end": now + proj["duration"], "chance": proj["chance"], "share": proj["share"],
                "scrap": proj["scrap"], "ammo": proj["ammo"], "heat": proj["heat"], "channel_id": lobby["channel_id"],
            }
            async with self.guild_lock("coop", gid):  # leaf lock
                data = await self._get_coops(gid)
                data[lobby["id"]] = record
                await self._save_coops(gid, data)
        return None

    async def _resolve_finished_coops(self, guild: discord.Guild, now: float):
        gid = guild.id
        async with self.guild_lock("coop", gid):
            data = await self._get_coops(gid)
            done = {k: v for k, v in data.items() if float(v.get("end", 0)) <= now}
            if not done:
                return
            for k in done:
                data.pop(k, None)
            await self._save_coops(gid, data)
        for rec in done.values():
            try:
                await self._payout_coop(guild, rec)
            except Exception:
                log.exception("Vice Syndicate: co-op payout failed for %s", rec.get("id"))

    async def _payout_coop(self, guild: discord.Guild, rec: Dict[str, Any]):
        gid = guild.id
        h = HEIST_MAP.get(rec["heist_id"], {"name": "Co-op Heist", "heat": 1.0, "id": ""})
        success = random.random() <= float(rec.get("chance", 0.0))
        share = float(rec.get("share", 0.0)) if success else round(float(rec.get("share", 0.0)) * 0.20)
        for m in rec["members"]:
            async with self.player_lock(gid, m):
                p, _ = await self.tick_and_load(gid, m)
                if p.get("coop_id") == rec["id"]:
                    p.pop("coop_id", None)
                p["vault_cash"] = float(p.get("vault_cash", 0.0)) + share
                if success:
                    p["vault_scrap"] = float(p.get("vault_scrap", 0.0)) + float(rec.get("scrap", 0))
                    p["vault_ammo"] = float(p.get("vault_ammo", 0.0)) + float(rec.get("ammo", 0))
                    p["heists_completed"] = int(p.get("heists_completed", 0)) + 1
                    p["heat"] = min(5.0, float(p.get("heat", 0.0)) + float(rec.get("heat", 1.0)))
                    add_note(p, f"🎭 **Co-op {h['name']} succeeded!** +{fmt_money(share)} banked in your Safe.")
                else:
                    p["heat"] = min(5.0, float(p.get("heat", 0.0)) + float(rec.get("heat", 1.0)) * 0.5)
                    add_note(p, f"🎭 **Co-op {h['name']} was blown.** Crew salvaged {fmt_money(share)} each.")
                bump_contract(p, "heists")
                await self.save_player(gid, m, p)
        crew = ", ".join(self._name(guild, m) for m in rec["members"])
        ch = guild.get_channel(int(rec.get("channel_id") or 0)) or await self._resolve_drop_channel(guild)
        if ch is not None:
            try:
                await ch.send(embed=discord.Embed(
                    title=f"{'🏆 CO-OP HEIST SUCCESS' if success else '💥 CO-OP HEIST BLOWN'} — {h['name']}",
                    description=f"**Crew:** {crew}\n**Each member:** `+{fmt_money(share)}` banked in their Safe.",
                    color=discord.Color.from_rgb(88, 235, 145) if success else discord.Color.from_rgb(255, 72, 72),
                ))
            except Exception:
                pass
        if success and rec["heist_id"] in BANK_HEISTS:
            await self._add_market_event(gid, "bankheist")

    # =====================================================================
    # 2.0 STREET RACES
    # =====================================================================

    NPC_RACERS = ["Street Kid in a Futo", "Vagos Lowrider", "Ballas Buffalo", "Off-duty Interceptor", "Tuner Club Sultan", "Mystery Hypercar"]

    def _race_embed(self, title: str, race: Dict[str, Any], pot: float) -> discord.Embed:
        lines = []
        for r in race["racers"]:
            pos = int(min(100.0, r["dist"]) / 100.0 * 16)
            lane = "▬" * pos + "🏎️" + "▬" * (16 - pos)
            extra = f" · {r['nitro_note']}" if r.get("nitro_note") else ""
            lines.append(f"`{lane}`🏁 **{r['name']}** — {min(100, int(r['dist']))}%{extra}")
        if race.get("finished"):
            status = "🏁 **FINISHED!**"
        elif race.get("green"):
            status = "🟢 **NITRO WINDOW OPEN — HIT 🔥 NOW!**"
        else:
            status = "🔴 Nitro window closed — wait for green"
        lines += ["", status]
        if pot > 0:
            lines.append(f"💰 Pot: `{fmt_money(pot)}`")
        return discord.Embed(title=title, description="\n".join(lines), color=discord.Color.from_rgb(0, 212, 255))

    async def _run_race(self, channel: discord.abc.Messageable, racers: List[Dict[str, Any]], title: str, pot: float) -> Dict[str, Any]:
        race = {"racers": racers, "green": False, "finished": False}
        window_start = random.randint(3, 6)
        window = {window_start, window_start + 1}
        total_speed = max(1.0, sum(float(r["speed"]) for r in racers))
        view = RaceView(race)
        msg = await channel.send(embed=self._race_embed(title, race, pot), view=view)
        for t in range(1, 30):
            race["green"] = t in window
            try:
                await msg.edit(embed=self._race_embed(title, race, pot), view=view)
            except Exception:
                pass
            await asyncio.sleep(2.0)
            for r in racers:
                rel = float(r["speed"]) / total_speed * len(racers)  # 1.0 when both rides are equal
                r["dist"] += 10.0 * (0.6 + 0.4 * rel) * random.uniform(0.85, 1.15)
                if r.get("uid") is None and not r["nitro_used"] and ((t in window and random.random() < 0.55) or t == window_start + 2):
                    r["nitro_used"] = True
                    boost = 22.0 if t in window else 8.0
                    r["dist"] += boost
                    r["nitro_note"] = "🔥 perfect" if t in window else "💨 early"
            if any(r["dist"] >= 100.0 for r in racers):
                break
        race["finished"], race["green"] = True, False
        view.stop()
        winner = max(racers, key=lambda r: (r["dist"], r["speed"]))
        try:
            await msg.edit(embed=self._race_embed(title, race, pot), view=None)
        except Exception:
            pass
        return winner

    @commands.command(name="race", aliases=["streetrace"])
    @commands.guild_only()
    async def race_cmd(self, ctx: commands.Context, target: Optional[discord.Member] = None, *, wager: Optional[str] = None):
        """Street race: `.race` / `.race 50k` (vs NPC) or `.race @user 100k` (PvP)."""
        raw = (wager or "").strip()
        if raw.lower().split(" ")[0] in ("npc", "bot"):
            raw = raw[3:].strip()
        amount = 0.0
        if raw:
            parsed = parse_amount(raw.split(" ")[0])
            if parsed is None:
                return await ctx.send("Invalid wager. Examples: `.race 50k`, `.race @user 1.5m`.")
            amount = parsed
        if target is not None:
            if target.bot or target.id == ctx.author.id:
                return await ctx.send("Pick another real player to race (or just `.race` to race an NPC).")
            return await self._pvp_race(ctx, target, amount)
        return await self._npc_race(ctx, amount)

    async def _npc_race(self, ctx: commands.Context, amount: float):
        gid, uid = ctx.guild.id, ctx.author.id
        if (gid, uid) in self.active_racers:
            return await ctx.send("You're already in a race!")
        now = time.time()
        eid = f"race_{int(now * 1000)}_{uid}"
        async with self.player_lock(gid, uid):
            p, _ = await self.tick_and_load(gid, uid)
            left = 120.0 - (now - float(p.get("last_npc_race_at", 0.0)))
            if left > 0:
                return await ctx.send(f"⏳ Your ride is cooling down — next NPC race in **{fmt_duration(left)}**.")
            stats = compute_stats(p)
            if amount > 0:
                cap = casino_max_bet(stats)
                if amount > cap:
                    return await ctx.send(f"Max wager right now is **{fmt_money(cap)}**.")
                if float(p.get("cash", 0.0)) < amount:
                    return await ctx.send(f"You need **{fmt_money(amount)}** in cash to wager that.")
                escrow_put(p, eid, amount, "race")
            p["last_npc_race_at"] = now
            await self.save_player(gid, uid, p)
        npc = random.choice(self.NPC_RACERS)
        racers = [
            {"uid": uid, "name": ctx.author.display_name, "speed": float(stats["speed"]), "dist": 0.0, "nitro_used": False},
            {"uid": None, "name": npc, "speed": float(stats["speed"]) * random.uniform(0.85, 1.12), "dist": 0.0, "nitro_used": False},
        ]
        self.active_racers.add((gid, uid))
        try:
            winner = await self._run_race(ctx.channel, racers, f"🏁 STREET RACE — {ctx.author.display_name} vs {npc}", amount)
        finally:
            self.active_racers.discard((gid, uid))
        won = winner.get("uid") == uid
        async with self.player_lock(gid, uid):
            p, _ = await self.tick_and_load(gid, uid)
            stats = compute_stats(p)
            if amount > 0:
                staked = escrow_take(p, eid)
                if staked is None:
                    result = "⚠️ Race voided — your wager was already refunded."
                elif won:
                    p["cash"] = float(p.get("cash", 0.0)) + staked * 1.9
                    result = f"🏆 **{ctx.author.display_name}** beat **{npc}** and won **{fmt_money(staked * 1.9)}**!"
                else:
                    result = f"💨 **{npc}** won. You lost your **{fmt_money(staked)}** wager."
            elif won:
                reward = max(1_000.0, stats["cash_hr"] * 0.25)
                p["cash"] = float(p.get("cash", 0.0)) + reward
                p["scrap"] = float(p.get("scrap", 0.0)) + 10
                p["ammo"] = float(p.get("ammo", 0.0)) + 10
                result = f"🏆 **{ctx.author.display_name}** beat **{npc}**! Street cred: **+{fmt_money(reward)}**, +10 Scrap, +10 Ammo."
            else:
                result = f"💨 **{npc}** smoked you this time. Tune your ride and try again in 2 min!"
            p["heat"] = min(5.0, float(p.get("heat", 0.0)) + 0.10)
            bump_contract(p, "race_any")
            await self.save_player(gid, uid, p)
        await ctx.send(result)
        await self._add_market_event(gid, "race")

    async def _pvp_race(self, ctx: commands.Context, target: discord.Member, amount: float):
        gid, a, b = ctx.guild.id, ctx.author.id, target.id
        if (gid, a) in self.active_racers or (gid, b) in self.active_racers:
            return await ctx.send("One of you is already racing!")
        pa = await self.load_player(gid, a)
        left = 60.0 - (time.time() - float(pa.get("last_race_at", 0.0)))
        if left > 0:
            return await ctx.send(f"⏳ Next race challenge in **{fmt_duration(left)}**.")
        if amount > 0:
            cap = min(casino_max_bet(compute_stats(pa)), casino_max_bet(compute_stats(await self.load_player(gid, b))))
            if amount > cap:
                return await ctx.send(f"Max wager between you two is **{fmt_money(cap)}**.")
        view = ChallengeView(b, 60.0)
        pot_txt = f" for **{fmt_money(amount)}** each (winner takes **{fmt_money(amount * 2)}**)" if amount > 0 else ""
        msg = await ctx.send(
            content=target.mention,
            embed=discord.Embed(title="🏁 STREET RACE CHALLENGE",
                                description=f"**{ctx.author.display_name}** challenged **{target.display_name}** to a street race{pot_txt}!\n"
                                            f"{target.display_name}, accept within 60 seconds.",
                                color=discord.Color.from_rgb(0, 212, 255)),
            view=view, allowed_mentions=self._only_user(b),
        )
        tp = await self.load_player(gid, b)
        if (tp.get("notify") or {}).get("race"):
            await self._dm(b, content=f"🏁 **{ctx.author.display_name}** challenged you to a race in **{ctx.guild.name}**: {msg.jump_url}")
        await view.wait()
        if not view.accepted:
            try:
                await msg.edit(embed=discord.Embed(title="🏁 STREET RACE", description="Challenge declined or expired.", color=discord.Color.dark_grey()), view=None)
            except Exception:
                pass
            return
        now = time.time()
        eid = f"race_{int(now * 1000)}_{a}_{b}"
        async with self.players_lock(gid, a, b):
            pa, _ = await self.tick_and_load(gid, a)
            pb, _ = await self.tick_and_load(gid, b)
            if amount > 0:
                if float(pa.get("cash", 0.0)) < amount or float(pb.get("cash", 0.0)) < amount:
                    return await ctx.send("Someone can't cover the wager anymore — race cancelled.")
                escrow_put(pa, eid, amount, "race")
                escrow_put(pb, eid, amount, "race")
            pa["last_race_at"] = pb["last_race_at"] = now
            await self.save_player(gid, a, pa)
            await self.save_player(gid, b, pb)
            racers = [
                {"uid": a, "name": ctx.author.display_name, "speed": float(compute_stats(pa)["speed"]), "dist": 0.0, "nitro_used": False},
                {"uid": b, "name": target.display_name, "speed": float(compute_stats(pb)["speed"]), "dist": 0.0, "nitro_used": False},
            ]
        self.active_racers.update({(gid, a), (gid, b)})
        try:
            winner = await self._run_race(ctx.channel, racers, f"🏁 {ctx.author.display_name} vs {target.display_name}", amount * 2)
        finally:
            self.active_racers.discard((gid, a))
            self.active_racers.discard((gid, b))
        async with self.players_lock(gid, a, b):
            pa, _ = await self.tick_and_load(gid, a)
            pb, _ = await self.tick_and_load(gid, b)
            win_p = pa if winner["uid"] == a else pb
            if amount > 0:
                sa, sb = escrow_take(pa, eid), escrow_take(pb, eid)
                if sa is None or sb is None:
                    if sa is not None:
                        pa["cash"] = float(pa.get("cash", 0.0)) + sa
                    if sb is not None:
                        pb["cash"] = float(pb.get("cash", 0.0)) + sb
                    result = "⚠️ Race voided — wagers were refunded."
                else:
                    win_p["cash"] = float(win_p.get("cash", 0.0)) + sa + sb
                    result = f"🏆 **{winner['name']}** wins the race and takes **{fmt_money(sa + sb)}**!"
            else:
                result = f"🏆 **{winner['name']}** wins the race and the bragging rights!"
            for q in (pa, pb):
                q["heat"] = min(5.0, float(q.get("heat", 0.0)) + 0.15)
                bump_contract(q, "race_any")
            await self.save_player(gid, a, pa)
            await self.save_player(gid, b, pb)
        await ctx.send(result)
        await self._add_market_event(gid, "race")

    # =====================================================================
    # 2.0 CASINO
    # =====================================================================

    @commands.command(name="wheel", aliases=["luckywheel", "spin"])
    @commands.guild_only()
    async def wheel_cmd(self, ctx: commands.Context):
        """Spin the free Diamond Casino Lucky Wheel (once every 24h)."""
        gid, uid = ctx.guild.id, ctx.author.id
        async with self.player_lock(gid, uid):
            p, _ = await self.tick_and_load(gid, uid)
            now = time.time()
            left = WHEEL_COOLDOWN - (now - float(p.get("last_wheel_at", 0.0)))
            if left > 0:
                return await ctx.send(f"🎡 The wheel is resetting — next free spin in **{fmt_duration(left)}**.")
            prize = random.choices(WHEEL_PRIZES, weights=[w["weight"] for w in WHEEL_PRIZES])[0]
            stats = compute_stats(p)
            pid = prize["id"]
            if pid.startswith("cash"):
                hours = {"cash1": 1, "cash3": 3, "cash8": 8}[pid]
                amt = max(1_000.0 * hours, stats["cash_hr"] * hours)
                p["cash"] = float(p.get("cash", 0.0)) + amt
                p["lifetime_cash"] = float(p.get("lifetime_cash", 0.0)) + amt
                result = f"**{fmt_money(amt)}** cash!"
            elif pid == "parts":
                p["scrap"] = float(p.get("scrap", 0.0)) + 300
                p["ammo"] = float(p.get("ammo", 0.0)) + 300
                result = "**300 Scrap + 300 Ammo**!"
            elif pid == "overdrive":
                p["overdrive_until"] = max(now, float(p.get("overdrive_until", 0.0))) + 3600.0
                result = f"**1h Empire Overdrive** (2× cash until <t:{int(p['overdrive_until'])}:t>)!"
            elif pid == "scrub":
                p["heat"] = 0.0
                result = "a **Heat wipe** — Wanted Level is now `0★`!"
            elif pid == "gold":
                p["gold_bars"] = int(p.get("gold_bars", 0)) + 1
                result = "a **GOLD BAR** 🪙 — jackpot!"
            else:
                result = "nothing this time… better luck tomorrow!"
            p["last_wheel_at"] = now
            bump_contract(p, "wheel")
            await self.save_player(gid, uid, p)
        strip = [random.choice(WHEEL_PRIZES)["emoji"] for _ in range(7)]
        msg = await ctx.send(embed=discord.Embed(title="🎡 LUCKY WHEEL", description=f"Spinning…\n\n{' '.join(strip)}\n{'⠀ ' * 3}🔺",
                                                 color=discord.Color.gold()))
        for _ in range(3):
            await asyncio.sleep(0.9)
            strip = strip[1:] + [random.choice(WHEEL_PRIZES)["emoji"]]
            try:
                await msg.edit(embed=discord.Embed(title="🎡 LUCKY WHEEL", description=f"Spinning…\n\n{' '.join(strip)}\n{'⠀ ' * 3}🔺",
                                                   color=discord.Color.gold()))
            except Exception:
                pass
        await asyncio.sleep(0.9)
        strip[3] = prize["emoji"]
        try:
            await msg.edit(embed=discord.Embed(
                title="🎡 LUCKY WHEEL",
                description=f"{' '.join(strip)}\n{'⠀ ' * 3}🔺\n\n**{ctx.author.display_name}** landed on {prize['emoji']} {result}",
                color=discord.Color.gold()))
        except Exception:
            pass

    async def _casino_stake(self, ctx: commands.Context, raw_bet: str) -> Optional[float]:
        amount = parse_amount(raw_bet)
        if amount is None or amount <= 0:
            await ctx.send("Invalid bet. Examples: `50k`, `1.5m`, `250000`.")
            return None
        return amount

    def _bj_hand(self, hand: List[str], hide_second: bool = False) -> str:
        if hide_second and len(hand) >= 2:
            return f"`{hand[0]}` `🂠`"
        return " ".join(f"`{c}`" for c in hand) + f"  (**{card_value(hand)}**)"

    def _bj_embed(self, game: Dict[str, Any]) -> discord.Embed:
        done = game.get("done")
        desc = [
            f"**Dealer:** {self._bj_hand(game['dealer'], hide_second=not done)}",
            f"**{game['name']}:** {self._bj_hand(game['player'])}",
            "",
            f"💰 Bet: `{fmt_money(game['bet'])}`" + (" (doubled)" if game.get("doubled") else ""),
        ]
        if done:
            desc += ["", game.get("result", "")]
        else:
            desc += ["", "Hit 🃏 · Stand ✋ · Double 💰 (first two cards only). Auto-stand after 2 min."]
        return discord.Embed(title="🃏 DIAMOND CASINO BLACKJACK", description="\n".join(desc), color=discord.Color.from_rgb(0, 168, 120))

    @commands.command(name="blackjack", aliases=["bj"])
    @commands.guild_only()
    async def blackjack_cmd(self, ctx: commands.Context, bet: str):
        """Play blackjack: `.blackjack 50k`."""
        amount = await self._casino_stake(ctx, bet)
        if amount is None:
            return
        gid, uid = ctx.guild.id, ctx.author.id
        if (gid, uid) in self.active_tables:
            return await ctx.send("Finish your current hand first!")
        eid = f"bj_{int(time.time() * 1000)}_{uid}"
        async with self.player_lock(gid, uid):
            p, _ = await self.tick_and_load(gid, uid)
            cap = casino_max_bet(compute_stats(p))
            if amount > cap:
                return await ctx.send(f"Table limit for you is **{fmt_money(cap)}**.")
            if float(p.get("cash", 0.0)) < amount:
                return await ctx.send(f"You need **{fmt_money(amount)}** in cash.")
            escrow_put(p, eid, amount, "blackjack hand", ttl=900)
            bump_contract(p, "casino")
            await self.save_player(gid, uid, p)
        game = {"uid": uid, "gid": gid, "eid": eid, "bet": amount, "name": ctx.author.display_name,
                "player": [draw_card(), draw_card()], "dealer": [draw_card(), draw_card()],
                "done": False, "doubled": False, "lock": asyncio.Lock()}
        self.active_tables.add((gid, uid))
        view = BlackjackView(self, game)
        if card_value(game["player"]) == 21 or card_value(game["dealer"]) == 21:
            await self._bj_finish(game)
            view.stop()
            return await ctx.send(embed=self._bj_embed(game))
        view.message = await ctx.send(embed=self._bj_embed(game), view=view)

    async def _bj_finish(self, game: Dict[str, Any]):
        pv = card_value(game["player"])
        if pv > 21:
            factor, text = 0.0, "💥 **Bust!** The house takes it."
        else:
            natural = len(game["player"]) == 2 and pv == 21 and not game.get("doubled")
            dealer_natural = len(game["dealer"]) == 2 and card_value(game["dealer"]) == 21
            if not natural and not dealer_natural:
                while card_value(game["dealer"]) < 17:
                    game["dealer"].append(draw_card())
            dv = card_value(game["dealer"])
            if natural and not dealer_natural:
                factor, text = 2.5, "🌟 **BLACKJACK!** Pays 3:2."
            elif dealer_natural and not natural:
                factor, text = 0.0, "🖤 Dealer has **blackjack**."
            elif dv > 21:
                factor, text = 2.0, "🏆 Dealer busts — **you win!**"
            elif pv > dv:
                factor, text = 2.0, "🏆 **You win!**"
            elif pv == dv:
                factor, text = 1.0, "🤝 **Push** — bet returned."
            else:
                factor, text = 0.0, "❌ Dealer wins."
        async with self.player_lock(game["gid"], game["uid"]):
            p, _ = await self.tick_and_load(game["gid"], game["uid"])
            staked = escrow_take(p, game["eid"])
            if staked is None:
                text = "⚠️ Hand voided — your bet was already refunded."
            else:
                payout = staked * factor
                p["cash"] = float(p.get("cash", 0.0)) + payout
                if payout > 0:
                    text += f" Paid **{fmt_money(payout)}**."
            await self.save_player(game["gid"], game["uid"], p)
        game["done"] = True
        game["result"] = text
        self.active_tables.discard((game["gid"], game["uid"]))

    async def blackjack_action(self, interaction: Optional[discord.Interaction], view: "BlackjackView", action: str):
        game = view.game
        async with game["lock"]:
            if game.get("done"):
                if interaction is not None and not interaction.response.is_done():
                    await interaction.response.send_message("This hand is over.", ephemeral=True)
                return
            if action == "hit":
                game["player"].append(draw_card())
                if card_value(game["player"]) >= 21:
                    await self._bj_finish(game)
            elif action == "double":
                if len(game["player"]) != 2:
                    return await interaction.response.send_message("You can only double on your first two cards.", ephemeral=True)
                async with self.player_lock(game["gid"], game["uid"]):
                    p, _ = await self.tick_and_load(game["gid"], game["uid"])
                    entry = p.get("escrow", {}).get(game["eid"])
                    if entry is None or float(p.get("cash", 0.0)) < game["bet"]:
                        return await interaction.response.send_message("Not enough cash to double.", ephemeral=True)
                    p["cash"] = float(p["cash"]) - game["bet"]
                    entry["amount"] = float(entry["amount"]) + game["bet"]
                    await self.save_player(game["gid"], game["uid"], p)
                game["bet"] *= 2
                game["doubled"] = True
                game["player"].append(draw_card())
                await self._bj_finish(game)
            else:
                await self._bj_finish(game)
            if game.get("done"):
                view.stop()
            embed = self._bj_embed(game)
            if interaction is not None:
                await interaction.response.edit_message(embed=embed, view=None if game.get("done") else view)
            elif view.message is not None:
                try:
                    await view.message.edit(embed=embed, view=None)
                except Exception:
                    pass

    @commands.command(name="roulette")
    @commands.guild_only()
    async def roulette_cmd(self, ctx: commands.Context, bet: str, *, choice: str):
        """Roulette: `.roulette 50k red` (red/black/odd/even/low/high/green or 0-36)."""
        amount = await self._casino_stake(ctx, bet)
        if amount is None:
            return
        c = choice.strip().lower()
        c = {"r": "red", "b": "black", "g": "green", "zero": "0"}.get(c, c)
        valid = {"red", "black", "odd", "even", "low", "high", "green"}
        if c not in valid and not (c.isdigit() and 0 <= int(c) <= 36):
            return await ctx.send("Pick `red`, `black`, `odd`, `even`, `low` (1-18), `high` (19-36), `green` or a number `0-36`.")
        gid, uid = ctx.guild.id, ctx.author.id
        spin = random.randint(0, 36)
        if c.isdigit():
            factor = 36.0 if spin == int(c) else 0.0
        elif c == "green":
            factor = 36.0 if spin == 0 else 0.0
        elif spin == 0:
            factor = 0.0
        elif c == "red":
            factor = 2.0 if spin in ROULETTE_REDS else 0.0
        elif c == "black":
            factor = 2.0 if spin not in ROULETTE_REDS else 0.0
        elif c == "odd":
            factor = 2.0 if spin % 2 == 1 else 0.0
        elif c == "even":
            factor = 2.0 if spin % 2 == 0 else 0.0
        elif c == "low":
            factor = 2.0 if spin <= 18 else 0.0
        else:
            factor = 2.0 if spin >= 19 else 0.0
        async with self.player_lock(gid, uid):
            p, _ = await self.tick_and_load(gid, uid)
            cap = casino_max_bet(compute_stats(p))
            if amount > cap:
                return await ctx.send(f"Table limit for you is **{fmt_money(cap)}**.")
            if float(p.get("cash", 0.0)) < amount:
                return await ctx.send(f"You need **{fmt_money(amount)}** in cash.")
            p["cash"] = float(p["cash"]) - amount + amount * factor
            bump_contract(p, "casino")
            await self.save_player(gid, uid, p)

        def color_of(n: int) -> str:
            return "🟢" if n == 0 else ("🔴" if n in ROULETTE_REDS else "⚫")

        msg = await ctx.send(embed=discord.Embed(title="🎰 ROULETTE", description="The ball is spinning…", color=discord.Color.dark_red()))
        for _ in range(2):
            await asyncio.sleep(0.9)
            fake = random.randint(0, 36)
            try:
                await msg.edit(embed=discord.Embed(title="🎰 ROULETTE", description=f"… {color_of(fake)} **{fake}** …", color=discord.Color.dark_red()))
            except Exception:
                pass
        await asyncio.sleep(0.9)
        outcome = f"🏆 **{ctx.author.display_name}** wins **{fmt_money(amount * factor)}**!" if factor else f"❌ {ctx.author.display_name} loses **{fmt_money(amount)}**."
        try:
            await msg.edit(embed=discord.Embed(title="🎰 ROULETTE",
                                               description=f"Ball landed on {color_of(spin)} **{spin}** · Bet: `{c}` · `{fmt_money(amount)}`\n\n{outcome}",
                                               color=discord.Color.dark_red()))
        except Exception:
            pass

    @commands.command(name="coinflip", aliases=["cf"])
    @commands.guild_only()
    async def coinflip_cmd(self, ctx: commands.Context, target: discord.Member, bet: str):
        """Coinflip duel: `.coinflip @user 50k`."""
        amount = await self._casino_stake(ctx, bet)
        if amount is None:
            return
        if target.bot or target.id == ctx.author.id:
            return await ctx.send("Pick another real player to flip against.")
        gid, a, b = ctx.guild.id, ctx.author.id, target.id
        pa, pb = await self.load_player(gid, a), await self.load_player(gid, b)
        cap = min(casino_max_bet(compute_stats(pa)), casino_max_bet(compute_stats(pb)))
        if amount > cap:
            return await ctx.send(f"Max bet between you two is **{fmt_money(cap)}**.")
        view = ChallengeView(b, 60.0)
        msg = await ctx.send(
            content=target.mention,
            embed=discord.Embed(title="🪙 COINFLIP DUEL",
                                description=f"**{ctx.author.display_name}** wants to flip **{target.display_name}** for **{fmt_money(amount)}** each!",
                                color=discord.Color.gold()),
            view=view, allowed_mentions=self._only_user(b),
        )
        if (pb.get("notify") or {}).get("race"):
            await self._dm(b, content=f"🪙 **{ctx.author.display_name}** challenged you to a coinflip in **{ctx.guild.name}**: {msg.jump_url}")
        await view.wait()
        if not view.accepted:
            try:
                await msg.edit(embed=discord.Embed(title="🪙 COINFLIP", description="Challenge declined or expired.", color=discord.Color.dark_grey()), view=None)
            except Exception:
                pass
            return
        async with self.players_lock(gid, a, b):
            pa, _ = await self.tick_and_load(gid, a)
            pb, _ = await self.tick_and_load(gid, b)
            if float(pa.get("cash", 0.0)) < amount or float(pb.get("cash", 0.0)) < amount:
                return await ctx.send("Someone can't cover the bet anymore — coinflip cancelled.")
            a_wins = random.random() < 0.5
            winner, loser = (pa, pb) if a_wins else (pb, pa)
            winner["cash"] = float(winner["cash"]) + amount
            loser["cash"] = float(loser["cash"]) - amount
            bump_contract(pa, "casino")
            bump_contract(pb, "casino")
            await self.save_player(gid, a, pa)
            await self.save_player(gid, b, pb)
        win_name = ctx.author.display_name if a_wins else target.display_name
        try:
            await msg.edit(embed=discord.Embed(title="🪙 COINFLIP", description="Flipping… 🪙", color=discord.Color.gold()), view=None)
            await asyncio.sleep(1.2)
            await msg.edit(embed=discord.Embed(title="🪙 COINFLIP",
                                               description=f"**{win_name}** wins **{fmt_money(amount * 2)}**!", color=discord.Color.gold()))
        except Exception:
            pass

    # =====================================================================
    # 2.0 BOUNTIES
    # =====================================================================

    async def _get_bounties(self, guild_id: int) -> Dict[str, Any]:
        raw = await self.config.guild_from_id(int(guild_id)).bounties_json()
        try:
            data = json.loads(raw) if raw else {}
        except Exception:
            data = {}
        return data if isinstance(data, dict) else {}

    async def _claim_bounty(self, guild_id: int, target_id: int) -> float:
        async with self.guild_lock("bounties", guild_id):  # leaf lock
            data = await self._get_bounties(guild_id)
            entry = data.pop(str(target_id), None)
            if entry is None:
                return 0.0
            await self.config.guild_from_id(int(guild_id)).bounties_json.set(json.dumps(data))
            return float(entry.get("total", 0.0))

    @commands.command(name="bounty", aliases=["hitlist"])
    @commands.guild_only()
    async def bounty_cmd(self, ctx: commands.Context, target: Optional[discord.Member] = None, amount: Optional[str] = None):
        """`.bounty` lists bounties · `.bounty @user 1m` puts a price on someone's head."""
        gid = ctx.guild.id
        if target is None:
            data = await self._get_bounties(gid)
            rows = sorted(data.items(), key=lambda kv: float(kv[1].get("total", 0)), reverse=True)[:10]
            if not rows:
                return await ctx.send("🎯 No bounties right now. Post one with `.bounty @user <amount>`.")
            lines = [f"`#{i}` **{self._name(ctx.guild, int(uid))}** — `{fmt_money(e.get('total', 0))}`" for i, (uid, e) in enumerate(rows, 1)]
            lines.append("\nFirst successful `.rob` on a target takes the whole bounty!")
            return await ctx.send(embed=discord.Embed(title="🎯 SYNDICATE HIT LIST", description="\n".join(lines), color=discord.Color.dark_red()))
        if target.bot or target.id == ctx.author.id:
            return await ctx.send("Pick another real player.")
        val = parse_amount(amount)
        if val is None or val < 10_000:
            return await ctx.send("Minimum bounty is **$10,000**. Example: `.bounty @user 250k`.")
        async with self.player_lock(gid, ctx.author.id):
            p, _ = await self.tick_and_load(gid, ctx.author.id)
            if float(p.get("cash", 0.0)) < val:
                return await ctx.send(f"You need **{fmt_money(val)}** in cash.")
            p["cash"] = float(p["cash"]) - val
            await self.save_player(gid, ctx.author.id, p)
            async with self.guild_lock("bounties", gid):
                data = await self._get_bounties(gid)
                entry = data.setdefault(str(target.id), {"total": 0.0, "posters": {}})
                entry["total"] = float(entry.get("total", 0.0)) + val
                entry.setdefault("posters", {})[str(ctx.author.id)] = float(entry["posters"].get(str(ctx.author.id), 0.0)) + val
                total = entry["total"]
                await self.config.guild_from_id(gid).bounties_json.set(json.dumps(data))
        await ctx.send(f"🎯 **{ctx.author.display_name}** added **{fmt_money(val)}** to the bounty on **{target.display_name}** "
                       f"(total: **{fmt_money(total)}**).", allowed_mentions=discord.AllowedMentions.none())

    # =====================================================================
    # 2.0 DM NOTIFICATIONS & NEWS
    # =====================================================================

    async def _open_notify(self, ctx: commands.Context):
        p = await self.load_player(ctx.guild.id, ctx.author.id)
        view = NotifyView(self, ctx.guild.id, ctx.author.id, p.get("notify") or {})
        await ctx.send(embed=view.embed(), view=view)

    @empire_cmd.command(name="notify", aliases=["notifications"])
    @commands.guild_only()
    async def vs_notify_cmd(self, ctx: commands.Context):
        """Choose which alerts are sent to your DMs."""
        await self._open_notify(ctx)

    @commands.command(name="vsnotify")
    @commands.guild_only()
    async def vsnotify_cmd(self, ctx: commands.Context):
        """Choose which Vice Syndicate alerts are sent to your DMs."""
        await self._open_notify(ctx)

    @commands.command(name="news", aliases=["vsnews"])
    async def news_cmd(self, ctx: commands.Context):
        """DMs you an explained list of everything new in Vice Syndicate."""
        pages = {lang: list(pp) for lang, pp in NEWS_PAGES.items()}
        renamed = getattr(self, "renamed_commands", {})
        if renamed:
            ro = "\n".join(f"• `.{old}` → `.{new}`" for old, new in renamed.items())
            pages["ro"].append(("ℹ️ Comenzi redenumite pe acest server",
                                "Alte plugin-uri foloseau deja aceste nume, așa că aici se folosesc așa:\n" + ro))
            pages["en"].append(("ℹ️ Renamed commands on this server",
                                "Other plugins already use these names, so here they are:\n" + ro))
        view = NewsView(pages, "ro")
        try:
            await ctx.author.send(embed=view.embed(), view=view)
        except discord.Forbidden:
            return await ctx.send("📪 I can't DM you — enable **Direct Messages** from server members and run `.news` again.")
        if ctx.guild is not None:
            await ctx.send(f"📬 {ctx.author.mention}, check your DMs for the Vice Syndicate 2.0 patch notes!",
                           allowed_mentions=self._only_user(ctx.author.id))

    # =====================================================================
    # 2.0 CONVOY (live message, attack types, escort phase, scaling)
    # =====================================================================

    async def _build_convoy(self, guild: discord.Guild) -> Dict[str, Any]:
        now = time.time()
        powers, incomes = [], []
        try:
            all_members = await self.config.all_members(guild)
        except Exception:
            all_members = {}
        for _uid, mdata in all_members.items():
            raw = mdata.get("state_json")
            if not raw:
                continue
            try:
                p = json.loads(raw)
            except Exception:
                continue
            if now - float(p.get("last_tick", 0.0)) > 7 * 86400:
                continue
            base = default_player()
            base.update(p)
            st = compute_stats(base)
            powers.append(float(st["crew_power"]))
            incomes.append(float(st["cash_hr"]))
        n = max(1, min(10, len(powers)))
        med_power = statistics.median(powers) if powers else 200.0
        avg_inc = sum(incomes) / len(incomes) if incomes else 10_000.0
        max_hp = int(max(6000, round(med_power * 12 * n)))
        return {
            "name": "MERRYWEATHER GOLD ARMORED CONVOY",
            "hp": max_hp,
            "max_hp": max_hp,
            "cash_pot": round(max(25_000_000.0, avg_inc * 2.0 * n), 2),
            "scrap_pot": 400.0 * n,
            "ammo_pot": 400.0 * n,
            "expires_at": now + 7200.0,
            "damage": {},
            "last_hit": {},
            "rpg_last": {},
            "escort_until": 0.0,
            "escort_done": False,
            "channel_id": None,
            "message_id": None,
            "finalized": False,
        }

    def _convoy_embed(self, guild: Optional[discord.Guild], convoy: Dict[str, Any]) -> discord.Embed:
        now = time.time()
        dmg_map = convoy.get("damage", {})
        top = sorted(dmg_map.items(), key=lambda x: float(x[1]), reverse=True)[:3]
        top_lines = [f"`#{i}` **{self._name(guild, int(u))}** — `{int(d):,}` DMG" for i, (u, d) in enumerate(top, 1)]
        escort = now < float(convoy.get("escort_until", 0.0))
        desc = [
            "A heavily armored **Merryweather Gold Convoy** is rolling through Los Santos! Hit it with the buttons below (or `.attack`).",
            "",
            "• **Bounty:** ~**2h of YOUR income** each (×0.25–×2 by damage share)"
            f" + `{int(convoy['scrap_pot'])} Scrap` & `{int(convoy['ammo_pot'])} Ammo` split by damage"
            f" + **1 Gold Bar** (top striker · {CONVOY_GOLD_MIN_STRIKERS}+ strikers · max {CONVOY_GOLD_PER_DAY}/day)",
            f"• **Escapes:** <t:{int(convoy['expires_at'])}:R>",
            "• 🔫 Pistol: free · 🎯 Sniper: 25 Ammo, ×2 · 🚀 RPG: 60 Ammo + 40 Scrap, ×4 (3-min cooldown) · shared 1-min cooldown",
        ]
        if escort:
            desc.append(f"• 🛡️ **ESCORT ACTIVE** until <t:{int(convoy['escort_until'])}:T> — damage scales with your ride's **Armor**!")
        elif not convoy.get("escort_done"):
            desc.append("• ⚠️ A Merryweather escort arrives at **50% HP**.")
        desc += ["", "**Top Strikers:**", *(top_lines or ["*No strikes yet!*"])]
        recent = list(convoy.get("log", []))[-5:]
        if recent:
            desc += ["", "**Recent hits:**", *reversed(recent)]
        e = discord.Embed(title=f"🚛 {convoy['name']}", description="\n".join(desc), color=discord.Color.from_rgb(245, 185, 66))
        e.set_image(url="attachment://convoy_hp.png")
        return e

    def _convoy_file(self, convoy: Dict[str, Any]) -> discord.File:
        escort = time.time() < float(convoy.get("escort_until", 0.0))
        return discord.File(self.renderer.render_convoy_bar(convoy.get("hp", 0), convoy.get("max_hp", 1), escort), filename="convoy_hp.png")

    def _convoy_message(self, convoy: Dict[str, Any]) -> Optional[discord.PartialMessage]:
        ch_id, msg_id = convoy.get("channel_id"), convoy.get("message_id")
        if not ch_id or not msg_id:
            return None
        ch = self.bot.get_channel(int(ch_id))
        if ch is None or not hasattr(ch, "get_partial_message"):
            return None
        return ch.get_partial_message(int(msg_id))

    async def _finalize_convoy_message(self, convoy: Dict[str, Any], title: str, desc: str, color: discord.Color):
        msg = self._convoy_message(convoy)
        if msg is None:
            return
        try:
            await msg.edit(embed=discord.Embed(title=title, description=desc, color=color), attachments=[], view=None)
        except Exception:
            pass

    def _schedule_convoy_render(self, guild_id: int):
        self._convoy_dirty.add(guild_id)
        task = self._convoy_render_tasks.get(guild_id)
        if task is None or task.done():
            self._convoy_render_tasks[guild_id] = asyncio.create_task(self._convoy_render_worker(guild_id))

    async def _convoy_render_worker(self, guild_id: int):
        try:
            while guild_id in self._convoy_dirty:
                self._convoy_dirty.discard(guild_id)
                await asyncio.sleep(3.0)  # debounce: many hits -> one edit
                convoy = await self._get_convoy(guild_id)
                if not convoy or convoy.get("finalized") or float(convoy.get("hp", 0)) <= 0:
                    return
                msg = self._convoy_message(convoy)
                if msg is None:
                    return
                guild = self.bot.get_guild(guild_id)
                if guild is not None and await self._convoy_buried(convoy) and await self._bump_convoy_panel(guild):
                    continue  # re-posted fresh at the bottom (already up to date)
                try:
                    await msg.edit(embed=self._convoy_embed(guild, convoy), attachments=[self._convoy_file(convoy)], view=self.convoy_view)
                except Exception:
                    pass
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Vice Syndicate: convoy render failed")

    async def _check_convoy_escape(self, guild: discord.Guild, now: float):
        async with self.guild_lock("convoy", guild.id):
            convoy = await self._get_convoy(guild.id)
            if not convoy or convoy.get("finalized") or float(convoy.get("hp", 0)) <= 0:
                return
            if now <= float(convoy.get("expires_at", 0)):
                return
            convoy["finalized"] = True
            await self._save_convoy(guild.id, convoy)
        await self._finalize_convoy_message(
            convoy, "🚛 CONVOY ESCAPED",
            f"The Merryweather convoy got away with `{int(convoy['hp']):,}` armor left. Watch for the next one!",
            discord.Color.dark_grey(),
        )

    async def _convoy_strike(self, guild: discord.Guild, user: discord.abc.User, kind: str) -> Tuple[str, Optional[discord.Embed]]:
        text, embed, _live = await self._convoy_strike_ex(guild, user, kind)
        return text, embed

    async def _convoy_strike_ex(self, guild: discord.Guild, user: discord.abc.User, kind: str
                                ) -> Tuple[str, Optional[discord.Embed], Optional[Dict[str, Any]]]:
        """Returns (text, kill_embed, live_convoy). live_convoy is set only when a hit landed and the convoy survived;
        kill_embed only when this hit destroyed it; both None = the attack didn't happen (cooldown, ammo, …)."""
        atk = CONVOY_ATTACKS.get(kind)
        if atk is None:
            return "Unknown attack. Use `pistol`, `sniper` or `rpg`.", None, None
        gid, uid = guild.id, user.id
        async with self.guild_lock("convoy", gid):
            now = time.time()
            convoy = await self._get_convoy(gid)
            if not convoy or now > float(convoy.get("expires_at", 0)) or float(convoy.get("hp", 0)) <= 0:
                return "No active Armored Convoy right now—check `.convoy` for ETA.", None, None
            key = str(uid)
            last_hit = float(convoy.get("last_hit", {}).get(key, 0.0))
            if now - last_hit < CONVOY_SHARED_CD:
                return f"⏳ Reloading heavy ordnance! You can attack again in **{fmt_duration(CONVOY_SHARED_CD - (now - last_hit))}**.", None, None
            if atk["own_cd"]:
                last_rpg = float(convoy.get("rpg_last", {}).get(key, 0.0))
                if now - last_rpg < atk["own_cd"]:
                    return f"⏳ RPG reloading — ready in **{fmt_duration(atk['own_cd'] - (now - last_rpg))}** (Pistol/Sniper still work).", None, None
            async with self.player_lock(gid, uid):
                player, _ = await self.tick_and_load(gid, uid)
                if float(player.get("ammo", 0.0)) < atk["ammo"] or float(player.get("scrap", 0.0)) < atk["scrap"]:
                    return f"Need **{atk['ammo']} Ammo**" + (f" + **{atk['scrap']} Scrap**" if atk["scrap"] else "") + f" for a {atk['name']}.", None, None
                player["ammo"] = float(player.get("ammo", 0.0)) - atk["ammo"]
                player["scrap"] = float(player.get("scrap", 0.0)) - atk["scrap"]
                bump_contract(player, "convoy_hit")
                await self.save_player(gid, uid, player)
                stats = compute_stats(player)
            power = max(50, int(stats["crew_power"]))
            dmg = power * random.uniform(0.85, 1.25) * atk["mult"]
            escort = now < float(convoy.get("escort_until", 0.0))
            if escort:
                dmg *= max(0.25, min(1.5, float(stats["armor"]) / 150.0))
            dmg = max(1, int(round(dmg)))

            convoy.setdefault("last_hit", {})[key] = now
            if atk["own_cd"]:
                convoy.setdefault("rpg_last", {})[key] = now
            convoy.setdefault("damage", {})[key] = float(convoy.get("damage", {}).get(key, 0.0)) + dmg
            convoy["hp"] = max(0, int(convoy["hp"]) - dmg)
            name = getattr(user, "display_name", str(uid))

            if convoy["hp"] > 0:
                extra = ""
                hit_log = convoy.setdefault("log", [])
                hit_log.append(f"{atk['emoji']} **{name}** — `{dmg:,}` DMG" + (" *(vs escort)*" if escort else ""))
                if not convoy.get("escort_done") and convoy["hp"] <= convoy["max_hp"] * 0.5:
                    convoy["escort_until"] = now + CONVOY_ESCORT_SECONDS
                    convoy["escort_done"] = True
                    extra = "\n🛡️ **MERRYWEATHER ESCORT ARRIVED!** For 2 minutes, damage depends on your ride's **Armor**."
                    hit_log.append("🛡️ **Merryweather escort arrived!**")
                del hit_log[:-5]
                await self._save_convoy(gid, convoy)
                self._schedule_convoy_render(gid)
                esc = " *(escort armor)*" if escort else ""
                return (f"{atk['emoji']} **{name}** hit the convoy with a **{atk['name']}** for **`{dmg:,}` DMG**{esc}! "
                        f"(HP: `{convoy['hp']:,} / {convoy['max_hp']:,}`){extra}"), None, convoy

            # --- destroyed: split the bounty ---
            await self._save_convoy(gid, {})
            dmg_map = convoy.get("damage", {})
            total_dmg = max(1.0, sum(float(v) for v in dmg_map.values()))
            top_uid = max(dmg_map.items(), key=lambda x: float(x[1]))[0]
            n_strikers = len(dmg_map)
            payout_lines = []
            for s_uid, s_dmg in sorted(dmg_map.items(), key=lambda x: float(x[1]), reverse=True):
                share = float(s_dmg) / total_dmg
                uid_int = int(s_uid)
                async with self.player_lock(gid, uid_int):
                    p_member, _ = await self.tick_and_load(gid, uid_int)
                    # Personal reward: ~2h of YOUR income, scaled by how much you contributed (whales can't inflate it)
                    factor = min(2.0, max(0.25, share * n_strikers))
                    own_income = compute_stats(p_member, overdrive=False)["cash_hr"]
                    c_rew = round(max(2_000.0, own_income) * 2.0 * factor, 2)
                    s_rew = round(float(convoy["scrap_pot"]) * share)
                    a_rew = round(float(convoy["ammo_pot"]) * share)
                    p_member["cash"] = float(p_member.get("cash", 0.0)) + c_rew
                    p_member["lifetime_cash"] = float(p_member.get("lifetime_cash", 0.0)) + c_rew
                    p_member["scrap"] = float(p_member.get("scrap", 0.0)) + s_rew
                    p_member["ammo"] = float(p_member.get("ammo", 0.0)) + a_rew
                    gold_note = ""
                    if s_uid == top_uid:
                        cg = daily_counter(p_member, "convoy_gold")
                        if n_strikers < CONVOY_GOLD_MIN_STRIKERS:
                            gold_note = f" *(no Gold Bar: needs {CONVOY_GOLD_MIN_STRIKERS}+ strikers)*"
                        elif cg["count"] >= CONVOY_GOLD_PER_DAY:
                            gold_note = " *(daily Gold Bar limit reached)*"
                        else:
                            p_member["gold_bars"] = int(p_member.get("gold_bars", 0)) + 1
                            cg["count"] += 1
                            gold_note = " + **1 Gold Bar**"
                    await self.save_player(gid, uid_int, p_member)
                payout_lines.append(
                    f"• **{self._name(guild, uid_int)}** ({int(round(share * 100))}% DMG, ×{factor:.2f}): `+{fmt_money(c_rew)}`, `+{s_rew} Scrap`, `+{a_rew} Ammo`{gold_note}"
                )
        if len(payout_lines) > 25:  # keep the embed under Discord's 4096-char description limit
            hidden = len(payout_lines) - 25
            payout_lines = payout_lines[:25] + [f"*…and {hidden} more strikers were paid their share.*"]
        embed = discord.Embed(
            title="🏆 CONVOY DESTROYED — BOUNTY SPLIT!",
            description=f"**{name}** landed the killing blow (`{dmg:,}` DMG)!\n\n" + chr(10).join(payout_lines),
            color=discord.Color.from_rgb(0, 212, 255),
        )
        await self._finalize_convoy_message(convoy, "🏆 CONVOY DESTROYED", f"**{name}** landed the killing blow! Bounty split below.",
                                            discord.Color.from_rgb(0, 212, 255))
        await self._add_market_event(gid, "convoy")
        return f"💥 **{name}** destroyed the convoy!", embed, None

    async def convoy_button(self, interaction: discord.Interaction, kind: str):
        if interaction.guild is None:
            return await interaction.response.send_message("Use this in the server.", ephemeral=True)
        convoy = await self._get_convoy(interaction.guild.id)
        live_id = convoy.get("message_id") if convoy else None
        msg_id = getattr(getattr(interaction, "message", None), "id", None)
        if not convoy or (live_id and msg_id and int(live_id) != int(msg_id)):
            return await interaction.response.send_message(
                "⚠️ This convoy message is outdated — attack the **latest** convoy message (or use `.attack`).", ephemeral=True)
        text, embed, live = await self._convoy_strike_ex(interaction.guild, interaction.user, kind)
        if embed is not None:  # killing blow -> public payout message
            await interaction.response.send_message(content=text, embed=embed)
        elif live is not None:  # hit landed -> refresh the panel itself, no extra chat message
            try:
                await interaction.response.edit_message(
                    embed=self._convoy_embed(interaction.guild, live), attachments=[self._convoy_file(live)], view=self.convoy_view)
            except Exception:
                if not interaction.response.is_done():
                    await interaction.response.defer()
        else:  # cooldown / not enough ammo -> private note that disappears on its own
            await self._ephemeral_note(interaction, text)

    @staticmethod
    async def _ephemeral_note(interaction: discord.Interaction, text: str, seconds: float = 8.0):
        try:
            await interaction.response.send_message(text, ephemeral=True, delete_after=seconds)
        except TypeError:  # very old discord.py without delete_after on interactions
            await interaction.response.send_message(text, ephemeral=True)

    async def _bump_convoy_panel(self, guild: discord.Guild, force: bool = False) -> bool:
        """Re-posts the live convoy panel as the newest message in its channel and deletes the old one."""
        now = time.time()
        if not force and now - self._convoy_last_bump.get(guild.id, 0.0) < 60.0:
            return False
        async with self.guild_lock("convoy", guild.id):
            convoy = await self._get_convoy(guild.id)
            if (not convoy or convoy.get("finalized") or float(convoy.get("hp", 0)) <= 0
                    or now > float(convoy.get("expires_at", 0)) or not convoy.get("channel_id")):
                return False
            ch = guild.get_channel(int(convoy["channel_id"]))
            if ch is None:
                return False
            old_msg = self._convoy_message(convoy)
            try:
                sent = await ch.send(embed=self._convoy_embed(guild, convoy), file=self._convoy_file(convoy), view=self.convoy_view)
            except Exception:
                return False
            convoy["message_id"] = sent.id
            await self._save_convoy(guild.id, convoy)
            self._convoy_last_bump[guild.id] = now
        if old_msg is not None:
            try:
                await old_msg.delete()
            except Exception:
                pass
        return True

    async def _convoy_buried(self, convoy: Dict[str, Any], threshold: int = 5) -> bool:
        """True when at least `threshold` messages were posted below the live panel."""
        ch = self.bot.get_channel(int(convoy.get("channel_id") or 0))
        if ch is None or not hasattr(ch, "history") or not convoy.get("message_id"):
            return False
        count = 0
        try:
            async for _m in ch.history(limit=threshold, after=discord.Object(id=int(convoy["message_id"]))):
                count += 1
        except Exception:
            return False
        return count >= threshold

    # =====================================================================
    # 2.0 DROPS (button claim + 5% Gold Bar bonus)
    # =====================================================================

    async def try_claim_drop(self, guild: Optional[discord.Guild], user: discord.abc.User,
                             interaction: Optional[discord.Interaction] = None, ctx: Optional[commands.Context] = None,
                             drop_id: Optional[str] = None):
        async def reply(text: Optional[str] = None, embed: Optional[discord.Embed] = None, public: bool = False):
            if interaction is not None:
                await interaction.response.send_message(content=text, embed=embed, ephemeral=not public)
            elif ctx is not None:
                await ctx.send(content=text, embed=embed)

        if guild is None:
            return await reply("Use this in the server.")
        now = time.time()
        await self._cleanup_expired_drops(now)
        gid, uid = guild.id, user.id
        drop = self.active_drops.get(gid)
        if not drop or now > float(drop.get("expires_at", 0)) or (drop_id and drop.get("id") != drop_id):
            return await reply("No active contraband drop right now.")
        if drop.get("claimed_by") is not None:
            return await reply(f"Too slow! **{self._name(guild, drop['claimed_by'])}** already claimed that drop.")
        # --- atomic claim (no await between the checks above and these two lines) ---
        drop["claimed_by"] = uid
        self.active_drops.pop(gid, None)

        async with self.player_lock(gid, uid):
            player, _ = await self.tick_and_load(gid, uid)
            stats = compute_stats(player)
            cash_reward = max(float(drop["base_cash"]), round(stats["cash_hr"] * 0.45, 2))
            scrap_reward = float(drop["base_scrap"])
            ammo_reward = float(drop["base_ammo"])
            player["cash"] = float(player.get("cash", 0.0)) + cash_reward
            player["lifetime_cash"] = float(player.get("lifetime_cash", 0.0)) + cash_reward
            player["scrap"] = float(player.get("scrap", 0.0)) + scrap_reward
            player["ammo"] = float(player.get("ammo", 0.0)) + ammo_reward
            gold_bonus = random.random() < DROP_GOLD_CHANCE
            if gold_bonus:
                player["gold_bars"] = int(player.get("gold_bars", 0)) + 1
            bump_contract(player, "drop_claim")
            await self.save_player(gid, uid, player)

        name = getattr(user, "display_name", str(uid))
        desc = chr(10).join([
            f"**{name}** secured **{drop['title']}** first!",
            f"• **Cash:** `+{fmt_money(cash_reward)}`",
            f"• **Scrap Parts:** `+{int(scrap_reward)}`",
            f"• **Ammo Crates:** `+{int(ammo_reward)}`",
            *(["• 🪙 **JACKPOT! +1 Gold Bar** was hidden in the crate!"] if gold_bonus else []),
        ])
        embed = discord.Embed(title="🎯 DROP CLAIMED!", description=desc,
                              color=discord.Color.gold() if gold_bonus else discord.Color.from_rgb(0, 168, 255))
        ch_id, msg_id = drop.get("channel_id"), drop.get("message_id")
        if ch_id and msg_id:
            chan = guild.get_channel(int(ch_id)) or self.bot.get_channel(int(ch_id))
            if chan is not None and hasattr(chan, "get_partial_message"):
                try:
                    await chan.get_partial_message(int(msg_id)).edit(
                        embed=discord.Embed(title=f"📦 {drop['title']} — CLAIMED", description=f"Claimed by **{name}**. Watch for the next drop!",
                                            color=discord.Color.dark_grey()),
                        attachments=[], view=None)
                except Exception:
                    pass
        await reply(embed=embed, public=True)
        await self._add_market_event(gid, "drop")
