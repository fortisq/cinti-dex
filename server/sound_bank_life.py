"""People, animals, tools, places, magic, monsters, menus and music, built from real recordings.

The sister of sound_bank_war: RECIPES says which recordings a sound is made of, where in them the
moment is, and how the layers are put together; `sound_files.render` makes the sound. GAPS names what
the shelf has no honest recording of: a game stays silent there and the report says so.

A cow is a cow: animals and people come only from recordings of that animal or of a person. What no
microphone can record (magic, monsters, spaceships, menus) comes from sounds that studios made for it, and
`source` says so. Where a thing was put together from others (a chest from a hinge, wood and a latch, a
punch from meat and leather, as films do it), `source` names the parts.

"style" limits a sound to one kind of game: "fantasy", "scifi", "sport" (races too), "retro" (8-bit). A name with a
slash is another version of the same thing: "click/fantasy" replaces "click" in a fantasy game.
"run-dirt" is the running step on the ground of "step-dirt".

A take is written as text, one or more layers with " | " between them:
    wood-drop 0.035+0.55 db=-5 pitch=0.8 delay=0.4 eq=400:0/4000:-8
is the recording "wood-drop" from second 0.035 for 0.55 seconds, 5 dB quieter, lower and slower, 0.4
seconds later, with everything above 400 Hz turned down bit by bit.

NOBODY HAS LISTENED. The recordings were chosen by what they are, from all 609 of the Sonniss GDC 2024
bundle and the other packs with a clear licence; the moments were found in the waves and in pictures of
the sound, and the results measured.
"""

from __future__ import annotations

# pack | folder in it | our short name -> file
_SHELF = (
    ("sonniss-1", "BluezoneCorp - Alien Tripod", {
        "glass-rain": "Bluezone_BC0292_alien_tripod_debris_glass_falling_003.wav"}),
    ("sonniss-1", "BluezoneCorp - Industrial Lever Switch", {
        "lever-small": "Bluezone_BC0302_industrial_lever_switch_small_003.wav",
        "lever-b": "Bluezone_BC0302_industrial_lever_switch_039.wav",
        "lever-a": "Bluezone_BC0302_industrial_lever_switch_014.wav"}),
    ("sonniss-1", "BluezoneCorp - Stone Impact", {
        "stone-hammer": "Bluezone_BC0297_stone_impact_hammer_015.wav",
        "stone-bar": "Bluezone_BC0297_stone_impact_steel_bar_01_010.wav",
        "stone-a": "Bluezone_BC0297_stone_impact_015.wav",
        "stone-b": "Bluezone_BC0297_stone_impact_041.wav"}),
    ("sonniss-1", "BluezoneCorp - Tiny Gears - Small Mechanism", {
        "gear-clicks": "Bluezone_BC0301_tiny_gears_small_mechanism_click_complex_011.wav",
        "gear-click": "Bluezone_BC0301_tiny_gears_small_mechanism_click_003.wav"}),
    ("sonniss-1", "Bolt - Backyard Rain & Thunder - Suburban Rain Recordings", {
        "rain-night": "RAIN_Rain at Night Slow Crescendo Calm Suburban_BOLT_BackyardRain_UsiPro.wav",
        "thunder-a": "RAIN_Distant Thunder and Rain Long Thunderstorm C_BOLT_BackyardRain_UsiPro.wav"}),
    ("sonniss-1", "Bolt - Berlin Vignettes - Ambiences and Sonic Curiosities", {
        "zoo-kids": "AMBPark_Berlin Zoo Kids Talking Walla Birdsong_BOLT_H1 9624.wav"}),
    ("sonniss-1", "Chupapsound - Essential Scifi", {
        "vortex": "DSGN VORTEX IN.wav"}),
    ("sonniss-1", "DavidDumais - Explosion SFX Pack", {
        "wood-crash": "WOODCrsh_Designed Wood Crash And Debris 13_DDUMAIS_NONE.wav"}),
    ("sonniss-1", "Doex Studio - Qantum UI", {
        "ui-metal": "UI_Window_MEDIUM_SlideMetal_02_CLOSED.wav"}),
    ("sonniss-1", "Eiravaein Works - Flask", {
        "cork-in": "OBJCont_Flask,gourd,oblong,medium,plasticsiliconecork,liquid,replace,alt6_EWKR.wav",
        "canteen": "OBJCont_Flask,wood,canteen,medium,clothstrap,metalbanding,woodcork,liquid,shaking,sloshing_EWKR.wav"}),
    ("sonniss-1", "InMotionAudio - Cave Design", {
        "drip": "WATRDrip_SingleDrip03_InMotionAudio_CaveDesign.wav",
        "drip-cave": "WATRDrip_SingleDripDesign05_InMotionAudio_CaveDesign.wav",
        "cave-drips": "AMBUndr_CaveDesign01_InMotionAudio_CaveDesign.wav"}),
    ("sonniss-1", "InMotionAudio - GEODRONE", {
        "geodrone": "DSGNDron_Geofon17_InMotionAudio_GEODRONE.wav"}),
    ("sonniss-1", "InMotionAudio - Lawn Mower Ambience", {
        "mowing": "MOTRElec_LawnMowing01_InMotionAudio_LawnMowerAmbience.wav"}),
    ("sonniss-1", "InMotionAudio - Manchester Ambience", {
        "tram": "TRNTram_TramByPass04_InMotionAudio_ManchesterAmbience.wav",
        "city-a": "AMBUrbn_CityAmbience07_InMotionAudio_ManchesterAmbience.wav",
        "city-b": "AMBUrbn_CityAmbience17_InMotionAudio_ManchesterAmbience.wav"}),
    ("sonniss-1", "InMotionAudio - Mask Foley", {
        "fabric": "FOLYMisc_FabricMask_Movement06_InMotionAudio_MaskFoley.wav"}),
    ("sonniss-1", "InMotionAudio - Sinister Textures 1", {
        "eerie-subway": "DSGNErie_EerieSubway01_InMotionAudio_Sinister Textures Volume 1.wav"}),
    ("sonniss-1", "InMotionAudio - Sinister Textures 2", {
        "eerie-air": "DSGNErie_Eerie06_InMotionAudio_SinisterTexturesVolume2.wav"}),
    ("sonniss-1", "InMotionAudio - Sinister Textures 3", {
        "clock-tick": "CLOCKTick_ClockMultiReverb11_InMotionAudio_SinisterTextures3.wav"}),
    ("sonniss-2", "InMotionAudio - Sound of the Corn", {
        "corn-leaf": "VEGELeaf_CornLeafMovements02_InMotionAudio_SoundoftheCorn.wav",
        "corn-stalks": "VEGEMisc_CornStalkMovements20_InMotionAudio_SoundoftheCorn.wav",
        "corn-wind": "WINDVege_CornFieldsDay02_InMotionAudio_SoundoftheCorn.wav"}),
    ("sonniss-2", "InMotionAudio - Submerge", {
        "rocks-water": "WATRMvmt_WaterRockMovement04_InMotionAudio_Submerge.wav",
        "water-in": "WATRImpt_Impact20_InMotionAudio_Submerge.wav",
        "drain": "WATRDran_Drain02_InMotionAudio_Submerge.wav"}),
    ("sonniss-2", "InMotionAudio - Torn T-Shirt", {
        "rip-a": "CLOTHRip_CottonRips13_InMotionAudio_TornTShirt.wav",
        "rip-b": "CLOTHRip_CottonRips44_InMotionAudio_TornTShirt.wav",
        "rip-c": "CLOTHRip_CottonRips74_InMotionAudio_TornTShirt.wav",
        "rip-d": "CLOTHRip_CottonRips92_InMotionAudio_TornTShirt.wav"}),
    ("sonniss-2", "InMotionAudio - Train Station Ambience", {
        "station-a": "AMBTran_TrainStation06_InMotionAudio_TrainStationAmbience.wav",
        "station-b": "AMBTran_TrainStation10_InMotionAudio_TrainStationAmbience.wav"}),
    ("sonniss-2", "InMotionAudio - UK Construction Ambience", {
        "building-site": "AMBCnst_Construction03_InMotionAudio_UKConstructionAmbience.wav",
        "building-site-b": "AMBCnst_Construction07_InMotionAudio_UKConstructionAmbience.wav"}),
    ("sonniss-2", "InMotionAudio - UK Motorway", {
        "motorway-night": "AMBTraf_Night07_Traffic_H4N_InMotionAudio_UKMotorwaySamples.wav",
        "motorway": "AMBTraf_Day09_Traffic_NTG4_InMotionAudio_UKMotorwaySamples.wav"}),
    ("sonniss-2", "InMotionAudio - UK Police Vehicle", {
        "cell-door": "VEHDoor_PoliceFordTransitVan_CellDoor02_InMotionAudio_UKPoliceVehicleSamples.wav",
        "cell-latch": "VEHMisc_PoliceFordTransitVan_CellFoley02_InMotionAudio_UKPoliceVehicleSamples.wav",
        "cell-lock": "VEHMech_PoliceFordTransitVan__CellDoor_LockOpen02_InMotionAudio_UKPoliceVehicleSamples.wav"}),
    ("sonniss-2", "InMotionAudio - UK Shops", {
        "shop": "AMBPubl_ShopAmbience04_InMotionAudio_UKShopSamples.wav",
        "shop-b": "AMBPubl_ShopAmbience08_InMotionAudio_UKShopSamples.wav"}),
    ("sonniss-2", "InMotionAudio - UK Train Interior Ambience", {
        "train-in-a": "AMBTran_TrainInterior06_InMotionAudio_UKTrainInteriorAmbience.wav",
        "train-in-b": "AMBTran_TrainInterior21_InMotionAudio_UKTrainInteriorAmbience.wav"}),
    ("sonniss-2", "InMotionAudio - Wood", {
        "wood-drop": "WOODImpt_Drops20_InMotionAudio_Wood.wav",
        "wood-snap": "WOODBrk_Snap09_InMotionAudio_Wood.wav"}),
    ("sonniss-2", "Jake Fielding - British Train Station Ambiences", {
        "station-hall": "AMBTran_Train Station Boulevard Entrance Ambience,_JF_Train Station Atmos.wav",
        "underground": "AMBTran_Underground Station Ambience, Knightsbridge,_JF_Train Station Atmos.wav"}),
    ("sonniss-2", "Jake Fielding - Circus Ambiences", {
        "tent-hammer": "AMBCnst_Hammering, Tools, Tent, Reverb_JF_Circus.wav",
        "generator": "MACHFan_Generator, Air Conditioning, Motor, Hum_JF_Circus_02.wav"}),
    ("sonniss-2", "Jake Fielding - Drill - Foley & Bursts", {
        "drill-burst": "TOOLPowr_Drill Burst, Rev, Mechanical Tool, Electric,_Jake Fielding_Drill_09.wav",
        "drill-bursts": "TOOLPowr_Drill Burst, Rev, Mechanical Tool, Electric,_Jake Fielding_Drill_22.wav",
        "drill-handling": "FOLYMisc_Drill Movement, Set Down_Jake Fielding_Drill.wav"}),
    ("sonniss-2", "Jake Fielding - Industrial Harbor", {
        "dover": "AMBInd_Distant Port Atmos, Dover, Industrial, Vehicles,_Jake Fielding_Industrial Harbor.wav",
        "port-boats": "BOATMisc_Boats going past, Port_Jake Fielding_Industrial Harbor.wav"}),
    ("sonniss-2", "Jake Fielding - Neutral Interior Walla", {
        "walla-a": "CRWDWalla_Neutral Interior Walla, Hushed Voices, Reverberant,_Jake Fielding_INT WALLA_03.wav",
        "walla-b": "CRWDWalla_Neutral Interior Walla, Hushed Voices, Reverberant,_Jake Fielding_INT WALLA_05.wav"}),
    ("sonniss-2", "Jake Fielding - Red Kite", {
        "red-kite": "BIRDPrey_Red Kite Call, Screech, Bird of Prey, Hawk,_Jake Fielding_Red Kite_02.wav"}),
    ("sonniss-2", "Jake Fielding - Sounds of Spain", {
        "songbird": "BIRDSong_Bird, Nature, Isolated, Spain_Jake Fielding_Sounds of Spain.wav",
        "cicadas": "AMBBird_Cicadas, Crickets, Insects, Birds, Nature,_Jake Fielding_Sounds of Spain_02.wav",
        "spanish-square": "AMBTown_Town Square 02_Jake Fielding_Sounds of Spain.wav"}),
    ("sonniss-2", "Jake Fielding - Squeaky Gates", {
        "gate-latch": "DOORGate_Metal Gate Spring Latch Mechanism, Screech_Jake Fielding_Squeaky Gates_01.wav"}),
    ("sonniss-2", "Jake Fielding - Symphony of Steel - Steelwork Ambiences", {
        "steel-cut": "METLFric_Steel Cutting, Machine, Industrial, Factory_JF_SoS.wav",
        "welding": "METLFric_Steel Welding & Grinding, Machine, Industrial_JF_SoS.wav",
        "steelworks": "AMBInd_Industrial Warehouse Construction Ambience_JF_SoS_01.wav"}),
    ("sonniss-2", "Jake Fielding - Train Onboards", {
        "train-door": "DOORHydr_Train Door Close_JF_Train Tracks .wav",
        "metro": "TRNSbwy_London Underground, Metro, Break Squeal,_JF_Train Tracks_03.wav"}),
    ("sonniss-2", "Justsoundeffects - Forest Ambiences", {
        "coal-tit": "BIRDSong_Spring Noon Coniferous Forest Coal Tit Wind_JSE_FA.wav",
        "owls": "BIRDPrey_Spring Night Deciduous Forest Many Tawny Owls Wind Leaves Rustling_JSE_FA.wav",
        "forest-edge": "AMBForst_Spring Afternoon Edge of Mixed Forest Yellowhammer Eurasian Blackcap Tree Pipit "
                       "Insects_JSE_FA.wav",
        "forest-noon": "AMBForst_Spring Noon Deciduous Forest Gentle Wind Leaves Rustling Blackbird Raven in "
                       "Background_JSE_FA.wav"}),
    ("sonniss-2", "Justsoundeffects - Forests of Norway", {
        "woodpecker": "BIRDMisc_Green Woodpeckers Calling On Lakeshore Far Away_JSE_FoN.wav",
        "wind-forest": "WINDVege_Mixed Forest Wind Blowing Through Birches Beeches And Spruces Tree Trunk "
                       "Squeaking_JSE_FoN_Quad.wav",
        "rain-leaves": "RAINVege_Rain Mixed Forest Dropping On Leaves And Gravel Path_JSE_FoN_Quad.wav",
        "birch-morning": "AMBForst_Morning Small Birch Forest Willow Warbler Singing Many Insects Humming_JSE_FoN_Quad.wav"}),
    ("sonniss-2", "Justsoundeffects - Gore Mini Pack", {
        "flesh-drop": "GOREFlsh_Flesh Drops on Floor 03_JSE_GMP.wav",
        "splatter": "GORESplt_Gore Splatter 01_JSE_GMP.wav",
        "celery": "GOREBone_Bone Breaks Celery 01_JSE_GMP.wav"}),
    ("sonniss-2", "Justsoundeffects - Melee Weapons", {
        "axe-drop": "WEAPAxe_One-Handed Axe Drops_JSE_MW.wav",
        "blade-scrape": "WEAPSwrd_Weapon 03 Slow Scrapes_JSE_MW.wav",
        "axe-flesh": "WEAPAxe_Long Two-Handed Axe Flesh Hit_JSE_MW.wav",
        "shield": "WEAPArmr_Metal Shield Block Hits_JSE_MW.wav"}),
    ("sonniss-2", "Justsoundeffects - Steampunk Gadgets", {
        "steam-puff": "AIRBrst_Steam Release Short 03_JSE_SG_Mono.wav",
        "steam-hall": "AMBDsgn_Factory Hall with Large Steam Mashines 02_JSE_SG.wav"}),
    ("sonniss-2", "Justsoundeffects - Water in Motion", {
        "soft-water": "WATRMvmt_Soft Movement 01_JSE_WIM.wav",
        "bubbles": "WATRUndwtr_Evolving Underwater Bubbles_JSE_WIM.wav"}),
    ("sonniss-2", "Mechanical Wave - Cardboard and Paper", {
        "big-book": "PAPRHndl_Large Book Squeak Page Turn_ 01_MWSFX_CDAP.wav",
        "paper": "PAPRHndl_Paper Sheet Crumple_ 04_MWSFX_CDAP.wav",
        "box-hit": "OBJPack_Big Cardboard Box Impact_ 02_MWSFX_CDAP.wav",
        "box-slide": "OBJPack_Big Cardboard Box Slide_ 04_MWSFX_CDAP.wav"}),
    ("sonniss-2", "Mechanical Wave - Cinematic Feel", {
        "film-horn": "DSGNBram_Cinematic Horn_MWSFX_CF 05.wav"}),
    ("sonniss-2", "Mechanical Wave - Farm Animals", {
        "pig": "ANMLFarm_Pig Squeal and Snort-18_MWSFX_FA.wav",
        "chicks": "BIRDFowl_Chick Squawks-02_MWSFX_FA.wav",
        "rooster": "BIRDFowl_Rooster Call-12_MWSFX_FA.wav",
        "geese": "BIRDFowl_Goose Baby And Adult-02_MWSFX_FA.wav"}),
    ("sonniss-2", "Mechanical Wave - Glass", {
        "glass-break": "GLASBrk_Glass Break Hit_04_MWSFX_GL.wav",
        "bottle-open": "GLASMisc_Glass Bottle Open_01_MWSFX_GL.wav"}),
    ("sonniss-2", "Mechanical Wave - Lumberjack", {
        "tree-crack": "WOODBrk_Tree Crack and Fall-13_MWSFX_TJ.wav",
        "tree-fall": "WOODBrk_Large Tree Heavy Fall-07_MWSFX_LJ.wav",
        "chainsaw": "MOTRComb_Chainsaw Working_QUAD-01_MWSFX_LJ.wav"}),
    ("sonniss-2", "Mechanical Wave - Sound Effects Collection", {
        "shears": "TOOLHand_Shears Slide Open Close_ 01_MWSFX_SEC.wav",
        "hand-bell": "BELLHand_Metallic Bell_ 22_MWSFX_SEC.wav",
        "cat": "ANMLCat_Cat Moew_ 03_MWSFX_SEC.wav"}),
    ("sonniss-2", "Mechanical Wave - Torturing Metal", {
        "scrap": "METLCrsh_Drop Fall Metal Rattle Scrap Debris_06_MWSFX_TM.wav"}),
    ("sonniss-2", "Nick McMahan - Cascadia Flowing Water", {
        "brook": "WATRFlow_Brook Full Large Olympic Alpine Loop_Cascadia FW.wav",
        "creek": "WATRFlow_Creek Rocky Distant Falls Loop_Cascadia FW.wav"}),
    ("sonniss-2", "Nick McMahan - Cascadia Shore Waves", {
        "surf": "WATRSurf_Ocean Medium to Large Rocks 02 Loop_Cascadia Shore Waves.wav",
        "lake": "WATRLap_Lake Small Sandy Beach Loop_Cascadia Shore Waves.wav"}),
    ("sonniss-2", "Orbital Emitter - Cinematic Transitions for Editors Volume 2", {
        "gong": "80,TheGong.wav"}),
    ("sonniss-5", "Pole Position - Peugeot 208 JWRC 2020", {
        "rally-208": "Peugeot 208 JWRC - t5 - EXT - RACE START - By Up Stop - MS Decoded - RSM191.wav"}),
    ("sonniss-5", "Pole Position - Steam Engine Model", {
        "steam-whistle": "Steam Engine Model - Engine - Whistle Short - CO-100k - Pitched Down 3 Octaves.wav",
        "steam-slow": "Steam Engine Model - Engine - Start Run Whistle Off Short 1 - CO-100k - Pitched Down 3 Octaves.wav",
        "steam-model": "Steam Engine Model - Engine - Start Run Press Machine Whistle Off - Flywheel - Right - DPA 4062.wav"}),
    ("sonniss-5", "Pole Position - Subway Station", {
        "escalator": "Escalator - Subway Station - Ride POV - Ride 2 Escalators 1 - MS Decoded - RSM 191.wav",
        "subway-crowd": "Crowd - Stockholm - Subway Station - Tunnel - Busy with Luggage By - LS5.wav"}),
    ("sonniss-6", "Pole Position - The Garden Tools Library", {
        "mower": "Lawn Mower - EXT - IDLE - Start Run Off - Turn Point 2 - ORTF - MKH 8040.wav"}),
    ("sonniss-6", "Pole Position - The Metal Hit Sweeteners Library", {
        "iron-hammer": "Iron - Thick - HIT - Hammer.wav",
        "toolbox": "Toolbox - DROP.wav"}),
    ("sonniss-6", "Pole Position - The Skydiving and Parachute Library", {
        "freefall": "Skydiver - ONBRD - FLYING - Exit Plane Jump and Flying 2 - Chest - MKH8020.wav"}),
    ("sonniss-6", "Pole Position - The Stormbat Hull Interaction Library", {
        "hull": "Aluminium Boat Hull - ROCKING - High Intensity - MKH8060.wav"}),
    ("sonniss-6", "Pole Position - Wind In Trees", {
        "wind-aspen": "Wind - Aspen - Gusts - Close - Inside Canopy - XY - MKH8060.wav",
        "wind-cherry": "Wind - Cherry Tree - Strong - Bed - On Ground - ORTF - CMC6.wav"}),
    ("sonniss-6", "Pole Position - Winter Forest Stream", {
        "stream-strong": "Stream - STRONG - Medium Speed - Flow - Gush - Thick Surge with Tonal Burbling.wav"}),
    ("sonniss-6", "Rescopic Sound - Distinct Whooshes", {
        "whoosh-fast": "WHSH_Pure SciFi-Whoosh Fast 03_RSCPC_DW.wav",
        "whoosh-slow": "WHSH_Deviant-Whoosh Flabby Slow 09_RSCPC_DW.wav"}),
    ("sonniss-6", "Rescopic Sound - Parallax", {
        "ship-air": "AMBMisc_Ambience Low 03_RSCPC_PX.wav",
        "ship-moving": "SCIMisc_Movement 03_RSCPC_PX.wav"}),
    ("sonniss-6", "Rescopic Sound - User Interaction", {
        "ui-confirm": "UIAlert_Confirm Middle 12_RSCPC_USIN.wav",
        "ui-window": "UIMvmt_Window Open Thin 05_RSCPC_USIN.wav"}),
    ("sonniss-6", "Rogue Waves - Creaking Door", {
        "door-creak": "DOORCreak_Wooden Door, Opening and Closing 09_RogueWaves_CreakingDoor.wav",
        "door-slam": "DOORCreak_Wooden Door, Door Slams, Impacts, 3_RogueWaves_CreakingDoor.wav"}),
    ("sonniss-6", "Rogue Waves - Yacht & Marina", {
        "yacht-cabin": "BOATInt_Atmos, INT Small yacht cabin, hatch open,_RogueWaves_YachtMarina.wav",
        "marina": "AMBNaut_Atmos, EXT Marina, boats, rope creaking,_RogueWaves_YachtMarina_11.wav",
        "ropes": "BOATMech_EXT Small yacht, rope moving through metal_RogueWaves_YachtMarina.wav"}),
    ("sonniss-7", "Sculptunes - Rome - Urban City Surround", {
        "pub-rome": "AMBRest_Rome_Indoor-PubCrowd-InteriorCrowd.wav",
        "rome-night": "AMBUrbn_Rome-LateNight-Traffic.wav"}),
    ("sonniss-7", "Sonic Bat - Antique Clock Mechanism", {
        "clock-strike": "SBacm_Mechanism 003.wav"}),
    ("sonniss-7", "Sonic Bat - Basketball Match Ambience", {
        "basketball-b": "SBbma_Masculine U-18 Match 004.wav",
        "basketball-a": "SBbma_Feminine League Match 010.wav"}),
    ("sonniss-8", "Sonic Bat - Futsal Match Ambience", {
        "futsal-b": "SBfma_Masculine League Match 001.wav"}),
    ("sonniss-8", "Sonic Bat - Handball Match Ambience", {
        "handball-a": "SBhma_Feminine EHF European Cup Match 002.wav",
        "handball-b": "SBhma_Masculine League Match 002.wav"}),
    ("sonniss-8", "Sonic Bat - Roller Hockey Match Ambience", {
        "hockey-a": "SBrhma_Feminine League Match 004.wav"}),
    ("sonniss-8", "Sonic Bat - Videogame Foley Essentials Vol. II", {
        "wood-box": "SBvfe2_Shaking Small Wooden Box 030.wav",
        "rock-drop": "SBvfe2_Medium Rock Dropping 011.wav",
        "branches": "SBvfe2_Dry Tree Branches Contact 024.wav",
        "glass-clink": "SBvfe2_Glass 114.wav"}),
    ("sonniss-8", "Sonik Sound Library - Spatial Countryside", {
        "wind-howl": "WIND_Wind, Soft Wind Howling, Soft Leaves Rustle on Concrete_KS_Spatial Counstryside-Stereo_KSL_KS011.wav"}),
    ("sonniss-8", "Sonik Sound Library - Spatial Rain & Thunders", {
        "rain-heavy": "RAIN_Weather, Rain, Heavy with Distant Thunders_KS_Spatial Rain & Thunders-AmbiX_KSL_KS010.wav",
        "rain-gutter": "RAINMetl_Rain, Water Gurgling and Spraying in Gutter during Rainstorm, Distant Thunder Rumble_KS_Spatial "
                       "Rain & Thunders-Surround_KSL_KS010.wav",
        "thunder-b": "THUN_Weather, Rain, Light Rain with Thuder Rumbles and Vehicles Passing on Wet Floor_KS_Spatial Rain & "
                     "Thunders-Stereo_KSL_KS010.wav"}),
    ("sonniss-8", "Stefano Cremona - Rivers, Streams, Creeks", {
        "river": "River_02.wav",
        "river-calm": "Calm_River_02.wav",
        "creek-small": "Small_Creek_Close_02.wav"}),
    ("sonniss-8", "Systematic Sound - General Ambience Series - Nightscapes 01", {
        "night-trees": "AMBForst_Nighttime-Woodlands Windy Trees Rustling Quiet_SYSO_SYSO009.wav",
        "wet-street": "AMBUrbn_Nighttime-Urban Side Street Empty Rain Dops Hum_SYSO_SYSO009.wav",
        "suburb-night": "AMBSubn_Nighttime-Suburban Residential Area Main Street Lively 01_SYSO_SYSO009.wav"}),
    ("sonniss-8", "Systematic Sound - General Ambience Series - Quiet Rooms 01", {
        "basement": "AMBRoom_Quiet Room House A Basement Boilerroom_SYSO_SYSO0013.wav",
        "quiet-room": "AMBRoom_Quiet Room Flat C Livingroom 02_SYSO_SYSO0013.wav"}),
    ("sonniss-8", "Systematic Sound - General Ambience Series - Rural Countryside 01", {
        "wheat": "AMBRurl_Field Wheat Dry Sizzle Insects Wind Soft_SYSO_SYSO011.wav",
        "pasture": "AMBFarm_Ranch Horse Pasture Snorting Chewing Trotting_SYSO_SYSO011.wav",
        "open-plain": "AMBRurl_Meadow Open Plane Windy Deep Rumble_SYSO_SYSO011-1.wav"}),
    ("sonniss-9", "TheWorkRoom Audio Post - Modern Office Ambiences", {
        "office": "MOD019.wav",
        "office-b": "MOD011.wav"}),
    ("sonniss-9", "TheWorkRoom Audio Post - Music Spill", {
        "club-wall": "MUS004.wav",
        "club-wall-b": "MUS026.wav"}),
    ("sonniss-9", "TheWorkRoom Audio Post - South African Ambiences - Protests", {
        "protest": "SAPST01.wav"}),
    ("sonniss-9", "UberDuo - Game Night Audio Props", {
        "dice": "GAMEBoard_Dice, Contact, Die, Roll, On Table_UberDuo_Game.wav",
        "chess": "GAMEBoard_Chess, Contact, King Takes_UberDuo_Game.wav",
        "tiles": "GAMEBoard_Scrabble, Shotgun, Tiles, Drop_UberDuo_Game.wav",
        "pawns": "GAMEBoard_Kid's Board Game, Shotgun, Pawns_UberDuo_Game_05.wav"}),
    ("sonniss-9", "UberDuo - Horsin’ Around – Character Play Set", {
        "horse-trot": "ANMLHors_Horse, Quarter Horse, Mare, Trot_Uberduo_HORS_Stereo-001.wav",
        "horse-snort-b": "ANMLHors_Horse, Quarter Horse, Mare, Snort_Uberduo_HORS_Stereo-001.wav",
        "horse-snort-a": "ANMLHors_Horse, Quarter Horse, Mare, Snort_Uberduo_HORS_Mono-002.wav"}),
    ("sonniss-9", "UberDuo - Inhale – Owen – Character Playset", {
        "gasp": "HMNBrth_Human, Adult, Male, Breath, Surprise, Gasp_UberDuo_INHL_17.wav",
        "last-breath": "HMNBrth_Human, Adult, Male, Exhale, Mouth, Dying_UberDuo_INHL_09.wav"}),
    ("sonniss-9", "UberDuo - Inhale – Tanja – Character Playset", {
        "panic": "HMNBrth_Human, Adult, Female, Breathe, Growing Panic_UberDuo_INHL.wav",
        "panting": "HMNBrth_Human, Adult, Female, Panting, Nose, Loop_UberDuo_INHL.wav"}),
    ("sonniss-9", "UberDuo - The Bathroom Audio Playset", {
        "tap": "WATRPlmb_Sink, Bathroom, Water, Run, Rinse Toothbrush_UberDuo_BATH.wav"}),
    ("sonniss-9", "UberDuo - The Kitchen Sink Audio Playset", {
        "plates": "FOODKware_Kitchen, Sink, Plates Stack In Drainer_UberDuo_SINK.wav",
        "rinse": "FOODKware_Kitchen, Sink, Glass, Rinse_UberDuo_SINK.wav"}),
    ("sonniss-9", "UberDuo - The Mountain Townhouse Audio Playset", {
        "fan": "MACHFan_Bathroom Fan, On And Run_UberDuo_TOWN.wav",
        "flush": "WATRPlmb_Toilet, Flush Cycle_UberDuo_TOWN.wav"}),
    ("sonniss-9", "UberDuo - The School Audio Playset", {
        "cafeteria": "School, Cafeteria, Ambience.wav",
        "class-door": "Door, heavy, classroom, open.wav",
        "desk": "Desk, Move, Scrape, Fast.wav",
        "marker": "Whiteboard, marker, write, cursive.wav"}),
    ("sonniss-9", "UberDuo - The Supermarket Audio Play Set", {
        "supermarket": "AMBMrkt_Crowd, Supermarket, Aisle, Grocery, Shopping_UberDuo_MRKT_01.wav"}),
    ("sonniss-9", "UberDuo - The Wood Stove Audio Prop Set", {
        "stove-door": "DOORMetl_Woodstove, Door, Iron, Close_UberDuo_WOOD.wav",
        "stove-fire": "FIREMisc_Fire Crackling In A Woodstove_UberDuo_WOOD.wav"}),
    ("sonniss-9", "UberDuo - The Workshop Audio Playset", {
        "clamp": "TOOLHand_Bar Clamp, Screw, Tighten_UberDuo_TOOL.wav",
        "stapler": "TOOLHand_Staple Gun_UberDuo_TOOL.wav"}),
    ("sonniss-9", "UberDuo - The ‘hood Audio Playset", {
        "suburb-day": "AMBUrbn_City, Buffalo, Residential, Traffic, General_UberDuo_HOOD.wav",
        "suburb-roll": "AMBUrbn_City, Buffalo, Residential, Traffic, Roll_UberDuo_HOOD.wav"}),
    ("sonniss-9", "Used Bin Loops - Lo-Tech Premium Degraded Tape FX", {
        "chord-major": "UBL_Lo-Tech_90_one_shot_atmosphere_C#maj.wav"}),
    ("sonniss-9", "Wavemotion - Rally Legend", {
        "rally-start": "VEHRace-EXT_Rally Car-Race Start 03_WM_RALLYLEGEND.wav"}),
    ("sonniss-9", "Wavemotion - Ski Ride", {
        "ski": "SPRTWntr-EXT_Skiing On Soft Snow 01_WM_SKIRIDE.wav",
        "skier-by": "SPRTWntr-EXT_Skier Pass By Right To Left 03_WM_SKIRIDE.wav",
        "ski-lift": "AMBAlpn-EXT_Ski Lift Station Ambience_02_WM_SKIRIDE.wav"}),
    ("music-ehlers", "Alexander Ehlers - Free Music Pack", {
        "mus-mission": "Alexander Ehlers - Great mission.mp3",
        "mus-flags": "Alexander Ehlers - Flags.mp3",
        "mus-devil": "Alexander Ehlers - Waking the devil.mp3",
        "mus-doomed": "Alexander Ehlers - Doomed.mp3",
        "mus-space": "Alexander Ehlers - Spacetime.mp3",
        "mus-twists": "Alexander Ehlers - Twists.mp3",
        "mus-warped": "Alexander Ehlers - Warped.mp3"}),
    ("music-battle", "", {
        "mus-battle": "battleThemeA.mp3"}),
    ("music-town", "", {
        "mus-town": "TownTheme.mp3"}),
    ("music-cave", "", {
        "mus-cave": "song18_0.mp3"}),
    ("music-dream", "", {
        "mus-dream": "the_field_of_dreams.mp3"}),
    ("music-cyber", "", {
        "mus-cyber": "Cyberpunk%20Moonlight%20Sonata%20v2.mp3"}),
    ("music-junkala", "", {
        "mus-level1": "Juhani Junkala [Retro Game Music Pack] Level 1.wav",
        "mus-level2": "Juhani Junkala [Retro Game Music Pack] Level 2.wav",
        "mus-level3": "Juhani Junkala [Retro Game Music Pack] Level 3.wav"}),
)


