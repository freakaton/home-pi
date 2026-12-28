# Finding and watching a film

Once `./setup.sh` says *All set*, open the address it printed on any phone, laptop or TV on your home
network. This page walks through one film, from the search to the sofa.

The pictures on this page come from home-pi's own test, which installs home-pi from scratch on every
change, searches a made-up indexer for the public-domain film *Night of the Living Dead* (1968),
downloads a short stand-in for it and takes these screenshots on the way.

## The home page

![The home page, with tiles for search, the Library Doctor, Transmission and Jellyfin](images/home.png)

Each tile opens one part of home-pi: **Media Harvester** to search and download, **Library Doctor**
to see what was checked and fixed, **Transmission** for what's downloading right now, and
**Jellyfin** to watch. The **System** link under the tiles shows whether every part of home-pi is
running.

## Put it on a phone or tablet

home-pi can sit on the home screen with its own icon and open full screen, like an app. On a computer,
follow **Install the app** under the tiles, or open `/install`, and scan the code with the phone's
camera. Then, on the phone:

- **iPhone or iPad**: in Safari tap **Share** (it may be under **•••**), then **Add to Home Screen**.
- **Android**: in Chrome open the **⋮** menu, then **Add to home screen** or **Install app**.

The app always opens the address in the code. To make it work away from home too, see
[Tailscale](network.md#tailscale).

## Add an indexer first

An indexer is a site home-pi searches for releases. home-pi doesn't come with any, so search has
nowhere to look until you add one. Open `/prowlarr/` (the search page links to it too), choose
**Add Indexer**, pick one you have access to and save. Once it's added, Prowlarr lists it on its
start page:

![Prowlarr's indexer list with one indexer added](images/prowlarr-indexers.png)

Add as many as you like: home-pi searches all of them at once.

## Search and pick a release

Type a title, choose **Movie** or **TV** and press **Search**. Results arrive as each indexer
answers, so a slow one doesn't hold up the rest.

![Search results for Night of the Living Dead, with size, seeders and quality for each release](images/search.png)

Each row is one release: its size, how many seeders (**S**) and leechers (**L**) it has, and tags
for its resolution, audio and subtitles. Sort them with the buttons above the list:

- **Faster**: most seeders first, so the download finishes soonest.
- **Optimal**: a balance of seeders and size. A good default.
- **Higher quality**: the biggest releases first, which are usually the highest resolution.

Releases with fewer than two seeders always sink to the bottom: they may never finish.

## Grab it

Press **Grab** on the release you want. home-pi hands it to Transmission and says where it goes:
films to `Movies`, series to `TV_Shows`, depending on the Movie / TV choice you searched with.

![The release marked as sent to the Movies folder](images/grabbed.png)

## Checked and tidied

When the download finishes, home-pi tells Jellyfin to look for it, and the media doctor checks it.
On its own the doctor makes the simple fixes, such as which audio track plays first; with AI it also
handles subtitles, names and the rest. The **Library Doctor** page shows what it found and what it
did.

![The Library Doctor page after the download was checked](images/library-health.png)

See [The media doctor](media-doctor.md) for what it fixes on its own and what it can do with AI.

## Watch it

A minute or two later the film is in Jellyfin, with its poster and description. Open the
**Jellyfin** tile or `/jellyfin/` and sign in with the name and password you gave `./setup.sh`.

![Jellyfin's home screen with the film in the Movies library](images/jellyfin.jpg)

On a TV or phone, the Jellyfin app or Infuse works the same way: add a Jellyfin server with the
address `setup.sh` printed, followed by `/jellyfin`, and the same account.

## When something doesn't work

If search finds nothing, a download never starts or Jellyfin won't open, open the **System** link
under the tiles on the home page, or `/system`. It lists every part of home-pi and whether it answers right now, and checks again
every few seconds.

![The System page with every service running](images/system.png)

A part that doesn't answer turns red and says what stops working without it. A part that has just
started can take a minute or two to answer. If it stays red, run `./setup.sh` again in the home-pi
folder and press Enter at every question: it starts whatever has stopped. If that doesn't help,
restart the computer home-pi runs on.

Under a red part is a command such as `docker compose logs prowlarr`. If you ask someone for help,
run it in the home-pi folder and send them what it prints.
