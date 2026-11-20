# Changelog

All notable changes to this project will be documented in this file.
Please follow [the Keep a Changelog standard](https://keepachangelog.com/en/1.0.0/).

## [Unreleased]

### Changed

- Every Docker image is pinned to an exact version and digest, so `docker compose pull` gives the same stack
  until a Dependabot update is merged.
- Containers now use the host's DNS; forcing public resolvers is opt-in via `docker-compose.override.yml` (see README).