# Packs whose files have good names already: pack | folder | start of the file name | its end | start of our name | the names
_HOME = "The Essential Retro Video Game Sound Effects Collection [512 sounds] By Juhani Junkala/"
_FAMILIES = (
    ("kenney-rpg", "OGG", "", ".ogg", "ken-",
     "beltHandle1 beltHandle2 bookClose bookFlip1 bookFlip2 bookFlip3 bookOpen bookPlace1 bookPlace2 bookPlace3 chop cloth1 "
     "cloth2 cloth3 cloth4 clothBelt clothBelt2 doorClose_1 doorClose_2 doorClose_4 doorOpen_1 doorOpen_2 drawKnife1 "
     "drawKnife2 drawKnife3 dropLeather footstep00 footstep01 footstep02 footstep03 footstep04 footstep05 footstep06 "
     "footstep07 footstep08 footstep09 handleCoins handleCoins2 handleSmallLeather handleSmallLeather2 knifeSlice knifeSlice2 "
     "metalClick metalLatch metalPot1 metalPot2 metalPot3"),
    ("rpg-sounds", "RPG Sound Pack/NPC/beetle", "", ".wav", "rpg-",
     "bite-small bite-small2 bite-small3"),
    ("rpg-sounds", "RPG Sound Pack/NPC/giant", "", ".wav", "rpg-",
     "giant1 giant3"),
    ("rpg-sounds", "RPG Sound Pack/NPC/gutteral beast", "", ".wav", "rpg-",
     "mnstr11 mnstr14 mnstr5 mnstr7 mnstr9"),
    ("rpg-sounds", "RPG Sound Pack/NPC/ogre", "", ".wav", "rpg-",
     "ogre1 ogre2 ogre4"),
    ("rpg-sounds", "RPG Sound Pack/NPC/shade", "", ".wav", "rpg-",
     "shade12 shade6 shade7 shade8 shade9"),
    ("rpg-sounds", "RPG Sound Pack/NPC/slime", "", ".wav", "rpg-",
     "slime10 slime5 slime6 slime8 slime9"),
    ("rpg-sounds", "RPG Sound Pack/battle", "", ".wav", "rpg-",
     "swing swing2 swing3 sword-unsheathe sword-unsheathe2 sword-unsheathe3 sword-unsheathe4"),
    ("rpg-sounds", "RPG Sound Pack/inventory", "", ".wav", "rpg-",
     "armor-light chainmail1 chainmail2 cloth cloth-heavy coin2"),
    ("khron", "Elemental Spells Vol 1/Elemental_Spells_Vol_1/Dark/Dark_Aura_Loop", "", ".wav", "kel-",
     "Dark_Aura_Loop"),
    ("khron", "Elemental Spells Vol 1/Elemental_Spells_Vol_1/Dark/Dark_Hit", "", ".wav", "kel-",
     "Dark_Hit_01 Dark_Hit_02 Dark_Hit_03"),
    ("khron", "Elemental Spells Vol 1/Elemental_Spells_Vol_1/Dark/Dark_Resurrection", "", ".wav", "kel-",
     "Dark_Resurrection"),
    ("khron", "Elemental Spells Vol 1/Elemental_Spells_Vol_1/Dark/Dark_Spell", "", ".wav", "kel-",
     "Dark_Spell_01 Dark_Spell_02 Dark_Spell_03"),
    ("khron", "Elemental Spells Vol 1/Elemental_Spells_Vol_1/Fire/Fire_Hit", "", ".wav", "kel-",
     "Fire_Hit_01 Fire_Hit_02 Fire_Hit_03"),
    ("khron", "Elemental Spells Vol 1/Elemental_Spells_Vol_1/Fire/Fire_Spell", "", ".wav", "kel-",
     "Fire_Spell_01 Fire_Spell_02 Fire_Spell_03"),
    ("khron", "Elemental Spells Vol 1/Elemental_Spells_Vol_1/Ice/Ice_Magic_Buff", "", ".wav", "kel-",
     "Ice_Magic_Buff_01 Ice_Magic_Buff_02"),
    ("khron", "Elemental Spells Vol 1/Elemental_Spells_Vol_1/Ice/Ice_hit", "", ".wav", "kel-",
     "Ice_hit_01 Ice_hit_02 Ice_hit_03"),
    ("khron", "Elemental Spells Vol 1/Elemental_Spells_Vol_1/Ice/Ice_spell", "", ".wav", "kel-",
     "Ice_spell_01 Ice_spell_02 Ice_spell_03"),
    ("khron", "Elemental Spells Vol 1/Elemental_Spells_Vol_1/Lighting/Lighting_Aura_loop", "", ".wav", "kel-",
     "Lighting_Aura_loop"),
    ("khron", "Elemental Spells Vol 1/Elemental_Spells_Vol_1/Lighting/Lighting_Hit", "", ".wav", "kel-",
     "Lighting_Hit_01 Lighting_Hit_02 Lighting_Hit_03"),
    ("khron", "Elemental Spells Vol 1/Elemental_Spells_Vol_1/Lighting/Lighting_Magic_Buff", "", ".wav", "kel-",
     "Lighting_Magic_Buff_01 Lighting_Magic_Buff_02"),
    ("khron", "Elemental Spells Vol 1/Elemental_Spells_Vol_1/Lighting/Lighting_Spell", "", ".wav", "kel-",
     "Lighting_Spell_01 Lighting_Spell_02 Lighting_Spell_03"),
    ("khron", "Elemental Spells Vol 1/Elemental_Spells_Vol_1/Poison/Poison_Aura_Loop", "", ".wav", "kel-",
     "Poison_Aura_Loop"),
    ("khron", "Elemental Spells Vol 1/Elemental_Spells_Vol_1/Poison/Poison_Hit", "", ".wav", "kel-",
     "Poison_Hit_01 Poison_Hit_03 Poison_Hit_04"),
    ("khron", "Elemental Spells Vol 1/Elemental_Spells_Vol_1/Poison/Poison_Spell", "", ".wav", "kel-",
     "Poison_Spell_01 Poison_Spell_02 Poison_Spell_03"),
    ("khron", "Elemental Spells Vol 1/Elemental_Spells_Vol_1/Rock/Rocks_Hit", "", ".wav", "kel-",
     "Rocks_Hit_01 Rocks_Hit_02 Rocks_Hit_03"),
    ("khron", "Elemental Spells Vol 1/Elemental_Spells_Vol_1/Rock/Rocks_Spell", "", ".wav", "kel-",
     "Rocks_Spell_01 Rocks_Spell_02 Rocks_Spell_03"),
    ("khron", "Elemental Spells Vol 1/Elemental_Spells_Vol_1/Water/Water_Hit", "", ".wav", "kel-",
     "Water_Hit_01 Water_Hit_02 Water_Hit_03"),
    ("khron", "Elemental Spells Vol 1/Elemental_Spells_Vol_1/Water/Water_Magic_Buff", "", ".wav", "kel-",
     "Water_Magic_Buff_01 Water_Magic_Buff_02 Water_Magic_Buff_03"),
    ("khron", "Elemental Spells Vol 1/Elemental_Spells_Vol_1/Water/Water_Spell", "", ".wav", "kel-",
     "Water_Spell_01 Water_Spell_02 Water_Spell_03"),
    ("khron", "Elemental Spells Vol 1/Elemental_Spells_Vol_1/Wind/Wind_Hit", "", ".wav", "kel-",
     "Wind_Hit_01 Wind_Hit_02 Wind_Hit_03"),
    ("khron", "Elemental Spells Vol 1/Elemental_Spells_Vol_1/Wind/Wind_Spell", "", ".wav", "kel-",
     "Wind_Spell_01 Wind_Spell_02 Wind_Spell_03"),
    ("khron", "Fantasy Magic Weapons Vol 1/Fantasy Magic Weapons Vol 1", "", ".wav", "kfw-",
     "Earth_Arrow_Whoosh_01 Earth_Arrow_Whoosh_02 Earth_Arrow_Whoosh_03 Earth_Shooting_NoReverb_02 Earth_Shooting_NoReverb_03 "
     "Magic_Sword_Attack_01 Magic_Sword_Attack_02 Magic_Sword_Attack_03 Magical_Bow_PullBack_01 Magical_Bow_PullBack_02 "
     "Shooting_Wind_Arrow_NoReverb_02 Shooting_Wind_Arrow_NoReverb_03 Wind_Arrow_Whoosh_01"),
    ("khron", "Monster Library Vol 1/Monster Library Vol 1/1.Attack_Quick", "", ".wav", "k1-",
     "Attack_Quick_02 Attack_Quick_03"),
    ("khron", "Monster Library Vol 1/Monster Library Vol 1/12.Slow_Breathing", "", ".wav", "k1-",
     "Slow_Breathing_Loop"),
    ("khron", "Monster Library Vol 1/Monster Library Vol 1/14.short_Roar", "", ".wav", "k1-",
     "Short_Roar_02"),
    ("khron", "Monster Library Vol 1/Monster Library Vol 1/15.Long_Roar", "", ".wav", "k1-",
     "Long_Roar_01 Long_Roar_02 Long_Roar_03"),
    ("khron", "Monster Library Vol 1/Monster Library Vol 1/16.Eating_Loop", "", ".wav", "k1-",
     "Eating_Loop"),
    ("khron", "Monster Library Vol 1/Monster Library Vol 1/19.Death", "", ".wav", "k1-",
     "Death_01 Death_02 Death_03"),
    ("khron", "Monster Library Vol 1/Monster Library Vol 1/2.Attack_Normal", "", ".wav", "k1-",
     "Attack_Normal_01 Attack_Normal_02"),
    ("khron", "Monster Library Vol 1/Monster Library Vol 1/20.Recieve_Attack_Quick", "", ".wav", "k1-",
     "Recieve_Attack_Quick_01 Recieve_Attack_Quick_04"),
    ("khron", "Monster Library Vol 1/Monster Library Vol 1/21.Recieve_Attack_Medium", "", ".wav", "k1-",
     "Recieve_Attack_Medium_01 Recieve_Attack_Medium_02 Recieve_Attack_Medium_04"),
    ("khron", "Monster Library Vol 1/Monster Library Vol 1/24.Bite", "", ".wav", "k1-",
     "Bite_01 Bite_02 Bite_03"),
    ("khron", "Monster Library Vol 1/Monster Library Vol 1/4.Danger", "", ".wav", "k1-",
     "Danger_01 Danger_04"),
    ("khron", "Monster Library Vol 1/Monster Library Vol 1/5.Friendship_Call", "", ".wav", "k1-",
     "Friendship_Call_01 Friendship_Call_02 Friendship_Call_03 Friendship_Call_04"),
    ("khron", "Monster Library Vol 1/Monster Library Vol 1/6.Scream", "", ".wav", "k1-",
     "Scream_01 Scream_03"),
    ("khron", "Monster Library Vol 1/Monster Library Vol 1/7.Step", "", ".wav", "k1-",
     "Step_01 Step_02 Step_03 Step_04 Step_05"),
    ("khron", "Monster Library Vol 1/Monster Library Vol 1/8.Step_With_Materials", "", ".wav", "k1-",
     "Footstep_Gravel Footstep_Leaves Footstep_Metal Footstep_Sand Footstep_Water"),
    ("khron", "Monster Library Vol 1/Monster Library Vol 1/9.Growl", "", ".wav", "k1-",
     "Growl_01 Growl_02 Growl_03 Growl_04 Growl_05"),
    ("khron", "Monster Library Vol 2/Unreal/Monster Library Vol 2", "WAV_UI_", ".wav", "k2-",
     "AgressiveShout_02 Attack_HighInstensity_01 Attack_HighInstensity_03 Attack_MediumInstensity_01 "
     "Attack_MediumInstensity_02 Death_01 Death_02 Death_04 DeepLowGrowl_01 DeepLowGrowl_02 DeepLowGrowl_03 DragonShout_01 "
     "DragonShout_02 DragonShout_04 DragonShout_05 Eating_Loop Footstep_01 Footstep_02 Footstep_05 Footstep_06 "
     "Footstep_Earth_03 Low~Growl_04 Movement_Flying_Loop_01 Movement_Flying_Loop_02 RecieveAttack_HighIntensity_02 "
     "RecieveAttack_HighIntensity_03 RecieveAttack_HighIntensity_04 RecieveAttack_NormalIntensity_03 "
     "RecieveAttack_NormalIntensity_05 Shout_02 Shout_03 Shout_04 Shout_05 SlowBreathing_01"),
    ("retro-512", _HOME + "Death Screams/Human", "sfx_", ".wav", "r-",
     "deathscream_human1 deathscream_human2 deathscream_human3"),
    ("retro-512", _HOME + "Explosions/Long", "sfx_", ".wav", "r-",
     "exp_long1 exp_long2 exp_long3"),
    ("retro-512", _HOME + "Explosions/Medium Length", "sfx_", ".wav", "r-",
     "exp_medium1 exp_medium2 exp_medium3 exp_medium6"),
    ("retro-512", _HOME + "General Sounds/Coins", "sfx_", ".wav", "r-",
     "coin_double1 coin_single1 coin_single4"),
    ("retro-512", _HOME + "General Sounds/Fanfares", "sfx_", ".wav", "r-",
     "sounds_fanfare1 sounds_fanfare2"),
    ("retro-512", _HOME + "General Sounds/Menu Sounds", "sfx_", ".wav", "r-",
     "menu_move1 menu_move2 menu_select1 menu_select2"),
    ("retro-512", _HOME + "General Sounds/Negative Sounds", "sfx_", ".wav", "r-",
     "sounds_error1 sounds_error2 sounds_negative1 sounds_negative2"),
    ("retro-512", _HOME + "General Sounds/Positive Sounds", "sfx_", ".wav", "r-",
     "sounds_powerup1 sounds_powerup2 sounds_powerup3 sounds_powerup4"),
    ("retro-512", _HOME + "General Sounds/Simple Damage Sounds", "sfx_", ".wav", "r-",
     "damage_hit1 damage_hit2 damage_hit3"),
    ("retro-512", _HOME + "Movement/Footsteps", "sfx_", ".wav", "r-",
     "movement_footsteps1a movement_footsteps1b"),
    ("retro-512", _HOME + "Movement/Jumping and Landing", "sfx_", ".wav", "r-",
     "movement_jump1 movement_jump10_landing movement_jump2 movement_jump3 movement_jump9_landing"),
    ("retro-512", _HOME + "Movement/Opening Doors", "sfx_", ".wav", "r-",
     "movement_dooropen1 movement_dooropen2"),
    ("retro-512", _HOME + "Movement/Portals and Transitions", "sfx_", ".wav", "r-",
     "movement_portal1 movement_portal2"),
    ("retro-512", _HOME + "Weapons/Cannon", "sfx_", ".wav", "r-",
     "wpn_cannon1 wpn_cannon2 wpn_cannon3"),
    ("retro-512", _HOME + "Weapons/Grenade Whistles", "sfx_", ".wav", "r-",
     "wpn_grenadewhistle1 wpn_missilelaunch"),
    ("retro-512", _HOME + "Weapons/Lasers", "sfx_", ".wav", "r-",
     "wpn_laser1 wpn_laser2 wpn_laser3"),
    ("retro-512", _HOME + "Weapons/Machinegun", "sfx_", ".wav", "r-",
     "wpn_machinegun_loop1 wpn_machinegun_loop4"),
    ("retro-512", _HOME + "Weapons/Melee", "sfx_", ".wav", "r-",
     "wpn_punch1 wpn_punch2 wpn_punch3 wpn_sword1 wpn_sword2 wpn_sword3"),
    ("retro-512", _HOME + "Weapons/Shotgun", "sfx_", ".wav", "r-",
     "weapon_shotgun1 weapon_shotgun2 weapon_shotgun3"),
    ("retro-512", _HOME + "Weapons/Single Shot Sounds", "sfx_", ".wav", "r-",
     "weapon_singleshot1 weapon_singleshot3 weapon_singleshot7"),
)

