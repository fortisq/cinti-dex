"""Weapons, explosions, armour, engines and science fiction, built from real recordings.

RECIPES says for every sound of a game which recordings it is made of, where in them the shot is, and
how the layers are put together; `sound_files.render` makes the sound. GAPS names what the shelf has no
honest recording of: a game stays silent there and the report says so.

A gun is a gun: firearms, cannons, explosions, vehicles and aircraft come only from recordings of that
thing or of a near relative (a howitzer for a tank gun), and `source` says which. Only recipes with
"style": "scifi" use designed sounds; only games of that kind may take them.
Big sounds are layers, as sound designers build them: crack, body, bass, a real far recording as the
echo, debris. Every take uses another shot of the recording, so two shots are never the same.
"cannon" is what a game gets; "cannon/raw" and "cannon/deep" are the other letters the owner may choose.

NOBODY HAS LISTENED. The recordings were chosen by what they are, from all 609 of the Sonniss GDC 2024
bundle; the shots were found in the waves, and the results measured.
"""

from __future__ import annotations

import random

# number of the bundle | folder in it | our short name -> file
_SHELF = (
    (1, "Dramatic Cat - SVD Dragunov", {
        "svd": "GUNRif_SVD Dragunov 7.62×54R SOURCE Single Shots 30m Front MikroUsi_DRCA_DRAG_AB.wav",
        "svd-studio": "GUNRif_SVD Dragunov 7.62×54R DESIGNED Single Shot Core Long_DRCA_DRAG_Stereo_05.wav",
        "svd-magazine": "GUNMech_SVD Dragunov 7.62×54R SOURCE Magazine Insert Slow_DRCA_DRAG_CO-100K.wav"}),
    (1, "Dramatic Cat - Saiga-12", {
        "saiga": "GUNShotg_Saiga 12 Cal.12 DESIGNED Single Shot Core Long_DRCA_SG12_Stereo.wav"}),
    (1, "Dramatic Cat - Magnum 7250", {
        "tractor-pass": "VEHFarm_Tractor Magnum 7250 EXTERIOR Pass By 01 STEREO_DRCA_MAGN_MKH8040 MKH30.wav",
        "tractor": "VEHFarm_Tractor Magnum 7250 ONBOARD Driving Sequence Idle And Revving ENGINE LEFT_DRCA_MAGN_UsiPro.wav",
        "tractor-cab": "VEHFarm_Tractor Magnum 7250 ONBOARD Driving Sequence Constant RPMs 01 INTERIOR_DRCA_MAGN_MK012.wav"}),
    (1, "DavidDumais - Explosion SFX Pack", {
        "car-blast": "DESTRCrsh_Designed Car Explosion With Metal Breaking And Glass Shattering  06_DDUMAIS_NONE.wav",
        "deep-blast": "EXPLDsgn_Nuclear Explosion 07_DDUMAIS_NONE.wav",
        "blast": "EXPLReal_Medium Realistic Explosion 15_DDUMAIS_NONE.wav",
        "wood": "WOODCrsh_Designed Wood Crash And Debris 13_DDUMAIS_NONE.wav"}),
    (1, "BluezoneCorp - Alien Tripod", {
        "rubble": "Bluezone_BC0292_alien_tripod_debris_rock_collapse_earthquake_rumble_large_005.wav",
        "glass": "Bluezone_BC0292_alien_tripod_debris_glass_falling_003.wav"}),
    (1, "BluezoneCorp - Stone Impact", {
        "stone-1": "Bluezone_BC0297_stone_impact_015.wav",
        "stone-2": "Bluezone_BC0297_stone_impact_041.wav"}),
    (1, "Dramatic Cat - Audi Q2", {
        "suv-idle": "VEHCar_Audi Q2 ONBOARD Turn On Start Long Idle Stop Shutoff EXHAUST CENTER_DRCA_AUQ2_UsiPro.wav",
        "suv-pass": "VEHCar_Audi Q2 EXTERIOR Pass By Slow Decelerating Then Accelerating MSD_DRCA_AUQ2_MKH8040 MKH30.wav"}),
    (1, "Dramatic Cat - Audi Q7", {
        "horn-car": "VEHHorn_Audi Q7 EXTERIOR Horn Short And Long MONO_DRCA_AUQ7_Kmr81i.wav"}),
    (1, "Bryan Gold - 1967 Corvette Convertible Work-Up", {
        "corvette": "VEHCar_1967 Corvette OnBoard-Group F  Intake MIC, "
                    "Start Hot Lap 03_GoldSND_M1C 101419_aaOVP3tvPKSk.wav",
        "corvette-pass": "VEHCar_1967 Corvette EXT-Group A  Approach In Accelerate MEDIUM Lead car then Vette "
                         "Left to Right 02 M1_GoldSND_M1C 101419_aaOVPpPmTQSk.wav"}),
    (1, "DavidDumais - ATV Arctic Cat 650 H1", {
        "quad": "VEHAtv-Mono_Medium Steady Rpm Loop 01_DDUMAIS_ATV ARCTIC CAT 650 H1.wav",
        "quad-pass": "VEHAtv-Mono_Driveby 03_DDUMAIS_ATV ARCTIC CAT 650 H1.wav"}),
    (1, "Cactuzz Sound - 1993 Suzuki VS 800 GL Intruder", {
        "motorbike": "1993 Suzuki VS 800 GL Intruder, Onboard, Cruising, City, long engine start, slow cruise, Mix.wav",
        "motorbike-pass": "1993 Suzuki VS 800 GL Intruder, pass-by back to front, asphalt, M-S.wav"}),
    (1, "Dramatic Cat - Lake Boat - Mercury 4-stroke 60HP", {
        "boat-pass": "BOATMotr_Boat Mercury EXTERIOR Pass By Ride Away STEREO_DRCA_MERC_MKH8040 MKH30.wav",
        "boat": "BOATWash_Boat Mercury ONBOARD Riding Sequence Various Speeds 01 FRONT_DRCA_MERC_MKH8040.wav"}),
    (1, "BluezoneCorp - Sci Fi Weapon", {
        "sf-cannon": "Bluezone_BC0295_sci_fi_weapon_cannon_shot_002.wav",
        "sf-gun": "Bluezone_BC0295_sci_fi_weapon_gun_shot_008.wav"}),
    (1, "BluezoneCorp - High Voltage", {
        "arc": "Bluezone_BC0299_electricity_surge_discharge_electrical_arc_crackling_002_01.wav",
        "sparks": "Bluezone_BC0299_electricity_texture_sizzling_crackling_006.wav"}),
    (1, "Doex Studio - 90s Anime SFX Pack", {"sf-beam": "Laser_Beam_004.wav"}),
    (1, "DavidDumais - Robotic Creatures Sound FX", {
        "mech-steps": "CREAMisc_Heavy Mechanical Footsteps 03_DDUMAIS_MCSFX.wav",
        "robot-on": "CREAMisc_Creature Power On 14_DDUMAIS_MCSFX.wav",
        "robot-growl": "CREAMisc_Creature 05 Long Growl 31_DDUMAIS_MCSFX.wav"}),
    (1, "Chupapsound - Essential Scifi", {
        "ship-pass": "SPACESHIP PASS BY 9.wav", "ship-low": "WHOOSH PASS SF LOW.wav"}),
    (1, "CB Sounddesign - Sci-Fi Voices Volume 01 Mothership", {
        "ship-alert": "Mothership_Entering_hostile_territory_All_crew_members_be_on_high_alert.wav",
        "ship-strike": "Mothership_Initiating_strike_teams_infiltrating_enemy_ships.wav",
        "ship-denied": "Mothership_Access_denied.wav",
        "ship-waiting": "Mothership_Awaiting_response.wav"}),
    (1, "CB Sounddesign - Sci-Fi Voices Volume 02 Big Battle Robot", {
        "robot-androids": "Androids detected.wav",
        "robot-target": "Target acquired Engaging stealth mode.wav"}),
    (1, "CB Sounddesign - Sci-Fi Voices Volume 03 Advanced Android", {
        "android-orders": "Carrying out orders.wav",
        "android-hostile": "Hostile presence detected.wav",
        "android-done": "Maintenance complete.wav",
        "android-upload": "Uploading information.wav"}),
    (2, "Mechanical Wave - Torturing Metal", {
        "scrap": "METLCrsh_Drop Fall Metal Rattle Scrap Debris_06_MWSFX_TM.wav",
        "metal-screech": "METLFric_Screeching Metal Rub-11_MWSFX_TM.wav",
        "metal-blow": "METLImpt_Metal Impact-03_MWSFX_TM.wav"}),
    (2, "Mechanical Wave - Cinematic Feel", {"ship-heavy": "WHSH_Sci-Fi Heavy Whoosh_MWSFX_CF 29.wav"}),
    (3, "Pole Position - Beretta 1201 F", {
        "shotgun-racking": "Beretta 1201F - VAR SFX - Failed Racking Movements - MS Decoded - MKH418S.wav"}),
    (3, "Pole Position - Artillery Vehicle Bandkanon 1C", {
        "bandkanon": "Bandkanon 1C - t1 - ONBRD - SLOW - Start Drive Stop Reverse Stop Drive Stop Off - ENGINE - Mix.wav",
        "bandkanon-outside": "Bandkanon 1C - t6 - EXT - STEADY RPMS - Start Away By - MS Decoded - RSM191.wav",
        "bandkanon-shell": "Bandkanon 1C - t10 - VAR SFX - Simulated Shell Ejection 1 - MS Decoded - RSM191.wav"}),
    (3, "Pole Position - Beechcraft Baron 58 1969", {
        "plane": "Beechcraft Baron 58 - t11 - ONBRD - IDLE - Right ENGINE - Start Stationary Idle Increasing RPMS Off "
                 "- EXHAUST - AKG-D12.wav",
        "plane-pass": "Beechcraft Baron 58 - t2 - EXT - TAKE OFF - By - M10.wav",
        "stall-warning": "Beechcraft Baron 58 - t12 - VAR SFX - Stall Warning - MS Decoded - RSM191.wav"}),
    (3, "Pole Position - Citroen C3 R5 WRC2 2019", {
        "rally-pass": "Citroen C3 R5 WRC2 - t1 - EXT - GEARSHIFTS - By - EXTERIOR 1 - Mix.wav"}),
    (3, "Pole Position - Audi Ur-Quattro 1983", {
        "quattro": "Audi Quattro - t4 - ONBRD - GEARSHIFTS - Drive - ENGINE - Center - MKH8020.wav"}),
    (4, "Pole Position - Citroen Xsara WRC 2001", {
        "rally": "Citroen Xsara WRC - t6 - ONBRD - MEDIUM - Drive Various - ENGINE - Intake - DPA4062.wav"}),
    (4, "Pole Position - Citroen C5 2002", {
        "car": "Citroen C5 - t6 - ONBRD - STEADY RPMS - Drive - EXHAUST - Mix.wav",
        "car-pass": "Citroen C5 - t5 - EXT - RAMPS - By - M10.wav"}),
    (4, "Pole Position - Ferrari 458 2013", {
        "sports-pass": "Ferrari 458 Straight Pipes - t4 - EXT - GEARSHIFTS - By - ORTF - MKH8040.wav",
        "horn-sports": "Ferrari 458 Straight Pipes - t11 - VAR SFX - Horn Various - Wide AB - MKH8060.wav"}),
    (4, "Pole Position - Fiat-Sunlight T 67 2013", {
        "van": "Fiat RV - t1 - EXT - SLOW - Start Away Up Reverse Stop Away By Up Stop Off - EXTERIOR 1 - Mix.wav"}),
    (4, "Pole Position - Colt Python .357 Magnum", {
        "colt": "Colt Python 357 Magnum - FIRING - Take 1 - 4m Left - CSS5.wav",
        "colt-far": "Colt Python 357 Magnum - FIRING - Take 3 - 160m Behind - ORTF - CM4.wav",
        "colt-load": "Colt Python 357 Magnum - VAR SFX - Loading Gun - CO100K.wav"}),
    (4, "Pole Position - Dan Wesson .445 SuperMag", {
        "wesson-far": "Dan Wesson 445 - FIRING - Take 1 - 100m In Front Off Axis - ORTF - MKH8040.wav"}),
    (4, "Pole Position - Desert Eagle .44", {
        "eagle": "Desert Eagle - FIRING - Take 1 - 4m Left - CSS5.wav",
        "eagle-magazine": "Desert Eagle - VAR SFX - Magazine In and Out - Take 3 - MKH8060.wav"}),
    (5, "Pole Position - Smith & Wesson .38 Chiefs Special Model 60", {
        "smith-far": "Smith & Wesson 60 - FIRING - Take 1 - 100m In Front Off Axis - ORTF - MKH8040.wav",
        "smith": "Smith & Wesson 60 - FIRING - Take 3 - 3m Behind Left - CO100K.wav",
        "smith-open": "Smith & Wesson 60 - VAR SFX - Open Close Revovler with Shells - XY - RSM191.wav"}),
    (5, "Pole Position - Franchi SPAS-12 Combat Shotgun", {
        "spas-20m": "SPAS-12 - FIRING - Pump Action - Take 1 - 20m In Front - AB - MKH8020.wav",
        "spas": "SPAS-12 - FIRING - Semi Automatic - Take 1 - 3m Behind Left - CO100K.wav",
        "spas-pump": "SPAS-12 - VAR SFX - Pump Action Fast - Close - MS - MKH418s.wav"}),
    (5, "Pole Position - Hammerli 280 22LR", {
        "small-far": "Hämmerli 280 - FIRING - 170m In Front - DR05.wav",
        "small": "Hämmerli 280 - FIRING - 4m Right - ORTF - CM4.wav"}),
    (5, "Pole Position - Lynx 50 Cal Sniper Rifle", {
        "lynx-far": "Lynx 50 - FIRING - Take 1 - 65m Behind - ORTF - CM3.wav",
        "lynx": "Lynx 50 - FIRING - Take 2 - 4m Left - CSS5.wav",
        "lynx-shells": "Lynx 50 - VAR SFX - Shell Ejections - Take 2 - CO100k.wav"}),
    (5, "Pole Position - Pvpjbv 2062 1982", {
        "tracks": "Pvpjbv 2062 - t1 - ONBRD - SLOW - Start Drive Stop Reverse Stop Drive Stop Off - TRACKS - Left - PZM.wav",
        "carrier-pass": "Pvpjbv 2062 - t4 - EXT - GEARSHIFTS - By - EHRM.wav",
        "carrier": "Pvpjbv 2062 - t9 - ONBRD - FAST - Drive Various - ENGINE - VP88.wav",
        "cannon-loading": "Pvpjbv 2062 - t12 - VAR SFX - Cannon Reloading - ONBOARD - Trolly - MKH8040.wav"}),
    (5, "Pole Position - Range Rover 4.4 SDV8", {
        "jeep": "Range Rover SDV8 - t12 - ONBRD - FAST - Drive Various - EXHAUST - Left - BETA58.wav"}),
    (5, "Pole Position - Morris Oxford 1969", {
        "old-car": "Morris Oxford - t1 - ONBRD - SLOW - Start Drive Stop Reverse Drive Stop - ENGINE - Center - DPA4061.wav",
        "old-car-pass": "Morris Oxford - t4 - EXT - GEARSHIFTS - By - CSS5.wav"}),
    (5, "Pole Position - Polaris Sportsman 500 XP 2006", {
        "quad-2": "Polaris Sportsman 500 - t9 - ONBRD - MEDIUM - Drive Various - ENGINE - Transmission - DPA4062.wav",
        "quad-2-pass": "Polaris Sportsman 500 - t5 - EXT - RAMPS - By - ORTF - MKH8040.wav"}),
    (5, "Pole Position - McLaren 720S Spider SSG 2019", {
        "mclaren-pass": "McLaren 720S - t3 - EXT - FAST - Start Away Up Reverse Stop Away By Horn Up Stop Off "
                        "- EXTERIOR 1 - Mix.wav"}),
    (6, "Pole Position - The Warfare 2 Library", {
        "howitzer": "Haubits FH77 Howitzer - FIRING - Multiple Shots 2 - FRONT - MKH8060.wav",
        "rocket": "RPG - FIRING AND IMPACT - Through Car Roof Hit Metal - XY - MKH8040.wav",
        "tank-mine": "Tank Mine - EXPLOSION - Mounted on Metal Beam - DISTANT - AMBEO BLD.wav",
        "ak5": "Ak 5 - FIRING - Hit Metal Armor Plate - Single Shots 2 - HANDHELD NEAR SHOOTER - MS - 418-S.wav"}),
    (6, "Pole Position - The Indoor Gun Acoustics 2 Library", {
        "ak5-hall": "AK5 7,62mm - FIRING - Large Hall - Long Bursts - 3m Behind Left - MS Decoded - MKH418S.wav",
        "mp5-hall": "MP5 9mm - FIRING - Large Hall - Bursts - 1m Side - MKH8060.wav",
        "glock-room": "Glock 17 9mm - FIRING - Small Living Room - Single Shots - 5m In Front - MS - RSM191.wav"}),
    (6, "Pole Position - The Aircraft Ambient Library", {
        "helicopter": "Helicopter - Military - FLY - By - Overhead - ORTF - MKH8040.wav",
        "mustang": "P51 Mustang - TAKE OFF - By - DPA4017.wav",
        "airliner": "Jet - Airliner - Fly - By - Overhead - Distant - Some Leaves and Wind - CMC6.wav"}),
    (6, "Pole Position - The Skydiving and Parachute Library", {
        "transport-pass": "DeHavilland DHC6 - EXT - TAKE OFF - By 4 - ORTF - MKH8040.wav",
        "transport-door": "Skydiver - ONBRD - INTERIOR PLANE - Flying with Door Open - Chest - MKH8020.wav",
        "parachute": "Parachutist - EXT - PARACHUTE DEPLOY - Distant 3 - RSM191.wav"}),
    (6, "Pole Position - The Vehicle Doors and More Library", {
        "horn-coach": "Man Lions Coach - VAR SFX - Horn Various - Mono - RSM191.wav"}),
    (6, "Rescopic Sound - Sci-Fi Energy Weapons", {
        "sf-mech": "SCIMech_Mech Processed Metal 27_RSCPC_SFEW.wav",
        "sf-plasma": "SCIWeap_Flyby Plasma J 01_RSCPC_SFEW.wav",
        "sf-reload": "SCIWeap_Reload Compact O 01_RSCPC_SFEW.wav",
        "sf-pulse": "SCIWeap_Shot Pulse YR 05_RSCPC_SFEW.wav"}),
    (6, "Rescopic Sound - Parallax", {
        "sf-hum": "SCIMisc_Movement 03_RSCPC_PX.wav",
        "sf-zap": "SCIMisc_Zap Short 14_RSCPC_PX.wav"}),
    (8, "The Soundcatcher - Seismic Activities", {
        "rails": "Metal_Rails_Pack_Rumble_Rattle_Shake_Vibrate_Debris_Mkh8040_Seismic_Activities_03.Wav",
        "staircase": "Staircase_Metal_Rumble_Rattling_Vibrate_Debris_D100_Seismic_Activities_03.Wav"}),
    (8, "Sonic Bat - Videogame Foley Essentials Vol. II", {"rock": "SBvfe2_Medium Rock Dropping 011.wav"}),
    (8, "Systematic Sound - General Ambience Series - Rural Countryside 01", {
        "plain": "AMBRurl_Meadow Open Plane Windy Deep Rumble_SYSO_SYSO011-1.wav"}),
    (9, "UberDuo - The ‘hood Audio Playset", {
        "police": "AMBUrbn_City, Buffalo, Residential, Traffic, Police_UberDuo_HOOD_04.wav"}),
    (9, "Wavemotion - Rally Legend", {
        "legend-pass-1": "VEHRace-EXT_Rally Car-Straight Pass By 04_WM_RALLYLEGEND.wav",
        "legend-pass-2": "VEHRace-EXT_Rally Car-Straight Uphill Pass By 14_WM_RALLYLEGEND.wav"}),
    (9, "Unreal SFX - Battle Droid", {
        "droid-change": "Droid-Transformation-07.wav",
        "droid-engine": "Droid-Vehicles_12.wav"}),
)
_FILES = {name: (f"sonniss-{number}", f"{folder}/{file}")
          for number, folder, files in _SHELF for name, file in files.items()}

