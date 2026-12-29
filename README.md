<div align="center">

# LocalTorrent

**Share files across a LAN with no server, no tracker, no internet — two Python processes find each other by UDP multicast and swap SHA-256-verified pieces over TCP.**

A BitTorrent-inspired peer-to-peer client written entirely in Python's standard library: an `asyncio` engine, a Tkinter GUI, and a CLI. Python 3 only — nothing to `pip install` to run it.

[Features](#-features) · [How it works](#-how-it-works) · [Wire protocol](#-wire-protocol) · [Install](#-install) · [Usage](#-usage) · [Verified behaviour](#-verified-behaviour) · [Limitations](#️-limitations--honest-notes)

<img src="docs/architecture.png" alt="LocalTorrent architecture: a seeder and a leecher process, each with a PeerManager, PiecePicker and UDP multicast discovery; a table of the length-prefixed TCP messages exchanged between them" width="100%">

*The whole system in one picture. Discovery is UDP multicast; everything else is a length-prefixed TCP protocol between two processes. Drawn from `localtorrent/engine/` — the SVG is in `docs/`.*

</div>

---

## ✨ Features

| | |
|---|---|
| **No server, no tracker** | Peers announce the info-hashes they hold on `239.255.255.250:6882` every 5 s. Anyone on the LAN running the same torrent connects straight to them. |
| **Standard library only** | `asyncio`, `socket`, `struct`, `hashlib`, `json`, `tkinter`. `requirements.txt` is comments — the runtime has zero dependencies. |
| **Verified pieces** | 512 KiB pieces, each one SHA-256 hashed before a byte touches the disk. A bad piece is never written; it is re-requested. |
| **Multi-file torrents** | Share a folder; `.ltorrent` paths are POSIX-relative (`docs/sub/deep.bin`) and pieces may straddle file boundaries. |
| **Rarity-first picking** | Pieces the fewest peers hold are requested first, so rare pieces replicate early. |
| **Pipelined requests** | Up to 5 outstanding 16 KiB block requests per peer (~80 KiB in flight) to keep TCP busy. |
| **Choke / unchoke** | At most 4 peers are unchoked per node; the rest are choked and re-evaluated every 10 s. |
| **GUI, CLI or both** | Tkinter window for day-to-day use; `create` / `seed` / `download` subcommands for scripting. Same engine, same process, one thread apart. |
| **Packaged** | Linux AppImage and a Windows installer (Inno Setup) are built from `packaging/`, cross-compiled from Linux via Wine. |

---

## 🧠 How it works

```mermaid
sequenceDiagram
    autonumber
    participant S as Seeder (port 6881)
    participant M as UDP multicast 239.255.255.250:6882
    participant L as Leecher (port 6882)
    participant D as Disk

    S->>M: announce {info_hash, peer_id, port 6881}
    L->>M: announce {info_hash, peer_id, port 6882}
    M-->>L: seeder's announce (info_hash matches, peer_id ≠ own)
    L->>S: TCP connect · handshake "LocalTorrent/1.0" + 32-byte info_hash + 20-byte peer_id
    S->>L: handshake (same shape)
    S->>L: Bitfield (all pieces) + Unchoke
    loop while pieces are missing
        L->>S: Request(piece, offset, 16384)  × up to 5 in flight
        S->>L: Piece(piece, offset, block)
        L->>L: 32 blocks arrived → sha256(piece) == pieces[i] ?
        L->>D: write piece into each file it overlaps
        L-->>S: Have(piece)   (to every connected peer)
    end
```

**Three things make it tick:**

1. **Discovery replaces the tracker.** Every node binds UDP `:6882`, joins the multicast group and broadcasts a tiny JSON announce per torrent on a 5 s loop. When an announce arrives with an info-hash this node cares about — and a peer id that isn't its own — it dials the sender's TCP port. Each address is dialled once.
2. **Pieces are the unit of trust.** The leecher assembles 16 KiB blocks in a buffer; only when every block of a piece is present does it hash the whole 512 KiB and compare it to the `.ltorrent`. Match → written to disk and `Have` is broadcast. Mismatch → buffers thrown away, blocks re-requested from whoever has them.
3. **The picker is rarity-first.** For each peer, candidates are the pieces that peer has, this node lacks, and at least one peer holds; they're sorted by how many peers hold them, ascending. The rarest piece's next unrequested block goes out first.

<img src="docs/piece-state.png" alt="Piece state machine: pending block → requested (in a 5-deep pipeline) → downloading (block buffered) → verifying (SHA-256 of the assembled piece) → verified and written to disk, or failed and re-requested; choke or disconnect returns requested blocks to pending" width="100%">

*A block's life on the downloading side. Note the dashed red path: a hash mismatch does not mark anything corrupt on the seeder — the piece simply becomes a candidate again.*

---

## 📜 Wire protocol

Every message after the handshake is `[4-byte big-endian length][1-byte id][payload]`, where `length` counts the id byte plus the payload. Source: `localtorrent/engine/peer.py` and `peer_manager.py`.

| Message | ID | Payload | Direction | Notes |
|---|---|---|---|---|
| **Handshake** | — | `0x10` `"LocalTorrent/1.0"` · 8 zero bytes · **32-byte** raw info_hash · 20-byte peer_id `-LT1000-` + 12 hex | both, first | Not length-prefixed. 32 bytes for the hash, not BitTorrent's 20 — SHA-256, not SHA-1. Peer drops the socket if the info_hash doesn't match. |
| **Bitfield** | `0x01` | ⌈pieces / 8⌉ bytes, MSB-first | both | Sent once after the handshake, only if the sender holds at least one piece. |
| **Have** | `0x02` | 4 bytes: piece index | broadcast | Sent to every connected peer after a piece verifies locally. |
| **Request** | `0x03` | 12 bytes: piece index, byte offset, length | leecher → seeder | Length is 16 384, or the piece's remainder. Served only if the sender is not choking the peer and holds the piece. |
| **Piece** | `0x04` | 8-byte header (piece index, offset) + block | seeder → leecher | Answer to a Request. Discarded if the receiver already has that piece. |
| **Choke** | `0x07` | — | both | Receiver clears its pending requests to that peer and asks elsewhere. |
| **Unchoke** | `0x08` | — | both | Receiver immediately fills its 5-slot request pipeline. |
| **Keep-alive** | (length 0) | — | — | Accepted on read and ignored. This client never sends one. |

Not implemented, unlike BitTorrent: `Cancel` (`0x05`), `Interested`/`Not Interested`, endgame mode, encryption. See [Limitations](#️-limitations--honest-notes).

### The `.ltorrent` file

Plain JSON, not bencode:

```json
{
  "name": "sample-pack",
  "info_hash": "10541e07…9d8ce",
  "piece_length": 524288,
  "pieces": ["…64 hex chars × 26…"],
  "files": [
    {"path": "readme.txt", "length": 20},
    {"path": "audio.bin", "length": 3000000},
    {"path": "video.bin", "length": 8000000},
    {"path": "docs/notes.txt", "length": 1200000},
    {"path": "docs/sub/deep.bin", "length": 1100000}
  ],
  "created_by": "LocalTorrent/1.0",
  "creation_date": 1798540000
}
```

`info_hash` is `sha256(json.dumps(info, sort_keys=True, separators=(',',':')))` over `{name, piece_length, pieces, files}`. Files are concatenated in the listed order and sliced into 512 KiB pieces, so a piece can straddle two files.

---

## 🖥 A real transfer, two processes on one machine

What the leecher prints while pulling a 13.3 MB, 5-file folder from a seeder, and the hashes afterwards:

<img src="docs/loopback-transfer.png" alt="Terminal card: the leecher's log showing discovery, handshake, 26 pieces verified one every ~7 ms, and identical sha256sum output for original and downloaded files" width="100%">

*26 pieces × 512 KiB, 200 ms from first request to last verified piece on loopback. Pieces 1–24 elided — each is the same `INFO … verified piece N` line. Reproducible with the commands in [Verified behaviour](#-verified-behaviour); the card is rendered by `docs/render-terminal-card.py` from the raw log.*

## 🖼 The GUI

<img src="docs/gui-seeding.png" alt="LocalTorrent Tkinter window in a dark zinc theme with a cyan logo, toolbar buttons Add Torrent / Share File / Share Folder / Remove, and a table listing one torrent named sample-pack at 100% with status Seeding" width="850">

*Real window under Xvfb, one torrent seeding. The table polls the engine every 500 ms: name, size, progress, status, peers. That is the whole UI — there is no speed graph, no per-file view, no pause button.*

---

## 🚀 Install

**Prerequisite:** Python 3.10+ with `tkinter` available (on Debian/Ubuntu: `sudo apt install python3-tk`; Arch ships it with `python`). No `pip install` needed to run from source.

### From source

```bash
git clone https://github.com/AIB1TAL0S/P2P-FILE-SHARING.git
cd P2P-FILE-SHARING
python3 -m localtorrent gui                 # or: create / seed / download, see Usage
```

### Linux AppImage

```bash
pip install pyinstaller                     # build-time only
bash packaging/build_appimage.sh            # → dist/LocalTorrent-x86_64.AppImage
dist/LocalTorrent-x86_64.AppImage           # no args = GUI; subcommands pass through
```

The script creates `.venv-build/`, runs `pyinstaller localtorrent.spec`, drops the binary into `packaging/AppDir/` and packs it with `appimagetool` (downloaded to `/tmp` if not on `PATH`).

### Windows installer

Cross-compiled from Linux with Wine — no Windows machine needed for the build:

```bash
sudo pacman -S wine                         # or: sudo apt install wine
bash packaging/build_windows_installer.sh   # → dist/LocalTorrent-Windows-Setup.exe
```

That script calls `packaging/build_windows_wine.sh` if `dist/LocalTorrent-Windows.exe` is missing (installs a portable Windows Python 3.12.10 with Tk into a Wine prefix under `.wine-build/`, runs PyInstaller there), then installs Inno Setup 6.7.2 into the same prefix and compiles `packaging/localtorrent.iss`. The installer registers `.ltorrent` and adds an *open-with* entry for `.torrent`.

---

## ⚙️ Usage

| Command | What it does |
|---|---|
| `python -m localtorrent create <file-or-dir>` | Writes `<name>.ltorrent` into the **current directory**. |
| `python -m localtorrent seed <torrent> --port 6881` | Serves every piece. **Run it from inside the shared folder** — see the note below. |
| `python -m localtorrent download <torrent> --output <dir> --port 6882` | Downloads into `<dir>`, then keeps serving what it has. |
| `python -m localtorrent gui` | Opens the window. No subcommand does the same. |
| `python -m localtorrent <file.ltorrent>` | Opens the GUI and prompts for a download folder. |

**The one thing to know about paths.** File paths in a `.ltorrent` are relative to the torrent's *root*, and the engine resolves them against its working directory (`seed`) or `--output` (`download`) directly. The torrent's `name` is **not** prepended. So:

```bash
# 1. create the .ltorrent somewhere OUTSIDE the folder (it lands in the cwd; don't pass `.` — see Limitations)
cd ~
python -m localtorrent create ~/Photos/holiday-2026    # → ~/holiday-2026.ltorrent

# 2. seed: must run with the shared folder as the working directory
cd ~/Photos/holiday-2026
python -m localtorrent seed ~/holiday-2026.ltorrent --port 6881

# 3. on another machine: files land directly in --output, no holiday-2026/ sub-folder
python -m localtorrent download holiday-2026.ltorrent --output ~/Downloads --port 6882
```

Two nodes on one machine need different `--port`s (the defaults already differ: 6881 for `seed`, 6882 for `download`). Discovery always uses UDP 6882 and is shared by every node on the host.

### Creating a torrent from the GUI

**Share File** / **Share Folder** → pick a path → the `.ltorrent` is written to the directory the GUI was launched from. **Add Torrent** → pick a `.ltorrent` → pick a download folder → it appears in the table. The GUI engine allocates TCP ports from 6881 upward, one per torrent.

---

## 🧪 Verified behaviour

Every row was exercised on this machine with the unmodified engine. The loopback runs were done inside a user network namespace (`unshare -Urn`) so that multicast had a clean `lo` to loop over — see Limitations for why.

**The proof run** (Python 3.12.14, Linux):

```bash
# 1. a 5-file, 13 300 019-byte folder of random bytes
mkdir -p sample-pack/docs/sub && cd sample-pack
head -c 8000000 /dev/urandom > video.bin;  head -c 3000000 /dev/urandom > audio.bin
head -c 1200000 /dev/urandom > docs/notes.txt;  head -c 1100000 /dev/urandom > docs/sub/deep.bin
echo "hello localtorrent" > readme.txt

# 2. torrent
python -m localtorrent create ~/lt/sample-pack   # → ./sample-pack.ltorrent in cwd, 26 pieces

# 3. two real CLI processes, isolated netns with a multicast route on lo
unshare -Urn bash -c 'ip link set lo up; ip route add 224.0.0.0/4 dev lo
  python -m localtorrent seed ../sample-pack.ltorrent --port 6881 &
  sleep 1.5
  python -m localtorrent download ../sample-pack.ltorrent --output ../out --port 6882 & wait'

# 4. compare
(cd sample-pack && find . -type f | sort | xargs sha256sum) > /tmp/a
(cd out       && find . -type f | sort | xargs sha256sum) > /tmp/b && diff /tmp/a /tmp/b && echo IDENTICAL
```

| Behaviour | How it was proven |
|---|---|
| UDP multicast discovery finds a peer with the same info-hash | Seeder log: `Discovered peer at 0.0.0.0:6882` → `Added peer 127.0.0.1:6882. Total peers: 1`, 1.5 s after the leecher started. Both nodes discovered each other. |
| A node ignores its own announces | Only one peer is added per node in the two-node run; the seeder never connects to itself despite announcing on the same socket. |
| Handshake, Bitfield, Unchoke arrive in that order | Raw-socket probe (`peer.py` handshake replayed by hand): `recv 0x01 fc` — six 1-bits for a 6-piece torrent — then `recv 0x08`. |
| Multi-file torrent with pieces spanning file boundaries | Piece 2 of the test torrent maps to `(audio.bin, 524288, …, 175712)` + `(video.bin, 0, …, 348576)` via `Torrent._get_piece_mapping`; verified piece 2 downloaded fine. |
| Rarity-first picker | `PiecePicker.get_next_block_request` sorts candidates by `piece_counts` ascending; with one seeder every piece has count 1, so blocks come out in piece order — exactly the 0→25 order in the log. |
| 5-deep request pipeline | `PeerConnection.max_pending_requests = 5`; `_send_requests` loops `while len(peer.pending_requests) < 5`. Each `Piece` received frees one slot and refills it. |
| Every piece SHA-256 verified before disk | 26 × `Successfully downloaded and verified piece N` from `PeerManager._peer_message_loop`, each after `Torrent.write_piece` returned `True`. |
| Downloaded bytes are identical to the source | `sha256sum` of all 5 files before and after: identical, `diff` of the two listings is empty. |
| A corrupt piece is rejected and never written | Seeder's copy of `video.bin` had one byte flipped in piece 15. Leecher: 25 × `verified piece`, then `Hash mismatch for piece 15 … Redownloading…` repeating. `write_piece` returned `False`, nothing was written for that piece. |
| A seeder dying mid-transfer is noticed, not hung on | Seeder `kill -9` 0.4 s into a 300 MB download (49 of 573 pieces in): leecher logs `ERROR Error in message loop for 127.0.0.1: [Errno 104] Connection reset by peer` within 1 ms. The peer leaves the set and its requested blocks return to the picker (`remove_peer` runs those steps first). It then idles — there is nobody left to ask. |

Timing: 26 pieces in 200 ms wall time on loopback (≈ 65 MiB/s), bounded by the 16 KiB block size and one peer — not a LAN figure.

---

## ⚠️ Limitations & honest notes

- **LAN-only, by design.** Discovery is link-local multicast with TTL 2. There is no DHT, no tracker, no way to reach a peer your multicast packets can't reach. Across the internet it simply does not work.
- **Multicast is a hard dependency.** If UDP 6882 can't be bound, discovery logs an error and the node sits idle — it will never connect. Some Wi-Fi drivers and power-managed links drop multicast loopback (this machine's `wlo1` did), so two nodes on the *same* laptop may not see each other on Wi-Fi; Ethernet and `lo` with a multicast route work. There is no manual "add peer IP" fallback.
- **The seeder trusts its files.** `seed` sets the bitfield to *all pieces* without hashing anything on disk. If a file is missing, `_read_piece_sync` returns `b""` and the seeder silently ignores every request for that piece — the leecher sees a peer that never answers, not an error. A partial seeder is therefore indistinguishable from a stuck one.
- **A bad seeder means an endless retry loop.** Hash mismatch re-requests the same piece from the same peers with no backoff, no blacklist and no cap. In the corrupt-piece test the leecher logged the mismatch ~every 8 ms until killed. Good news: nothing wrong ever reaches the disk.
- **Not a BitTorrent client.** No bencode, no `.torrent` support (the GUI intercepts a `.torrent` path and tries to `json.load` it — it will fail), SHA-256 instead of SHA-1, 32-byte info_hash, no `Interested` handshake, no `Cancel`, no endgame mode, no encryption, no resume state on disk. The `HOW_IT_WORKS.md` in this repo describes an endgame mode and 30-second announces; the code has neither — it announces every 5 s.
- **Every node re-downloads from scratch.** On restart the bitfield starts empty. The GUI marks a torrent complete if `output_dir/<name>` exists — without hashing it — which for folder torrents is the wrong path (see the path note), so it mostly does nothing.
- **A dead peer leaves a traceback in the log.** `PeerConnection.close()` awaits `wait_closed()`, which raises `ConnectionResetError` when the other end was killed. `remove_peer` has already done its useful work by then, but the `finally` block surfaces an unretrieved-task traceback instead of a clean `Removed peer` line.
- **Discovery is per-process with one fixed port.** All torrent tasks in one GUI share one UDP socket and announce loop. Several processes on one host all bind `:6882` without error (`SO_REUSEADDR`) — but only one of them receives any given multicast datagram, so a second process on the same host may never discover anything.
- **`create .` makes a nameless torrent.** `Path('.').name` is `''`, so the output is literally `.ltorrent` with `"name": ""`, and the GUI's *file exists* completion check can never match it. Pass a real path (`create ~/Photos/holiday-2026`), not `.`.
- **The GUI is plain Tkinter.** Dark theme, one table, four buttons. No pause/resume, no speed graph, no per-file selection, no piece map. Nodes dial each other in both directions after discovery, so two CLI nodes see `Total peers: 2` for one remote host — each direction is its own socket.
- **The Tkinter GUI has only been driven under Xvfb on Linux.** The Windows build path (`build_windows_wine.sh` → Inno Setup) is in the repo but was not executed for this README; `packaging/localtorrent.iss` also still points at `https://github.com/Dom-torrento/localtorrent`, not this repository.
- **No tests in the repo.** The verification above is what was run; nothing automates it.

---

## 🛠 Repo layout

```tree
localtorrent/
├── __main__.py                 # CLI: create · seed · download · gui; a bare .ltorrent path opens the GUI
├── engine/
│   ├── discovery.py            # UDP multicast announce/listen on 239.255.255.250:6882
│   ├── metainfo.py             # .ltorrent (JSON) create/read/write, info_hash = sha256(canonical JSON)
│   ├── peer.py                 # PeerConnection: handshake, length-prefixed send/read, 5-slot pipeline
│   ├── peer_manager.py         # peer set, choke loop, message loop, piece assembly, Have broadcast
│   ├── piece_picker.py         # rarity-first selection of the next 16 KiB block
│   ├── runner.py               # EngineThread: background asyncio loop for the GUI
│   └── torrent.py              # piece ↔ file mapping, SHA-256 check, read/write
└── gui/
    └── app.py                  # Tkinter window (table + toolbar + status bar), polls the engine
packaging/
├── AppDir/                     # AppRun, .desktop, icon — filled by build_appimage.sh
├── build_appimage.sh           # venv → PyInstaller → appimagetool → dist/LocalTorrent-x86_64.AppImage
├── build_windows_wine.sh       # Windows Python in Wine → PyInstaller → dist/LocalTorrent-Windows.exe
├── build_windows_installer.sh  # Inno Setup 6.7.2 in Wine → dist/LocalTorrent-Windows-Setup.exe
└── localtorrent.iss            # installer script; registers .ltorrent
docs/                           # README images, their SVG sources, render-terminal-card.py
localtorrent.spec                # PyInstaller spec (Tkinter hidden imports, windowed, .ico)
HOW_IT_WORKS.md · localtorrent_spec.md
requirements.txt                # no runtime dependencies — comments only
```

**Regenerate the diagrams:** the two SVGs in `docs/` are hand-written against the code; edit and run `rsvg-convert -w 1600 docs/architecture.svg -o docs/architecture.png`. The terminal card comes from a real log: `python docs/render-terminal-card.py <run-dir> "footer" > loopback-transfer.svg && rsvg-convert -w 1600 loopback-transfer.svg -o docs/loopback-transfer.png`.

---

## License

No licence file is present in the repository. The code is published on GitHub; treat it as all-rights-reserved until the author adds one.