FILES: dict[str, tuple[str, str]] = {
    **{name: (pack, f"{folder}/{file}" if folder else file) for pack, folder, files in _SHELF for name, file in files.items()},
    **{start + name.replace("~", "-"): (pack, f"{folder}/{head}{name.replace('~', ' ')}{end}")
       for pack, folder, head, end, start, names in _FAMILIES for name in names.split()}}

RECIPES: dict[str, dict] = {}


def _layer(text: str, files: dict[str, tuple[str, str]] | None = None) -> dict:
    """One layer: a short name, start+seconds, then what is done to it."""
    name, place, *rest = text.split()
    file, member = (files or FILES)[name]
    start, seconds = map(float, place.split("+"))
    layer = {"file": file, "member": member, "start": start, "seconds": seconds, "part": "whole"}
    for key, value in (item.split("=") for item in rest):
        if key == "eq":
            layer[key] = [[float(number) for number in point.split(":")] for point in value.split("/")]
        else:
            layer[key] = value if key == "part" else float(value)
    return layer


def _sound(name: str, kind: str, group: str, when: str, loud: float, words: str, source: str, why: str, *takes: str,
           style: str = "") -> None:
    if name in RECIPES:
        raise ValueError(f"two recipes are called {name}")
    recipe = {"role": name.split("/")[0], "kind": kind, "class": group, "when": when, "words": words, "source": source, "why": why,
              "loud": loud, "takes": [{"layers": [_layer(layer) for layer in take.split(" | ")]} for take in takes],
              "distances": kind not in ("menu", "music", "ambience") and style != "retro"}
    RECIPES[name] = {**recipe, "style": style} if style else recipe


def _running(ground: str) -> None:
    """The walking step of this ground, faster and harder, with clothes that move."""
    walk = RECIPES[f"step-{ground}"]
    clothes = ("cloth2", "clothBelt2", "cloth3", "cloth1", "cloth4")
    takes = [{"layers": [{**layer, "pitch": round(layer.get("pitch", 1.0) * 1.07, 3)} for layer in take["layers"]]
              + [_layer(f"ken-{clothes[number % 5]} 0+{_CLOTH[clothes[number % 5]]} db=-13 delay=0.03")]}
             for number, take in enumerate(walk["takes"])]
    RECIPES[f"run-{ground}"] = {**walk, "role": f"run-{ground}", "words": "run running sprint " + walk["words"],
                                "source": walk["source"] + ", and moving clothes", "loud": walk["loud"] + 4.0, "takes": takes,
                                "why": "The walking step, faster, harder and with clothes: no recording of somebody running exists here."}


_CLOTH = {"cloth1": 0.657, "cloth2": 0.411, "cloth3": 0.473, "cloth4": 0.38, "clothBelt2": 0.749}

# element | what kind of spell | words | the spell | its hit
_SPELLS = (
    ("fire", "a fire", "fire flame fireball burn ignite lava meteor",
     "kel-Fire_Spell_01 0+2.826, kel-Fire_Spell_02 0+2.452, kel-Fire_Spell_03 0+3.235",
     "kel-Fire_Hit_01 0+1.234, kel-Fire_Hit_02 0+1.595, kel-Fire_Hit_03 0+1.703"),
    ("ice", "an ice", "ice frost freeze cold snowball icicle",
     "kel-Ice_spell_01 0+3.812, kel-Ice_spell_02 0+4.24, kel-Ice_spell_03 0+4.032",
     "kel-Ice_hit_01 0+2.918, kel-Ice_hit_02 0+2.321, kel-Ice_hit_03 0+1.684"),
    ("lightning", "a lightning", "lightning thunderbolt storm electric shock",
     "kel-Lighting_Spell_01 0+2.109, kel-Lighting_Spell_02 0+2.351, kel-Lighting_Spell_03 0+3.161",
     "kel-Lighting_Hit_01 0+2.101, kel-Lighting_Hit_02 0+1.507, kel-Lighting_Hit_03 0+1.649"),
    ("water", "a water", "water wave tide bubble",
     "kel-Water_Spell_01 0+2.9, kel-Water_Spell_02 0+2.9, kel-Water_Spell_03 0+2.9",
     "kel-Water_Hit_01 0+1.758, kel-Water_Hit_02 0+1.559, kel-Water_Hit_03 0+1.534"),
    ("earth", "a rock", "earth rock stone boulder quake",
     "kel-Rocks_Spell_01 0+2.652, kel-Rocks_Spell_02 0+3.382, kel-Rocks_Spell_03 0+2.643",
     "kel-Rocks_Hit_01 0+1.574, kel-Rocks_Hit_02 0+2.788, kel-Rocks_Hit_03 0+1.463"),
    ("wind", "a wind", "wind air gust tornado",
     "kel-Wind_Spell_01 0+3.748, kel-Wind_Spell_02 0+4.477, kel-Wind_Spell_03 0+4.503",
     "kel-Wind_Hit_01 0+1.674, kel-Wind_Hit_02 0+2.057, kel-Wind_Hit_03 0+2.17"),
    ("dark", "a dark", "dark shadow curse necromancer death demon",
     "kel-Dark_Spell_01 0+3.16, kel-Dark_Spell_02 0+4.896, kel-Dark_Spell_03 0+4.995",
     "kel-Dark_Hit_01 0+2.594, kel-Dark_Hit_02 0+1.46, kel-Dark_Hit_03 0+1.407"),
    ("poison", "a poison", "poison acid toxic venom gas plague",
     "kel-Poison_Spell_01 0+4.996, kel-Poison_Spell_02 0+5.546, kel-Poison_Spell_03 0+4.567",
     "kel-Poison_Hit_01 0+2.945, kel-Poison_Hit_03 0+2.305, kel-Poison_Hit_04 0+1.899"),
)

