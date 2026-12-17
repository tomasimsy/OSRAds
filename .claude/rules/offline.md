# Offline rule

- The app must run with no network access at runtime.
- Do not call external APIs, CDNs, or hosted fonts or scripts.
- Bundle all fonts, logos, and assets under `brand/` or the repo.
- Ollama runs locally. Do not point it at a remote endpoint.
- Network use is allowed only for installing dependencies during setup, and must be documented.
- Exception (owner-approved): the daily posting job (`osrads.post`) may call the Meta Graph API when the computer is online. Copy generation, rendering, grading, and the weather refresh stay offline or use only the NWS fetch described in CLAUDE.md.