# The second at which each shot begins, read from the waves.
_SHOTS = {
    "svd": (.342, 5.342, 10.341, 15.342, 20.341, 25.341, 30.34),
    "lynx": (.012, 9.005, 18.004, 27.004, 36.004, 45.004),
    "lynx-far": (.276, 9.191, 18.191),
    "colt": (.001, 10.496, 21.394, 32.757, 43.711, 55.172),
    "colt-far": (.474, 11.399, 35.057, 45.493, 56.244),
    "wesson-far": (.268, 8.267, 16.266, 24.27, 32.269, 40.267),
    "smith": (.32, 12.123, 23.035, 33.982, 43.826),
    "smith-far": (.617, 9.778, 20.934, 30.841, 40.88),
    "eagle": (.013, 10.011, 20.011, 30.011, 40.011, 50.011),
    "small": (1.304, 9.303, 17.303, 25.303, 33.303),
    "small-far": (1.81, 9.811, 17.811, 25.811, 33.811),
    "spas": (.135, 8.368, 16.657, 34.158, 42.705, 51.076, 59.906),
    "spas-20m": (.182, 7.919, 15.739, 23.277, 31.444, 39.934, 48.759),
    "saiga": (.115, 5.135, 10.122, 15.122, 20.119, 25.13, 30.128),
    "glock-room": (3.404, 6.804, 10.204, 13.606, 17.005, 20.404),
    "ak5-hall": (.004, 4.304),
    "mp5-hall": (.004, 4.502, 9.002),
    "ak5": (.782, 7.569, 19.693, 25.59, 30.75, 35.59, 40.947, 47.558),
    "howitzer": (.112, 29.8, 81.862, 109.571, 133.446, 164.584, 183.404, 211.684),
}

# The bullets of that rifle strike a steel plate three quarters of a second after the shot: the clear strikes, the best one first.
_STRIKES = (20.444, 31.503, 36.345, 48.321, 26.335)

# Short recordings, and the second at which they end: a layer never asks for more.
_ENDS = {
    "rock": .59, "metal-blow": 1.45, "scrap": .75, "metal-screech": 3.26, "glass": 1.49, "wood": 1.71, "stone-1": 1.59,
    "stone-2": 1.99,
    "blast": 2.35, "car-blast": 5.13, "arc": 3.51, "sparks": 2.81, "sf-pulse": 1.41, "sf-gun": .99, "sf-cannon": 1.04, "sf-zap": 2.13,
    "sf-mech": 1.63, "robot-on": 1.75, "robot-growl": 1.71, "ship-pass": 5.33, "ship-low": 3.78, "android-orders": 2.47,
    "android-upload": 2.75, "android-done": 2.38, "android-hostile": 2.67, "robot-target": 4.44, "robot-androids": 3.52,
    "ship-alert": 6.83, "ship-strike": 5.47, "ship-denied": 2.74, "ship-waiting": 2.74,
}

