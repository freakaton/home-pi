# Ports and remote access

home-pi needs nothing from your router to work at home. Forwarding one port makes downloads faster.
To watch away from home, use a VPN, and never open the web page to the internet.

## The two ports home-pi uses

| Port | What it's for | Who should reach it |
| --- | --- | --- |
| `HTTP_PORT`: 80, or 8080 on a Mac, Synology or Unraid | The web page, Jellyfin, Prowlarr and Transmission | Only devices on your home network or VPN |
| `TRANSMISSION_PEER_PORT`: 51413 | Other peers connecting to your downloads | Anyone on the internet: forward it |

Prowlarr, Transmission and Jellyfin also have their own ports (9696, 9091 and 8096), but those only
answer on the home-pi computer itself. Other devices reach them through the web page, at
`/prowlarr/`, `/transmission/` and `/jellyfin/`.

## Port 51413: faster downloads

A torrent download works both ways: your computer connects to other peers, and other peers connect
to yours. Without the port forwarded, your router turns away the second kind, so you only reach the
peers that can take incoming connections. Downloads still work, but they're often slower. Releases
with few seeders may not start at all, and you seed less back.

Transmission tries to open the port on the router by itself, but from inside Docker that rarely
works. Forwarding it by hand takes two steps in your router's settings page. Its address is usually
printed on a sticker on the router.

1. **Give the home-pi computer a fixed address.** Look for *DHCP reservation*, *Static lease* or
   *Address reservation*, pick the home-pi computer from the list of devices and save. Restart the
   computer so it picks up the address.
2. **Forward the port to it.** Look for *Port forwarding*, *Virtual server* or *NAT*. Add a rule for
   port **51413**, protocol **TCP and UDP** (or one rule for each), pointing at the address from
   step 1.

To check it worked, open `/transmission/` on the home-pi page, then *Edit preferences* → *Network*.
It should say the port is open.

??? note "It still says closed"
    Some internet providers put several homes behind one shared address (*carrier-grade NAT*), so
    nothing can reach your router from outside. Compare the WAN or internet address on your router's
    status page with the one a site such as `ifconfig.me` shows. If they differ, forwarding can't
    work, and you'll have to ask your provider for a public address. home-pi still downloads without
    one.

To use a different port, run `./setup.sh` again, answer yes to *Change advanced settings* and change
*Port other peers reach downloads on*. Then forward that port in its place.

## Watching away from home

!!! danger "Never forward port 80 or 8080"
    home-pi has no login. Anyone who reaches the web page can search, start downloads and open
    Transmission and Prowlarr. Never forward `HTTP_PORT` on your router and never run home-pi on a
    server that faces the internet.

Instead, use a VPN: it lets your phone or laptop join your home network from anywhere, and nobody
else can.

### Tailscale

[Tailscale](https://tailscale.com) is the easiest: it's free for personal use and needs no router
settings.

1. [Download Tailscale](https://tailscale.com/download) for the home-pi computer and sign in. On
   Synology it's in Package Center, and on Unraid it's a plugin in Community Applications.
2. Install Tailscale on your phone or laptop and sign in with the same account.
3. Find the home-pi computer's Tailscale address in the Tailscale app: a name or an address starting
   with `100.`. Open `http://<that address>` in a browser, adding `:8080` if home-pi uses port 8080.

In Infuse or the Jellyfin app, add a second server with that address followed by `/jellyfin`, and
sign in with the same account.

To use one [home screen icon](using.md#put-it-on-a-phone-or-tablet) both at home and away, set
`APP_URL` in `.env` to the home-pi computer's Tailscale name, such as
`http://home-pi.example.ts.net`, adding `:8080` if home-pi uses port 8080, and run
`docker compose up -d`. The code at `/install` then opens that address.

You don't have to turn Tailscale on each time on an iPhone or iPad. In the Tailscale app, tap your
picture, then **VPN On Demand**, and set Wi-Fi and cellular to **Do Nothing**: Tailscale then connects
when you open an address ending in `.ts.net`. This stops working if you connect another VPN, until you
turn Tailscale on by hand again.

### Your router's own VPN

Many routers have a VPN server built in, often WireGuard or OpenVPN. If yours does, turn it on in the
router's settings and install the matching app on your phone. Once connected, open home-pi at the
same address as at home.
