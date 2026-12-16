# Pick the hardware

home-pi runs on any computer that can run Docker and stay switched on. Downloads, seeding, the media
doctor and Jellyfin all run on that computer. When it's off or asleep, none of them work.

## Which computer

| | Raspberry Pi | Used mini PC | A laptop or PC you own |
| --- | --- | --- | --- |
| What to get | Raspberry Pi 5 or 4, 4 GB or more | Lenovo ThinkCentre Tiny or similar | What you have |
| Power use | Lowest | Low | Higher |
| Noise | Silent | Nearly silent | Depends |
| Converting video | Slow | Comfortable | Usually comfortable |
| Library drive | External USB drive | Inside, or external USB | Inside, or external USB |
| Installing | A fresh system on a memory card | Linux in place of Windows | Docker Desktop on Mac or Windows |

You can start on a laptop you own and move to a Pi or a mini PC later: the library is ordinary
files on a drive.

### Raspberry Pi

The smallest and quietest choice, and the one home-pi was born on. Get a **Raspberry Pi 5 or 4 with
at least 4 GB of memory** (8 GB leaves more room), the official power supply, a microSD card of
32 GB or more for the system and a USB drive for the library.

A Pi plays files to a TV well, but it's slow at converting video. When a TV or phone can't play a
file as it is, Jellyfin converts it on the fly, and on a Pi that can stutter. Apps that play most
formats themselves, such as Infuse or the Jellyfin app on most smart TVs, avoid the conversion. The
media doctor also fixes the files that would most often need it.

The first start builds home-pi on the Pi itself, which takes 10–20 minutes.

### A used mini PC

Office mini PCs such as the **Lenovo ThinkCentre Tiny** (M710q, M720q, M920q and their neighbours)
sell used for little. They have far more power than a Pi, use little more electricity, are nearly
silent and fit a 2.5-inch drive inside. Any similar small PC from the last eight years works.

It needs Linux installed in place of Windows. The install guide for it walks through that.

### A laptop or PC you already own

The cheapest way to start, as long as it can stay on. A Mac or Windows PC runs home-pi in
Docker Desktop. A laptop's lid and power settings matter most:
[keep it awake](#why-a-sleeping-computer-stops-downloading).

### A NAS you already have

A Synology or Unraid box that's already on all the time works too. On Synology, check that your
model runs Container Manager, Synology's Docker. Synology and Unraid already serve their own pages
on port 80, so home-pi uses port 8080 there.

## Which drive

- **Size.** A film takes 2–20 GB and an episode about a tenth of that, so a 1 TB drive holds roughly
  50 to 500 films. Setup warns when less than 20 GB is free.
- **Hard drive or SSD.** Either plays video smoothly. A hard drive costs less per terabyte; an SSD is
  silent and copes better with being knocked. A Pi's system card should never hold the library:
  memory cards wear out under constant writing.
- **Power.** A Raspberry Pi can't power every drive from its USB port. A 2.5-inch portable drive
  usually works with the official power supply. A 3.5-inch desktop drive needs one with its own
  power adapter, or a powered USB hub.
- **Format.** On a Pi or a mini PC, a drive formatted for Linux (ext4) works best. Drives formatted
  for Windows or Mac (NTFS, exFAT, APFS) can cause permission errors. The install guides show how to
  format one. Formatting erases the drive, so copy anything you need off it first.
- **Connect it to the right port.** On a Pi or a PC, use a USB 3 port: it's usually blue or marked
  *SS*.

## Why a sleeping computer stops downloading

A computer that's asleep has its processor and network stopped. While it sleeps:

- **Downloads pause**, and so does seeding, so other peers can't get pieces from you.
- **Jellyfin can't be reached**, so the TV says the server is offline.
- **The media doctor waits**, so fresh downloads aren't checked or fixed.

Everything carries on when it wakes up, but nothing happens in between. So a computer running
home-pi should stay awake and plugged in:

- **MacBook:** in System Settings → Battery → Options, turn on *Prevent automatic sleeping on power
  adapter when the display is off*. A MacBook still sleeps when its lid closes, unless it's connected
  to power and an external display.
- **iMac or Mac mini:** in System Settings → Energy, turn on *Prevent automatic sleeping when the
  display is off*.
- **Windows:** in Settings → System → Power & battery, set *When plugged in, put my device to sleep after* to
  *Never*. In Control Panel → Power Options → *Choose what closing the lid does*, set *When I close
  the lid* to *Do nothing* for *Plugged in*.
- **Docker Desktop** must start when you sign in: turn on *Start Docker Desktop when you sign in to
  your computer* in its settings. home-pi then starts with it.

A Raspberry Pi, a mini PC or a NAS doesn't sleep. A Pi switches back on when the power returns after
a cut and starts home-pi by itself. A mini PC does the same once its *power on after power loss*
setting is on, and its install guide shows where that is.