# Equalisers: (hertz, dB) points of a smooth curve.
_THUMP = [[20, 4], [160, 2], [400, -14], [2000, -30]]               # only the blow in the chest
_SNAP = [[20, -20], [300, -8], [1200, 0], [9000, 2]]                # only the hard edge
_RUMBLE = [[20, 4], [120, 2], [500, -6], [3000, -14]]
_DEEP = [[20, 3], [90, 2], [220, -18]]
_BITS = [[20, -14], [250, -6], [1500, 0], [9000, 2]]                # falling pieces, not the bang before them
_DULL = [[20, 2], [150, 2], [600, -10], [2500, -24], [9000, -40]]   # as from far away
_EXHAUST = [[20, -10], [60, -4], [150, 0], [500, 6], [3000, 9]]       # a microphone at the exhaust hears too little edge
_PUNCH = [[20, -7], [60, -5], [120, -1], [250, 3], [600, 5], [3000, 4], [9000, 1]]     # a blast that small speakers play too
_LIGHT = [[20, -5], [80, -3], [200, 1], [3000, 1]]                  # with less of the deepest tones
_FIELD = [[20, 0], [300, 0], [1400, -8], [4500, -22]]               # as from across a field

RECIPES: dict[str, dict] = {}


def _layer(name: str, start: float, seconds: float, part: str = "whole", db: float = 0.0, **more) -> dict:
    """A piece of a recording. More: pitch, eq, width, delay, fade, rise, pan, exact."""
    file, member = _FILES[name]
    seconds = min(seconds, _ENDS.get(name, 1e9) - start)
    return {"file": file, "member": member, "start": round(start, 3), "seconds": round(seconds, 3),
            "part": part, "db": round(db, 2), **more}


def _shot(name: str, number: int, seconds: float, part: str = "crack", db: float = 0.0, **more) -> dict:
    """One shot of a recording that holds several, counted around."""
    return _layer(name, _SHOTS[name][number % len(_SHOTS[name])], seconds, part, db, **more)


def _echo(name: str, number: int, seconds: float = 2.6, db: float = -13.0, **more) -> dict:
    """The answer of the land: a shot recorded from far away, its own bang turned down by the engine."""
    return _shot(name, number, seconds, "tail", db, **{"width": 1.3, "fade": min(1.0, seconds / 2), **more})


def _rumble(seconds: float, db: float, eq: list) -> tuple[dict, ...]:
    """A deep blast that dies away evenly: the same piece three times, longer and weaker each time."""
    return tuple(_layer("deep-blast", .05, seconds * long, "bass", db - less, eq=eq, fade=seconds * long - .01, delay=.01)
                 for long, less in ((.4, 0), (.7, 5), (1.0, 11)))


def _add(name: str, kind: str, group: str, when: str, words: str, source: str, why: str, takes: list, **more) -> None:
    RECIPES[name] = {"role": name.partition("/")[0], "kind": kind, "class": group, "when": when, "words": words,
                     "source": source, "why": why, "distances": True, **more,
                     "takes": [{"layers": list(layers)} for layers in takes]}


# ---------------------------------------------------------------------------
# Firearms
# ---------------------------------------------------------------------------

def _firearms() -> None:
    def gun(name: str, words: str, source: str, why: str, takes: list, **more) -> None:
        _add(name, "effect", "gun", "attack", words, source, why, takes, **more)

    gun("rifle", "rifle shot gun shoot marksman musket bullet firing carbine soldier infantry",
        "Dragunov rifle 30 m in front, a .50 rifle 4 m away for the blow, the echo of a .50 rifle 65 m away",
        "A real army rifle; the heavier rifle only adds the pressure that a small microphone loses.",
        [(_shot("svd", k, .9, eq=[[20, -6], [60, -2], [120, 0]], fade=.4), _shot("lynx", k, .5, "body", -12, eq=_THUMP, fade=.25),
          _echo("lynx-far", k))
         for k in range(7)])
    gun("rifle/studio", "rifle shot", "Dragunov rifle, one shot, mixed by the people who recorded it",
        "The same rifle as its makers would use it in a game. Only one take.",
        [(_layer("svd-studio", 0, 2.6, fade=.8),)], drive=1.0)
    gun("rifle/assault", "assault rifle automatic carbine soldier single shot",
        "Swedish army rifle AK5 outdoors, near the shooter, with the echo of a magnum revolver 160 m away",
        "A real assault rifle, one shot at a time.",
        [(_shot("ak5", k, .72, fade=.25), _shot("lynx", k + 2, .4, "body", -11, eq=_THUMP, fade=.2),
          _echo("colt-far", k, 2.2, -12)) for k in range(7)])
    gun("sniper", "sniper marksman long range anti-materiel scope heavy rifle .50",
        "Lynx .50 rifle 4 m away, the same rifle 65 m away as its echo", "It is a sniper rifle, and its echo is its own.",
        [(_shot("lynx", k, 2.4, fade=1.3), _shot("svd", k, .4, "crack", -8, eq=_SNAP, fade=.2),
          _echo("lynx-far", k, 3.4, -9, width=1.4)) for k in range(6)], loud=-14.0)
    gun("pistol", "pistol handgun sidearm gun small shot officer police",
        "Smith & Wesson .38 3 m away, the same gun 100 m away as its echo", "A real handgun outdoors with its own echo.",
        [(_shot("smith", k, .7, fade=.4), _shot("lynx", k + 1, .3, "body", -15, eq=_THUMP, fade=.15),
          _echo("smith-far", k, 1.8, -13)) for k in range(5)], loud=-16.0)
    gun("pistol/heavy", "magnum desert eagle heavy pistol hand cannon",
        "Desert Eagle .44 4 m away, a .445 revolver 100 m away as the echo", "A real heavy pistol.",
        [(_shot("eagle", k, 1.3, fade=.8), _echo("wesson-far", k, 2.4, -13)) for k in range(6)])
    gun("pistol/revolver", "revolver western cowboy sheriff six-shooter",
        "Colt Python .357 4 m away, the same gun 160 m away as its echo", "A real revolver with its own echo.",
        [(_shot("colt", k, 1.3, fade=.8), _echo("colt-far", k, 3.0, -11)) for k in range(5)])
    gun("old-gun", "musket flintlock blunderbuss black powder old rifle pistol redcoat pirate buccaneer",
        "SPAS-12 shotgun, 20 m in front, played lower and without its hard edge, a magnum revolver 160 m away as the echo",
        "A near relative: one large charge in a smooth barrel; black powder burns slower and is duller. No musket and no flintlock is on the shelf.",
        [(_shot("spas-20m", k, 1.1, pitch=pitch, eq=[[20, 3], [250, 2], [1200, 0], [4000, -7], [12000, -14]], fade=.7),
          _shot("eagle", k, .5, "body", -9, pitch=.7, eq=_THUMP, fade=.3), _echo("colt-far", k, 3.0, -14, pitch=.8))
         for k, pitch in enumerate((.78, .82, .75, .8, .77, .84, .74))], loud=-16.0, drive=2.0)
    gun("pistol/indoors", "pistol room house corridor bunker inside indoor",
        "Glock 17 fired in a small living room, 5 m in front", "A real pistol in a real room, for fights in houses.",
        [(_shot("glock-room", k, 1.2, fade=.7),) for k in range(6)], drive=1.3)
    gun("pistol/small", "small calibre .22 target practice light gun",
        "Hämmerli .22 sport pistol 4 m away, a .38 revolver low under it, the same pistol 170 m away as its echo",
        "The lightest real gun on the shelf.",
        [(_shot("small", k, .7, fade=.4), _shot("smith", k, .3, "body", -10, eq=_THUMP, fade=.15), _echo("small-far", k, 1.6, -15))
         for k in range(5)], drive=2.4, loud=-20.0)
    shotguns = [(_shot("spas", k, .8, fade=.45),
                 _shot("spas-20m", k, .8, "body", -5, eq=[[20, 3], [250, 2], [1500, -3]], fade=.4),
                 _shot("lynx", k, .5, "body", -10, eq=_THUMP, fade=.25), _echo("colt-far", k, 2.4, -13)) for k in range(7)]
    gun("shotgun", "shotgun buckshot scatter gun combat hunting",
        "SPAS-12 shotgun 3 m and 20 m away, a magnum revolver 160 m away as the echo",
        "A real combat shotgun, heard from two places.", shotguns, loud=-14.0)
    gun("shotgun/pump", "pump action shotgun rack reload", "SPAS-12 fired, then its own pump worked close by",
        "The same shotgun, shot and reload in one, for slow guns.",
        [(*shotguns[k], _layer("spas-pump", start, seconds, "debris", -15, delay=.42 + .03 * k, fade=.08, rise=.01))
         for k, (start, seconds) in enumerate(((.15, .85), (2.0, .75), (4.1, .7), (6.0, .8), (7.86, .62)))], loud=-14.0)
    gun("shotgun/studio", "automatic shotgun heavy boom", "Saiga-12 shotgun, mixed by the people who recorded it",
        "As its makers would use it in a game.", [(_shot("saiga", k, 1.9, fade=.8),) for k in range(6)], drive=1.0, loud=-14.0)


def _volley(seed: int, shots: int, per_minute: float, one, echo, last) -> list[dict]:
    """Shots in a row, each from another take, a little uneven as a real gun is."""
    dice, out = random.Random(seed), []
    for i in range(shots):
        begin = max(0.0, i * 60 / per_minute + (dice.gauss(0, .0025) if i else 0))
        pitch, level = dice.gauss(1, .012), dice.gauss(0, .5)
        for layer in one(i, seed):
            out.append({**layer, "pitch": round(pitch * layer.get("pitch", 1), 4), "db": round(layer["db"] + level, 2),
                        "exact": True, "delay": round(begin, 4)})
        out.append({**(last if i == shots - 1 else echo)(i + seed), "delay": round(begin, 4)})
    return out