# Only for games in the old 8-bit style: name | kind | class | when | loudness | words | source | takes
_RETRO = """
music-level1 | music | music |  | -26 | retro 8-bit pixel arcade platform jump run level puzzle | "Level 1" of the Retro Game Music Pack by Juhani Junkala: 90 beats a minute | mus-level1 0+74.25
music-level2 | music | music |  | -26 | retro 8-bit pixel arcade action shooter arcade fast level | "Level 2" of the Retro Game Music Pack by Juhani Junkala: 140 beats a minute | mus-level2 0+72.792
music-level3 | music | music |  | -26 | retro 8-bit pixel arcade boss fight fast hard level | "Level 3" of the Retro Game Music Pack by Juhani Junkala: 140 beats a minute | mus-level3 0+81.891
win | menu | menu |  | -22 | win victory won triumph | a short 8-bit fanfare by Juhani Junkala | r-sounds_fanfare1 0+0.512, r-sounds_fanfare2 0+0.276
click | menu | menu |  | -30 | click button select menu | 8-bit effects by Juhani Junkala | r-menu_move1 0+0.035, r-menu_move2 0+0.056
confirm | menu | menu |  | -28 | confirm accept start ok order | 8-bit effects by Juhani Junkala | r-menu_select1 0+0.347, r-menu_select2 0+0.301
error | menu | menu |  | -28 | error denied wrong impossible fail | 8-bit effects by Juhani Junkala | r-sounds_error1 0+0.321, r-sounds_error2 0+0.26
success | menu | menu |  | -26 | success complete achievement unlock upgrade level | 8-bit effects by Juhani Junkala | r-sounds_powerup2 0+0.739, r-sounds_powerup4 0+0.734
lose | menu | menu |  | -24 | lose defeat game over dead | 8-bit effects by Juhani Junkala | r-sounds_negative1 0+1.442, r-sounds_negative2 0+0.76
rifle | effect | effect | attack | -22 | shot shoot gun rifle bullet pistol firing | 8-bit effects by Juhani Junkala | r-weapon_singleshot1 0+0.135, r-weapon_singleshot3 0+0.182, r-weapon_singleshot7 0+0.13
shotgun | effect | effect | attack | -21 | shotgun spread shot | 8-bit effects by Juhani Junkala | r-weapon_shotgun1 0+0.367, r-weapon_shotgun2 0+0.623, r-weapon_shotgun3 0+0.644
burst | effect | menu | attack | -24 | machine gun rapid fire | 8-bit effects by Juhani Junkala | r-wpn_machinegun_loop1 0+0.058, r-wpn_machinegun_loop4 0+0.053
cannon | effect | effect | attack | -20 | cannon tank artillery heavy | 8-bit effects by Juhani Junkala | r-wpn_cannon1 0+0.894, r-wpn_cannon2 0+1.283, r-wpn_cannon3 0+2.864
missile | effect | effect | attack | -21 | missile rocket launch | 8-bit effects by Juhani Junkala | r-wpn_missilelaunch 0+0.778, r-wpn_grenadewhistle1 0+0.971
laser | effect | menu | attack | -22 | laser blaster plasma energy shot | 8-bit effects by Juhani Junkala | r-wpn_laser1 0+0.36, r-wpn_laser2 0+0.112, r-wpn_laser3 0+0.752
explosion | effect | effect | death | -18 | explosion explode grenade bomb blast boom mine | 8-bit effects by Juhani Junkala | r-exp_medium1 0+1.722, r-exp_medium2 0+1.395, r-exp_medium3 0+1.124, r-exp_medium6 0+1.265
explosion-big | effect | effect | death | -16 | huge big explosion destroyed boss | 8-bit effects by Juhani Junkala | r-exp_long1 0+1.722, r-exp_long2 0+2.225, r-exp_long3 0+1.951
sword | effect | menu | attack | -23 | sword blade slash axe swing melee | 8-bit effects by Juhani Junkala | r-wpn_sword1 0+0.106, r-wpn_sword2 0+0.091, r-wpn_sword3 0+0.133
punch | effect | hit | hit | -21 | punch fist kick | 8-bit effects by Juhani Junkala | r-wpn_punch1 0+0.099, r-wpn_punch2 0+0.098, r-wpn_punch3 0+0.099
hurt | voice | menu | hurt | -23 | hurt pain damage hit | 8-bit effects by Juhani Junkala | r-damage_hit1 0+0.055, r-damage_hit2 0+0.046, r-damage_hit3 0+0.109
death | voice | voice | death | -22 | death die | 8-bit effects by Juhani Junkala | r-deathscream_human1 0+0.528, r-deathscream_human2 0+0.607, r-deathscream_human3 0+0.675
coin | effect | menu |  | -26 | coin gold money | 8-bit effects by Juhani Junkala | r-coin_single1 0+0.412, r-coin_single4 0+0.135, r-coin_double1 0+0.204
pickup | effect | menu |  | -26 | pickup collect item power | 8-bit effects by Juhani Junkala | r-sounds_powerup1 0+0.831, r-sounds_powerup3 0+0.413
jump | effect | menu |  | -27 | jump hop leap | 8-bit effects by Juhani Junkala | r-movement_jump1 0+0.135, r-movement_jump2 0+0.182, r-movement_jump3 0+0.182
land | effect | menu |  | -28 | land landing | 8-bit effects by Juhani Junkala | r-movement_jump9_landing 0+0.069, r-movement_jump10_landing 0+0.068
step | effect | menu | step | -31 | step walk run feet | 8-bit effects by Juhani Junkala | r-movement_footsteps1a 0+0.044, r-movement_footsteps1b 0+0.045
door | effect | effect |  | -26 | door open close | 8-bit effects by Juhani Junkala | r-movement_dooropen1 0+0.122, r-movement_dooropen2 0+0.124
portal | effect | magic |  | -23 | portal teleport warp | 8-bit effects by Juhani Junkala | r-movement_portal1 0+1.4, r-movement_portal2 0+2.181
"""


def _steps() -> None:
    """Steps, clothes and gear."""
    _sound("step-dirt", "effect", "step", "step", -30,
           "dirt earth mud path ground soil field farm battlefield trench",
           "a footstep from Kenney's pack (the pack does not say on which ground), with a footstep on gravel from a game sound "
           "pack under it",
           "Dull shoe steps with a little loose ground: what earth and a path sound like; no named recording of a step on earth "
           "exists here.",
           "ken-footstep05 0+0.272 | k1-Footstep_Gravel 0.09+0.5 db=-9 pitch=0.92",
           "ken-footstep07 0+0.252 | k1-Footstep_Gravel 0.09+0.5 db=-9 pitch=1.04",
           "ken-footstep09 0+0.211 | k1-Footstep_Gravel 0.09+0.5 db=-10 pitch=1.12",
           "ken-footstep04 0+0.319 | k1-Footstep_Gravel 0.09+0.5 db=-8 pitch=0.86")
    _sound("step-gravel", "effect", "step", "step", -30,
           "gravel stones path road rubble railway drive",
           "a footstep on gravel, from a game sound pack, with a footstep from Kenney's pack as the weight",
           "The pack itself names the ground: gravel.",
           "k1-Footstep_Gravel 0.09+0.95 | ken-footstep05 0+0.272 db=-6",
           "k1-Footstep_Gravel 0.09+0.95 pitch=0.93 | ken-footstep07 0+0.252 db=-6",
           "k1-Footstep_Gravel 0.09+0.95 pitch=1.07 | ken-footstep04 0+0.319 db=-5")
    _sound("step-grass", "effect", "step", "step", -31,
           "grass leaves forest meadow bush jungle undergrowth field garden",
           "corn leaves and corn stalks moved by hand, and one footstep in leaves from a game sound pack",
           "Real plants that rub and bend, with the weight of a shoe under them.",
           "k1-Footstep_Leaves 0+0.55 | ken-footstep05 0+0.272 db=-8",
           "corn-leaf 0.462+0.42 fade=0.32 | ken-footstep09 0+0.211 db=-6",
           "corn-stalks 5.63+0.32 eq=3000:0/9000:-5 fade=0.2 | ken-footstep07 0+0.252 db=-6",
           "corn-stalks 7.137+0.3 eq=3000:0/9000:-5 fade=0.2 | ken-footstep04 0+0.319 db=-5")
    _sound("step-snow", "effect", "step", "step", -31,
           "snow winter ice frozen arctic alps mountain",
           "soft snow under skis, short pieces, with a dull footstep from Kenney's pack under it",
           "It is real snow being pressed, but by a ski and not by a boot; no recording of a step in snow exists here.",
           "ski 1.2+0.42 eq=60:-8/300:0 fade=0.32 | ken-footstep05 0+0.272 db=-9",
           "ski 6.54+0.4 eq=60:-8/300:0 fade=0.32 | ken-footstep09 0+0.211 db=-9",
           "ski 8.66+0.42 eq=60:-8/300:0 fade=0.32 | ken-footstep06 0+0.238 db=-9",
           "ski 4.835+0.38 eq=60:-8/300:0 fade=0.32 | ken-footstep04 0+0.319 db=-8")
    _sound("step-sand", "effect", "step", "step", -31,
           "sand desert beach dune dust coast",
           "a footstep in sand from a game sound pack, with a dull footstep from Kenney's pack under it",
           "The pack itself names the ground: sand. It is one recording at four speeds.",
           "k1-Footstep_Sand 0.085+0.5 | ken-footstep05 0+0.272 db=-9",
           "k1-Footstep_Sand 0.085+0.5 pitch=0.92 | ken-footstep06 0+0.238 db=-9",
           "k1-Footstep_Sand 0.085+0.5 pitch=1.08 | ken-footstep04 0+0.319 db=-9",
           "k1-Footstep_Sand 0.085+0.5 pitch=0.97 | ken-footstep09 0+0.211 db=-10")
    _sound("step-hard", "effect", "step", "step", -30,
           "concrete asphalt stone street floor city road tiles bunker hall corridor",
           "a footstep from Kenney's pack (the pack does not say on which ground)",
           "Shoe steps with a clear knock: they fit a hard floor; which floor it was, nobody wrote down.",
           "ken-footstep00 0+0.245", "ken-footstep01 0+0.277", "ken-footstep03 0+0.265", "ken-footstep08 0+0.252",
           "ken-footstep02 0+0.238")
    _sound("step-wood", "effect", "step", "step", -30,
           "wood wooden deck planks bridge cabin ship floor house",
           "a footstep from Kenney's pack (the pack does not say on which ground), on top of a piece of wood dropped on wood",
           "The knock of real wood gives the step its floor.",
           "ken-footstep02 0+0.238 | wood-drop 0.192+0.1 db=-4 pitch=0.72 eq=400:0/4000:-8",
           "ken-footstep04 0+0.319 | wood-drop 0.037+0.13 db=-5 pitch=0.66 eq=400:0/4000:-10",
           "ken-footstep06 0+0.238 | wood-drop 0.367+0.16 db=-3 pitch=0.7 eq=400:0/4000:-8",
           "ken-footstep07 0+0.252 | wood-drop 0.192+0.1 db=-4 pitch=0.62 eq=400:0/4000:-8")
    _sound("step-metal", "effect", "step", "step", -30,
           "metal grate steel ship deck catwalk ladder stairs factory",
           "a footstep on metal from a game sound pack, with a footstep from Kenney's pack",
           "The pack itself names the ground: metal. It is one recording at three speeds.",
           "k1-Footstep_Metal 0+0.42 | ken-footstep00 0+0.245 db=-7",
           "k1-Footstep_Metal 0+0.42 pitch=0.93 | ken-footstep01 0+0.277 db=-7",
           "k1-Footstep_Metal 0+0.42 pitch=1.08 | ken-footstep03 0+0.265 db=-7")
    _sound("step-water", "effect", "step", "step", -28,
           "water shallow puddle swamp river mud wet rain marsh",
           "a footstep in water from a game sound pack, and stones moved in shallow water",
           "Splashes of real water with the weight of a step.",
           "k1-Footstep_Water 0+0.64 | ken-footstep05 0+0.272 db=-8",
           "rocks-water 0.07+0.26 | k1-Footstep_Water 0+0.5 db=-6 pitch=0.94",
           "rocks-water 0.41+0.25 | k1-Footstep_Water 0+0.5 db=-6 pitch=1.08",
           "k1-Footstep_Water 0+0.64 pitch=0.9 | ken-footstep09 0+0.211 db=-7")
    for ground in ("dirt", "gravel", "grass", "snow", "sand", "hard", "wood", "metal", "water"):
        _running(ground)
    _sound("step-big", "effect", "impact", "step", -18,
           "giant troll golem dinosaur ogre dragon boss heavy stomp titan",
           "heavy steps made for giant monsters by a game sound studio, two packs on top of each other",
           "Made for this: the deep blow of one, the crunching ground of the other. A giant exists in no recording.",
           "k2-Footstep_01 0+0.95 | k1-Step_01 0+0.5 db=-2",
           "k2-Footstep_02 0+0.95 | k1-Step_02 0+0.48 db=-3",
           "k2-Footstep_05 0+0.95 | k1-Step_03 0+0.55 db=-1.5",
           "k2-Footstep_06 0+1 | k1-Step_04 0+0.5 db=-2",
           "k2-Footstep_Earth_03 0+1 | k1-Step_05 0+0.489 db=-3")
    _sound("hoof", "effect", "step", "step", -24,
           "horse hoof trot gallop cavalry pony mule donkey rider",
           "a mare trotting past, single steps of her hoofs", "Real hoofs. Four steps from the moment she is nearest.",
           "horse-trot 4.095+0.28 fade=0.12", "horse-trot 4.74+0.3 fade=0.12", "horse-trot 5.64+0.24 fade=0.1",
           "horse-trot 6.07+0.3 fade=0.12")
    _sound("jump", "effect", "step", "", -28,
           "jump hop leap spring",
           "a cloth shaken once and a footstep from Kenney's pack",
           "The push of a shoe and the clothes. There is no grunt with it: no such voice exists here.",
           "ken-footstep08 0+0.252 | ken-cloth1 0+0.6 db=-3 delay=0.02",
           "ken-footstep03 0+0.265 | rpg-cloth 0+0.45 db=-4 delay=0.02",
           "ken-footstep01 0+0.277 | ken-cloth2 0+0.38 db=-3 delay=0.02")
    _sound("land", "effect", "step", "", -25,
           "land landing jump down lands feet",
           "two footsteps from Kenney's pack at nearly the same moment, leather and cloth",
           "Both feet come down, the clothes follow.",
           "ken-footstep03 0+0.265 pitch=0.88 | ken-footstep08 0+0.252 db=-2 pitch=0.92 delay=0.035 | "
           "ken-dropLeather 0+0.411 db=-8 delay=0.02",
           "ken-footstep07 0+0.252 pitch=0.85 | ken-footstep05 0+0.272 db=-1 pitch=0.9 delay=0.03 | "
           "ken-cloth3 0+0.473 db=-8 delay=0.03",
           "ken-footstep01 0+0.277 pitch=0.85 | ken-footstep09 0+0.211 db=-1 pitch=0.88 delay=0.04 | "
           "rpg-cloth-heavy 0+0.36 db=-9 delay=0.02")
    _sound("cloth", "effect", "body", "", -30,
           "cloth clothes move flag tent sail cape robe turn crouch",
           "cloth moved by hand: a fabric mask, ski gloves, and Kenney's cloth", "Real cloth.",
           "rpg-cloth 0+0.454", "fabric 0.13+0.62", "ken-cloth1 0+0.657", "fabric 2.505+0.55", "ken-clothBelt2 0+0.749")
    _sound("leather", "effect", "body", "", -30,
           "leather belt bag strap boots saddle holster gear",
           "leather and the buckle of a belt moved by hand, Kenney's pack", "Real leather.",
           "ken-handleSmallLeather 0+0.334", "ken-handleSmallLeather2 0+0.303", "ken-beltHandle1 0+0.273",
           "ken-beltHandle2 0+0.473", "ken-clothBelt 0+0.719")
    _sound("armour-move", "effect", "body", "step", -29,
           "chainmail plate armour knight armor gear moves rattle soldier walks",
           "chain mail and light armour moved, from a role-play sound pack", "The pack names them: chain mail, light armour.",
           "rpg-chainmail1 0+0.55", "rpg-chainmail2 0+0.746", "rpg-armor-light 0+0.45")
    _sound("cloth-rip", "effect", "body", "hit", -25,
           "cloth rip tear sail shirt torn bandage",
           "a cotton T-shirt torn apart", "Real cotton.",
           "rip-a 0.055+0.28", "rip-b 0+0.82", "rip-c 0.12+0.24 fade=0.06", "rip-d 0.41+0.24 fade=0.06")


def _people() -> None:
    """People: voices, bodies, crowds."""
    _sound("hurt", "voice", "voice", "hurt", -24,
           "hurt pain human man soldier wounded hit player person villager",
           "a man who gasps, surprised",
           "A real man's short breath in. It is a gasp and no cry of pain; that is missing. One recording at three speeds.",
           "gasp 0.17+0.42 fade=0.1", "gasp 0.17+0.42 pitch=0.93 fade=0.1", "gasp 0.17+0.42 pitch=1.06 fade=0.1")
    _sound("death", "voice", "voice", "death", -25,
           "death die dies human man soldier person killed last breath",
           "a man breathing out for the last time, played by an actor",
           "A real voice, recorded for this. One man, one recording; no woman and no scream exist here.",
           "last-breath 0.15+2.9 fade=0.8", "last-breath 3.9+0.85 fade=0.25")
    _sound("breath", "loop", "voice", "", -34,
           "breathing out of breath tired exhausted panic fear run sprint",
           "a woman breathing faster and faster in panic, and a woman panting",
           "Real breath, two women; no man out of breath exists here.",
           "panic 9.2+9.55", "panting 0.1+8.98")
    _sound("body-hit", "effect", "hit", "hit", -21,
           "hit body flesh impact struck wound person animal thud",
           "pieces of meat dropped on a floor, with leather and cloth",
           "Meat falls like a body is hit: this is how it is made for films.",
           "flesh-drop 2.242+0.35 fade=0.12 | ken-dropLeather 0+0.411 db=-8",
           "flesh-drop 4.602+0.4 fade=0.12 | ken-cloth3 0+0.473 db=-10",
           "flesh-drop 0+0.3 fade=0.12 | ken-dropLeather 0+0.411 db=-8 pitch=0.88",
           "flesh-drop 9.52+0.42 fade=0.15 | ken-cloth2 0+0.411 db=-10")
    _sound("gore", "effect", "hit", "hit", -21,
           "blood gore splatter flesh wound horror zombie butcher",
           "wet meat torn and thrown", "Recorded for horror games.",
           "splatter 0+0.95", "splatter 2.405+0.85", "splatter 4.8+0.75", "splatter 7.21+1.05")
    _sound("bone-break", "effect", "hit", "hit", -21,
           "bone break crack snap neck finisher horror skeleton gore",
           "celery broken by hand, and a piece of meat dropped", "Celery is what films use for bones.",
           "celery 0.255+0.62 fade=0.2 | flesh-drop 0+0.3 db=-6 fade=0.12",
           "celery 0.9+0.56 fade=0.2 | flesh-drop 2.242+0.3 db=-6 fade=0.12",
           "celery 0.255+0.62 pitch=0.85 fade=0.2 | flesh-drop 4.602+0.35 db=-5 fade=0.12")
    _sound("punch", "effect", "hit", "hit", -20,
           "punch fist kick brawl fight boxing slap elbow martial arts",
           "meat slapped on a floor, a leather strap and the swish of an arm",
           "Built as films build it. Nobody recorded a real fist hit; see the list of what is missing.",
           "flesh-drop 2.242+0.22 pitch=1.12 fade=0.1 | ken-dropLeather 0+0.411 db=-4 pitch=1.2 | rpg-swing 0+0.225 db=-12",
           "flesh-drop 4.602+0.22 pitch=1.05 fade=0.1 | ken-dropLeather 0+0.411 db=-3 | rpg-swing2 0+0.142 db=-12",
           "flesh-drop 9.69+0.2 pitch=1.15 fade=0.1 | ken-dropLeather 0+0.411 db=-4 pitch=1.1 | rpg-swing3 0+0.134 db=-12",
           "flesh-drop 0+0.2 pitch=1.08 fade=0.1 | ken-dropLeather 0+0.411 db=-3 pitch=0.92 | rpg-swing 0+0.225 db=-12 pitch=1.1")
    _sound("body-fall", "effect", "body", "fall", -22,
           "falls body dead collapse knocked down drops ground person soldier",
           "large pieces of meat dropped on a floor, heavy cloth and leather", "The weight of a body and its clothes.",
           "flesh-drop 7.105+0.95 fade=0.3 | rpg-cloth-heavy 0+0.38 db=-7 | ken-dropLeather 0+0.411 db=-8 pitch=0.8 delay=0.12",
           "flesh-drop 9.52+0.9 fade=0.3 | rpg-cloth 0+0.45 db=-8 | ken-dropLeather 0+0.411 db=-8 pitch=0.75 delay=0.1",
           "flesh-drop 4.602+0.85 pitch=0.88 fade=0.3 | ken-cloth1 0+0.6 db=-8 | "
           "ken-dropLeather 0+0.411 db=-7 pitch=0.8 delay=0.06")
    _sound("crowd", "ambience", "bed", "ambience", -34,
           "crowd people hall museum church lobby visitors murmur audience waiting",
           "people talking with low voices in a large room", "Real people, no single word stands out.",
           "walla-a 2+40 | walla-b 5+38 db=-8",
           "walla-b 4+40")
    _sound("tavern", "ambience", "bed", "ambience", -32,
           "tavern inn pub bar restaurant cafe saloon guests drinking feast",
           "the inside of a crowded pub in Rome", "A real pub full of guests. It is of our time; nothing in it is medieval.",
           "pub-rome 4+40", "pub-rome 120+40")
    _sound("canteen", "ambience", "bed", "ambience", -33,
           "canteen cafeteria school mess hall dining kitchen lunch",
           "a school cafeteria", "The real place.",
           "cafeteria 4+44 eq=30:-14/80:-8/160:0")
    _sound("protest", "ambience", "bed", "ambience", -28,
           "riot protest demonstration march crowd shouting street revolution mob angry",
           "a protest march in South Africa that chants and sings",
           "Real people who shout together. Do not use it for a battle: they sing.",
           "protest 13+44", "protest 120+44")
    _sound("playground", "ambience", "bed", "ambience", -34,
           "children kids playground zoo school yard park family",
           "children talking in the Berlin zoo, birds", "Real children, far away.",
           "zoo-kids 8+44")


