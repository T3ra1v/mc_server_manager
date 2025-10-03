# server_manager.py
import os
import subprocess
import tkinter as tk
import threading
from tkinter import ttk, filedialog, messagebox
from pathlib import Path

APP_DIR = Path(__file__).parent.resolve()
CONFIG_FILE = Path.cwd() / "config.txt"
INFO_FILE = Path.cwd() / "info.txt"

DEFAULT_SEARCH_PATH = str(APP_DIR)

# ------------------ Utility: read/write config ------------------
def read_config_path():
    if CONFIG_FILE.exists():
        try:
            for line in CONFIG_FILE.read_text(encoding="utf-8").splitlines():
                if line.strip().startswith("path="):
                    return line.strip()[5:]
        except Exception:
            pass
    return DEFAULT_SEARCH_PATH

def write_config_path(p):
    CONFIG_FILE.write_text(f"path={p}", encoding="utf-8")

# ------------------ Parse server.properties ------------------
def read_server_properties(path):
    props = {}
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            for raw in f:
                line = raw.rstrip("\n")
                if "=" in line:
                    key, val = line.split("=", 1)
                    props[key.strip()] = val
    except Exception:
        pass
    return props

def write_server_properties(path, newprops):
    # Alle Zeilen lesen und Schlüssel ersetzen, andere unverändert lassen
    lines = []
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()
    except Exception:
        # wenn die Datei nicht existiert, aus Schlüsseln erstellen
        with open(path, "w", encoding="utf-8") as f:
            for k, v in newprops.items():
                f.write(f"{k}={v}\n")
        return
    out = []
    seen = set()
    for line in lines:
        if "=" in line:
            key = line.split("=", 1)[0].strip()
            if key in newprops:
                out.append(f"{key}={newprops[key]}\n")
                seen.add(key)
            else:
                out.append(line)
        else:
            out.append(line)
    # alle neuen Schlüssel anhängen, die nicht in der Datei sind
    for k, v in newprops.items():
        if k not in seen:
            out.append(f"{k}={v}\n")
    with open(path, "w", encoding="utf-8") as f:
        f.writelines(out)

# ------------------ Scan filesystem ------------------
def find_server_dirs_gen(root_path):
    """
    Generator: liefert Serverordner nacheinander.
    """
    for dirpath, dirnames, filenames in os.walk(root_path):
        has_bat = any(fn.lower().endswith(".bat") for fn in filenames)
        has_props = "server.properties" in filenames
        if has_bat and has_props:
            yield os.path.abspath(dirpath)

# ------------------ Build hierarchical tree ------------------
def build_tree(root_path, server_dirs):
    """
    Build nested dict tree from server_dirs relative to root_path.
    Each node: { "children": {}, "is_server": bool, "abs_path": path_if_server_else_None }
    """
    root_path = os.path.abspath(root_path)
    tree = {"children": {}, "is_server": False, "abs_path": None, "name": os.path.basename(root_path) or root_path}
    for d in server_dirs:
        rel = os.path.relpath(d, root_path)
        parts = rel.split(os.sep)
        node = tree
        for i, part in enumerate(parts):
            if part not in node["children"]:
                node["children"][part] = {"children": {}, "is_server": False, "abs_path": None, "name": part}
            node = node["children"][part]
        node["is_server"] = True
        node["abs_path"] = os.path.abspath(d)
    return tree