def _machine_guns() -> None:
    def light(i, seed):
        return [_shot("svd", i * 3 + seed, .45, fade=.2)]

    def heavy(i, seed):
        return [_shot("lynx", i + seed, .55, fade=.2),
                _shot("howitzer", i, .35, "body", -9, eq=[[20, 0], [150, 0], [500, -18]], fade=.15)]

    def small(i, seed):
        return [_shot("smith", i * 2 + seed, .3, fade=.15), _shot("svd", i + seed, .3, "body", -7, fade=.15)]

    def big(i, seed):
        return [_shot("lynx", i + seed, .9, pitch=.84, fade=.4),
                _shot("howitzer", i + seed, .9, "body", -4, pitch=1.15, fade=.5)]

    def echo(i):
        return _echo("lynx-far", i, .8, -20, fade=.25)

    def last(i):
        return _echo("lynx-far", i, 2.8, -12)

    def slow(i):
        return _echo("lynx-far", i, 1.0, -18, pitch=.85, fade=.3)

    def slow_last(i):
        return _echo("lynx-far", i, 3.2, -11, pitch=.85)

    words = "burst machine gun automatic mg salvo gunfire assault"
    _add("burst", "effect", "burst", "attack", words + " assault rifle light machine gun coaxial turret",
         "Dragunov rifle 30 m away, seven different shots set in a row at 690 a minute, with the real echo of a .50 rifle",
         "Every shot is a real shot and none is repeated within seven; no machine gun outdoors is on the shelf.",
         [_volley(k, shots, rate, light, echo, last)
          for k, (shots, rate) in enumerate(((5, 690), (7, 700), (4, 680), (6, 700), (8, 690), (3, 690)))])
    _add("burst/heavy", "effect", "heavy-gun", "attack",
         words + " heavy machine gun .50 calibre browning roof mounted emplacement",
         "Lynx .50 rifle 4 m away, six different shots at 540 a minute, each with the low blow of a howitzer",
         "The same cartridge as a heavy machine gun.",
         [_volley(k, shots, rate, heavy, echo, last)
          for k, (shots, rate) in enumerate(((5, 540), (7, 530), (4, 550), (9, 540)))])
    _add("burst/hall", "effect", "burst", "attack", words + " indoor hangar bunker tunnel hall",
         "Swedish army rifle AK5, real bursts of nine shots inside a large hall", "As recorded, for fights inside big rooms.",
         [(_shot("ak5-hall", k, 3.2, fade=1.2),) for k in range(2)], drive=1.2)
    _add("burst/smg", "effect", "burst", "attack", words + " submachine gun smg mp5 uzi indoor",
         "MP5 submachine gun, real bursts inside a large hall, with the echo of a .38 revolver 100 m away",
         "The real gun; there is no recording of it outdoors.",
         [(_shot("mp5-hall", k, 2.6, fade=1.4), _echo("smith-far", k, 2.0, -14, delay=.5)) for k in range(3)])
    _add("burst/light", "effect", "burst", "attack", words + " small smg gangster tommy gun pistol calibre",
         "Smith & Wesson .38 and Dragunov, different shots in a row at 800 a minute", "Pistol cartridges fired in a row, outdoors.",
         [_volley(k + 10, shots, 800, small, echo, lambda i: _echo("smith-far", i, 2.0, -12))
          for k, shots in enumerate((6, 8, 4, 10))], loud=-15.0)
    _add("autocannon", "effect", "heavy-gun", "attack",
         "autocannon auto cannon chain gun flak anti-air aa gun 20mm 30mm ifv gunship",
         "Lynx .50 rifle played slower, with a howitzer's blast under each shot, at 200 a minute",
         "Between a heavy rifle and a cannon; no autocannon is on the shelf, both are its near relatives.",
         [_volley(k + 20, shots, 200, big, slow, slow_last) for k, shots in enumerate((3, 4, 2, 5))], loud=-12.0)
    _add("autocannon/single", "effect", "heavy-gun", "attack", "autocannon single shot anti-tank rifle light cannon turret",
         "Lynx .50 rifle played slower with a howitzer's blast", "One shot of the same gun, for games that count every shot.",
         [_volley(k + 30, 1, 200, big, slow, slow_last) for k in range(6)], loud=-12.0)


def _handling() -> None:
    def cuts(name: str, places: tuple, fade: float) -> list:
        return [(_layer(name, start, seconds, fade=fade),) for start, seconds in places]

    _add("reload", "effect", "body", "attack", "reload magazine ammo rearm load clip rifle",
         "Dragunov rifle, magazine pushed in, close", "The thing itself.",
         cuts("svd-magazine", ((.23, .88), (3.24, 1.05), (6.32, 1.2), (9.24, .9), (12.23, 1.05), (15.24, .85)), .08), loud=-25.0)
    _add("reload/pistol", "effect", "body", "attack", "pistol handgun magazine reload",
         "Desert Eagle, magazine in and out", "The thing itself.",
         cuts("eagle-magazine", ((1.2, .5), (4.78, .4), (8.76, .4), (14.3, .35), (16.95, .65)), .08), loud=-26.0)
    _add("reload/shotgun", "effect", "body", "attack", "shotgun pump rack cock",
         "SPAS-12, pump worked back and forward, close", "The thing itself.",
         cuts("spas-pump", ((.12, .85), (1.98, .75), (4.08, .72), (5.98, .8), (7.84, .65), (10.05, .5), (11.9, .5)), .06), loud=-24.0)
    _add("reload/revolver", "effect", "body", "attack", "revolver load cartridges cylinder western",
         "Smith & Wesson .38 opened and closed, Colt Python loaded round by round",
         "Two real revolvers, put in order: open, load, close.",
         [(_layer("smith-open", opened, .35, db=-2, fade=.1),
           *(_layer("colt-load", start, .13, db=-5, delay=.45 + .3 * i, fade=.09, eq=[[20, -40], [500, -14], [1500, 0]])
             for i, start in enumerate(loads)),
           _layer("smith-open", 8.6, .3, delay=.5 + .3 * len(loads), fade=.12))
          for opened, loads in ((.66, (3.93, 5.16, 6.32)), (3.1, (7.25, 13.56, 15.79)), (5.5, (17.69, 19.44, 5.16)))], loud=-26.0)
    _add("reload/draw", "effect", "body", "attack", "draw weapon ready cock bolt arm switch weapon equip",
         "Beretta 1201 shotgun, bolt and lifter worked by hand", "A real gun handled close by.",
         cuts("shotgun-racking", ((.46, .92), (3.68, .9), (8.45, .3), (12.12, .5), (5.94, .3)), .08), loud=-25.0)
    _add("cannon-reload", "effect", "machine", "attack", "reload cannon shell breech loader tank artillery ammo rack",
         "Pvpjbv 2062 tank hunter, its cannon loaded, recorded inside", "The thing itself, inside the vehicle.",
         cuts("cannon-loading", ((.7, 3.9), (8.1, 3.9), (37.1, 1.9), (44.6, 2.3), (41.85, .9)), .3), loud=-22.0)
    _add("shell-casing", "effect", "debris", "attack", "shell casing cartridge brass eject empty bullet falls",
         "Lynx .50 rifle, empty cartridges falling on a hard floor",
         "The thing itself. A rifle's are smaller, so they are played a little higher.",
         [(_layer("lynx-shells", start, seconds, pitch=pitch, fade=.15, rise=.002),) for start, seconds, pitch in
          ((14.64, 1.6, 1.2), (21.37, 1.3, 1.25), (9.42, 1.0, 1.15), (2.46, 1.2, 1.2), (17.66, 1.2, 1.2))], loud=-27.0)
    _add("shell-casing/cannon", "effect", "machine", "attack", "shell case cannon tank artillery eject empty heavy brass",
         "Bandkanon gun carriage, an empty 155 mm case thrown out", "The thing itself. It rings, as a big metal tube does.",
         cuts("bandkanon-shell", ((1.72, 3.6), (22.8, 4.4), (43.3, 4.2)), 1.2), loud=-20.0)


# ---------------------------------------------------------------------------
# Cannons, rockets, explosions
# ---------------------------------------------------------------------------

def _cannon(k: int, pitch: float, crack: float, bass: float, tail: float, seconds: float = 4.0) -> list[dict]:
    return [_shot("howitzer", k, seconds, "body", pitch=pitch, fade=1.2),
            _shot("lynx", k, .6, "crack", crack, eq=_SNAP, fade=.3),
            _layer("deep-blast", .05, 1.2, "bass", bass, eq=_DEEP, fade=1.19, delay=.004),
            _echo("lynx-far", k, 3.4, tail, pitch=.72, width=1.4)]


def _cannons() -> None:
    def cannon(name: str, words: str, source: str, why: str, takes: list, **more) -> None:
        _add(name, "effect", "cannon", "attack", words, source, why, takes, **more)

    words = "cannon tank gun main heavy crack turret shell panzer"
    cannon("cannon", words + " tank destroyer battleship naval deck gun",
           "Howitzer FH77 fired, recorded in front, played a little lower; crack and echo of a .50 rifle; a deep blast under it",
           "The nearest relative of a tank gun: a big gun, fired. No tank gun is on the shelf.",
           [_cannon(k, pitch, -5, -6, -13) for k, pitch in enumerate((.86, .88, .84, .87, .85, .89))])
    cannon("cannon/raw", words, "Howitzer FH77 fired, recorded in front, with a weak real echo", "Almost exactly as recorded.",
           [(_shot("howitzer", k, 5.0, "whole", fade=1.8), _echo("lynx-far", k, 3.4, -14, pitch=.8, width=1.9))
            for k in range(6)], drive=1.0)
    cannon("cannon/deep", words + " super heavy railway fortress", "The same howitzer, played lower, with more bass",
           "For the biggest guns of a game.",
           [_cannon(k, pitch, -6, -5, -11, 5.0) for k, pitch in enumerate((.72, .74, .70, .73, .71))], loud=-10.5)
    cannon("cannon/light", words + " light tank anti-tank gun field gun", "The same howitzer, played higher, with a harder crack",
           "For smaller cannons of 50 to 75 mm.",
           [(_shot("howitzer", k, 3.0, "body", pitch=pitch, fade=1.2), _shot("lynx", k, .9, "crack", -3, pitch=.92, fade=.5),
             _echo("lynx-far", k + 1, 3.2, -12, pitch=.82, width=1.4)) for k, pitch in enumerate((1.12, 1.15, 1.1, 1.14, 1.17))],
           loud=-12.0)
    cannon("artillery", "artillery howitzer battery mortar siege long range bombardment barrage field gun",
           "Howitzer FH77 155 mm fired, eight different shots, a deep blast under it, with a long far echo",
           "It is an artillery gun.",
           [(_shot("howitzer", k, 5.0, "body", pitch=pitch, fade=1.8),
             *_rumble(2.8, -9, _DEEP),
             _echo("colt-far", k, 5.5, -13, pitch=.7, width=1.2, fade=2.5))
            for k, pitch in enumerate((.96, .98, .94, .97, .95, .99, .96, .93))])
    cannon("old-cannon", "old cannon pirate ship black powder bronze fort castle napoleonic mortar",
           "Howitzer FH77 played lower and without its hard edge",
           "A near relative; black powder burns slower and is duller. No old cannon is on the shelf.",
           [(_shot("howitzer", k, 4.5, "body", pitch=pitch, eq=[[20, -2], [80, -1], [200, 3], [1000, 2], [4000, -7], [12000, -15]], fade=1.8),
             _echo("colt-far", k, 5.0, -12, pitch=.66, width=1.2, fade=2.2)) for k, pitch in enumerate((.76, .79, .74, .78, .75))],
           loud=-12.0)