def _doors() -> None:
    """Doors, locks, chests, switches."""
    _sound("door", "effect", "effect", "", -24,
           "door open opens house room wooden",
           "wooden doors that are opened, and an old one that creaks", "Real doors.",
           "ken-doorOpen_1 0+0.915",
           "ken-doorOpen_2 0+1.409",
           "door-creak 0.74+1.5 fade=0.2 | ken-doorOpen_1 0+0.4 db=-4",
           "class-door 0.2+2.5 eq=60:-12/250:0 fade=0.3")
    _sound("door-close", "effect", "effect", "", -22,
           "door close closes shut house room wooden",
           "wooden doors that are closed", "Real doors.",
           "ken-doorClose_1 0+0.671", "ken-doorClose_2 0+0.608", "ken-doorClose_4 0+0.599", "door-creak 4.615+1.2 fade=0.4")
    _sound("door-slam", "effect", "hit", "", -17,
           "door slam slams shut angry kick breach wind haunted",
           "an old wooden door that is slammed", "A real door, five times.",
           "door-slam 2.262+0.75", "door-slam 8.512+1", "door-slam 11.127+1.1", "door-slam 12.872+1.1", "door-slam 6.062+0.95")
    _sound("door-metal", "effect", "effect", "", -20,
           "metal door iron steel cell prison jail bunker hatch vault armoury",
           "the cell door of a police van, and the iron door of a stove", "Real iron doors.",
           "cell-door 3.177+1.4 fade=0.4",
           "stove-door 3.436+0.5 fade=0.2 | cell-latch 0.03+0.5 db=-6",
           "cell-door 0.65+0.9 fade=0.3",
           "stove-door 1.306+0.4 fade=0.15 | cell-door 3.177+0.6 db=-5")
    _sound("door-slide", "effect", "machine", "", -21,
           "sliding door train lift elevator automatic airlock shop metro spaceship hatch hydraulic",
           "the door of a train closing", "A real door that slides and hits its frame.",
           "train-door 0+1.18 pitch=0.97", "train-door 0+1.18 pitch=0.88")
    _sound("gate", "effect", "effect", "", -25,
           "gate portcullis fence garden cemetery iron metal creak squeak",
           "a metal gate with a spring latch", "Real gates.",
           "gate-latch 9.03+1.75 eq=3000:0/7000:-6 fade=0.3", "gate-latch 3.7+1.75 eq=3000:0/7000:-6 fade=0.3",
           "gate-latch 0+1.25 eq=3000:0/7000:-6 fade=0.25", "gate-latch 1.7+1.1 eq=3000:0/7000:-6 fade=0.25")
    _sound("lock", "effect", "body", "", -26,
           "lock unlock key latch bolt open locked handle safe",
           "the lock of a police cell, a metal latch and the latch of a gate", "Real locks.",
           "cell-lock 0.27+0.42", "cell-lock 0.05+0.65", "ken-metalLatch 0+0.257", "gate-latch 5.18+0.45 eq=3000:0/9000:-6")
    _sound("chest", "effect", "effect", "", -24,
           "chest treasure box crate loot open lid container coffin",
           "an old creaking door, a small wooden box and a latch",
           "A lid is a creak, wood and a latch. Put together: no chest was recorded.",
           "door-creak 0.76+0.75 pitch=1.15 fade=0.1 | wood-box 0.38+0.35 db=-1 delay=0.58 | ken-metalLatch 0+0.257 db=-8",
           "door-creak 1.25+0.75 pitch=1.2 fade=0.1 | wood-box 1.56+0.3 db=-1 delay=0.56 | ken-metalLatch 0+0.257 db=-8 pitch=0.9",
           "door-creak 3.1+0.8 pitch=1.18 fade=0.1 | wood-box 0.38+0.35 db=-1 pitch=0.9 delay=0.6 | cell-lock 0.27+0.3 db=-6")
    _sound("switch", "effect", "body", "", -25,
           "switch lever button machine turn on power lamp trap mechanism",
           "levers and small switches made for games by a sound studio", "The files are named as switches.",
           "lever-small 0+0.36", "lever-b 0+1.15", "lever-a 0.285+0.95", "gear-clicks 0+0.24")


def _work() -> None:
    """Tools and work."""
    _sound("hammer", "effect", "hit", "", -22,
           "hammer build builds construct craft nail repair carpenter tent workshop place",
           "hammers striking in a big tent while it is put up", "Real hammering.",
           "tent-hammer 4.35+0.41 fade=0.3", "tent-hammer 6.52+0.41 fade=0.3", "tent-hammer 8.185+0.43 fade=0.3",
           "tent-hammer 10.79+0.4 fade=0.3")
    _sound("build", "effect", "effect", "", -22,
           "build built construct construction place placed craft base tower wall house block",
           "hammer blows, wood put down and a wooden box", "What is heard when something is put together: real wood, real blows.",
           "wood-drop 0.035+0.55 | tent-hammer 4.35+0.4 db=-3 delay=0.22 fade=0.3 | tent-hammer 6.52+0.4 db=-2 delay=0.5 fade=0.3",
           "wood-box 0.38+0.6 | tent-hammer 8.185+0.4 db=-3 delay=0.3 fade=0.3 | wood-drop 0.035+0.5 db=-4 delay=0.62",
           "wood-drop 0.035+0.5 pitch=0.85 | tent-hammer 10.79+0.4 db=-3 delay=0.25 fade=0.3 | "
           "tent-hammer 4.35+0.4 db=-2 delay=0.55 fade=0.3")
    _sound("anvil", "effect", "machine", "attack", -21,
           "anvil forge smith blacksmith iron metal hammer craft sword armour",
           "a hammer on thick iron", "Thick iron that is struck, short and dull. It is no anvil: none that rings was recorded.",
           "iron-hammer 0+0.8 pitch=0.86", "iron-hammer 1.795+0.8 pitch=0.82", "iron-hammer 3.58+0.8 pitch=0.88",
           "iron-hammer 5.345+0.8 pitch=0.84", "iron-hammer 10.325+0.8 pitch=0.8")
    _sound("mine-stone", "effect", "hit", "attack", -20,
           "mine mining pick pickaxe stone rock ore quarry dig wall",
           "stone struck with a hammer and with a steel bar", "Steel on stone, as a pick is.",
           "stone-hammer 0+0.68", "stone-bar 0+0.78", "stone-hammer 0+0.68 pitch=0.9", "stone-bar 0+0.78 pitch=1.08")
    _sound("stone-hit", "effect", "hit", "hit", -20,
           "stone rock hit wall thrown sling boulder brick",
           "stones struck and dropped", "Real stones.",
           "stone-hammer 0+0.35 | rock-drop 0+0.4 db=-4 delay=0.06",
           "stone-a 0+0.75 fade=0.2",
           "stone-b 0+0.9 fade=0.25")
    _sound("chop", "effect", "hit", "attack", -20,
           "chop axe wood tree lumberjack cut log harvest firewood",
           "an axe in wood, from Kenney's pack, and wood that cracks", "Real wood.",
           "ken-chop 0+0.236 | wood-drop 0.035+0.5 db=-5 pitch=0.8",
           "ken-chop 0+0.236 pitch=0.93 | wood-snap 0.562+0.3 db=-6 delay=0.03",
           "ken-chop 0+0.236 pitch=1.06 | wood-drop 0.035+0.5 db=-5 pitch=0.7")
    _sound("wood-break", "effect", "impact", "death", -17,
           "wood break crate fence barrel smash splinter door broken furniture boards",
           "wood that snaps, cracks and falls in pieces",
           "Real wood; one take is a crash that a studio put together from real wood.",
           "wood-crash 0+1.65",
           "wood-snap 0.56+0.4 | tree-crack 2.3+1.6 db=-2 delay=0.05 | wood-drop 0.035+0.55 db=-6 delay=0.4",
           "branches 0.53+0.6 | wood-snap 0.285+0.5 db=2 | wood-box 0.38+1.4 db=-3 delay=0.2 | "
           "wood-box 0.38+0.6 db=13 pitch=0.45 eq=500:0/2500:-12",
           "tree-crack 2.3+1.8 pitch=0.85 | wood-snap 0.56+0.35 db=-2 | wood-drop 0.035+0.55 db=0 pitch=0.6 eq=500:0/3000:-10")
    _sound("tree-fall", "effect", "effect", "death", -16,
           "tree fall timber falls forest lumberjack",
           "large trees that crack and fall", "Exactly that.",
           "tree-fall 0+11.6", "tree-crack 0.02+4.5")
    _sound("drill", "effect", "machine", "", -23,
           "drill power tool screw mechanic workshop garage repair electric",
           "an electric drill, short bursts", "A real drill.",
           "drill-burst 0.17+1.25", "drill-bursts 3.725+0.7", "drill-bursts 6.225+0.8", "drill-bursts 10.945+0.9")
    _sound("repair", "effect", "machine", "", -25,
           "repair fix mechanic wrench ratchet screw maintenance engineer",
           "a screw clamp tightened, a drill and tools put down", "Real tools in somebody's hands.",
           "clamp 1.79+1.55 fade=0.3 | drill-handling 3.4+0.6 db=-2 delay=1.4",
           "drill-bursts 5.36+0.45 | clamp 3.25+1.4 db=-2 delay=0.45 | drill-handling 1.8+0.5 db=-4 delay=1.75",
           "clamp 4.25+1.5 fade=0.3 | drill-burst 1.28+0.2 db=-6 delay=1.4")
    _sound("repair/old", "effect", "effect", "", -24,
           "repair fix mend carpenter ship cart wall wood nail maintenance",
           "hammer blows, a screw clamp tightened and wood put down", "Tools of a time without electricity.",
           "tent-hammer 4.35+0.4 fade=0.3 | tent-hammer 6.52+0.4 delay=0.42 db=-1 fade=0.3 | clamp 1.79+1.2 delay=0.9 fade=0.3",
           "wood-drop 0.035+0.55 | clamp 4.25+1.1 db=-1 delay=0.35 fade=0.3 | tent-hammer 8.185+0.4 delay=1.35 fade=0.3",
           "tent-hammer 10.79+0.4 fade=0.3 | tent-hammer 8.185+0.4 db=-1 delay=0.45 fade=0.3 | wood-box 0.38+0.5 db=-3 delay=0.95")
    _sound("saw-metal", "effect", "machine", "", -22,
           "cut metal steel grinder angle grinder factory machine saw industrial",
           "steel cut by a machine in a steelworks", "A real machine.",
           "steel-cut 4+4 fade=0.8", "steel-cut 22+4 fade=0.8", "welding 11.3+4 fade=0.8")
    _sound("welding", "loop", "machine", "", -30,
           "weld welding torch repair ship factory grind sparks robot",
           "welding and grinding in a steelworks", "Exactly that.",
           "welding 0.2+11")
    _sound("stapler", "effect", "body", "", -26,
           "staple stapler nail gun tack office upholstery",
           "a staple gun", "A real one.",
           "stapler 0.01+0.3", "stapler 0.38+0.35")
    _sound("tools", "effect", "body", "", -24,
           "toolbox tools pick up drop put down bag metal parts scrap loot",
           "a metal toolbox set down, and pieces of scrap", "Real metal in a box.",
           "toolbox 1.87+0.7", "toolbox 5.3+0.8", "toolbox 10.595+0.8", "scrap 0.005+0.7", "toolbox 14.115+0.8")
    _sound("chainsaw", "loop", "machine", "", -24,
           "chainsaw saw forest lumberjack horror cut tree",
           "a chainsaw at work in a forest", "Exactly that.",
           "chainsaw 11+12", "chainsaw 22+13")
    _sound("mower", "loop", "engine", "engine", -26,
           "lawn mower mowing garden grass small engine petrol",
           "a petrol lawn mower standing, and lawn mowing", "Real ones.",
           "mower 4+25", "mowing 10+30")
    _sound("machine", "loop", "machine", "engine", -28,
           "machine generator fan pump air conditioning motor server ventilation",
           "a generator with its fan at a circus", "A real machine that runs evenly.",
           "generator 3+28")
    _sound("fan", "loop", "machine", "engine", -32,
           "fan ventilator air small vent bathroom duct",
           "a bathroom fan", "Exactly that.",
           "fan 0.3+3.2")
    _sound("steam", "effect", "effect", "", -23,
           "steam hiss release pipe valve boiler locomotive steampunk pressure",
           "short bursts of steam", "Recorded steam.",
           "steam-puff 0+0.95", "steam-puff 2.39+1.1", "steam-puff 4.8+0.95", "steam-puff 7.205+0.9", "steam-puff 9.605+0.95")
    _sound("shears", "effect", "body", "", -26,
           "shears scissors cut hedge hair cloth paper garden sheep",
           "big shears opened and closed", "Exactly that.",
           "shears 0.075+0.35", "shears 0.52+0.4", "shears 1+0.3", "shears 1.325+0.33")
    _sound("harvest", "effect", "body", "", -24,
           "harvest crops corn wheat farm pick reap sickle field gather plants",
           "corn stalks bent and broken by hand", "Real crops in somebody's hands; no scythe and no sickle were recorded.",
           "corn-stalks 5.1+0.85 eq=3000:0/9000:-4 fade=0.2", "corn-stalks 6.37+0.95 eq=3000:0/9000:-4 fade=0.2",
           "corn-stalks 0.26+0.95 eq=3000:0/9000:-4 fade=0.2", "corn-stalks 7.55+0.9 eq=3000:0/9000:-4 fade=0.2")
    _sound("leaves", "effect", "body", "", -29,
           "leaves bush rustle hide plant bamboo grass branch move",
           "corn leaves and dry branches moved by hand", "Real plants.",
           "corn-leaf 0+1.95", "branches 0.04+1.25", "corn-stalks 2.47+1 eq=3000:0/9000:-5 fade=0.3",
           "corn-stalks 8.1+1 eq=3000:0/9000:-5 fade=0.3")


