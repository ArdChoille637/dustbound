"""Where every Field Note's lesson comes from (host side only, never shipped to the card).

data.NOTES gives each note a source key. This table maps the key to the public pages it was
checked against (docs/SURVIVAL.md, "Sources", checked 2026-11-28). tests/test_notes.py fails any
note whose key is missing here. Re-check these before each release: guidance changes.
"""
SOURCES = {
    "cdc_heat": ("CDC, symptoms of heat-related illness",
                 ["https://www.cdc.gov/extreme-heat/signs-symptoms/"]),
    "cdc_snakes": ("CDC NIOSH, venomous snakes",
                   ["https://www.cdc.gov/niosh/outdoor-workers/about/venomous-snakes.html"]),
    "nps_water": ("NPS, Great Smoky Mountains, hiking safety",     # v2.0, read 2026-12-30
                  ["https://www.nps.gov/grsm/planyourvisit/hikingsafety.htm"]),
    "usfs_lost": ("Forest Service, if you get lost; NPS trip planning guide",
                  ["https://www.fs.usda.gov/visit/know-before-you-go/if-you-get-lost",
                   "https://www.fs.usda.gov/r06/mthood/safety-ethics",
                   "https://home.nps.gov/subjects/healthandsafety/upload/Trip-Planning-Guide-Package-508c.pdf"]),
    "cdc_rodents": ("CDC, how to clean up after rodents",
                    ["https://www.cdc.gov/healthy-pets/rodent-control/clean-up.html"]),
    "cdc_boil": ("CDC, water treatment when hiking or camping",
                 ["https://www.cdc.gov/drinking-water/prevention/water-treatment-hiking-camping-traveling.html",
                  "https://www.cdc.gov/global-water-sanitation-hygiene/about/about-household-water-treatment.html"]),
    "ready_bleeding": ("Ready.gov, steps to control bleeding; Stop the Bleed",
                       ["https://www.ready.gov/training/steps_to_control_bleeding.pdf",
                        "https://www.stopthebleed.org/get-trained/"]),
    "ready_kit": ("Ready.gov, build a kit", ["https://www.ready.gov/kit"]),
    "ready_plan": ("Ready.gov, family emergency communication plan",
                   ["https://www.ready.gov/sites/default/files/2020-03/family-emergency-communication-planning-document.pdf"]),
    "nws_flood": ("NWS, Turn Around Don't Drown",
                  ["https://www.weather.gov/safety/flood-turn-around-dont-drown"]),
    "nws_tornado": ("NWS, what to do during a tornado",             # v2.0, read 2026-12-30
                    ["https://www.weather.gov/safety/tornado-during"]),
    "nws_lightning": ("NWS, lightning safety",
                      ["https://www.weather.gov/safety/lightning-safety-overview"]),
    # v1.5, read 2026-12-29
    "niosh_sips": ("CDC NIOSH, heat stress: workplace recommendations",
                   ["https://www.cdc.gov/niosh/heat-stress/recommendations/index.html"]),
    "ready_quake": ("Ready.gov, earthquakes; Earthquake Country Alliance, Drop, Cover, and Hold On",
                    ["https://www.ready.gov/earthquakes", "https://www.earthquakecountry.org/step5/"]),
    "ready_heat": ("Ready.gov, extreme heat", ["https://www.ready.gov/heat"]),
    "phmsa_gas": ("PHMSA, recognizing and responding to pipeline emergencies",
                  ["https://primis.phmsa.dot.gov/stakeholder-comms/emergencyresponse"]),
    "blm_mines": ("BLM, dangers at abandoned mine lands",
                  ["https://www.blm.gov/programs/aml-environmental-cleanup/aml/dangers"]),
    # v1.6, read 2026-12-30
    "usfa_wildfire": ("USFA, wildfire evacuation", ["https://www.usfa.fema.gov/wui/outreach/wildfire-evacuation.html"]),
    "calfire_embers": ("CAL FIRE, home hardening", ["https://www.fire.ca.gov/home-hardening"]),
    "epa_smoke": ("EPA, how to create a cleaner air room at home",
                  ["https://www.epa.gov/wildfires/how-create-cleaner-air-room-home"]),
    "medline_burns": ("MedlinePlus, minor burns", ["https://medlineplus.gov/ency/patientinstructions/000662.htm"]),
    "esfi_wires": ("ESFI, downed power lines", ["https://www.esfi.org/downed-power-lines/"]),
    "cdc_generator": ("CDC, use a generator safely",
                      ["https://www.cdc.gov/natural-disasters/psa-toolkit/use-a-generator-safely.html"]),
    # v1.7, read 2026-12-30
    "fsis_power": ("USDA FSIS, keeping food safe during an emergency",
                   ["https://www.fsis.usda.gov/food-safety/safe-food-handling-and-preparation/food-safety-basics/keeping-food-safe-during"]),
    "epa_bleach": ("EPA, emergency disinfection of drinking water",
                   ["https://www.epa.gov/ground-water-and-drinking-water/emergency-disinfection-drinking-water"]),
    "cdc_cleanup": ("CDC, cleaning safely after a disaster", ["https://www.cdc.gov/natural-disasters/safety/index.html"]),
    "cdc_stress": ("CDC, healthy ways to deal with stress after a natural disaster",
                   ["https://www.cdc.gov/natural-disasters/teens/healthy-ways-to-deal-with-stress.html"]),
    # v1.8, read 2026-12-30
    "cdc_radiation": ("CDC, radiation emergencies: get inside",
                      ["https://www.cdc.gov/radiation-emergencies/response/get-inside.html"]),
    "nps_wildlife": ("National Park Service, 7 ways to safely watch wildlife",
                     ["https://www.nps.gov/subjects/watchingwildlife/7ways.htm"]),
}