def _rockets() -> None:
    _add("missile", "effect", "launch", "attack",
         "missile rocket launch rpg bazooka anti-air anti-tank launcher salvo torpedo katyusha",
         "RPG fired, the launch only, with the gas blast of a howitzer and a far echo under it",
         "The first quarter of a second is the thing itself, recorded once; what follows is the gas of a howitzer. No rocket motor and no "
         "anti-air missile is on the shelf, so it is a bang more than a hiss.",
         [(_layer("rocket", .311, .262, "crack", pitch=pitch, fade=.1),
           _shot("howitzer", k, 1.5, "body", -8, pitch=1.3, eq=[[20, -6], [120, 0], [1000, 0], [9000, 3]], fade=1.1),
           _echo("lynx-far", k, 3.2, -11, pitch=.9), _echo("colt-far", k, 3.0, -17, pitch=.9)) for k,
           pitch in enumerate((1.0, .94, 1.05, .97, 1.02))])
    _add("rocket-hit", "effect", "explosion", "hit", "rocket hit missile impact rpg warhead shaped charge strike",
         "RPG hitting metal, a tank mine and a howitzer blast under it, falling metal and glass of a car, a real far echo",
         "The impact is the thing itself, recorded once; the layers around it change.",
         [(_layer("rocket", .575, 3.0, "crack", pitch=pitch, eq=_LIGHT, fade=1.5),
           _layer("tank-mine", .844, 2.5, "body", -5, pitch=round(pitch * .94, 3), eq=_PUNCH, fade=1.6),
           _shot("howitzer", k + 3, 2.5, "bass", -11, pitch=.62, eq=_RUMBLE, fade=1.6),
           _layer("car-blast", .9 + .25 * k, 2.6, "debris", -10, eq=_BITS, delay=.2, fade=1.0),
           _echo("lynx-far", k, 3.4, -13, pitch=.7, width=1.4)) for k, pitch in enumerate((1.0, .94, 1.06, .9))], loud=-10.5)


def _falling(k: int, what: str, db: float = -8.0, delay: float = .22) -> tuple:
    """What comes down after a blast: metal and glass of a car, earth or wood, then a stone from another recording each time."""
    stone, pan = (("rock", -.5), ("stone-1", .4), ("stone-2", .6), ("rock", -.3))[k % 4]
    return ({"metal": _layer("car-blast", .9 + .3 * (k % 4), 3.4, "debris", db, eq=_BITS, rise=.15, fade=1.2, delay=delay),
             "earth": _layer("rubble", .6 + .5 * (k % 4), 2.6, "debris", db, pitch=1.3, eq=_BITS, rise=.2, fade=1.4, delay=delay),
             "wood": _layer("wood", .1, 1.6, "debris", db, pitch=round(.8 + .08 * (k % 3), 2), eq=_BITS, rise=.03, fade=.6, delay=delay + .08)}[what],
            _layer(stone, 0, .9, "debris", db - 5, pitch=round(.9 + .05 * (k % 5), 2), pan=pan,
                   delay=round(.75 + .13 * (k % 3), 2), rise=.005))


def _blast(k: int, lead: str, pitch: float, echo: str, falls: str) -> tuple:
    """One explosion. Another real one leads each time, so that two in a row are not the same with another speed."""
    def mine(db: float, pitch: float) -> dict:
        return _layer("tank-mine", .844, 4.5, "body", db, pitch=pitch, eq=_PUNCH, fade=1.6)

    def studio(db: float, pitch: float) -> dict:
        return _layer("blast", .02, 2.3, "crack", db, pitch=pitch, eq=_LIGHT, fade=1.0)

    first = {"mine": (mine(0, pitch), studio(-7, 1.12)), "studio": (studio(0, pitch), mine(-9, .8)),
             "car": (_layer("car-blast", 0, 5.0, "crack", pitch=pitch, fade=1.8), mine(-6, .85))}[lead]
    under = () if lead == "car" else (_shot("howitzer", k + 2, 3.0, "body", -10, pitch=round(.66 + .03 * (k % 3), 2),
                                            eq=[[20, 0], [120, 1], [500, 0], [3000, -10]], fade=2.0, delay=.01),)
    far = echo == "colt-far"
    return (*first, *under, *_rumble(3.6, -15, _RUMBLE), _echo(echo, k, 5.0 if far else 3.4, -10 if far else -9, pitch=.7 if far else .58, width=1.0),
            *_falling(k, falls, -14 if lead == "car" else -9, .6 if lead == "car" else .25))


def _big_blast(k: int, pitch: float, falls: str) -> tuple:
    """The mine first and the studio blast after it, then the other way round."""
    after, turned = round(.42 + .07 * k, 2), k % 2
    return (_layer("tank-mine", .844, 4.2, "body", -7 if turned else 0, pitch=pitch, eq=_PUNCH, fade=2.2, delay=after * turned, exact=bool(turned)),
            _layer("blast", .02, 2.3, "crack", 0 if turned else -8, pitch=pitch, eq=_LIGHT, fade=1.0, delay=after * (1 - turned), exact=not turned),
            _shot("lynx", k, .6, "crack", -9, pitch=.8, eq=_SNAP, fade=.3),
            _shot("howitzer", k + 4, 4.5, "body", -8, pitch=round(.5 + .03 * k, 2), eq=_RUMBLE, fade=2.6, delay=.015),
            *_rumble(8.4, -16, [[20, -2], [90, 2], [350, 0], [3000, -12]]),
            *(_layer("rubble", .3, long, "debris", db, pitch=.85, eq=[[20, -14], [120, -5], [400, 0]], rise=.4, fade=long - .4, delay=.6)
              for long, db in ((2.8, -10), (5.4, -16))),
            *(_falling(k + 1, falls, -8, .5) if falls == "metal" else
              (_falling(k, falls, -9, .3)[0], *_falling(k + 1, falls, -11, .9))),
            _echo("lynx-far", k, 5.0, -9, pitch=.55, width=1.0, fade=3.0), _echo("colt-far", k, 6.0, -9, pitch=.55, width=1.0, fade=3.0))


def _explosions() -> None:
    def blast(name: str, when: str, words: str, source: str, why: str, takes: list, **more) -> None:
        _add(name, "effect", "explosion", when, words, source, why, takes, **more)

    words = "explosion explode blast boom detonate bomb shell barrel fuel"
    once = "One take, played at three speeds."
    blast("explosion", "death", words + " vehicle destroyed medium",
          "In turn a tank mine set off on a steel beam, a medium blast of an explosion library and a car blowing up; under them a howitzer, "
          "a weak deep rumble, falling earth, metal or stones, a real far echo",
          "Three real explosions are all there are on the shelf; every explosion of a game comes from them. The deep rumble was made in a studio.",
          [_blast(k, *row) for k, row in enumerate((
              ("mine", 1.0, "lynx-far", "earth"), ("studio", .95, "colt-far", "metal"), ("car", 1.0, "wesson-far", "metal"),
              ("mine", .9, "colt-far", "earth"), ("studio", 1.04, "lynx-far", "earth"), ("car", 1.07, "smith-far", "metal")))])
    blast("explosion/raw", "death", words, "Tank mine set off on a steel beam, recorded from a distance, with a weak real echo",
          "Almost exactly as recorded. " + once,
          [(_layer("tank-mine", .844, 5.0, "whole", pitch=pitch, fade=2.0), _echo("lynx-far", k, 3.4, -18, pitch=.7, width=1.6))
           for k, pitch in enumerate((1.0, .93, 1.07))], drive=1.0, deep=True)       # nearly as it was recorded
    blast("explosion/studio", "death", words, "A medium explosion from an explosion library, with a far echo", once,
          [(_layer("blast", .02, 2.3, "crack", pitch=pitch, fade=1.9), _echo("lynx-far", k, 3.4, -14, pitch=.7, width=1.5))
           for k, pitch in enumerate((1.0, .93, 1.07))], drive=1.0)
    blast("explosion/car", "death", words + " car truck vehicle metal glass",
          "A car blowing up with breaking metal and glass, put together by an explosion library, with a tank mine under it",
          "Made for exactly this. " + once,
          [(_layer("car-blast", 0, 5.0, "crack", pitch=pitch, fade=1.8),
            _layer("tank-mine", .844, 3.5, "body", -4, pitch=round(pitch * .92, 3), fade=1.8),
            _echo("lynx-far", k, 3.4, -14, pitch=.65, width=1.5)) for k, pitch in enumerate((1.0, .93, 1.07))])
    blast("explosion/old", "death", words + " ship powder magazine keg gunpowder cannon old",
          "In turn a tank mine set off on a steel beam and a medium blast of an explosion library; under them a howitzer, a weak deep rumble, "
          "falling wood, earth and stones, a real far echo",
          "For a time before motors: nothing of a car is in it. No exploding powder is on the shelf.",
          [_blast(k, *row) for k, row in enumerate((
              ("mine", .92, "lynx-far", "wood"), ("studio", .9, "colt-far", "wood"), ("mine", 1.02, "colt-far", "earth"),
              ("studio", 1.0, "lynx-far", "wood")))])
    blast("grenade", "hit", "grenade small explosion hand bomb charge dynamite burst",
          "Tank mine played faster and cut short, a studio recorded blast, the crack of a .50 rifle, small stones, a real far echo",
          "A small charge is a big one with less bass and a shorter end. No hand grenade is on the shelf.",
          [(_layer("tank-mine", .844, 1.9, "body", -2, pitch=pitch, eq=[[20, -5], [120, -1], [600, 1], [9000, 2]], fade=1.1),
            _layer("blast", .02, 1.7, "crack", 0, pitch=round(pitch * .95, 3), eq=[[20, -12], [110, -4], [300, 0], [9000, 1]],
                   fade=1.6),
            _shot("lynx", k, .5, "crack", -8, eq=_SNAP, fade=.25), _echo("lynx-far", k, 2.6, -13, pitch=.85),
            _layer(stone, 0, .8, "debris", -14, pitch=round(1.15 + .05 * k, 2), delay=round(.35 + .06 * k, 2), rise=.005, pan=pan))
           for k, (pitch, stone, pan) in enumerate(((1.3, "stone-1", -.4), (1.22, "rock", .5), (1.38, "stone-2", .2),
                                                    (1.26, "stone-1", -.6), (1.34, "rock", .3)))], loud=-12.0)
    blast("mine", "hit", "mine landmine anti-tank anti-personnel buried trap ied",
          "Tank mine set off on a steel beam, a howitzer under it, earth and stones coming down, a real far echo",
          "It is a tank mine; the falling earth is a collapse of rock played higher.",
          [(_layer("tank-mine", .844, 4.0, "body", pitch=pitch, eq=_PUNCH, fade=1.6),
            _shot("howitzer", k + 1, 2.4, "bass", -11, pitch=.66, eq=_RUMBLE, fade=1.6),
            _shot("lynx", k, .5, "crack", -9, eq=_SNAP, fade=.25),
            _layer("rubble", .6 + .5 * k, 2.6, "debris", -12, pitch=1.35, eq=_BITS, rise=.25, fade=1.4, delay=.3),
            _echo("lynx-far", k, 3.4, -13, pitch=.65, width=1.5)) for k, pitch in enumerate((1.0, .95, 1.06, .9))], loud=-10.5)
    blast("explosion-big", "death", words + " huge big building ship reactor ammunition depot fuel tank airstrike bomber nuclear",
          "A tank mine and a studio blast played much lower, one of them first and the other half a second later, a howitzer, a deep rumble, "
          "a collapse of rock, falling metal, a long far echo",
          "A real blast played slower does what a bigger charge does: longer, deeper, and more comes down.",
          [_big_blast(k, pitch, "metal") for k, pitch in enumerate((.76, .8, .72, .74))], loud=-9.5)
    blast("explosion-big/old", "death", words + " huge big ship powder magazine keg gunpowder castle old",
          "A tank mine and a studio blast played much lower, one of them first and the other half a second later, a howitzer, a deep rumble, "
          "a collapse of rock, breaking wood, a long far echo",
          "For a time before motors: nothing of a car is in it. No exploding ship is on the shelf.",
          [_big_blast(k, pitch, "wood") for k, pitch in enumerate((.76, .8, .72, .74))], loud=-9.5)
    blast("explosion-far", "ambience", "far distant explosion artillery front line thunder of guns horizon",
          "Tank mine and howitzer without treble, with a long far echo", "The same real blasts as heard over kilometres.",
          [(_layer("tank-mine", .82, 5.0, "tail", 0, pitch=pitch, eq=_DULL, fade=3.0),
            _shot("howitzer", k, 4.0, "tail", -3, pitch=.7, eq=_DULL, fade=2.5),
            _echo("colt-far", k, 6.0, -4, pitch=.7, width=1.4, fade=3.0))
           for k, pitch in enumerate((.8, .72, .88, .76))], loud=-22.0, distances=False, deep=True)       # so it is over kilometres