def _things() -> None:
    """Small things, water by hand, board games."""
    _sound("glass", "effect", "hit", "death", -18,
           "glass window bottle shatter break smash mirror lamp vase",
           "glass that breaks, with falling pieces", "Real glass; the falling pieces were put together in a studio.",
           "glass-break 0.085+1.05 | glass-rain 0+1.45 db=-7 delay=0.12",
           "glass-break 0.21+0.9 | glass-rain 0.24+1.2 db=-5 delay=0.05",
           "glass-break 0.085+1.05 pitch=0.85 | glass-rain 0+1.45 db=-5 pitch=0.92 delay=0.1")
    _sound("bottle", "effect", "body", "", -26,
           "bottle potion glass flask vial clink drink bar alchemy pick up",
           "glass touched, a bottle opened, a cork put in", "Real bottles.",
           "glass-clink 0+0.65",
           "cork-in 0.14+0.4 | glass-clink 0+0.5 db=-3 delay=0.12",
           "bottle-open 1.29+0.35 | glass-clink 0.13+0.4 db=-8 delay=0.1")
    _sound("drink", "effect", "body", "", -28,
           "drink water potion canteen flask thirst bottle sip refill",
           "a bottle opened and water moving in a wooden canteen",
           "The bottle and the water are real; nobody was recorded swallowing.",
           "bottle-open 3.136+0.3 | canteen 0.6+1.2 db=-3 delay=0.22 fade=0.3",
           "cork-in 0.14+0.35 | canteen 0.86+1.1 db=-1 delay=0.2 fade=0.3",
           "bottle-open 3.82+0.3 | canteen 0.34+1.2 db=-3 delay=0.2 fade=0.3")
    _sound("pots", "effect", "body", "", -24,
           "pot pan kitchen cook cooking dishes plates restaurant chef stir",
           "pots, and plates put into a rack", "Real kitchen things. Frying and boiling were never recorded.",
           "ken-metalPot2 0+0.933", "plates 1.24+1.1", "ken-metalPot3 0+0.903", "plates 0.07+0.95", "ken-metalPot1 0+1.456")
    _sound("tap", "loop", "machine", "", -30,
           "tap sink water wash kitchen bathroom fill",
           "water running into a sink", "Exactly that.",
           "tap 0.35+2.4", "rinse 0.4+2.1")
    _sound("book", "effect", "body", "", -27,
           "book page read map card paper turn diary scroll spell quest",
           "pages of a large book turned, and Kenney's book", "Real paper.",
           "big-book 0.06+0.8", "ken-bookFlip1 0+0.765", "ken-bookFlip2 0+0.426", "big-book 1.39+0.75", "ken-bookFlip3 0+0.227")
    _sound("card", "effect", "body", "", -28,
           "card cards play deal deck solitaire poker trade",
           "a page of a book flicked, short and quick, Kenney's pack", "Stiff paper that moves; no playing card was recorded.",
           "ken-bookFlip3 0+0.227 pitch=1.15", "ken-bookFlip3 0+0.227 pitch=1.3", "ken-bookFlip2 0+0.16 pitch=1.1 fade=0.08")
    _sound("paper", "effect", "body", "", -27,
           "paper crumple letter note package wrap document",
           "a sheet of paper crumpled", "Exactly that.",
           "paper 0.06+1.1", "paper 0.93+1.2", "paper 0.4+0.9")
    _sound("box", "effect", "body", "", -24,
           "cardboard box package parcel delivery push move warehouse shop drop",
           "a big cardboard box pushed and dropped", "Exactly that.",
           "box-hit 0.01+0.6",
           "box-slide 0+1.8",
           "box-slide 1.84+0.55 | box-hit 0.01+0.5 db=-2")
    _sound("drag", "effect", "machine", "", -22,
           "drag push pull heavy furniture desk crate table statue puzzle move block barricade",
           "a school desk pushed over the floor", "Exactly that.",
           "desk 0.53+1.5 eq=150:0/211:-6/300:0 fade=0.3", "desk 2.2+1.4 eq=150:0/211:-6/300:0 fade=0.3",
           "desk 0.53+1.5 pitch=0.85 eq=130:0/176:-6/250:0/355:-5/500:0 fade=0.3")
    _sound("write", "effect", "body", "", -30,
           "write pen marker board draw school note sign",
           "a marker on a white board", "Exactly that.",
           "marker 0.17+1.6", "marker 1.82+0.85", "marker 2.3+1.4")
    _sound("coin", "effect", "body", "", -26,
           "coin gold money buy sell purchase cash shop loot treasure reward",
           "coins in a hand and coins that fall", "Real coins, from two packs.",
           "ken-handleCoins 0+0.842", "ken-handleCoins2 0+0.334", "rpg-coin2 0.22+0.7 eq=6000:0/12000:-5",
           "ken-handleCoins 0+0.842 pitch=0.94")
    _sound("pickup", "effect", "body", "", -28,
           "pickup pick up collect item loot take grab inventory supply crate equipment",
           "small leather things and cloth taken in the hand", "Real things picked up; no melody and no beep.",
           "ken-handleSmallLeather2 0+0.303 | rpg-cloth 0+0.4 db=-5",
           "ken-handleSmallLeather 0+0.334 | ken-cloth2 0+0.411 db=-4",
           "ken-beltHandle2 0+0.473 | rpg-cloth 0+0.4 db=-6 pitch=1.08",
           "ken-dropLeather 0+0.411 | ken-cloth4 0+0.38 db=-4")
    _sound("drop-weapon", "effect", "machine", "", -22,
           "drop weapon axe sword falls metal ground throw down dropped tool",
           "a one-handed axe dropped on the ground", "Exactly that, four times.",
           "axe-drop 2.48+0.6", "axe-drop 7.265+0.6", "axe-drop 12.08+0.65", "axe-drop 16.75+0.65")
    _sound("clock", "effect", "machine", "", -30,
           "clock tick timer countdown time watch",
           "the ticks of a clock in a room", "A real clock.",
           "clock-tick 0+0.6", "clock-tick 1.175+0.6", "clock-tick 2.385+0.6", "clock-tick 3.585+0.6")
    _sound("clock-strike", "effect", "machine", "", -24,
           "clock strikes hour midnight grandfather church tower haunted mansion bell time",
           "an antique clock that strikes", "A real old clock with its long ring. It strikes seven times.",
           "clock-strike 1.65+14", "clock-strike 7.82+6")
    _sound("bell", "effect", "machine", "call", -26,
           "bell hand bell shop school reception ship door service",
           "a small metal bell shaken by hand", "A hand bell, no church bell.",
           "hand-bell 0.295+3.5 pitch=0.94 eq=900:0/1154:-6/1500:0/5000:0/12000:-6", "hand-bell 0.295+3.5 eq=5000:0/12000:-6")
    _sound("gong", "effect", "machine", "", -20,
           "gong temple monk asia japan china ceremony round",
           "a gong", "A real gong, from a pack for films.",
           "gong 0.1+6.2")
    _sound("dice", "effect", "body", "", -24,
           "dice roll die board game chance gamble casino",
           "dice on a table", "Exactly that.",
           "dice 0.13+0.6",
           "dice 2.36+0.4",
           "dice 0.25+0.45 | dice 2.36+0.35 db=0 delay=0.3")
    _sound("piece", "effect", "body", "", -25,
           "chess piece move place board game token figure pawn checkers tile",
           "chess pieces, pawns and wooden letter tiles on a board", "Exactly that.",
           "chess 0.04+0.25", "chess 0.895+0.25", "chess 0.895+0.25 pitch=0.92", "tiles 0.245+0.3", "pawns 0.265+0.4")
    _sound("scrape", "effect", "machine", "", -25,
           "scrape metal blade floor drag sharpen squeal horror",
           "a blade drawn slowly over metal", "Real metal.",
           "blade-scrape 0.33+0.75", "blade-scrape 9.7+0.8", "blade-scrape 14.43+0.65", "blade-scrape 21.605+0.75")
    _sound("whoosh", "effect", "swing", "", -24,
           "whoosh swoosh dash dodge roll fly by swing throw quick fast glide",
           "a science fiction whoosh made for games, and two air swings", "A whoosh is always made. This one is for our time and for later ones.",
           "whoosh-fast 0.12+1.3 fade=0.5", "whoosh-fast 0.12+1.3 pitch=1.2 fade=0.5", "whoosh-fast 0.12+1.4 pitch=0.88 fade=0.6",
           "rpg-swing 0+0.225", "rpg-swing3 0+0.134")
    _sound("whoosh/plain", "effect", "swing", "", -25,
           "whoosh swoosh dash dodge roll swing throw quick fast",
           "things swung through the air, from a role-play sound pack", "Plain air, nothing electronic in it.",
           "rpg-swing 0+0.225 pitch=0.8", "rpg-swing2 0+0.142 pitch=0.62", "rpg-swing3 0+0.134 pitch=0.6", "rpg-swing 0+0.225 pitch=0.68")
    _sound("swing", "effect", "swing", "attack", -23,
           "swing bat club stick staff pipe crowbar mace hammer wrench melee miss air",
           "things swung through the air, from a role-play sound pack", "The swing only: the hit is a sound of its own.",
           "rpg-swing 0+0.225 pitch=0.9", "rpg-swing2 0+0.142 pitch=0.75", "rpg-swing3 0+0.134 pitch=0.7", "rpg-swing 0+0.225 pitch=0.76")
    _sound("splash", "effect", "effect", "", -21,
           "splash water falls into dive wade fish pond pool swim jump",
           "things pushed into water, and stones moved in water", "Real water.",
           "water-in 0.17+1.6 fade=0.4",
           "rocks-water 0.06+0.75 fade=0.2 | water-in 0.17+1.2 db=-6",
           "rocks-water 0.7+0.5 fade=0.2 | soft-water 9.35+1 db=-3",
           "water-in 0.99+0.8 fade=0.3 | rocks-water 0.06+0.3 db=-3 pitch=0.85")
    _sound("swim", "effect", "body", "step", -27,
           "swim swimming swims diver water wade fish boat oar row paddle",
           "water moved softly by hand", "Real water in slow strokes; no swimmer was recorded.",
           "soft-water 0.2+2.4 fade=0.5", "soft-water 5+2 fade=0.5", "soft-water 9.05+2.1 fade=0.5", "soft-water 13+2.3 fade=0.5")
    _sound("drip", "effect", "body", "", -32,
           "drip drop water cave leak sewer tap",
           "single drops of water", "One is recorded, one is made for caves by the same studio.",
           "drip 0+0.14", "drip-cave 0+1.6 fade=0.6", "drip 0+0.14 pitch=0.88")
    _sound("drain", "effect", "body", "", -27,
           "drain gurgle sewer sink toilet pipe bath",
           "water running out of a pipe, and a toilet", "Exactly that.",
           "drain 0.17+2.4 fade=0.6", "drain 2.55+1.4 fade=0.4", "flush 0.29+5 fade=2")


def _weapons() -> None:
    """Blades, shields, bows."""
    _sound("sword", "effect", "swing", "attack", -23,
           "sword blade slash axe swing melee katana dagger knife spear cutlass saber sabre machete fight",
           "a knife drawn quickly through the air, Kenney's pack, with an air swing",
           "A real blade. The swing only: the hit is a sound of its own.",
           "rpg-swing 0+0.225 | ken-knifeSlice 0.06+0.5 db=-2 delay=0.02",
           "rpg-swing2 0+0.142 pitch=0.9 | ken-knifeSlice2 0+0.55 db=-2 delay=0.03",
           "rpg-swing3 0+0.134 pitch=0.85 | ken-knifeSlice 0.06+0.5 db=-2 pitch=0.92 delay=0.03",
           "rpg-swing 0+0.225 pitch=0.85 | ken-knifeSlice2 0+0.55 db=-2 pitch=1.06 delay=0.02")
    _sound("blade-hit", "effect", "hit", "hit", -19,
           "blade cut stab wound axe sword hits body flesh knife spear arrow hits person animal",
           "a two-handed axe in flesh (meat)", "Recorded for games as exactly that.",
           "axe-flesh 0.01+0.55", "axe-flesh 2.425+0.8 fade=0.25", "axe-flesh 4.82+0.9 fade=0.3", "axe-flesh 7.225+0.8 fade=0.25",
           "axe-flesh 9.62+0.75 fade=0.25")
    _sound("shield", "effect", "hit", "hit", -18,
           "shield block parry clash armour plate sword hits metal knight clang",
           "a weapon on a metal shield", "Recorded for games as exactly that.",
           "shield 0.005+0.95", "shield 2.41+0.95", "shield 4.805+0.95 eq=1900:0/2525:-10/3300:0", "shield 7.325+0.8",
           "shield 9.695+0.85")
    _sound("draw-sword", "effect", "body", "", -26,
           "draw sword unsheathe sheath blade equip ready katana knife",
           "a sword drawn from its sheath", "The files are named so.",
           "rpg-sword-unsheathe 0+0.42", "rpg-sword-unsheathe2 0+0.36", "rpg-sword-unsheathe3 0+0.45",
           "rpg-sword-unsheathe4 0+0.45")
    _sound("draw-knife", "effect", "body", "", -28,
           "draw knife dagger small blade sheath stealth",
           "a knife drawn, Kenney's pack", "Exactly that.",
           "ken-drawKnife1 0+0.396", "ken-drawKnife2 0+0.442", "ken-drawKnife3 0+0.473")
    _sound("bow", "effect", "swing", "attack", -22,
           "bow arrow archer shoot crossbow hunter elf longbow",
           "a bow shot made for magic games", "A sound studio made it; it is no recording of a bow, that is missing.",
           "kfw-Earth_Shooting_NoReverb_02 0.01+0.3 | ken-cloth4 0+0.38 db=-14",
           "kfw-Earth_Shooting_NoReverb_03 0.01+0.33",
           "kfw-Shooting_Wind_Arrow_NoReverb_02 0+0.55 fade=0.25",
           "kfw-Shooting_Wind_Arrow_NoReverb_03 0+0.6 fade=0.25", style="fantasy")
    _sound("bow-draw", "effect", "body", "", -29,
           "draw bow pull string bend aim archer crossbow load ready",
           "a bow that creaks as it is pulled, from a pack of magic weapons",
           "A sound studio made it for magic games; it is no recording of a plain bow.",
           "kfw-Magical_Bow_PullBack_01 0.3+0.98 fade=0.1", "kfw-Magical_Bow_PullBack_02 0.4+0.95 fade=0.1", style="fantasy")
    _sound("arrow-by", "effect", "swing", "", -25,
           "arrow flies past spear throw dart bolt projectile stone",
           "an arrow flying past, made for magic games", "A sound studio made it for exactly that.",
           "kfw-Earth_Arrow_Whoosh_02 0+0.36 fade=0.08", "kfw-Earth_Arrow_Whoosh_03 0+0.5 fade=0.1",
           "kfw-Earth_Arrow_Whoosh_01 0+0.5 fade=0.1", "kfw-Wind_Arrow_Whoosh_01 0+0.8 fade=0.4", style="fantasy")
    _sound("magic-sword", "effect", "magic", "attack", -18,
           "magic sword enchanted blade rune glowing legendary weapon",
           "strikes of a magic sword, made for games", "Magic exists in no recording; made for this.",
           "kfw-Magic_Sword_Attack_01 0.35+1.9 fade=0.8", "kfw-Magic_Sword_Attack_02 0.34+2 fade=0.9",
           "kfw-Magic_Sword_Attack_03 0+1.8 fade=0.8", style="fantasy")


def _magic() -> None:
    """Magic: made for games, because no recording of it can exist."""
    _sound("magic", "effect", "magic", "attack", -19,
           "magic spell cast wizard arcane sorcery enchant wand staff power",
           "spells of ice and lightning that grow, made for games", "Magic exists in no recording; made for this.",
           "kel-Ice_Magic_Buff_01 0+3.542", "kel-Lighting_Magic_Buff_01 0+2.818", "kel-Ice_Magic_Buff_02 0+2.92",
           "kel-Lighting_Magic_Buff_02 0+2.953", style="fantasy")
    _sound("heal", "effect", "magic", "", -22,
           "heal heals bless restore health potion cure buff shield priest angel",
           "a water spell that helps, made for games", "Magic exists in no recording; made for this.",
           "kel-Water_Magic_Buff_01 0+1.472", "kel-Water_Magic_Buff_02 0+1.792", "kel-Water_Magic_Buff_03 0+1.397", style="fantasy")
    _sound("portal", "effect", "magic", "", -20,
           "portal teleport warp vortex gate dimension summon appear spawn",
           "a vortex and a spell that wakes the dead, made for games", "Magic exists in no recording; made for this.",
           "vortex 0+4.6 fade=1", "kel-Dark_Resurrection 0+2.528", style="fantasy")
    _sound("portal/scifi", "effect", "magic", "", -20,
           "portal teleport warp vortex gate dimension beam appear spawn",
           "a vortex and a slow air whoosh, made for games", "No recording exists; made for this.",
           "vortex 0+4.6 fade=1", "whoosh-slow 0.82+3 fade=1", style="scifi")
    _sound("dark-aura", "loop", "magic", "engine", -32,
           "aura glow dark magic curse altar crystal hum rune",
           "the hum of dark magic, made for games", "Magic exists in no recording; made for this.",
           "kel-Dark_Aura_Loop 0+16", style="fantasy")
    _sound("lightning-aura", "loop", "magic", "engine", -32,
           "lightning aura electric field shield storm crackle",
           "crackling lightning around a body, made for games", "Magic exists in no recording; made for this.",
           "kel-Lighting_Aura_loop 0+4.2", style="fantasy")
    _sound("poison", "loop", "magic", "engine", -31,
           "poison cloud gas swamp acid pool toxic slime trap",
           "a bubbling cloud of poison, made for games", "Magic exists in no recording; made for this.",
           "kel-Poison_Aura_Loop 0+4.99 pitch=0.96", style="fantasy")


def _animals() -> None:
    """Animals: only the real animal."""
    _sound("horse", "voice", "animal", "call", -23,
           "horse pony stallion mare cavalry mount snort foal",
           "a mare that snorts", "Exactly that animal. A neigh was never recorded.",
           "horse-snort-b 0+0.86", "horse-snort-a 0+0.72", "horse-snort-b 0+0.86 pitch=0.94")
    _sound("pig", "voice", "animal", "call", -21,
           "pig boar piglet sow farm hog",
           "a pig that squeals and grunts", "Exactly that animal. One recording at two speeds.",
           "pig 0.18+1.3", "pig 0.18+1.3 pitch=0.9")
    _sound("chick", "voice", "animal", "call", -24,
           "chick chicks baby bird farm coop",
           "chicks", "Exactly that animal. A grown hen was never recorded.",
           "chicks 0.2+1.6 fade=0.3", "chicks 2.66+1.5 fade=0.3", "chicks 4.72+1.4 fade=0.3", "chicks 7.2+1.6 fade=0.3")
    _sound("rooster", "voice", "animal", "call", -21,
           "rooster cock cockerel morning farm village dawn",
           "a rooster that crows", "Exactly that animal.",
           "rooster 0.08+2.35", "rooster 0.08+2.35 pitch=0.95")
    _sound("goose", "voice", "animal", "call", -22,
           "goose geese gander farm pond",
           "geese, old and young", "Exactly that animal. A duck was never recorded.",
           "geese 0.52+2.2 fade=0.3", "geese 2.6+1.8 fade=0.3", "geese 6.32+2.2 fade=0.3")
    _sound("cat", "voice", "animal", "call", -23,
           "cat kitten meow pet",
           "a cat that miaows", "Exactly that animal.",
           "cat 0.09+1.02", "cat 1.35+0.72", "cat 2.245+1.1")
    _sound("bird", "voice", "animal", "call", -25,
           "bird songbird sparrow singing park garden finch robin",
           "a small bird singing in Spain, and a coal tit", "Real birds.",
           "songbird 0.71+0.86", "songbird 3.94+1.05", "coal-tit 0.6+2.1 eq=300:-14/1500:0", "coal-tit 8.6+2.3 eq=300:-14/1500:0",
           "songbird 7.14+1.1")
    _sound("hawk", "voice", "animal", "call", -23,
           "hawk eagle falcon kite buzzard bird of prey condor vulture",
           "a red kite", "A real bird of prey.",
           "red-kite 0.13+1.95", "red-kite 5.4+1.75", "red-kite 9.2+1.9", "red-kite 15.26+1.7", "red-kite 17.87+2.1")
    _sound("owl", "voice", "animal", "call", -25,
           "owl night forest tawny",
           "tawny owls in a night forest", "Exactly that animal.",
           "owls 7.27+1.7 eq=200:-16/400:0 fade=0.4", "owls 10.63+1.2 eq=200:-16/400:0 fade=0.4",
           "owls 13.87+1.4 eq=200:-16/400:0 fade=0.4")
    _sound("woodpecker", "voice", "animal", "call", -25,
           "woodpecker forest bird green yaffle",
           "green woodpeckers calling, far away", "The call of the bird. Its hammering was never recorded.",
           "woodpecker 2.75+1.75", "woodpecker 7.47+0.75", "woodpecker 10.6+0.95", "woodpecker 14.22+0.6")


