"""40-pin header numbering tables (physical <-> BCM <-> wiringPi) and normaliser.

Fills the missing numbering schemes of each extracted pin deterministically and
flags contradictions between schemes the source gave.
"""

PHYS_TO_BCM = {3: 2, 5: 3, 7: 4, 8: 14, 10: 15, 11: 17, 12: 18, 13: 27, 15: 22, 16: 23,
               18: 24, 19: 10, 21: 9, 22: 25, 23: 11, 24: 8, 26: 7, 27: 0, 28: 1, 29: 5,
               31: 6, 32: 12, 33: 13, 35: 19, 36: 16, 37: 26, 38: 20, 40: 21}
BCM_TO_PHYS = {v: k for k, v in PHYS_TO_BCM.items()}
WPI_TO_BCM = {0: 17, 1: 18, 2: 27, 3: 22, 4: 23, 5: 24, 6: 25, 7: 4, 8: 2, 9: 3, 10: 8,
              11: 7, 12: 10, 13: 9, 14: 11, 15: 14, 16: 15, 21: 5, 22: 6, 23: 13, 24: 19,
              25: 26, 26: 12, 27: 16, 28: 20, 29: 21, 30: 0, 31: 1}
POWER_3V3 = {1, 17}
POWER_5V = {2, 4}
GROUND = {6, 9, 14, 20, 25, 30, 34, 39}


def normalise(pin: dict) -> dict:
    """Return the pin with physical/bcm filled where derivable, plus 'derived'/'conflict' notes."""
    p = dict(pin)
    notes, conflicts = [], []
    phys, bcm, wpi = p["physical_pin"], p["bcm_gpio"], p["wiringpi_pin"]
    if wpi >= 0:
        b = WPI_TO_BCM.get(wpi)
        if b is None:
            conflicts.append(f"wiringPi {wpi} unknown")
        elif bcm >= 0 and bcm != b:
            conflicts.append(f"wiringPi {wpi} = BCM {b}, source says BCM {bcm}")
        elif bcm < 0:
            bcm = b
            notes.append(f"BCM from wiringPi {wpi}")
    if bcm >= 0:
        ph = BCM_TO_PHYS.get(bcm)
        if ph is None:
            conflicts.append(f"BCM {bcm} not on header")
        elif phys > 0 and phys != ph:
            conflicts.append(f"BCM {bcm} = pin {ph}, source says pin {phys}")
        elif phys <= 0:
            phys = ph
            notes.append(f"pin from BCM {bcm}")
    elif phys > 0 and phys in PHYS_TO_BCM:
        bcm = PHYS_TO_BCM[phys]
        notes.append(f"BCM from pin {phys}")
    p.update(physical_pin=phys, bcm_gpio=bcm, derived=notes, conflicts=conflicts)
    return p
