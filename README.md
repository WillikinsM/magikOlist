# magikOlist

> **YouTube Music True-Shuffle, Offline Playlist Chunker for Simple Devices, Collaborative Contributor Extractor & Zero-Knowledge Playlist Manager.**

![magikOlist Desktop Cockpit](docs/screenshots/desktop-cockpit.png)

magikOlist solves the practical frustrations of managing large YouTube Music playlists:

1. **Unbiased True Shuffle with Live Progress & Quota Guard**: Replaces YouTube Music's repetitive recommendation bias with a cryptographically uniform Fisher-Yates shuffle—either **in-place** or as a **separate copy** (with an optional custom name or short `<Original> (Shuffled)` default)—complete with a live track-by-track progress bar, ETA, and YouTube API daily quota estimator.
2. **Offline Playlist Chunks for Simple Devices**: Splits large libraries into lightweight chunks (e.g., 150 tracks each) with customizable naming templates (`{n}`, `{start}`, `{end}`, `{name}`) and zero-knowledge rolling rotations so simple devices, older phones, and low-memory players can download YouTube Music offline without freezing or truncating.
3. **Collaborative Contributor Track Extractor**: For multi-owner / collaborative playlists, detects who added each track, lets you filter by contributor, and extracts all tracks from a specific contributor into a brand-new playlist in one click.
3. **Account & Collaborative Playlist Picker**: Automatically lists playlists created on your connected YouTube account and remembers any pasted collaborative playlist links locally in your browser.
4. **Driving / Big-Button View**: Dedicated fullscreen OLED cockpit view (`#070709` obsidian + `#FF6B00` night-gauge amber) with oversized touch pads for one-tap shuffling and pushing your next offline playlist chunk.
5. **AI Vibe Extraction (Optional BYOK)**: Extracts mood-based sub-playlists from your indexed library using your own optional Google Gemini API key.
6. **Zero-Knowledge Privacy by Default**: User OAuth tokens, playlist caches, and API keys live exclusively in your browser (`IndexedDB`) with **0 bytes persisted on the server**. Opt-in **24/7 Server Automation** uses **AES-256-GCM** encryption and lets you pick your own auto-refresh day and time—toggling it off immediately purges your encrypted keys and cached playlist from the server.

---

## Architecture & Technology Stack

