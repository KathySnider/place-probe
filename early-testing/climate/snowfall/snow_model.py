"""Experimental fresh snowfall estimation model."""

import math

MODEL_VERSION = "1.1"

def saturation_pressure(t, ice=False):
    """Approximate saturation vapor pressure in hPa."""

    if ice:
        return 6.112 * math.exp(
            22.46 * t / (272.62 + t)
        )

    return 6.112 * math.exp(
        17.62 * t / (243.12 + t)
    )


def wet_bulb(t, rh, pressure, *, rh_reference="ice_below_freezing"):
    """
    Approximate liquid-water wet-bulb temperature in C.
    RH is a fraction, pressure is hPa.
    rh is relative to rh_reference ("ice_below_freezing" or "water")
    """

    if rh_reference == "ice_below_freezing":
        ice = t < 0

    elif rh_reference == "water":
        ice = False

    else:
        raise ValueError(
            f"Unknown humidity reference: {rh_reference}"
        )

    vapor = rh * saturation_pressure(t, ice=ice)

    gamma = 0.00066 * pressure

    low = t - 50.0
    high = t

    # Solve the psychrometric equation by bisection.
    for _ in range(40):
        mid = (low + high) / 2.0

        estimate = (
            saturation_pressure(mid)
            - gamma * (t - mid)
        )

        if estimate > vapor:
            high = mid
        else:
            low = mid

    return (low + high) / 2.0


def snowfall_fraction(tw):
    """Experimental transition between snow and rain."""

    return max(0.0, min(1.0, (1.0 - tw) / 2.0))



def snow_ratio(temp, wind, *, wind_coefficient=26.0):
    """Experimental fresh-snow density model."""

    density = (
        109.0 + 6.0 * temp
        + wind_coefficient * math.sqrt(wind)
    )

    density = max(50.0, min(450.0, density))

    return 1000.0 / density


def snow_ratio_class(temp):
    """
    CLASS-CTEM fresh snow density relationship.
    Melton et al. (2019), Appendix A4, equation A19.
    Temperature in Celsius.
    """

    if temp < 0:
        density = 67.92 + 51.25 * math.exp(temp / 2.59)
    else:
        density = 119.17 + 20.0 * temp

    return 1000.0 / density


def estimate_snowfall(pr, temp, rh, wind, pressure, *,
                      rh_reference="ice_below_freezing"):
    """
    Estimate daily fresh snowfall.

    Inputs:
        pr: total precipitation (mm water equivalent)
        temp: air temperature (C)
        rh: relative humidity (fraction, 0-1)
            Relative to rh_reference.
        wind: wind speed (m/s)
        pressure: surface pressure (hPa)
        rh_reference: "ice_below_freezing" or "water"

    Returns:
        Dictionary containing estimated snowfall components.
    """

    tw = wet_bulb(
        temp, rh, pressure,
        rh_reference=rh_reference
    )
    fraction = snowfall_fraction(tw)
    ratio = snow_ratio(temp, wind)

    swe = pr * fraction
    rain = pr - swe
    snow = swe * ratio

    return {
        "wet_bulb_c": tw,
        "snow_fraction": fraction,
        "slr": ratio,
        "swe_mm": swe,
        "rain_mm": rain,
        "snow_mm": snow,
    }