def _monsters() -> None:
    """Monsters: made for games, because no recording of them can exist."""
    _sound("growl", "voice", "animal", "call", -23,
           "growl monster beast creature werewolf raptor alien demon",
           "a monster, made for games by a sound studio", "No monster can be recorded; made for this.",
           "k1-Growl_01 0+1.512", "k1-Growl_02 0+1.587", "k1-Growl_03 0+1.127", "k1-Growl_05 0+1.841", "k1-Growl_04 0+1.271")
    _sound("roar", "voice", "animal", "attack", -18,
           "roar monster beast attack rage werewolf raptor demon",
           "a monster, made for games by a sound studio", "No monster can be recorded; made for this.",
           "k1-Long_Roar_01 0+1.1 | k2-Shout_02 0.1+1.4 db=-7 eq=300:0/800:-24",
           "k1-Long_Roar_02 0+1.08 | k2-Shout_03 0.1+1.4 db=-7 eq=300:0/800:-24",
           "k1-Long_Roar_03 0+1.3 | k2-Shout_05 0.1+1.5 db=-7 eq=300:0/800:-24",
           "k1-Short_Roar_02 0+0.624 | k2-Shout_04 0.08+0.9 db=-6 eq=300:0/800:-24 fade=0.3")
    _sound("beast-attack", "voice", "animal", "attack", -20,
           "monster beast attack claws quick leap creature",
           "a monster, made for games by a sound studio", "No monster can be recorded; made for this.",
           "k1-Attack_Quick_02 0+0.638", "k1-Attack_Normal_01 0+0.98", "k1-Attack_Quick_03 0+0.686", "k1-Attack_Normal_02 0+1")
    _sound("bite", "effect", "animal", "attack", -21,
           "bite claw maul jaws teeth monster beast zombie",
           "a monster, made for games by a sound studio", "No monster can be recorded; made for this.",
           "k1-Bite_01 0+1.287", "k1-Bite_02 0+1.392", "k1-Bite_03 0+1.189")
    _sound("beast-hurt", "voice", "animal", "hurt", -20,
           "monster beast hurt wounded creature",
           "a monster, made for games by a sound studio", "No monster can be recorded; made for this.",
           "k1-Recieve_Attack_Quick_01 0+0.748", "k1-Recieve_Attack_Quick_04 0+0.551", "k1-Recieve_Attack_Medium_01 0+0.727",
           "k1-Recieve_Attack_Medium_02 0+0.813", "k1-Recieve_Attack_Medium_04 0+0.913")
    _sound("beast-death", "voice", "animal", "death", -19,
           "monster beast death dies creature",
           "a monster, made for games by a sound studio", "No monster can be recorded; made for this.",
           "k1-Death_01 0+1.143", "k1-Death_02 0+1.049", "k1-Death_03 0+2.757")
    _sound("beast-eat", "loop", "animal", "", -30,
           "monster eats eating chews feeds zombie beast devour",
           "a monster, made for games by a sound studio", "No monster can be recorded; made for this.",
           "k1-Eating_Loop 0+9.996", "k2-Eating_Loop 0+6.07")
    _sound("beast-breath", "loop", "animal", "engine", -31,
           "monster breathes breathing sleeps near lurks beast behind you",
           "a monster, made for games by a sound studio", "No monster can be recorded; made for this.",
           "k1-Slow_Breathing_Loop 0+9.43", "k2-SlowBreathing_01 0+6.05")
    _sound("screech", "voice", "animal", "call", -20,
           "screech scream shriek alien harpy pterodactyl monster zombie infected",
           "a monster, made for games by a sound studio", "No monster can be recorded; made for this.",
           "k1-Scream_01 0+1.632", "k1-Scream_03 0+1.088", "k1-Danger_01 0+1.328", "k1-Danger_04 0+1.665")
    _sound("small-creature", "voice", "animal", "call", -24,
           "small friendly creature pet alien baby cute imp fairy",
           "a monster, made for games by a sound studio", "No monster can be recorded; made for this.",
           "k1-Friendship_Call_01 0+0.75", "k1-Friendship_Call_02 0+1.051", "k1-Friendship_Call_03 0+0.864",
           "k1-Friendship_Call_04 0+1.022")
    _sound("giant-growl", "voice", "animal", "call", -22,
           "giant ogre troll boss deep growl titan golem kraken",
           "a monster, made for games by a sound studio", "No monster can be recorded; made for this.",
           "k2-DeepLowGrowl_01 0.15+3", "k2-DeepLowGrowl_02 0+3.656", "k2-DeepLowGrowl_03 0+4.544", "k2-Low-Growl_04 0.05+4")
    _sound("giant-attack", "voice", "animal", "attack", -17,
           "giant ogre troll boss attack shout titan golem",
           "a monster, made for games by a sound studio", "No monster can be recorded; made for this.",
           "k2-Attack_MediumInstensity_01 0+1.176", "k2-Attack_MediumInstensity_02 0+1.417", "k2-Attack_HighInstensity_01 0+1.996",
           "k2-Attack_HighInstensity_03 0+2.246")
    _sound("giant-hurt", "voice", "animal", "hurt", -18,
           "giant ogre troll boss hurt titan golem",
           "a monster, made for games by a sound studio", "No monster can be recorded; made for this.",
           "k2-RecieveAttack_HighIntensity_03 0+1.544", "k2-RecieveAttack_HighIntensity_04 0+1.665",
           "k2-RecieveAttack_NormalIntensity_03 0+1.683", "k2-RecieveAttack_NormalIntensity_05 0+1.913")
    _sound("giant-death", "voice", "animal", "death", -16,
           "giant ogre troll boss death dies titan golem",
           "a monster, made for games by a sound studio", "No monster can be recorded; made for this.",
           "k2-Death_01 0+1.764", "k2-Death_04 0+2.257", "k2-Death_02 0+2.429", "k2-RecieveAttack_HighIntensity_02 0+2.357")
    _sound("dragon", "voice", "animal", "attack", -15,
           "dragon wyvern drake roar shout fire boss dinosaur",
           "a monster, made for games by a sound studio", "No monster can be recorded; made for this.",
           "k2-DragonShout_01 0+2.405 | k2-DeepLowGrowl_01 0.15+2.2 db=-7",
           "k2-DragonShout_02 0+2.475 | k2-DeepLowGrowl_03 0.1+2.3 db=-7",
           "k2-DragonShout_04 0+2.4 | k2-DeepLowGrowl_02 0.1+2.2 db=-7",
           "k2-DragonShout_05 0+2.259 | k2-AgressiveShout_02 0+2.3 db=-6")
    _sound("wings", "loop", "animal", "engine", -26,
           "wings flap fly dragon wyvern griffin giant bird",
           "a monster, made for games by a sound studio", "No monster can be recorded; made for this.",
           "k2-Movement_Flying_Loop_01 0+6.95", "k2-Movement_Flying_Loop_02 0+4")
    _sound("zombie", "voice", "animal", "call", -23,
           "zombie undead ghoul mutant moan groan walking dead infected",
           "a groaning monster, from a role-play sound pack", "No monster can be recorded; made for this.",
           "rpg-mnstr5 0+0.88", "rpg-mnstr14 0+0.86", "rpg-mnstr11 0+0.746", "rpg-mnstr7 0+0.6", "rpg-mnstr9 0+0.749")
    _sound("ghost", "voice", "animal", "call", -23,
           "ghost spirit wraith skeleton shade phantom banshee haunted",
           "a ghost, from a role-play sound pack", "No monster can be recorded; made for this.",
           "rpg-shade7 0+1.15", "rpg-shade8 0+1.5", "rpg-shade9 0+1.45", "rpg-shade12 0+1.25", "rpg-shade6 0+1.05")
    _sound("goblin", "voice", "animal", "call", -22,
           "goblin orc imp ogre kobold troll small brute",
           "an ogre and a giant, from a role-play sound pack", "No monster can be recorded; made for this.",
           "rpg-ogre1 0+0.38", "rpg-ogre2 0+0.585", "rpg-ogre4 0+0.574", "rpg-giant1 0+0.58", "rpg-giant3 0+0.57")
    _sound("slime", "effect", "animal", "step", -25,
           "slime blob jelly ooze goo snail worm",
           "wet slime, from a role-play sound pack", "No monster can be recorded; made for this.",
           "rpg-slime8 0+0.55", "rpg-slime9 0+0.486", "rpg-slime6 0+0.38", "rpg-slime5 0+0.276", "rpg-slime10 0+0.3")
    _sound("bug-monster", "effect", "animal", "call", -25,
           "giant spider insect monster bug scorpion ant alien crawler",
           "a small monster snapping, from a role-play sound pack", "Made for this. Real insects near by were never recorded.",
           "rpg-bite-small 0+0.379", "rpg-bite-small2 0+0.32", "rpg-bite-small3 0+0.48")


def _loops() -> None:
    """Fire, water, weather, trains, boats."""
    _sound("fire", "loop", "fire", "engine", -27,
           "fire campfire burning flames hearth torch fireplace stove burn wreck house",
           "wood burning in a stove, and the same recording an octave lower as its body",
           "Real fire, but a small one in a stove; no big fire was recorded.",
           "stove-fire 0+14 db=-3 | stove-fire 0+14 db=2 pitch=0.5 eq=2500:0/6000:-10 width=1.2",
           "stove-fire 0.3+13.5 db=-3 pitch=0.94 | stove-fire 0+14 db=2 pitch=0.45 eq=2500:0/6000:-10 width=1.2")
    _sound("water", "loop", "weather", "engine", -30,
           "water stream fountain flowing brook waterfall spring creek",
           "small streams, near", "Real running water.",
           "brook 15+20", "creek 5+20", "stream-strong 0.5+20")
    _sound("wind", "loop", "weather", "weather", -33,
           "wind windy breeze storm gust hill mountain plain",
           "wind in trees and in an open field", "Real wind.",
           "wind-aspen 4+26", "wind-cherry 16+24", "wind-forest 10+26")
    _sound("wind-howl", "loop", "weather", "weather", -32,
           "howling wind storm empty street ruin tower winter cold blizzard",
           "wind that howls round concrete", "Real wind at a building; no snowstorm was recorded.",
           "wind-howl 14+28")
    _sound("freefall", "loop", "weather", "engine", -25,
           "skydive freefall falling parachute wingsuit jump plane air rushing",
           "the air around a skydiver who falls", "Exactly that, recorded on his chest.",
           "freefall 24+26")
    _sound("rain", "loop", "weather", "weather", -30,
           "rain storm wet weather monsoon",
           "rain on trees and fields at night, rain on leaves, and heavy rain", "Real rain.",
           "rain-night 6+26", "rain-leaves 3+26", "rain-heavy 9+26")
    _sound("rain-roof", "loop", "weather", "weather", -31,
           "rain gutter roof house shelter window drips pipe",
           "rain that runs through a gutter", "Real rain at a house.",
           "rain-gutter 7+26")
    _sound("thunder", "effect", "effect", "weather", -20,
           "thunder storm lightning strike weather",
           "thunder of real storms, with some rain", "Real thunder, far away. No lightning that strikes near by was recorded.",
           "thunder-a 75.1+9 eq=400:0/2500:-10 fade=3", "thunder-a 2+9 eq=400:0/2500:-10 fade=3",
           "thunder-a 39.8+7 eq=400:0/2500:-10 fade=3", "thunder-b 23.2+8 eq=400:0/2500:-10 fade=3")
    _sound("train", "loop", "engine", "engine", -27,
           "train subway metro railway wagon locomotive rail",
           "inside a British train, and the London Underground", "Real trains, heard from inside.",
           "train-in-a 20+28", "train-in-b 30+28", "metro 4+26")
    _sound("escalator", "loop", "machine", "engine", -31,
           "escalator moving stairs conveyor belt elevator lift shaft",
           "an escalator in an underground station", "Exactly that.",
           "escalator 35+26")
    _sound("tram", "effect", "engine", "", -22,
           "tram streetcar passes street car rail city",
           "a tram that passes", "Exactly that.",
           "tram 0+12 fade=3")
    _sound("train-whistle", "effect", "machine", "call", -21,
           "train whistle locomotive steam engine station arrives leaves western",
           "the whistle of a model steam engine, made lower",
           "The whistle is real, the size is not: it was slowed down by the people who recorded it.",
           "steam-whistle 1.8+5 eq=450:0/635:-9/900:0 fade=1.5", "steam-whistle 12+5 eq=450:0/635:-9/900:0 fade=1.5")
    _sound("steam-engine", "loop", "engine", "engine", -26,
           "steam engine locomotive steampunk piston paddle steamer factory old train",
           "a model steam engine at work, and the same made slower and lower", "A real steam engine, but a small one.",
           "steam-slow 120+24", "steam-model 20+24")
    _sound("sail", "loop", "bed", "engine", -32,
           "sail ship boat wood creak mast rope galleon pirate deck sea",
           "the inside of a yacht in a marina: ropes, wood and water", "A real sailing boat at its mooring.",
           "yacht-cabin 6+30", "marina 16+28")
    _sound("rope", "effect", "body", "", -27,
           "rope pull winch climb anchor sail crane tie",
           "a rope pulled through a metal ring", "Exactly that.",
           "ropes 0.14+1.2 fade=0.2", "ropes 2.39+1.2 fade=0.2")
    _sound("hull", "loop", "bed", "engine", -32,
           "hull boat water waves deck rowing raft fishing ship",
           "water that knocks on the hull of a boat", "Exactly that.",
           "hull 1+26 pan=-0.7 | hull 60+26 pan=0.7")


def _places() -> None:
    """Places."""
    _sound("forest", "ambience", "bed", "ambience", -34,
           "forest wood trees day birds nature hike camp park",
           "the edge of a forest and a forest at noon, birds", "Recorded in the real place.",
           "forest-edge 12+28 eq=60:-8/200:0", "forest-noon 0+28 eq=60:-8/200:0", "forest-edge 45+28 eq=60:-8/200:0")
    _sound("birch-forest", "ambience", "bed", "ambience", -34,
           "birch forest spring morning birds north russia sweden finland",
           "a birch forest in the morning, birds", "Recorded in the real place.",
           "birch-morning 13+28 eq=60:-8/200:0")
    _sound("night-forest", "ambience", "bed", "ambience", -34,
           "night forest dark camp owl crickets horror woods",
           "a forest at night, with owls far away", "Recorded in the real place.",
           "owls 9+22 eq=60:-10/200:0 | night-trees 7+28 db=-6 eq=40:-14/120:-6/300:0",
           "night-trees 7+30 eq=40:-14/120:-6/300:0")
    _sound("farm", "ambience", "bed", "ambience", -34,
           "farm village countryside rural barn pasture",
           "the wind over a field, and far away a rooster and geese", "Real places and real animals, put together.",
           "wheat 4+58 | rooster 0.08+2.35 db=-15 eq=300:-12/900:0/2500:-4/6000:-18 delay=12 | "
           "geese 0.52+2.6 db=-19 eq=300:-12/900:0/2500:-6/6000:-20 delay=37 fade=0.6",
           "pasture 13+30")
    _sound("field", "ambience", "bed", "ambience", -34,
           "field meadow plain grass open steppe battlefield prairie savanna",
           "a wheat field and an open plain in the wind", "Recorded in the real place.",
           "wheat 16+28 eq=50:-10/200:0", "open-plain 5+28 eq=50:-14/160:-4/300:0")
    _sound("meadow-heat", "ambience", "bed", "ambience", -34,
           "summer hot dry mediterranean heat cicadas insects field noon africa",
           "cicadas in summer heat", "Recorded in the real place.",
           "cicadas 16+28")
    _sound("cornfield", "ambience", "bed", "ambience", -34,
           "corn field farm harvest maze horror scarecrow",
           "wind in a field of corn", "Recorded in the real place.",
           "corn-wind 16+28 | wheat 16+28 db=-8")
    _sound("desert", "ambience", "bed", "ambience", -35,
           "desert dune sand dry canyon western wasteland mars empty",
           "wind over open land", "Real wind, but not from a desert: no desert was recorded.",
           "open-plain 5+28 eq=60:-12/250:0 | wind-howl 14+28 db=-9",
           "wind-cherry 16+24 eq=1500:0/6000:-9 | wind-howl 14+28 db=-6")
    _sound("wind-snow", "ambience", "bed", "ambience", -34,
           "snow ice winter arctic mountain glacier frozen alps cold",
           "wind that howls round concrete, and wind in bare trees", "Real wind, but no snow in it: no snowy place was recorded.",
           "wind-howl 14+28 | wind-forest 10+28 db=-6 eq=1500:0/6000:-8",
           "wind-howl 14+28 pitch=0.9")
    _sound("city", "ambience", "bed", "ambience", -34,
           "city street traffic downtown urban cars crowd",
           "a big city from above, and a street", "Recorded in the real place.",
           "city-a 16+28", "city-b 16+28", "wet-street 0+28")
    _sound("night-city", "ambience", "bed", "ambience", -34,
           "night city street empty suburb neon rain police detective",
           "Rome late at night, and a suburb at night", "Recorded in the real place.",
           "rome-night 9+28", "suburb-night 11+28 eq=40:-16/100:-8/250:0")
    _sound("suburb", "ambience", "bed", "ambience", -34,
           "suburb neighbourhood street houses garden school home day",
           "a suburb by day", "Recorded in the real place.",
           "suburb-day 0+28", "suburb-roll 0+28")
    _sound("town-square", "ambience", "bed", "ambience", -34,
           "town square market village medieval people tavern street fair plaza",
           "a square in Spain with people", "The real place, of our time: people talk, nothing in it is medieval.",
           "spanish-square 14+28")
    _sound("motorway", "ambience", "bed", "ambience", -34,
           "motorway highway road traffic cars trucks bridge",
           "a motorway, near and at night", "Recorded in the real place.",
           "motorway-night 10+28",
           "motorway 2+28 pan=-0.7 | motorway 31+28 pan=0.7")
    _sound("train-station", "ambience", "bed", "ambience", -34,
           "train station platform railway terminal hall travel",
           "railway stations with people and announcements far away", "Recorded in the real place.",
           "station-a 8+28", "station-b 16+28", "station-hall 0+28")
    _sound("subway-station", "ambience", "bed", "ambience", -34,
           "subway metro underground platform tunnel",
           "an underground station", "Recorded in the real place.",
           "underground 13+28", "subway-crowd 3+28")
    _sound("harbour", "ambience", "bed", "ambience", -34,
           "harbour port dock ships pier quay container crane",
           "the port of Dover, and a port with boats", "Recorded in the real place.",
           "dover 0+28", "port-boats 16+28")
    _sound("sea", "ambience", "bed", "ambience", -31,
           "sea ocean beach coast waves shore island surf",
           "waves on a rocky shore", "Recorded in the real place.",
           "surf 10+40", "surf 70+40")
    _sound("lake", "ambience", "bed", "ambience", -34,
           "lake pond shore calm fishing water rowing",
           "small waves of a lake", "Recorded in the real place.",
           "lake 3+28")
    _sound("river", "ambience", "bed", "ambience", -33,
           "river stream water bridge valley raft",
           "a river, wide and calm", "Recorded in the real place.",
           "river 13+28", "river-calm 4+28", "creek-small 8+28")
    _sound("underwater", "ambience", "bed", "ambience", -33,
           "underwater dive submarine sea deep ocean fish diving",
           "bubbles and water, recorded under water", "Recorded in the real place.",
           "bubbles 12+28")
    _sound("cave", "ambience", "bed", "ambience", -35,
           "cave cavern mine tunnel dungeon grotto drip underground",
           "drops in a cave, made for games, with a quiet cellar under them", "The drops are made in a studio; the cellar is real.",
           "cave-drips 0+21 | basement 0+28 db=-15 eq=40:-14/120:-6/300:0/3000:0/8000:-20")
    _sound("ruins", "ambience", "bed", "ambience", -35,
           "ruins bombed empty house war destroyed abandoned broken rubble",
           "a quiet cellar and wind at a building", "Real rooms and real wind, put together.",
           "basement 0+28 db=-3 eq=40:-14/120:-6/300:0/3000:0/8000:-20 | wind-howl 14+28",
           "quiet-room 9+28 db=-3 eq=40:-14/120:-6/300:0 | wind-howl 14+28 pitch=0.93")
    _sound("building-site", "ambience", "bed", "ambience", -32,
           "construction site building crane workers road works",
           "a building site", "Recorded in the real place.",
           "building-site 16+28", "building-site-b 12+28")
    _sound("factory", "ambience", "bed", "ambience", -31,
           "factory industrial plant machines assembly line warehouse steel",
           "a steelworks and a generator", "Recorded in the real place.",
           "steelworks 0+28 width=1.5",
           "steelworks 0+28 db=-3 width=1.5 | generator 3+28 db=-6")
    _sound("steam-factory", "ambience", "bed", "ambience", -31,
           "steam factory steampunk boiler pipes victorian engine room ship",
           "a steam factory, put together by a sound studio", "Made from recordings of steam and machines.",
           "steam-hall 8+27 width=1.4")
    _sound("office", "ambience", "bed", "ambience", -36,
           "office computers keyboard control room bunker server command post",
           "offices with quiet machines and people", "Recorded in the real place.",
           "office 4+28 eq=60:-10/200:0", "office-b 1+28")
    _sound("supermarket", "ambience", "bed", "ambience", -34,
           "supermarket shop mall store cashier shopping",
           "a supermarket and shops", "Recorded in the real place.",
           "supermarket 16+28", "shop 16+28", "shop-b 11+28")
    _sound("club", "ambience", "bed", "ambience", -33,
           "club disco dance party bar music next door nightclub hotel",
           "the music of a club, heard through a wall", "Real, and a tune can be made out behind the wall.",
           "club-wall 1+30", "club-wall-b 0+30")
    _sound("space", "ambience", "bed", "ambience", -34,
           "space ship cabin interior corridor starship station sci-fi bridge",
           "the air of a spaceship, made for science fiction", "No spaceship can be recorded; made for this.",
           "ship-air 2+33.425", "ship-moving 5+33.483", style="scifi")
    _sound("haunted", "ambience", "bed", "ambience", -34,
           "haunted house ghost horror creepy mansion asylum nightmare graveyard dark",
           "dark tones made for horror, with a quiet room under them", "Fear has no recording; made for horror games.",
           "eerie-air 2+40 db=-2 | quiet-room 9+28 db=-4",
           "eerie-subway 4+44",
           "geodrone 1+30 | quiet-room 9+28 db=0")
    _sound("castle", "ambience", "bed", "ambience", -36,
           "castle hall stone throne room cathedral dungeon keep medieval interior",
           "a quiet stone cellar and a stove burning far away", "Real rooms and a real fire, put together; no castle was recorded.",
           "basement 0+28 eq=40:-14/120:-6/300:0/3000:0/8000:-20 | stove-fire 0+14 db=-9 pitch=0.6 eq=2500:0/6000:-10")