# ---------------------------------------------------------------------------
# What breaks and what is hit
# ---------------------------------------------------------------------------

def _strike(k: int, db: float, pitch: float = 1.0) -> dict:
    """A rifle bullet on a steel plate; the echo of the shot before it is turned down."""
    return _layer("ak5", _STRIKES[k % len(_STRIKES)], .3, "crack", db, pitch=pitch, eq=[[20, -60], [600, -40], [1400, -4], [3000, 0], [9000, 4]],
                  fade=.22, exact=True)


def _damage() -> None:
    stones = (("rock", -.6), ("stone-1", .5), ("rock", .2), ("stone-2", -.4), ("stone-1", .7))
    _add("collapse", "effect", "impact", "death",
         "collapse building rubble crumble ruin house wall tower destroyed avalanche landslide earthquake",
         "A collapse of rock from a library for destruction, single stones falling, wood and glass breaking, a tank mine low "
         "under the start, a real far echo",
         "Rock, wood and glass coming down is what a falling house is made of. No real building coming down is on the shelf.",
         [(*(_layer("rubble", 0, long, "body", db, pitch=pitch, eq=[[20, -9], [70, -2], [1000, 2], [6000, 4]], fade=long - .4,
                    exact=True)
             for long, db in ((3.4, -4), (5.6, -10))),
           _layer("tank-mine", .844, 2.5, "body", -2, pitch=.75, eq=_RUMBLE, fade=2.0),
           _layer("wood", 0, 1.7, "crack", -3, pitch=round(.8 + .04 * k, 2), delay=round(.02 + .03 * k, 2), pan=-.3, fade=.5,
                  exact=True),
           _layer("glass", 0, 2.2, "debris", -14, pitch=.95, delay=.5, pan=.4, fade=.8),
           *(_layer(name, 0, .9, "debris", -12 - i, pitch=round(.7 + .06 * ((i + k) % 4), 2), pan=pan, rise=.004,
                    delay=round(.4 + .55 * i + .11 * k, 2)) for i, (name, pan) in enumerate(stones)),
           _echo("lynx-far", k, 5.0, -9, pitch=.6, width=1.5, fade=3.0))
          for k, pitch in enumerate((1.0, .9, 1.1, .84))], loud=-13.0)
    orders = (("rock", "stone-1", "stone-2"), ("stone-2", "rock", "stone-1"), ("stone-1", "stone-2", "rock", "stone-2"),
              ("rock", "stone-2", "rock"), ("stone-1", "rock", "stone-2", "stone-1"))
    _add("debris", "effect", "debris", "hit", "debris shrapnel stones gravel pieces fall dirt ground bullet hits wall",
         "Single stones and a rock dropped, falling metal of a car", "Real stones and real metal falling.",
         [(*(_layer(name, 0, .9, "debris", -2 * i, pitch=round(.95 + .09 * ((i * 2 + k) % 4), 2), rise=.002,
                    delay=round(.11 * i + .03 * ((k * i) % 4), 2), pan=(-.5, .5, .1, -.2)[(i + k) % 4])
             for i, name in enumerate(order)),
           _layer("car-blast", 2.2 + .3 * k, 1.4, "debris", -10, eq=_BITS, fade=.7, delay=.1)) for k, order in enumerate(orders)])
    _add("debris/old", "effect", "debris", "hit", "debris splinters stones wood pieces fall dirt ground cannonball hits",
         "Single stones and a rock dropped, breaking wood", "Real stones and real wood; nothing of a car is in it.",
         [(*(_layer(name, 0, .9, "debris", -2 * i, pitch=round(.95 + .09 * ((i * 2 + k) % 4), 2), rise=.002,
                    delay=round(.11 * i + .03 * ((k * i) % 4), 2), pan=(-.5, .5, .1, -.2)[(i + k) % 4])
             for i, name in enumerate(order)),
           _layer("wood", .1, 1.5, "debris", -5, pitch=round(1.0 + .1 * k, 2), eq=_BITS, fade=.7, delay=.06)) for k, order in enumerate(orders)])
    _add("metal-creak", "effect", "machine", "", "metal steel iron creak creaks creaking groan groans bends stress hull submarine station old",
         "Steel rubbing on steel, played lower and slower", "Real steel under pressure, one recording in three pieces.",
         [(_layer("metal-screech", start, 1.5, pitch=pitch, eq=[[20, 0], [900, 0], [3000, -5], [9000, -14]], rise=.15, fade=.7),)
          for start, pitch in ((.1, .5), (1.6, .46), (.8, .58))], loud=-26.0)
    _add("wreck", "effect", "impact", "death", "wreck metal vehicle destroyed crash crumple tank hulk falls ship sinks steel bends",
         "Scrap metal dropped, steel struck, steel rubbing on steel, a steel staircase and rails shaken",
         "Real heavy metal being bent and dropped.",
         [(_layer("scrap", 0, .75, "crack", -1, pitch=pitch, fade=.25),
           _layer("metal-blow", 0, 1.5, "body", -8, pitch=round(pitch * .9, 3), fade=.9),
           _layer("metal-screech", .2 + .4 * k, 1.9, "debris", -13, pitch=.7, delay=.12, fade=1.7),
           _layer(("staircase", "rails")[k % 2], 3.0 + 4 * k, 2.6, "debris", -9, pitch=.85, eq=[[20, -24], [90, -6], [250, 0]],
                  delay=.08, fade=2.4),
           _echo("lynx-far", k, 2.4, -15)) for k, pitch in enumerate((.72, .66, .78, .7))], loud=-15.0)
    _add("armour-hit", "effect", "impact", "hit", "armour armor metal clang plate hull hit bounce shell tank steel penetration",
         "In turn scrap metal dropped, another clank of it and a warhead on metal; with each a tank mine cut short, a bullet on a steel plate, "
         "a real far echo",
         "Struck steel and a blast together; no shell striking a tank is on the shelf.",
         [({"scrap": _layer("scrap", 0, .24, "body", -2, pitch=pitch, fade=.16), "clank": _layer("scrap", .29, .46, "body", -2, pitch=pitch, fade=.25),
            "warhead": _layer("rocket", .575, .8, "body", 0, pitch=pitch, eq=_PUNCH, fade=.6)}[lead],
           _layer("tank-mine", .844, .26, "bass", -5, pitch=round(.95 + .04 * k, 2), eq=[[20, 2], [200, 0], [900, -10], [5000, -20]],
                  fade=.25),
           _strike(k, -4, .8), _echo("lynx-far", k, 1.8, -17))
          for k, (lead, pitch) in enumerate((("scrap", .8), ("clank", .74), ("warhead", .9), ("scrap", .7), ("clank", .84), ("warhead", 1.05)))])
    _add("armour-hit/heavy", "effect", "impact", "hit", "heavy shell hits tank armour penetrates critical",
         "RPG hitting metal, a howitzer low under it, scrap metal, a real far echo",
         "A real warhead striking real metal, one take with changing layers.",
         [(_layer("rocket", .575, 1.4, "crack", pitch=pitch, fade=.9),
           _shot("howitzer", k, .7, "bass", -4, pitch=.8, eq=_RUMBLE, fade=.6),
           _layer("scrap", 0, .75, "body", -7, pitch=round(.68 + .05 * k, 2), fade=.3), _echo("lynx-far", k, 2.4, -15, pitch=.8))
          for k, pitch in enumerate((.9, .84, .96, 1.02))], loud=-12.5)
    _add("bump", "effect", "impact", "hit", "bump crash collision ram cars karts bumper hit each other wall barrier side",
         "Scrap metal dropped and a piece of steel struck",
         "Real metal that meets metal. No two cars were recorded hitting each other.",
         [(_layer("scrap", start, .75 - start, "body", pitch=pitch, eq=[[20, 2], [200, 2], [2500, -3], [8000, -8]], fade=.3),
           _layer("metal-blow", 0, .5, "bass", -5, pitch=round(pitch * .8, 3), eq=[[20, 6], [200, 4], [450, -14], [900, -40]], fade=.45))
          for start, pitch in ((0, .9), (.13, .82), (0, 1.02), (.13, .95))], loud=-17.0)
    _add("ricochet", "effect", "hit", "hit", "ricochet bounce bullet armour plate small calibre no damage miss",
         "Bullets of an army rifle striking an armour plate, five different ones, heard from the shooter; scrap metal struck beside them",
         "The thing itself. It does not whine; that is a gap.",
         [(_strike(k, 0, pitch), _layer("scrap", start, .28, "body", -7, pitch=higher, eq=[[20, -40], [300, -16], [900, 0]], fade=.24))
          for k, (pitch, start, higher) in enumerate(((1.0, 0, 1.7), (1.0, .13, 1.4), (1.05, 0, 1.45), (.96, .13, 1.7), (1.0, 0, 1.95)))])


# ---------------------------------------------------------------------------
# Vehicles and aircraft
# ---------------------------------------------------------------------------

def _loop(name: str, words: str, source: str, why: str, takes: list, loud: float = -23.0, group: str = "engine", **more) -> None:
    _add(name, "loop", group, "engine", words, source, why, takes, loud=loud, **more)


def _pass(name: str, words: str, source: str, why: str, places: tuple, loud: float = -17.0) -> None:
    """Something that comes, passes and goes, as recorded; the last value, if there is one, is an equaliser."""
    _add(name, "effect", "engine", "engine", words, source, why,
         [(_layer(file, start, seconds, rise=1.0, fade=2.0, **({"eq": eq[0]} if eq else {})),) for file, start, seconds,
          *eq in places],
         loud=loud)


def _tracked() -> None:
    words = "tank tracks armoured tracked panzer artillery howitzer bulldozer excavator"
    _loop("tank-engine", words + " driving",
          "Bandkanon gun carriage driving, engine heard on board, with the tracks of a Pvpjbv tank hunter",
          "Two real tracked army vehicles, engine and tracks up close.",
          [(_layer("bandkanon", start, 14.5), _layer("tracks", clank, 14.5, "body", -5))
           for start, clank in ((111.0, 191.75), (121.0, 224.5))])
    _loop("tank-engine/idle", words + " idle waiting stands", "Bandkanon gun carriage standing with its engine running, from outside",
          "A real tracked army vehicle that waits.", [(_layer("bandkanon-outside", 5.0, 11.0),)], loud=-26.0)
    _loop("tank-engine/tracks", words + " squeak rattle clank", "The tracks of a Pvpjbv tank hunter, driving slowly",
          "Only the tracks, to lie under any engine.", [(_layer("tracks", start, 15.0),) for start in (148.0, 191.75)], loud=-25.0)
    _loop("tank-engine/light", words + " light tank apc ifv carrier", "Pvpjbv 2062 tank hunter driving, engine and tracks on board",
          "A light tracked army vehicle.", [(_layer("carrier", 57.0, 11.5), _layer("tracks", 166.5, 11.5, "body", -8))])
    _pass("tank-pass", words + " drives past", "Bandkanon gun carriage and Pvpjbv tank hunter driving past",
          "Real tracked army vehicles driving past.",
          (("carrier-pass", 34.0, 14.0), ("carrier-pass", 107.0, 14.0), ("carrier-pass", 167.0, 14.0),
           ("bandkanon-outside", 319.0, 15.0)))
    _add("tank-start", "effect", "engine", "engine", words + " start ignition enter", "Bandkanon gun carriage, engine started",
         "The thing itself.", [(_layer("bandkanon-outside", 2.85, 6.0, fade=2.5),), (_layer("bandkanon", 3.9, 6.0, fade=2.5),)],
         loud=-19.0)


