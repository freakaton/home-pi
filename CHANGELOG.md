# Changelog

All notable changes to this project will be documented in this file.
Please follow [the Keep a Changelog standard](https://keepachangelog.com/en/1.0.0/).

## [Unreleased]

### Changed

- Jellyfin, the library doctor and FlareSolverr are opt-in through `COMPOSE_PROFILES` in `.env`; with none
  set, only search and grab run, and the app hides what is off.
  To keep everything running after upgrading, add
  `COMPOSE_PROFILES=jellyfin,doctor,flaresolverr` to `.env`.
