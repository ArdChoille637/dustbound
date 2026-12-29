# Dustbound's pocket server for battles between two people (docs/LINK.md).
# On a microcontroller board this file starts by itself. On a phone or a computer: python3 main.py
import dustlink

NETWORK = "DUSTBOUND"       # the WiFi network that a board opens,
PASSWORD = "cactus-20"      # ... and its password: change it, 8 characters or more
LEVEL = 20                  # everyone fights at this level; 0: critters as they are

dustlink.main(NETWORK, PASSWORD, LEVEL)