def _wheeled() -> None:
    _loop("truck-engine",
          "truck lorry bus apc army supply convoy wheeled armoured personnel carrier heavy diesel tractor harvester",
          "Case Magnum tractor with a big diesel engine, engine and cab",
          "A heavy diesel as in an army truck; no army truck is on the shelf.",
          [(_layer("tractor", 13.5, 5.2), _layer("tractor-cab", 53.75, 14.0, "body", -6)), (_layer("tractor-cab", 10.75, 13.5),)])
    _loop("truck-engine/jeep", "jeep humvee off-road pickup scout 4x4 patrol armoured car",
          "Range Rover 4.4 with a diesel V8, heard at the exhaust", "A heavy off-road car with a big diesel, driven fast.",
          [(_layer("jeep", start, 8.0),) for start in (65.5, 7.0)])
    _pass("truck-pass", "truck lorry van bus apc tractor drives past",
          "A Case Magnum tractor and a light truck (Fiat camper) driving past", "Real heavy vehicles driving past.",
          (("tractor-pass", 4.0, 16.0), ("van", 94.0, 17.0)))
    _loop("car-engine", "car sedan taxi police civilian engine drive", "Citroen C5 at steady speed, exhaust", "A real everyday car.",
          [(_layer("car", start, 12.0, eq=_EXHAUST),) for start in (67.5, 136.5)])
    _loop("car-engine/idle", "car idle parked waiting", "Audi Q2 standing with its engine running, exhaust", "A real car that waits.",
          [(_layer("suv-idle", 6.0, 12.0, eq=[[20, -16], [60, -7], [150, 0], [500, 10], [3000, 14]]),)], loud=-28.0)
    _loop("car-engine/old", "old car van oldtimer vintage 1940s war staff car truck light",
          "Morris Oxford of 1969 driving, engine heard on board", "A real old engine, for old cars and small trucks.",
          [(_layer("old-car", start, 14.0, eq=[[20, -10], [60, -5], [150, 1], [500, 4], [3000, 1], [8000, -4]]),
            ) for start in (66.5, 89.0)])
    _pass("car-pass", "car drives past traffic street", "Citroen C5, Morris Oxford, Audi Q2 and a Corvette of 1967 driving past",
          "Four real cars.", (("car-pass", 117.0, 14.0), ("old-car-pass", 30.0, 12.0), ("suv-pass", .5, 11.0),
                              ("corvette-pass", 1.0, 12.0)))
    _add("car-start", "effect", "engine", "engine", "car start ignition enter drive off", "Audi Q2, engine started",
         "The thing itself.",
         [(_layer("suv-idle", .3, 5.5, eq=_EXHAUST, fade=2.5),)], loud=-22.0)
    _loop("race-engine", "racing rally sports car race formula drift speed",
          "Citroen Xsara and Audi Quattro rally cars and a Corvette racing car of 1967, driven hard",
          "Real racing engines.", [(_layer("rally", 64.75, 6.0, eq=[[20, 0], [85, 0], [105, -5], [130, 0]]),),
                                   (_layer("corvette", 139.25, 10.0),), (_layer("quattro", 74.5, 8.0),)])
    _pass("race-pass", "racing rally sports car drives past fast", "Rally cars, a Ferrari 458 and a McLaren 720S driving past fast",
          "Real racing cars at speed.",
          (("rally-pass", 17.0, 9.0), ("rally-pass", 54.0, 9.0), ("sports-pass", 18.0, 9.0), ("sports-pass", 49.0, 9.0),
           ("mclaren-pass", 86.0, 9.0), ("legend-pass-1", 0, 8.0), ("legend-pass-2", 0, 8.0)), loud=-16.0)
    _loop("buggy-engine", "buggy quad atv kart four-wheeler small", "Two quads, Arctic Cat 650 and Polaris 500, at steady speed",
          "The thing itself.", [(_layer("quad", .8, 20.0),), (_layer("quad-2", 54.25, 8.0),)])
    _pass("buggy-pass", "buggy quad atv drives past", "Two quads, Arctic Cat 650 and Polaris 500, driving past", "The thing itself.",
          (("quad-pass", 5.0, 13.0), ("quad-2-pass", 76.0, 12.0)))
    _loop("motorbike", "motorbike motorcycle scooter chopper courier", "Suzuki Intruder 800 cruising, heard on board",
          "The thing itself.",
          [(_layer("motorbike", start, 14.5),) for start in (28.5, 43.0)])
    _loop("motorbike/idle", "motorbike idle waiting", "Suzuki Intruder 800 with its engine turning slowly, heard on board",
          "The thing itself.",
          [(_layer("motorbike", 62.0, 7.4),)], loud=-26.0)
    _pass("motorbike-pass", "motorbike motorcycle drives past", "Suzuki Intruder 800 driving past", "The thing itself.",
          (("motorbike-pass", .5, 11.0),))
    _loop("boat-engine", "boat motorboat patrol landing craft speedboat river",
          "Motor boat with a 60 hp engine, on board at speed, with the water at the bow", "A real motor boat.",
          [(_layer("boat", start, 14.5),) for start in (53.5, 38.75)])
    _pass("boat-pass", "boat motorboat speedboat drives past", "Motor boat with a 60 hp engine driving past", "The thing itself.",
          (("boat-pass", 4.0, 16.0),))


def _aircraft() -> None:
    _loop("helicopter", "helicopter chopper rotor gunship blades hover",
          "Military helicopter coming near, its blades heard one by one",
          "The thing itself.", [(_layer("helicopter", near, seconds), _layer("helicopter", away, 12.0, "body", -13)) for near,
                                seconds, away in
           ((3.0, 5.0, 23.5), (3.75, 4.5, 22.5))], loud=-20.0)
    _pass("helicopter-pass", "helicopter gunship flies over", "Military helicopter flying over", "The thing itself.",
          (("helicopter", 2.0, 26.0),), loud=-15.0)
    _loop("propeller", "propeller plane airplane biplane bomber warplane fighter ww2 ww1 engine",
          "Beechcraft Baron, one propeller engine running fast, on the ground", "A real piston engine with a propeller.",
          [(_layer("plane", start, 14.5),) for start in (277.0, 252.0, 187.5)])
    _loop("propeller/inside", "plane transport inside cabin paratrooper jump door", "Inside a flying Twin Otter with its door open",
          "The thing itself, for scenes on board.", [(_layer("transport-door", 17.0, 26.0,
                                                             eq=[[20, 0], [105, 0], [123, -5], [145, 0]]),)], loud=-24.0)
    _pass("propeller-pass", "propeller plane fighter ww2 flies over strafing dive bomber warplane",
          "P-51 Mustang, Beechcraft Baron and Twin Otter flying past at take-off",
          "A real fighter of the Second World War, and two later propeller planes.",
          (("mustang", .3, 12.0), ("plane-pass", 80.0, 18.0),
           ("transport-pass", 9.0, 12.0, [[20, 0], [110, 0], [135, -6], [165, 0]])), loud=-14.0)
    _loop("jet", "jet airliner plane passenger fighter flying sky", "Airliner flying over, from far below",
          "A real jet, but high and far away, so it is dull; a fighter jet is a gap.",
          [(_layer("airliner", start, 13.0),) for start in (6.0, 17.0)])
    _pass("jet-pass", "jet airliner plane passenger flies over sky", "Airliner flying over, from far below",
          "A real jet, but high and far away; a fighter jet is a gap.", (("airliner", 4.0, 28.0),), loud=-19.0)
    _add("parachute", "effect", "body", "fall", "parachute opens paratrooper supply drop", "Parachute opening, heard from the ground",
         "The thing itself.", [(_layer("parachute", 0, 6.0, fade=2.0),)], loud=-22.0)


def _signals() -> None:
    _add("horn", "effect", "machine", "call", "horn honk car vehicle", "Horns of an Audi Q7 and a Ferrari 458", "Real car horns.",
         [*((_layer("horn-car", start, .78, eq=[[20, 0], [450, 0], [539, -3], [650, 0]], fade=.15),) for start in (.02, 1.24)),
          (_layer("horn-sports", .42, .7, fade=.15),)],
         loud=-19.0)
    _add("horn/truck", "effect", "machine", "call", "horn truck bus lorry coach heavy", "Horn of a coach, short and long",
         "A real heavy vehicle.",
         [(_layer("horn-coach", start, seconds, fade=.25),) for start,
          seconds in ((1.48, .8), (5.1, 1.0), (71.0, 1.7), (75.65, 1.2))],
         loud=-18.0)
    _add("siren", "effect", "machine", "call", "siren police car emergency chase",
         "Police car with its siren driving through a street in Buffalo",
         "The thing itself, once, with the street around it. An air-raid siren is a gap.",
         [(_layer("police", 0, 20.0, rise=.6, fade=6.0),)], loud=-18.0)
    _add("alarm-plane", "effect", "machine", "call", "stall warning cockpit plane alarm pilot danger",
         "Stall warning of a Beechcraft Baron, in the cockpit",
         "The real warning tone of a plane; it is a steady tone and is meant to be.",
         [(_layer("stall-warning", start, seconds, fade=.1),) for start, seconds in ((.05, 2.3), (4.9, 1.2))], loud=-24.0)


def _electricity() -> None:
    _add("sparks", "effect", "magic", "hit", "sparks electric short circuit broken cable fence wire crackle fuse",
         "High voltage crackling and an arc",
         "Real electricity.",
         [(_layer("sparks", 0, 2.6, pitch=pitch, fade=.9), _layer("arc", .1 + .7 * k, 1.2, "crack", -4,
                                                                  eq=[[20, -30], [400, -10], [1500, 0]], fade=.6))
          for k, pitch in enumerate((1.0, .93, 1.08))], loud=-21.0)


