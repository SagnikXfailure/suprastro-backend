# Ephemeris Selection & Licensing Documentation

## Selected Ephemeris: Swiss Ephemeris (`pyswisseph` 2.10.3.2)

- **Precision & Models:** Uses official Swiss Ephemeris data files (`sepl_18.se1` and `semo_18.se1`, covering 1800–2399 CE) with `FLG_SWIEPH` enabled by default for supported dates. Automatically falls back to Swiss Ephemeris built-in Moshier ephemeris (`FLG_MOSEPH`) for dates outside 1800–2399 CE or if `.se1` files are overridden/unavailable. Users may also supply custom `.se1` files in `%LOCALAPPDATA%\BharatJyotisha\ephe\`.
- **Supported Ayanāṃśas:** Lahiri (`SIDM_LAHIRI`), B.V. Raman (`SIDM_RAMAN`), Krishnamurti (`SIDM_KRISHNAMURTI`), Fagan-Bradley (`SIDM_FAGAN_BRADLEY`), Sri Yukteshwar (`SIDM_YUKTESHWAR`), True Citra (`SIDM_TRUE_CITRA`), and True Pushya (`SIDM_TRUE_PUSHYA`).

## Licensing Implications

- **Swiss Ephemeris (`pyswisseph`)** is dual-licensed by Astrodienst AG under:
  1. **AGPLv3** (open-source / non-commercial or AGPL-compliant open distribution), OR
  2. **Swiss Ephemeris Professional License** (commercial closed-source distribution).
- Before distributing a closed-source commercial installer, obtain a commercial Swiss Ephemeris license from Astrodienst AG or comply with AGPLv3 source-disclosure requirements.
- Alternative open-license ephemeris models (e.g., JPL DE421/DE440 via `skyfield` / `jplephem`, MIT license) can be swapped into `backend/app/astronomy/ephemeris.py` without changing any Jyotisha engine or database schema.