- **Frontend**: [Preact](https://preactjs.com/) + [Vite](https://vitejs.dev/) + [Tailwind CSS](https://tailwindcss.com/)
  - "The Night Cockpit" Hi-Fi design system
  - Client-side `IndexedDB` storage with live Zero-Knowledge Architecture inspector
  - Installable PWA with custom SVG/PNG icon suite
- **Backend**: Python 3.11+ with [FastAPI](https://fastapi.tiangolo.com/)
  - Official **YouTube Data API v3** (`playlists`, `playlistItems`) for OAuth sessions with polite jittered pacing and automatic HTTP `409`/`429` exponential backoff
  - **AES-256-GCM** envelope encryption (HKDF-SHA256) for opt-in 24/7 scheduled automation (APScheduler)
- **Database**: SQLite (WAL mode) — untouched during standard zero-knowledge browser sessions
- **Observability**: Prometheus metrics (`/metrics`), health probes (`/healthz`, `/readyz`), and structured JSON logging
- **Containerization**: Rootless multi-stage [Containerfile](Containerfile) (`USER appuser`, UID 10001, `--cap-drop=ALL`)

---

## Self-Hosting Tutorial

Magikolist runs anywhere containers run (local workstation, home server, or any Linux host).

### Step 1: Register Your App in Google Cloud (One-Time Server Owner Setup)

To allow users to click **Connect Account** and sign in with Google, register your Magikolist instance once in Google Cloud Console to obtain a `YTMUSIC_CLIENT_ID` and `YTMUSIC_CLIENT_SECRET`.

> **Note:** Only the server owner performs this setup once. Visitors opening your site never create or enter a Client ID—they simply click **Connect Account** and approve access on Google.

1. Open the [Google Cloud Console](https://console.cloud.google.com/) and create a new project (e.g., `Magikolist`).
2. Go to **APIs & Services → Library**, search for **YouTube Data API v3**, and click **Enable**.
3. Go to **APIs & Services → OAuth consent screen**:
   - Choose **External** (or Internal for Google Workspace) and fill in the app name (`Magikolist`) and your support email.
   - Under **Scopes**, add `https://www.googleapis.com/auth/youtube`.
   - If your app is in **Testing** publishing status, add the Google accounts that will sign in under **Test users** (or publish the app to Production for open access).
4. Go to **APIs & Services → Credentials**:
   - Click **+ Create Credentials → OAuth client ID**.
   - For **Application type**, select **TVs and Limited Input devices**.
   - Name it `Magikolist Device Client` and click **Create**.
5. Copy the generated **Client ID** and **Client Secret** — you will paste them into `.env` in the next step.

---

### Step 2: Configure Environment (`.env`)

Clone the repository and create your `.env` file from `.env.example`:

```bash
git clone https://github.com/your-username/magikolist.git
cd magikolist
cp .env.example .env
chmod 600 .env
```

Open `.env` and set your Google OAuth credentials and a random 32+ character `SECRET_KEY`:

```dotenv
# Google OAuth 2.0 Device Flow ("TVs and Limited Input devices" client)
YTMUSIC_CLIENT_ID=your-client-id.apps.googleusercontent.com
YTMUSIC_CLIENT_SECRET=your-client-secret

# Master encryption key used only when a user opts into 24/7 server automation
SECRET_KEY=replace-with-a-random-32-character-secret-key
```

---

### Step 3: Build & Run with Podman (or Docker)

```bash
podman-compose up -d --build
```

*(Or with Docker: `docker compose -f podman-compose.yml up -d --build`)*

Open **`http://localhost:8080`** in your browser.

#### Optional: Run as a `systemd` User Service (Auto-Start on Boot)
```bash
podman generate systemd --name magikolist --files
systemctl --user enable --now container-magikolist.service
```

---

## User Guide: Using Magikolist

### 1. Connect Your YouTube Music Account
1. In the **Master Deck** at the top of the page, click **Connect Account**.
2. Magikolist displays an 8-character code and a link to **`google.com/device`** (with a **Copy code** button).
3. Open `google.com/device`, paste the code, and click **Allow** on your Google account.
4. Magikolist detects approval automatically and stores your OAuth token exclusively in your browser's `IndexedDB`.

### 2. Select or Load Your Playlist
1. Choose one of your created playlists from the dropdown in the **Master Deck**, or paste any playlist URL/ID (including collaborative playlists owned by someone else) and click **Load playlist**.
2. Pasted playlists are remembered locally in your browser so you can switch between them anytime from the dropdown.

### 3. True Shuffle with Live Progress
1. Choose **In-place** (reorders your playlist directly) or **Separate copy** (creates a new shuffled playlist—leave the name blank for `<Original> (Shuffled)` or enter a custom name).
2. Click **Shuffle playlist in-place** (or **Create shuffled copy**) and watch the live track-by-track progress bar and ETA.

### 4. Offline Playlist Chunks & Scheduled Rotation
1. In **Offline playlist chunks**, choose your chunk size (`50–300` tracks, default `150 tracks`).
2. **Split playlists**: Customize the naming pattern using `{n}`, `{start}`, `{end}`, and `{name}` (with a live preview), then click **Create on YT** to publish lightweight offline-ready chunks to your library.
3. **Weekly rotation**: Maintains a single rotating offline playlist refreshed with fresh unplayed tracks.
4. **24/7 Server Automation (Optional)**: Enable in **Settings & privacy** and pick your preferred auto-refresh day and time. Toggling it off immediately deletes your encrypted keys and cached playlist from the server.

### 5. Verifying & Clearing Local Data
Click **Zero data on server** (or **24/7 vault active**) in the top bar at any time to inspect what is stored locally vs. on the server and wipe all browser data in one click with **Clear All Local Data**.

---

## YouTube Data API Quota & Large Playlists

magikOlist uses the official **YouTube Data API v3** for authenticated writes (reordering tracks and creating playlists) so users only need a standard 1-click Google OAuth login—no browser cookies or DevTools workarounds.

Because of Google Cloud's default API quota limits, keep these numbers in mind:

- **Default Google Cloud quota**: **10,000 units/day** per Google Cloud project (resets daily at midnight Pacific Time).
- **Cost per track write**: Moving or inserting 1 track (`playlistItems.update` / `playlistItems.insert`) costs **50 units** → **~199 track writes/day** on the default free quota.
- **How magikOlist handles large playlists (1,000+ / 2,800+ tracks)**:
  1. **Smart Shuffle Top 150 (Default for playlists > 180 tracks)**: Runs Fisher-Yates randomization across **all** tracks in your playlist (so songs at the bottom have the exact same chance as songs at the top), remembers which tracks were already pulled locally in `IndexedDB`, and moves **150 fresh unplayed tracks** to the top of your playlist (or into a 150-track copy). That costs **7,500 units**, fitting inside the free daily quota every day without errors.
  2. **Offline Playlist Chunks & Weekly Rotation**: Publishing a 150-track offline chunk also fits comfortably within the daily limit (**7,550 units**).
  3. **Want 1-shot full shuffles of 1,000+ tracks?**: As the self-hoster, you can request a free quota increase in Google Cloud Console (**APIs & Services → YouTube Data API v3 → Quotas**) and select **Full** in the Master Deck.

---

## Observability & Health Endpoints

- **Web Application**: `http://localhost:8080/`
- **Prometheus Metrics**: `http://localhost:8080/metrics`
- **Liveness Probe**: `http://localhost:8080/healthz`
- **Readiness Probe**: `http://localhost:8080/readyz`

---

## License

Licensed under the **PolyForm Noncommercial License 1.0.0** — see [LICENSE](LICENSE) for full details.

- **Free for personal & non-commercial use**: You may view, fork, self-host, and modify Magikolist for personal, educational, or non-commercial purposes.
- **Commercial rights reserved**: Selling, reselling, paid SaaS hosting, or any other commercial use is not permitted without a separate commercial license from the author.