def _far_battle() -> None:
    """A minute of war behind the horizon: single rifles, bursts, guns and blasts, each at its own place."""
    rifles = (("colt-far", 5.0), ("wesson-far", 4.0), ("lynx-far", 4.0), ("smith-far", 4.0), ("small-far", 3.0))
    takes = []
    for seed, field in ((4, 34.0), (9, 86.0)):
        dice, layers = random.Random(seed), [_layer("plain", field, 50.0, db=-18, eq=[[20, -14], [70, -4], [180, 0]])]

        def somewhere(low: float, high: float, wide: float = .9) -> dict:
            return {"db": round(dice.uniform(low, high), 1), "pan": round(dice.uniform(-wide, wide), 2)}

        for i in range(16):
            name, seconds = rifles[i % len(rifles)]
            layers.append(_shot(name, i + seed, seconds, "whole", eq=_FIELD, pitch=round(dice.uniform(.85, 1.1), 2),
                                delay=round(2 + i * 2.7 + dice.random(), 2), fade=1.5, rise=.004) | somewhere(-15, -7))
        for i in range(5):
            begin, place, name = 5 + i * 8.4 + 2 * dice.random(), somewhere(-14, -11), ("wesson-far", "lynx-far")[i % 2]
            layers += [_shot(name, shot + i, 1.6, "whole", eq=_FIELD, pitch=round(dice.gauss(.92, .01), 3),
                             delay=round(begin + shot * .094, 3), fade=.8, rise=.004) | place for shot in range(dice.randint(3, 7))]
        for i in range(8):
            name, start = (("howitzer", _SHOTS["howitzer"][i % 8]), ("tank-mine", .83))[i % 2]
            layers.append(_layer(name, start, 5.0, "tail", pitch=round(dice.uniform(.6, .85), 2), eq=_DULL,
                                 delay=round(.8 + i * 6 + 2 * dice.random(), 2), fade=3.0) | somewhere(-6, 0, .7))
        takes.append(layers)
    _add("battle-far", "ambience", "bed", "ambience", "distant battle war front line gunfire artillery battlefield ambience",
         "An open field with wind; real guns recorded 65 to 170 m away; howitzer and tank mine without treble",
         "Every shot in it is a real shot heard from far away.", takes, loud=-30.0, distances=False)


# ---------------------------------------------------------------------------
# Science fiction: designed sounds, only for games of that kind
# ---------------------------------------------------------------------------

def _science_fiction() -> None:
    def scifi(name: str, kind: str, group: str, when: str, words: str, source: str, why: str, takes: list, **more) -> None:
        _add(name, kind, group, when, words, source, why, takes, style="scifi", **more)

    def whole(names: tuple, seconds: float, fade: float = .05) -> list:
        return [(_layer(name, 0, seconds, fade=fade),) for name in names]

    made, spoken = "Made for science fiction.", "Spoken for science fiction games, in English."
    scifi("laser", "effect", "gun", "attack", "laser blaster plasma energy phaser pulse ray shot gun",
          "Energy weapon shot of a science fiction library, the edge of a real rifle, a real far echo", made,
          [(_layer("sf-pulse", .04, 1.1, "body", pitch=pitch, fade=.5), _shot("svd", k, .3, "crack", -10, eq=_SNAP, fade=.15),
            _echo("lynx-far", k, 1.8, -18)) for k, pitch in enumerate((1.0, .94, 1.06, .97, 1.03))], drive=1.2, loud=-16.0)
    scifi("laser/gun", "effect", "gun", "attack", "laser rifle blaster gun energy",
          "Science fiction gun shot, with a real far echo", made,
          [(_layer("sf-gun", 0, 1.0, "body", pitch=pitch, fade=.4), _echo("lynx-far", k, 1.8, -17))
           for k, pitch in enumerate((1.0, .94, 1.06, .9))], drive=1.2, loud=-16.0)
    scifi("laser/cannon", "effect", "cannon", "attack", "laser cannon turret mech heavy plasma cannon railgun spaceship battery",
          "Science fiction cannon shot, with a howitzer low under it and a real far echo",
          made + " The weight comes from the real gun.",
          [(_layer("sf-cannon", 0, 1.05, "body", pitch=pitch, fade=.4),
            _shot("howitzer", k, 3.0, "bass", -3, pitch=.75, eq=_RUMBLE, fade=1.8),
            _echo("lynx-far", k, 3.0, -13, pitch=.7, width=1.4)) for k, pitch in enumerate((.9, .84, .96, 1.0))], loud=-12.0)
    scifi("beam", "effect", "magic", "attack", "beam death ray big laser superweapon",
          "Laser beams of a library for Japanese cartoons of the 1990s",
          made, [(_layer("sf-beam", start, 2.3, pitch=.92, fade=.7),) for start in (0, 2.79, 5.59)], loud=-17.0)
    scifi("zap", "effect", "magic", "attack", "zap electric shock emp stun jam disrupt spark tesla hack",
          "A designed electric zap with a real arc of high voltage", "The crackle is real electricity.",
          [(_layer("sf-zap", 0, 2.0, "body", pitch=pitch, fade=.8),
            _layer("arc", .1 + .6 * k, 1.4, "crack", -5, fade=.6, eq=[[20, -30], [400, -12], [1500, 0]]))
           for k, pitch in enumerate((1.0, .92, 1.08))])
    scifi("plasma", "effect", "launch", "attack", "plasma ball projectile missile torpedo flies past",
          "Plasma shot flying past, of a science fiction library", made,
          [(_layer("sf-plasma", .3, 2.3, pitch=pitch, fade=.8),) for pitch in (1.0, .92, 1.08)], loud=-16.0)
    scifi("energy-reload", "effect", "machine", "attack", "reload recharge energy weapon cell battery",
          "Energy weapon reloaded, of a science fiction library", made,
          [(_layer("sf-reload", 0, 1.75, pitch=pitch, fade=.3),) for pitch in (1.0, .95, 1.05)])
    scifi("step-mech", "effect", "impact", "step", "mech robot walker giant step stomp titan",
          "Heavy mechanical footsteps, with the low blow of a howitzer, a little scrap metal and a real far echo", made,
          [(_layer("mech-steps", start, .95, "body", eq=[[20, -14], [60, -4], [150, 2], [2000, 5]], fade=.4),
            _shot("howitzer", k, .5, "bass", -14, pitch=.8, eq=_RUMBLE, fade=.4),
            _layer("scrap", 0, .75, "debris", -20, pitch=.6 + .04 * k, fade=.3, delay=.03), _echo("lynx-far", k, 1.6, -20, pitch=.7))
           for k, start in enumerate((.02, 1.67, 3.33, 4.82, 6.33, 7.79))], loud=-18.0)
    scifi("robot", "effect", "machine", "call", "robot droid android mech wakes up transforms servo",
          "Droid changing its shape, a machine creature switched on, worked metal", made,
          whole(("droid-change", "robot-on", "sf-mech"), 2.7, .4), loud=-21.0)
    scifi("robot-hurt", "effect", "hit", "hurt", "robot hurt damaged droid hit sparks",
          "Worked metal with a short electric arc and scrap metal", made,
          [(_layer("sf-mech", 0, 1.2, "body", pitch=pitch, fade=.5), _layer("scrap", 0, .75, "body", -8, pitch=1.1, fade=.3),
            _layer("arc", .3 + .7 * k, .6, "debris", -8, eq=[[20, -30], [500, -10], [1500, 0]], fade=.3, rise=.004))
           for k, pitch in enumerate((1.0, 1.1, .92))], loud=-18.0)
    scifi("robot-death", "effect", "impact", "death", "robot dies destroyed droid shut down broken",
          "A machine creature's growl, scrap metal, electric sparks, a studio recorded blast, a real far echo",
          made + " Metal, sparks and blast are real.",
          [(_layer("scrap", 0, .75, "crack", pitch=round(.8 - .05 * k, 2), fade=.3),
            _layer("blast", .02, 1.8, "body", -2, pitch=1.15, fade=.9),
            _layer("robot-growl", 0, 1.7, "body", -6, pitch=round(.85 - .06 * k, 2), delay=.08, fade=.8),
            _layer("sparks", .1 + .4 * k, 1.8, "debris", -13, delay=.3, fade=.9), _echo("lynx-far", k, 2.0, -17)) for k in range(3)],
          loud=-15.0)
    scifi("spaceship", "loop", "engine", "engine", "spaceship starship shuttle ufo alien cruiser",
          "Low moving hum of a science fiction library", made, [(_layer("sf-hum", 3.0, 30.0),)])
    scifi("hover", "loop", "engine", "engine", "hover hovercraft droid vehicle glider speeder bot",
          "Droid vehicle of a science fiction library", made, [(_layer("droid-engine", 1.0, 10.0),)], loud=-26.0)
    scifi("spaceship-pass", "effect", "magic", "engine", "spaceship flies past fighter shuttle speeder",
          "Spaceships flying past, of science fiction libraries", made, whole(("ship-pass", "ship-heavy", "ship-low"), 5.3, 1.0),
          loud=-16.0)
    # Every spoken line has a name of its own: "Access denied" is no version of "Awaiting response".
    for name, layer, who, line, more in (
            ("voice-yes", "android-orders", "Android voice", "Carrying out orders", "yes orders unit android robot answers acknowledged"),
            ("voice-uploading", "android-upload", "Android voice", "Uploading information", "android robot computer upload data hack"),
            ("voice-maintenance-complete", "android-done", "Android voice", "Maintenance complete", "android robot repair done"),
            ("voice-contact", "android-hostile", "Android voice", "Hostile presence detected", "enemy seen contact alert robot android"),
            ("voice-target", "robot-target", "Robot voice", "Target acquired. Engaging stealth mode", "robot target acquired stealth"),
            ("voice-androids", "robot-androids", "Robot voice", "Androids detected", "robot androids detected"),
            ("voice-ship-alert", "ship-alert", "Ship's computer", "Entering hostile territory. All crew members, be on high alert",
             "spaceship computer mothership bridge announcement warning high alert hostile territory crew"),
            ("voice-ship-strike-teams", "ship-strike", "Ship's computer", "Initiating strike teams, infiltrating enemy ships",
             "spaceship computer mothership bridge announcement attack strike teams boarding"),
            ("voice-ship-access-denied", "ship-denied", "Ship's computer", "Access denied", "spaceship computer door locked access denied"),
            ("voice-ship-awaiting-response", "ship-waiting", "Ship's computer", "Awaiting response", "spaceship computer waiting response")):
        scifi(name, "voice", "voice", "call", more, f'{who}, one line: "{line}"', spoken, whole((layer,), 9.0), distances=False)


for _part in (_firearms, _machine_guns, _handling, _cannons, _rockets, _explosions, _damage, _tracked, _wheeled, _aircraft, _signals,
              _electricity, _far_battle, _science_fiction):
    _part()

# What a game may ask for and the shelf cannot give honestly. It stays silent there.
GAPS: tuple[tuple[str, str], ...] = (
    ("drone-rotor", "No recording of a quadcopter or of any small electric rotor: drones fly without a sound."),
    ("missile-flight", "No recording of a rocket in flight, and none of the motor of an anti-air missile. The launch of a small rocket and its hit "
                       "are there, the rush between them is not."),
    ("shell-flight", "No recording of a shell or a bomb coming down, and none of a bullet flying past."),
    ("explosion-few", "All explosions are made from three real ones: a tank mine, a studio blast and a car. No other is on the shelf."),
    ("ricochet-whine", "No recording of a bullet that whines away. Bullets striking an armour plate are there."),
    ("jet-fighter", "No recording of a fighter jet, only of an airliner high in the sky."),
    ("radio", "No recording of soldiers or pilots talking over a radio, and none of radio noise."),
    ("lock-on", "No recording of a missile warning or a radar. The stall warning of a small plane is there, and it means "
                "something else."),
    ("air-raid-siren", "No recording of an air-raid siren. A police car with its siren is there, once."),
    ("turret-turn", "No recording of a tank turret or a gun turning."),
    ("minigun", "No recording of a gun with turning barrels."),
    ("flamethrower", "No recording of a flamethrower."),
    ("flare", "No recording of a signal flare or of a smoke grenade."),
    ("submarine", "No recording of a sonar, a torpedo or a submarine."),
    ("big-ship", "No recording of the engine or the horn of a big ship. A motor boat is there."),
    ("helicopter-start", "No recording of a helicopter starting or standing. One that comes near and flies over is there."),
)