def _sport() -> None:
    """Races and sport."""
    _sound("cheer", "effect", "voice", "", -22,
           "cheer crowd applause goal win victory stadium fans clap audience sport",
           "people in sports halls who cheer and clap", "Real cheers at real games.",
           "basketball-b 214.5+6 fade=2", "hockey-a 437.1+2.6 fade=0.9", "basketball-a 110.2+4.5 fade=1.5",
           "futsal-b 499.8+3.6 fade=1.2", "futsal-b 504.9+3 fade=1.2")
    _sound("stadium", "ambience", "bed", "ambience", -30,
           "stadium arena sport match football basketball hockey fans chant game hall",
           "people at handball, basketball and futsal games in a hall", "Real games in a hall; no open stadium was recorded.",
           "handball-a 96+34", "basketball-b 172+28", "futsal-b 210+40")
    _sound("whistle", "effect", "machine", "", -23,
           "referee whistle foul start stop kickoff coach sport training football",
           "the whistle of a referee, in a sports hall", "Real whistles during real games.",
           "basketball-b 67.7+1.3 eq=500:-14/1500:0 fade=0.3", "basketball-a 72.75+0.8 eq=500:-14/1500:0 fade=0.3",
           "handball-b 110.25+1.3 eq=500:-14/1500:0 fade=0.3", "basketball-b 418.6+1.2 eq=500:-14/1500:0 fade=0.3",
           "basketball-a 147.15+1.2 eq=500:-14/1500:0 fade=0.3")
    _sound("buzzer", "effect", "machine", "", -22,
           "buzzer final end time over sport basketball hockey period horn quiz",
           "the horn that ends a period in a sports hall", "Real horns during real games.",
           "basketball-b 471.95+1.9 fade=0.4", "basketball-b 481.9+1.9 eq=200:0/293:-5/430:0 fade=0.4")
    _sound("ball-bounce", "effect", "hit", "", -22,
           "ball bounce basketball dribble kick football soccer handball volleyball tennis hit",
           "balls in a sports hall", "Real balls on a hall floor; no kick on grass and no tennis was recorded.",
           "futsal-b 8.36+0.4 fade=0.2", "futsal-b 103.74+0.4 fade=0.2", "futsal-b 138.44+0.35 fade=0.2",
           "futsal-b 478.41+0.4 fade=0.2", "futsal-b 561.12+0.4 fade=0.2")
    _sound("race-start", "effect", "engine", "", -19,
           "race start grid rally racing green light launch burnout go",
           "rally cars that start", "Exactly that.",
           "rally-start 0+6.7 fade=1", "rally-208 23.6+6.4 fade=2")
    _sound("ski", "loop", "body", "engine", -28,
           "ski skiing snowboard sled snow slope downhill slide",
           "skis on soft snow", "Exactly that.",
           "ski 8.5+9.02", "ski 1+6.52")
    _sound("ski-pass", "effect", "swing", "", -24,
           "skier passes ski snowboard by downhill",
           "a skier who passes", "Exactly that.",
           "skier-by 0.9+4.2 fade=1")
    _sound("ski-lift", "loop", "machine", "engine", -29,
           "ski lift cable car chairlift mountain gondola",
           "a ski lift at work", "Exactly that.",
           "ski-lift 15+28")


def _menus() -> None:
    """Menus: soft and few."""
    _sound("click", "menu", "menu", "", -32,
           "click button select menu hover",
           "a small lever that clicks, its highest tones turned down", "A short knock, not a tone.",
           "lever-small 0.095+0.17 pitch=1.15 eq=4000:0/10000:-8 fade=0.1",
           "lever-small 0.095+0.17 pitch=1.25 eq=4000:0/10000:-8 fade=0.1")
    _sound("click/fantasy", "menu", "menu", "", -32,
           "click button select menu hover",
           "a small piece of metal and a book put down", "Things of an old world.",
           "ken-metalClick 0+0.442 eq=3000:0/9000:-8", "ken-bookPlace2 0+0.35", style="fantasy")
    _sound("click/scifi", "menu", "menu", "", -32,
           "click button select menu hover",
           "a tiny gear that turns, made for games", "Made for this; a short tick, not a tone.",
           "gear-click 0+0.05 eq=4000:0/10000:-8", "gear-click 0+0.05 pitch=0.85 eq=4000:0/10000:-8", style="scifi")
    _sound("confirm", "menu", "menu", "", -28,
           "confirm accept start ok order build buy",
           "a sound made for confirming in menus", "Made for this; air and a soft knock more than a tone.",
           "ui-confirm 0+1")
    _sound("confirm/fantasy", "menu", "menu", "", -28,
           "confirm accept start ok order build buy",
           "a book put down and a belt", "Things of an old world.",
           "ken-bookPlace1 0+0.273 | ken-beltHandle1 0+0.273 db=-5 delay=0.03",
           "ken-bookClose 0+0.227 | ken-beltHandle2 0+0.473 db=-6 delay=0.02", style="fantasy")
    _sound("error", "menu", "menu", "", -28,
           "error denied wrong impossible fail not enough",
           "the same small lever, much lower, twice", "Two dull knocks that say no; no buzz and no beep.",
           "lever-small 0.095+0.2 pitch=0.62 eq=2500:0/8000:-10 fade=0.15 | "
           "lever-small 0.095+0.2 pitch=0.55 eq=2500:0/8000:-10 delay=0.17 fade=0.15")
    _sound("open", "menu", "menu", "", -31,
           "open window panel map inventory",
           "a sound made for opening a window in menus", "Made for this; mostly air.",
           "ui-window 0+1")
    _sound("open/fantasy", "menu", "menu", "", -30,
           "open window panel map inventory book",
           "a book opened and a page turned", "Real paper.",
           "ken-bookOpen 0+0.147", "ken-bookFlip2 0+0.426", style="fantasy")
    _sound("close", "menu", "menu", "", -31,
           "close window panel map inventory back",
           "a sliding piece of metal, short and soft", "A small thing pushed shut.",
           "ui-metal 0.41+0.6 eq=2500:0/8000:-10 fade=0.3")
    _sound("close/fantasy", "menu", "menu", "", -30,
           "close window panel map inventory book back",
           "a book closed", "Real paper.",
           "ken-bookClose 0+0.227", "ken-bookPlace3 0+0.257", style="fantasy")
    _sound("success", "menu", "menu", "", -26,
           "success objective captured complete achievement unlock upgrade level secured",
           "a sound made for confirming, and one soft chord of a synthesiser", "A chord that comes and goes slowly.",
           "ui-confirm 0+1 | chord-major 0.05+3.4 db=-9 rise=0.05 fade=2.4")
    _sound("win", "menu", "menu", "", -20,
           "win victory won triumph",
           "the last bars of the orchestral piece \"Great mission\" by Alexander Ehlers",
           "A piece of music that really ends there.",
           "mus-mission 104+14.4 rise=0.6 fade=1")
    _sound("win/sport", "menu", "menu", "", -20,
           "win victory won triumph sport race goal champion",
           "people in a sports hall who cheer and clap", "Real cheers.",
           "basketball-b 214.5+7 rise=0.1 fade=3", style="sport")
    _sound("lose", "menu", "menu", "", -22,
           "lose defeat game over dead",
           "the quiet end of \"Flags\" by Alexander Ehlers, in a minor key",
           "Slow, low chords of a piece of music that really ends there; no joke sound.",
           "mus-flags 82.4+16 rise=0.5 fade=2")
    _sound("wave", "menu", "menu", "", -20,
           "wave round boss start",
           "a deep horn made for film trailers", "Made to announce something big. It is no siren, and never plays among real weapons.",
           "film-horn 0+6.6 fade=2")
    _sound("wave/fantasy", "menu", "menu", "", -20,
           "wave round boss start warning gong",
           "a gong", "A real gong.",
           "gong 0.1+6.2 fade=2", style="fantasy")


def _music() -> None:
    """Music: what each piece is, by its name, its pulse and its brightness."""
    _sound("music-tension", "music", "music", "", -26,
           "tension thriller stealth spy horror heist crime suspense dark",
           "\"Waking the devil\" by Alexander Ehlers: 125 beats a minute, dark, grows from quiet to loud",
           "Dark and low; more than half of it lies between 80 and 250 Hz.",
           "mus-devil 0+80")
    _sound("music-battle", "music", "music", "", -26,
           "battle fantasy knight siege heroic boss orc dragon sword role-play",
           "\"Battle Theme A\": 146 beats a minute, C minor, written for role-play games",
           "Made for battles with swords and magic. Not for tanks and rifles.",
           "mus-battle 2+80.9", style="fantasy")
    _sound("music-heavy", "music", "music", "", -26,
           "metal heavy zombie demon doom hell rage arena shooter",
           "\"Doomed\" by Alexander Ehlers: 100 beats a minute, dense and loud all the way",
           "The densest piece on the shelf, and named after what it is for.",
           "mus-doomed 19+76.4")
    _sound("music-mission", "music", "music", "", -26,
           "builder strategy explore adventure hopeful expedition colony tycoon sandbox",
           "\"Great mission\" by Alexander Ehlers: 79 beats a minute, D major, long chords",
           "Bright key, slow, no drums at the front: it stays behind the play.",
           "mus-mission 10+74.9")
    _sound("music-space", "music", "music", "", -26,
           "space sci-fi star galaxy station planet synth orbit",
           "\"Spacetime\" by Alexander Ehlers: 120 beats a minute, F major, synthesiser",
           "Named after it; deep bass comes in later.",
           "mus-space 9.5+92")
    _sound("music-puzzle", "music", "music", "", -26,
           "puzzle platform quirky physics casual logic board card",
           "\"Twists\" by Alexander Ehlers: 106 beats a minute, G major, its parts change often", "A bright key and many changes.",
           "mus-twists 9.5+110")
    _sound("music-warped", "music", "music", "", -26,
           "race racing driving electronic machine factory robot industrial techno fast",
           "\"Warped\" by Alexander Ehlers: 120 beats a minute, very even, drums from second 24", "The evenest pulse on the shelf.",
           "mus-warped 24+86")
    _sound("music-cyber", "music", "music", "", -26,
           "cyberpunk neon night city noir detective hacker",
           "\"Cyberpunk Moonlight Sonata\": 108 beats a minute, C sharp minor, very even", "Named after it.",
           "mus-cyber 4.5+102")
    _sound("music-calm", "music", "music", "", -26,
           "village town farm cosy relaxing medieval peaceful garden tavern",
           "\"Town Theme\": 92 beats a minute, G major, written for the towns of role-play games",
           "A calm piece for a peaceful place.",
           "mus-town 8+78")
    _sound("music-dream", "music", "music", "", -26,
           "dream soft gentle sad night sleep memory quiet",
           "\"The Field of Dreams\": few beats, quiet parts between louder ones", "The quietest piece on the shelf.",
           "mus-dream 2+74.9")
    _sound("music-cave", "music", "music", "", -26,
           "cave dungeon crystal secret dark mystery ghost haunted underground",
           "\"Crystal Cave\": 100 beats a minute, dark", "Named after it; little above 1000 Hz.",
           "mus-cave 0+49.4")
    _sound("music-flags", "music", "music", "", -26,
           "history empire civilization slow solemn map kingdom serious",
           "\"Flags\" by Alexander Ehlers: 84 beats a minute, G minor, long chords, quiet at the start and the end",
           "Slow and in a minor key. It is not a happy piece, as the old table said.",
           "mus-flags 4+82")


def _spells() -> None:
    """One spell and one hit for every element."""
    for element, kind, words, cast, hit in _SPELLS:
        _sound(f"{element}-magic", "effect", "magic", "attack", -18, f"{words} spell cast magic wizard sorcery staff",
               f"{kind} spell, made for games by a sound studio", "Magic exists in no recording; made for this.",
               *cast.split(", "), style="fantasy")
        _sound(f"{element}-hit", "effect", "magic", "hit", -17, f"{words} spell hits explodes magic impact",
               f"{kind} spell that hits, made for games by a sound studio", "Magic exists in no recording; made for this.",
               *hit.split(", "), style="fantasy")


def _eight_bit() -> None:
    """Small 8-bit effects by Juhani Junkala, for games that want that style and for no other."""
    for line in _RETRO.strip().splitlines():
        name, kind, group, when, loud, words, source, takes = (part.strip() for part in line.split(" | "))
        _sound(f"{name}/retro", kind, group, when, float(loud), words, source,
               "Made for games in the old 8-bit style, and only for them.", *takes.split(", "), style="retro")


for _part in (_steps, _people, _doors, _work, _things, _weapons, _magic, _animals, _monsters, _loops, _places, _sport, _menus,
              _music, _spells, _eight_bit):
    _part()

# What a game may ask for and the shelf cannot give honestly. It stays silent there.
GAPS: tuple[tuple[str, str], ...] = (
    ("step-real",
     "Nobody was recorded walking on snow, mud, grass or wood. Those steps are built from plain shoe steps and the sound of the "
     "ground."),
    ("run-real", "Nobody was recorded running. The running step is the walking step, faster and harder, with clothes."),
    ("pain", "One man gasps; that is all. No cry of pain of a man, a woman or a child."),
    ("scream", "One man breathes out for the last time. No scream, and no death of a woman or a child."),
    ("battle-cry", "No soldier or warrior who shouts, no charge and no shouted order."),
    ("effort", "Nobody grunts while lifting, jumping, throwing or climbing."),
    ("speech", "No soldier, villager or trader says a word. Spoken lines have to come from a voice maker."),
    ("fist-hit", "No real fist hit. Punches are built from meat, leather and cloth, as for films."),
    ("bow-real", "No real bow and arrow. The bow here is a studio sound for magic games; in other games a bow stays silent."),
    ("sword-clash", "No two blades that meet. There is a weapon on a metal shield."),
    ("melee-battle", "No crowd that fights with swords was recorded."),
    ("cow", "No cow was recorded; it stays silent."),
    ("sheep", "No sheep was recorded; it stays silent."),
    ("goat", "No goat was recorded; it stays silent."),
    ("dog", "No dog was recorded; it stays silent."),
    ("wolf", "No wolf was recorded; it stays silent."),
    ("bear", "No bear was recorded; it stays silent."),
    ("lion", "No lion or other big cat was recorded; it stays silent."),
    ("elephant", "No elephant was recorded; it stays silent."),
    ("monkey", "No monkey was recorded; it stays silent."),
    ("deer", "No deer was recorded; it stays silent."),
    ("duck", "No duck was recorded; it stays silent."),
    ("gull", "No gull was recorded; it stays silent."),
    ("crow", "No crow was recorded; it stays silent."),
    ("frog", "No frog was recorded; it stays silent."),
    ("snake", "No snake was recorded; it stays silent."),
    ("mouse", "No mouse or rat was recorded; it stays silent."),
    ("whale", "No whale was recorded; it stays silent."),
    ("dolphin", "No dolphin was recorded; it stays silent."),
    ("shark", "No shark was recorded; it stays silent."),
    ("chicken", "There are chicks and a rooster, but no grown hen."),
    ("horse-neigh", "The mare snorts and trots; she never neighs."),
    ("horse-gallop", "There are single hoofs at a trot. A gallop made of them stays a trot played faster."),
    ("insects", "There are cicadas far away in the heat. No bee, fly or cricket near by."),
    ("frying", "Nothing that fries or boils was recorded. There are pots, plates and a tap."),
    ("eat", "No person who eats, chews or swallows was recorded."),
    ("digging", "No shovel in earth was recorded; digging stays silent."),
    ("farm-tools", "No scythe, hoe or plough, and nobody milks. Farm work is corn that is bent and broken by hand."),
    ("hand-saw", "No hand saw. There are a chainsaw, a drill and hammers."),
    ("big-fire", "Only a small fire in a stove was recorded. It is lowered to give it a body."),
    ("church-bell", "No church bell. There are a hand bell and an old striking clock."),
    ("swimmer", "Nobody was recorded swimming or diving in. Water moved by hand is used."),
    ("waterfall", "No large waterfall. There are streams and rivers."),
    ("lightning-near", "All thunder is far away; no lightning strikes near by."),
    ("desert-real", "No desert was recorded. It is wind from other open land."),
    ("storm-real", "No snowstorm and no sandstorm. There is howling wind without snow or sand in it."),
    ("scan", "The only scanner on the shelf is a shrill hiss above 4000 Hz. It was left out."),
    ("jungle", "No tropical forest was recorded."),
    ("old-market", "No market and no inn of an old time. The people on the square and in the pub are of our time."),
    ("open-stadium", "All sport was recorded in halls; no open stadium."),
    ("ball-kick", "No kick of a football, no tennis and no golf. There are balls that bounce on a hall floor."),
    ("tyre-squeal", "No tyres that squeal and no starting gun. Races start with engines only."),
    ("children", "Children can be heard far away in a zoo; none speaks or laughs near by."),
    ("music-war",
     "No music for war with tanks and rifles. Such a game plays without music until there is one; the battle theme for role-play "
     "games is wrong for it."),
    ("music-sport", "No music for sport."),
    ("music-happy", "No merry music for cooking, children or party games. The 8-bit pieces are for 8-bit games only."),
    ("music-western", "No music for the Wild West, for pirates or for Asia."),
)
