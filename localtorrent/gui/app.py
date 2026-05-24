import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import logging
import os
import sys
from pathlib import Path
from localtorrent.engine.runner import EngineThread
from localtorrent.engine.metainfo import create_torrent, write_torrent

logger = logging.getLogger(__name__)


def _setup_gui_logging() -> Path:
    """Log to a file so GUI launchers (Gear Lever, file managers) don't open a terminal."""
    log_dir = Path.home() / ".local" / "share" / "localtorrent"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "localtorrent.log"

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
        handlers=[logging.FileHandler(log_file, encoding="utf-8")],
    )
    # Silence stdout/stderr so no terminal is spawned by the launcher
    if not sys.stdout or not sys.stdout.isatty():
        sys.stdout = open(os.devnull, "w")
        sys.stderr = open(os.devnull, "w")
    return log_file

class LocalTorrentApp(tk.Tk):
    def __init__(self, torrent_file=None):
        super().__init__()
        self.title("LocalTorrent")
        self.geometry("850x620")
        
        # Load window icon
        if hasattr(sys, '_MEIPASS'):
            icon_path = Path(sys._MEIPASS) / "packaging" / "localtorrent.png"
        else:
            icon_path = Path(__file__).resolve().parents[2] / "packaging" / "localtorrent.png"
            
        if icon_path.exists():
            try:
                img = tk.PhotoImage(file=str(icon_path))
                self.iconphoto(False, img)
            except Exception as e:
                logger.debug(f"Failed to load icon: {e}")
        
        self.engine = EngineThread()
        self.engine.start()
        
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self.on_closing)
        
        # Start polling loop
        self.after(500, self._poll_engine)
        if torrent_file:
            self.after(1000, lambda: self.auto_add_torrent(torrent_file))
        
    def _build_ui(self):
        # Premium Dark Theme Colors (Slate/Zinc palette)
        bg_dark = "#09090b"      # Zinc-950
        bg_card = "#18181b"      # Zinc-900
        bg_card_alt = "#27272a"  # Zinc-800
        accent_color = "#06b6d4" # Cyan-500
        accent_hover = "#0891b2" # Cyan-600
        fg_white = "#fafafa"     # Zinc-50
        fg_muted = "#a1a1aa"     # Zinc-400
        border_color = "#3f3f46" # Zinc-700
        
        # Configure main window
        self.configure(bg=bg_dark)
        
        # Configure ttk styles
        style = ttk.Style(self)
        if 'clam' in style.theme_names():
            style.theme_use('clam')
            
        # Base defaults
        style.configure(".", background=bg_dark, foreground=fg_white, font=("Segoe UI", 10))
        style.configure("TFrame", background=bg_dark)
        
        # Header / Brand Label Styles
        style.configure("Header.TFrame", background=bg_dark)
        style.configure("Logo.TLabel", background=bg_dark, foreground=accent_color, font=("Segoe UI", 16, "bold"))
        style.configure("SubLogo.TLabel", background=bg_dark, foreground=fg_muted, font=("Segoe UI", 9))
        
        # Tool Button Style
        style.configure("TButton", 
                        background=bg_card, 
                        foreground=fg_white, 
                        borderwidth=1, 
                        bordercolor=border_color,
                        darkcolor=bg_card,
                        lightcolor=bg_card,
                        relief="flat", 
                        padding=(14, 8), 
                        font=("Segoe UI", 9, "bold"))
                        
        style.map("TButton",
                  background=[("active", accent_color), ("pressed", accent_hover)],
                  foreground=[("active", bg_dark), ("pressed", bg_dark)],
                  bordercolor=[("active", accent_color)])
                  
        # Danger / Remove Button Style
        style.configure("Danger.TButton", 
                        background=bg_card, 
                        foreground="#f43f5e",  # Rose-500
                        borderwidth=1, 
                        bordercolor=border_color,
                        darkcolor=bg_card,
                        lightcolor=bg_card,
                        relief="flat", 
                        padding=(14, 8), 
                        font=("Segoe UI", 9, "bold"))
                        
        style.map("Danger.TButton",
                  background=[("active", "#f43f5e"), ("pressed", "#e11d48")],
                  foreground=[("active", fg_white), ("pressed", fg_white)],
                  bordercolor=[("active", "#f43f5e")])
        
        # Treeview Layout and Row Styling
        style.configure("Treeview", 
                        background=bg_card, 
                        fieldbackground=bg_card, 
                        foreground=fg_white, 
                        rowheight=34,
                        borderwidth=0,
                        font=("Segoe UI", 10))
                        
        style.configure("Treeview.Heading", 
                        background=bg_dark, 
                        foreground=fg_white, 
                        font=("Segoe UI", 9, "bold"),
                        borderwidth=1,
                        bordercolor=border_color,
                        padding=(8, 8))
                        
        style.map("Treeview", 
                  background=[("selected", accent_color)],
                  foreground=[("selected", bg_dark)])
                  
        style.map("Treeview.Heading",
                  background=[("active", border_color), ("pressed", border_color)])

        # Scrollbar Customization (Clam)
        style.configure("Vertical.TScrollbar", 
                        background=bg_card_alt, 
                        troughcolor=bg_dark, 
                        bordercolor=border_color, 
                        arrowcolor=fg_muted, 
                        relief="flat")
                        
        # Header layout
        header_frame = ttk.Frame(self, padding=(15, 15, 15, 5), style="Header.TFrame")
        header_frame.pack(side=tk.TOP, fill=tk.X)
        
        logo_label = ttk.Label(header_frame, text="⚡ LocalTorrent", style="Logo.TLabel")
        logo_label.pack(side=tk.LEFT, anchor=tk.W)
        
        desc_label = ttk.Label(header_frame, text="   Local Network Peer-to-Peer Sharing", style="SubLogo.TLabel")
        desc_label.pack(side=tk.LEFT, anchor=tk.S, pady=(0, 2))
        
        # Toolbar layout
        toolbar = ttk.Frame(self, padding=(15, 5, 15, 10))
        toolbar.pack(side=tk.TOP, fill=tk.X)
        
        btn_add = ttk.Button(toolbar, text="Add Torrent", command=self.on_add_torrent)
        btn_add.pack(side=tk.LEFT, padx=(0, 6))
        
        btn_share_file = ttk.Button(toolbar, text="Share File", command=self.on_share_file)
        btn_share_file.pack(side=tk.LEFT, padx=6)
        
        btn_share_folder = ttk.Button(toolbar, text="Share Folder", command=self.on_share_folder)
        btn_share_folder.pack(side=tk.LEFT, padx=6)
        
        btn_remove = ttk.Button(toolbar, text="Remove", command=self.on_remove_torrent, style="Danger.TButton")
        btn_remove.pack(side=tk.LEFT, padx=6)
        
        # Main Treeview Area
        main_frame = ttk.Frame(self, padding=(15, 5, 15, 0))
        main_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        
        columns = ("name", "size", "progress", "status", "peers")
        self.tree = ttk.Treeview(main_frame, columns=columns, show="headings")
        
        self.tree.heading("name", text="Name")
        self.tree.heading("size", text="Size")
        self.tree.heading("progress", text="Progress")
        self.tree.heading("status", text="Status")
        self.tree.heading("peers", text="Peers")
        
        self.tree.column("name", width=360, anchor=tk.W)
        self.tree.column("size", width=100, anchor=tk.CENTER)
        self.tree.column("progress", width=100, anchor=tk.CENTER)
        self.tree.column("status", width=100, anchor=tk.CENTER)
        self.tree.column("peers", width=80, anchor=tk.CENTER)
        
        scrollbar = ttk.Scrollbar(main_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Status bar
        style.configure("StatusBar.TFrame", background="#18181b")
        style.configure("StatusBar.TLabel",
                        background="#18181b",
                        foreground="#71717a",
                        font=("Segoe UI", 9))
        status_bar = ttk.Frame(self, padding=(15, 4, 15, 6), style="StatusBar.TFrame")
        status_bar.pack(side=tk.BOTTOM, fill=tk.X)
        
        self._status_torrents = tk.StringVar(value="Torrents: 0")
        self._status_peers = tk.StringVar(value="Peers: 0")
        self._status_version = tk.StringVar(value="LocalTorrent v1.0 · Local Network Only")
        
        ttk.Label(status_bar, textvariable=self._status_torrents, style="StatusBar.TLabel").pack(side=tk.LEFT)
        ttk.Label(status_bar, text="  |  ", style="StatusBar.TLabel").pack(side=tk.LEFT)
        ttk.Label(status_bar, textvariable=self._status_peers, style="StatusBar.TLabel").pack(side=tk.LEFT)
        ttk.Label(status_bar, textvariable=self._status_version, style="StatusBar.TLabel").pack(side=tk.RIGHT)

    def on_add_torrent(self):
        file_path = filedialog.askopenfilename(filetypes=[("LocalTorrent", "*.ltorrent")])
        if not file_path:
            return
            
        dest_path = filedialog.askdirectory(title="Select Download Location")
        if not dest_path:
            return
            
        logger.info(f"Adding torrent: {file_path} to {dest_path}")
        self.engine.add_torrent(file_path, dest_path)

    def on_share_file(self):
        target_path = filedialog.askopenfilename(title="Select File to Share")
        if target_path:
            self._create_torrent_from_path(target_path)

    def on_share_folder(self):
        target_path = filedialog.askdirectory(title="Select Folder to Share")
        if target_path:
            self._create_torrent_from_path(target_path)

    def _create_torrent_from_path(self, target_path):
        try:
            t_dict = create_torrent(target_path)
            out_name = f"{t_dict['name']}.ltorrent"
            write_torrent(t_dict, out_name)
            messagebox.showinfo("Success", f"Torrent created: {out_name}")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to create torrent: {e}")

    def on_remove_torrent(self):
        selection = self.tree.selection()
        if not selection:
            return
            
        for item in selection:
            info_hash = item
            self.engine.remove_torrent(info_hash)
            logger.info(f"Removed torrent {info_hash}")

    def _poll_engine(self):
        # The engine maintains a dictionary: { "info_hash": { "name": ..., "size": ..., ... } }
        with self.engine._lock:
            torrents = dict(self.engine.active_torrents)
            
        existing_items = self.tree.get_children()
        total_peers = 0
        
        for info_hash, data in torrents.items():
            peers = data.get("peers", 0)
            total_peers += peers
            values = (
                data.get("name", "Unknown"),
                data.get("size", "0 B"),
                f"{data.get('progress', 0.0):.1f}%",
                data.get("status", "Stopped"),
                peers
            )
            
            if info_hash in existing_items:
                self.tree.item(info_hash, values=values)
            else:
                self.tree.insert("", tk.END, iid=info_hash, values=values)
                
        # Remove deleted torrents
        for item_id in existing_items:
            if item_id not in torrents:
                self.tree.delete(item_id)
        
        # Update status bar
        self._status_torrents.set(f"Torrents: {len(torrents)}")
        self._status_peers.set(f"Peers: {total_peers}")
                
        self.after(500, self._poll_engine)

    def on_closing(self):
        logger.info("GUI closing, stopping engine...")
        # Signal the background asyncio loop to stop.
        # EngineThread is a daemon thread — it will be killed automatically
        # when the main process exits, so we don't block on join().
        self.engine.stop()
        self.destroy()

    def auto_add_torrent(self, file_path):
        if not file_path or not os.path.exists(file_path):
            return
        dest_path = filedialog.askdirectory(title=f"Select Download Location for {os.path.basename(file_path)}")
        if not dest_path:
            return
        logger.info(f"Auto-adding torrent: {file_path} to {dest_path}")
        self.engine.add_torrent(file_path, dest_path)


def run_gui(torrent_file=None):
    log_file = _setup_gui_logging()
    # Log where the log file is (only visible in the log file itself)
    logging.getLogger(__name__).info("LocalTorrent GUI starting. Log: %s", log_file)
    app = LocalTorrentApp(torrent_file=torrent_file)
    app.mainloop()
