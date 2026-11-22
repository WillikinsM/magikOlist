"""Command Line Interface for Magikolist."""

import argparse
import sys
import uvicorn
from rich.console import Console
from rich.table import Table
from magikolist.core.config import settings
from magikolist.db.database import db_manager
from magikolist.repositories.sqlite import SQLitePlaylistRepository, SQLiteTrackRepository, SQLiteBackupRepository
from magikolist.services.shuffler import ShuffleService
from magikolist.services.partitioner import CarPartitionerService
from magikolist.yt.adapter import YouTubeMusicAdapter

console = Console()


def cmd_serve(args):
    """Starts the Magikolist Web server."""
    console.print(f"[bold cyan]Starting Magikolist on {args.host}:{args.port}...[/bold cyan]")
    uvicorn.run(
        "magikolist.api.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_level="info",
    )


def cmd_sync(args):
    """Syncs a YouTube playlist and caches tracks locally."""
    console.print(f"[yellow]Syncing playlist: {args.playlist_id}...[/yellow]")
    db_manager.init_db()
    detail = YouTubeMusicAdapter.fetch_playlist(args.playlist_id)

    playlist_repo = SQLitePlaylistRepository()
    track_repo = SQLiteTrackRepository()
    playlist_repo.save_playlist(detail)
    track_repo.save_tracks(detail.playlist_id, detail.tracks)

    console.print(f"[bold green]Successfully synced {len(detail.tracks)} songs from '{detail.title}'![/bold green]")


def cmd_shuffle(args):
    """Shuffles the playlist with safety backup."""
    db_manager.init_db()
    playlist_repo = SQLitePlaylistRepository()
    track_repo = SQLiteTrackRepository()
    backup_repo = SQLiteBackupRepository()

    playlist = playlist_repo.get_playlist(args.playlist_id)
    if not playlist:
        console.print("[red]Playlist not found locally. Running sync first...[/red]")
        playlist = YouTubeMusicAdapter.fetch_playlist(args.playlist_id)
        playlist_repo.save_playlist(playlist)
        track_repo.save_tracks(playlist.playlist_id, playlist.tracks)

    service = ShuffleService(backup_repo, track_repo)
    console.print(f"[yellow]Shuffling {len(playlist.tracks)} tracks (mode: {args.mode})...[/yellow]")
    shuffled, mirror_id = service.execute_shuffle(
        playlist_id=playlist.playlist_id,
        playlist_title=playlist.title,
        tracks=playlist.tracks,
        mode=args.mode,
    )
    console.print(f"[bold green]True shuffle complete! ({len(shuffled)} songs reordered)[/bold green]")
    if mirror_id:
        console.print(f"[cyan]Mirror playlist created: {mirror_id}[/cyan]")


def cmd_divide(args):
    """Divides a playlist into car-friendly offline blocks."""
    db_manager.init_db()
    playlist_repo = SQLitePlaylistRepository()
    track_repo = SQLiteTrackRepository()

    playlist = playlist_repo.get_playlist(args.playlist_id)
    if not playlist:
        console.print("[red]Playlist not found locally. Run sync first.[/red]")
        sys.exit(1)

    partitioner = CarPartitionerService(track_repo)
    blocks = partitioner.generate_disjoint_blocks(playlist.tracks, block_size=args.block_size)

    table = Table(title=f"Car Blocks for {playlist.title} (Block Size: {args.block_size})")
    table.add_column("Block", justify="center", style="cyan")
    table.add_column("Title", style="magenta")
    table.add_column("Tracks", justify="right", style="green")

    for b in blocks:
        table.add_row(str(b.block_index), b.title, str(b.track_count))

    console.print(table)
    console.print(f"[green]Total {len(blocks)} blocks generated. All {len(playlist.tracks)} songs covered without overlap![/green]")


def main():
    parser = argparse.ArgumentParser(description="Magikolist CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # serve
    serve_parser = subparsers.add_parser("serve", help="Start Web server")
    serve_parser.add_argument("--host", default=settings.HOST)
    serve_parser.add_argument("--port", type=int, default=settings.PORT)
    serve_parser.add_argument("--reload", action="store_true")
    serve_parser.set_defaults(func=cmd_serve)

    # sync
    sync_parser = subparsers.add_parser("sync", help="Sync YouTube playlist")
    sync_parser.add_argument("playlist_id", help="Playlist ID or URL")
    sync_parser.set_defaults(func=cmd_sync)

    # shuffle
    shuffle_parser = subparsers.add_parser("shuffle", help="Shuffle playlist")
    shuffle_parser.add_argument("playlist_id", help="Playlist ID or URL")
    shuffle_parser.add_argument("--mode", choices=["in_place", "mirror"], default="in_place")
    shuffle_parser.set_defaults(func=cmd_shuffle)

    # divide
    divide_parser = subparsers.add_parser("divide", help="Divide playlist into car blocks")
    divide_parser.add_argument("playlist_id", help="Playlist ID or URL")
    divide_parser.add_argument("--block-size", type=int, default=150)
    divide_parser.set_defaults(func=cmd_divide)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
