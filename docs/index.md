# home-pi

home-pi turns a computer at home into a small film and series service. You search for a film or a
series and pick a release, and home-pi downloads it. It files the download under Movies or TV Shows,
checks it and tidies it up. A few minutes later it's in [Jellyfin](https://jellyfin.org), ready to
play on a TV, phone or laptop, or in Infuse.

**search → pick a release by size, seeders and quality → download → sorted into Movies or TV Shows →
checked by the media doctor → Jellyfin**

Only download content you have the right to.

## What you need

- **A computer that stays on.** A Raspberry Pi, a small used office PC, a NAS or a laptop you already
  own all work. [Pick the hardware](hardware.md) compares them.
- **A drive for the library.** A film takes 2–20 GB, so plan on a terabyte or more.
- **A home network you trust.** home-pi has no login: anyone on your Wi-Fi who opens the page can use
  it. To watch away from home, use a VPN, as [Ports and remote access](network.md) explains.
- **At least one indexer.** That's a site home-pi searches for releases. You add it in Prowlarr, which
  comes with home-pi. home-pi doesn't come with any.

![Search results in home-pi, each release with its size, seeders and quality](images/search.png)

[Finding and watching a film](using.md) shows the rest, from the search to Jellyfin.

## Installing

Step-by-step guides for each kind of computer are on the way. Until then, the
[README](https://github.com/freakaton/home-pi#running-it) has the short version: install Docker,
download home-pi and run `./setup.sh`, which asks a few questions and starts everything.

## Getting help

If something goes wrong, `data/setup.log` in the home-pi folder has the details. Attach it to a
[bug report](https://github.com/freakaton/home-pi/issues/new/choose).
