# Security policy

## Reporting a vulnerability

Please don't open a public issue for a security problem.

Report it privately through GitHub instead: go to the repository's **Security** tab and click
**Report a vulnerability**. Only the maintainer can see the report.

Include what you found, how to reproduce it, and which version or commit you tested. You should get
a reply within a week. Once a fix is released, the advisory is published and you are credited unless
you'd rather not be.

## Supported versions

Only the latest release gets security fixes.

## What is in scope

home-pi is meant to run on a home network. The web app has no login of its own. Only Caddy (the web
UI) and Transmission's peer port are published to the network. These count as vulnerabilities:

- a way to reach the app, Prowlarr, Transmission or Jellyfin from outside the LAN with the default
  setup
- reading or writing files outside the media and data folders
- running commands on the host or escaping a container
- API keys or tokens leaking into logs, pages or the repository

Someone on your own LAN being able to use the app without a password is expected behaviour, not a
vulnerability. So is anyone reaching it after you forward `HTTP_PORT` to the internet yourself.