# ------------------ GUI ------------------
class ServerManagerApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Server Manager")
        self.geometry("900x600")
        self.search_path = read_config_path()
        self.server_entries = []  # Liste der dicts per server (als Referenz)
        self.create_menu()
        self.create_widgets()
        self.refresh_tree()

    def create_menu(self):
        menubar = tk.Menu(self)
        action_menu = tk.Menu(menubar, tearoff=0)
        action_menu.add_command(label="Info", command=self.show_info)
        action_menu.add_command(label="Einstellungen", command=self.show_settings)
        menubar.add_cascade(label="Menü", menu=action_menu)
        self.config(menu=menubar)

    def create_widgets(self):
        top_frame = ttk.Frame(self)
        top_frame.pack(fill=tk.X, padx=8, pady=6)

        path_label = ttk.Label(top_frame, text="Suche in:")
        path_label.pack(side=tk.LEFT)
        self.path_var = tk.StringVar(value=self.search_path)
        self.path_entry = ttk.Entry(top_frame, textvariable=self.path_var, width=60)
        self.path_entry.pack(side=tk.LEFT, padx=6)
        browse_btn = ttk.Button(top_frame, text="Durchsuchen", command=self.browse_path)
        browse_btn.pack(side=tk.LEFT, padx=4)
        refresh_btn = ttk.Button(top_frame, text="Refresh", command=self.refresh_tree)
        refresh_btn.pack(side=tk.LEFT, padx=4)

        # Suchleiste
        search_frame = ttk.Frame(self)
        search_frame.pack(fill=tk.X, padx=8, pady=(0,6))
        ttk.Label(search_frame, text="Suche Ordner:").pack(side=tk.LEFT)
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.refresh_tree())
        self.search_entry = ttk.Entry(search_frame, textvariable=self.search_var)
        self.search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=6)

        # scrollbarer Bereich für Baum/Liste
        container = ttk.Frame(self)
        container.pack(fill=tk.BOTH, expand=True, padx=8, pady=6)

        canvas = tk.Canvas(container)
        scrollbar = ttk.Scrollbar(container, orient="vertical", command=canvas.yview)
        self.scrollable_frame = ttk.Frame(canvas)

        self.scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )

        canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    def browse_path(self):
        p = filedialog.askdirectory(initialdir=self.search_path or str(APP_DIR))
        if p:
            self.path_var.set(p)
            self.search_path = p
            write_config_path(p)
            self.refresh_tree()

    def show_info(self):
        text = "(info.txt nicht gefunden)"
        if INFO_FILE.exists():
            try:
                text = INFO_FILE.read_text(encoding="utf-8")
            except Exception:
                text = "(Fehler beim Lesen von info.txt)"
        win = tk.Toplevel(self)
        win.title("Info")
        txt = tk.Text(win, wrap=tk.WORD, width=80, height=20)
        txt.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)
        txt.insert("1.0", text)
        txt.config(state="disabled")

    def show_settings(self):
        win = tk.Toplevel(self)
        win.title("Einstellungen - Suchpfad")
        ttk.Label(win, text="Pfad zum Suchverzeichnis:").pack(anchor="w", padx=8, pady=(8,0))
        path_var = tk.StringVar(value=self.search_path)
        entry = ttk.Entry(win, textvariable=path_var, width=70)
        entry.pack(padx=8, pady=6)
        def save():
            p = path_var.get().strip()
            if not p:
                messagebox.showerror("Fehler", "Pfad darf nicht leer sein.")
                return
            if not os.path.isdir(p):
                if not messagebox.askyesno("Nicht gefunden", "Der Pfad existiert nicht. Trotzdem speichern?"):
                    return
            self.search_path = p
            self.path_var.set(p)
            write_config_path(p)
            self.refresh_tree()
            win.destroy()
        ttk.Button(win, text="Speichern", command=save).pack(padx=8, pady=8)

    def clear_scrollable(self):
        for child in self.scrollable_frame.winfo_children():
            child.destroy()
        self.server_entries.clear()

    def refresh_tree(self):
        root = self.path_var.get().strip() or DEFAULT_SEARCH_PATH
        if not os.path.isdir(root):
            messagebox.showerror("Fehler", f"Suchpfad nicht gefunden: {root}")
            return
        self.clear_scrollable()
        query = self.search_var.get().strip().lower()

        # Leere Liste für gefundenen Serverordnern
        self._found_servers = []

        # Hintergrundthread starten
        threading.Thread(target=self._scan_and_render_tree, args=(root, query), daemon=True).start()

    def _scan_and_render_tree(self, root, query):
        try:
            # Alle Serverordner sammeln
            for server_dir in find_server_dirs_gen(root):
                self._found_servers.append(server_dir)
                import time
                time.sleep(0.01)  # kleine Pause, damit GUI reagieren kann
            # Baum erstellen
            tree = build_tree(root, self._found_servers)
            # GUI aktualisieren im Mainthread
            self.after(0, lambda t=tree: self._render_node(
                self.scrollable_frame, t, indent=0, query=query,
                root_display_name=os.path.basename(root) or root
            ))
        except Exception as e:
            self.after(0, lambda: messagebox.showerror("Fehler", f"Fehler beim Durchsuchen:\n{e}"))
            
    def _render_node(self, parent, node, indent, query, root_display_name):
        # children sortiert für Konsistenz
        children_names = sorted(node["children"].keys(), key=str.lower)

        # Zeige Label nur für Ordner, die kein Server sind und nicht die Wurzel
        if not node.get("is_server") and not (indent == 0 and node["name"] == root_display_name):
            lbl = ttk.Label(parent, text=node["name"])
            lbl.pack(anchor="w", padx=20 + indent*20, pady=(6,2))

        # Wenn Server-Ordner, rendere direkt die Server-Zeile
        if node.get("is_server"):
            if (not query) or (query in node["name"].lower()):
                self._render_server_row(parent, node, indent)

        # Rekursion durch children
        for child in children_names:
            self._render_node(parent, node["children"][child], indent + 1, query, root_display_name)

    def _render_server_row(self, parent, node, indent):
        frame = ttk.Frame(parent, relief=tk.RIDGE, borderwidth=1, padding=(6,6))
        frame.pack(fill=tk.X, padx=20 + indent*20, pady=4, anchor="w")

        # Name label
        name_lbl = ttk.Label(frame, text=node["name"], width=28)
        name_lbl.grid(row=0, column=0, sticky="w")

        # Einstellungen button -> open server.properties with default editor
        props_path = os.path.join(node["abs_path"], "server.properties")
        def open_props():
            try:
                os.startfile(props_path)
            except Exception as e:
                messagebox.showerror("Fehler", f"Konnte server.properties nicht öffnen:\n{e}")
        set_btn = ttk.Button(frame, text="Einstellungen", command=open_props)
        set_btn.grid(row=0, column=1, padx=6)

        # Requisiten in Einträge einlesen
        props = read_server_properties(props_path)
        port_val = props.get("server-port", "")
        motd_val = props.get("motd", "")
        maxp_val = props.get("max-players", "")

        ttk.Label(frame, text="Port:").grid(row=0, column=2, padx=(8,2))
        port_var = tk.StringVar(value=port_val)
        port_entry = ttk.Entry(frame, textvariable=port_var, width=8)
        port_entry.grid(row=0, column=3)

        ttk.Label(frame, text="MOTD:").grid(row=0, column=4, padx=(8,2))
        motd_var = tk.StringVar(value=motd_val)
        motd_entry = ttk.Entry(frame, textvariable=motd_var, width=35)
        motd_entry.grid(row=0, column=5, sticky="w")

        ttk.Label(frame, text="Max-Players:").grid(row=0, column=6, padx=(8,2))
        maxp_var = tk.StringVar(value=maxp_val)
        maxp_entry = ttk.Entry(frame, textvariable=maxp_var, width=6)
        maxp_entry.grid(row=0, column=7)

        # Schaltfläche „Übernehmen“ -> „Requisiten schreiben“
        def apply_changes():
            newp = port_var.get().strip()
            newm = motd_var.get()
            newmax = maxp_var.get().strip()
            newprops = {}
            if newp != "":
                newprops["server-port"] = newp
            else:
                # entfernen? Wir schreiben leer, wenn wir dazu aufgefordert werden; besser ist es, es als leere Zeichenfolge zu belassen
                newprops["server-port"] = ""
            newprops["motd"] = newm
            newprops["max-players"] = newmax
            try:
                write_server_properties(props_path, newprops)
                messagebox.showinfo("Gespeichert", f"server.properties in {node['name']} aktualisiert.")
            except Exception as e:
                messagebox.showerror("Fehler", f"Konnte server.properties nicht schreiben:\n{e}")
        apply_btn = ttk.Button(frame, text="Apply", command=apply_changes)
        apply_btn.grid(row=0, column=8, padx=6)

        # Start-Button -> einzelne .bat starten; wenn mehrere .bat vorhanden sind -> Fehler
        def start_server():
            try:
                files = [f for f in os.listdir(node["abs_path"]) if f.lower().endswith(".bat")]
            except Exception as e:
                messagebox.showerror("Fehler", f"Konnte Verzeichnis nicht lesen:\n{e}")
                return
            if len(files) == 0:
                messagebox.showerror("Fehler", "Keine .bat Datei gefunden.")
                return
            if len(files) > 1:
                info = "Mehrere .bat Dateien gefunden:\n" + "\n".join(files)
                messagebox.showerror("Fehler - Mehrere .bat", info)
                return
            bat = files[0]
            bat_path = os.path.join(node["abs_path"], bat)
            try:
                # Windows: startet die .bat in neuem Fenster
                subprocess.Popen(f'start "" "{bat_path}"', cwd=node["abs_path"], shell=True)
            except Exception as e:
                messagebox.showerror("Fehler beim Starten", f"Konnte {bat} nicht starten:\n{e}")

        start_btn = ttk.Button(frame, text="Start", command=start_server)
        start_btn.grid(row=0, column=9, padx=6)

        # Filialreferenz (nicht unbedingt erforderlich, aber hilfreich)
        self.server_entries.append({
            "node": node,
            "frame": frame,
            "port_var": port_var,
            "motd_var": motd_var,
            "maxp_var": maxp_var
        })

# ------------------ Run ------------------
if __name__ == "__main__":
    app = ServerManagerApp()
    app.mainloop()
