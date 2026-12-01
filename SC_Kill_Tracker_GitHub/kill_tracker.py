"""
Star Citizen Kill Tracker
- Tasti globali (funzionano anche con il gioco in primo piano)
- Suono di conferma a ogni kill (tono diverso per tipo)
- Ogni kill ha timestamp, sistema e luogo
- Debriefing a fine missione: per ogni kill compili modello di nave e nome pilota
- Dati salvati in kill_tracker_data.json accanto allo script

Requisiti:  pip install keyboard
Avvio:      python kill_tracker.py   (oppure pythonw kill_tracker.py senza console)
"""
import csv
import json
import sys
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import keyboard

try:
    import winsound  # solo Windows
except ImportError:
    winsound = None

if getattr(sys, "frozen", False):  # eseguito come .exe
    BASE_DIR = Path(sys.executable).parent
else:
    BASE_DIR = Path(__file__).parent
DATA_FILE = BASE_DIR / "kill_tracker_data.json"

TIPI = {"light": "Light Fighter", "medium": "Medium Fighter", "large": "Large Ship"}
DEFAULT_KEYS = {"light": "ctrl+alt+1", "medium": "ctrl+alt+2", "large": "ctrl+alt+3"}
FREQ_SUONO = {"light": 1200, "medium": 900, "large": 650}  # Hz

# ----------------------------------------------------------------------------
# TEMA GRAFICO (colori modificabili)
# ----------------------------------------------------------------------------
BG, PANEL, PANEL2 = "#0b0f14", "#141a22", "#1c2430"
FG, MUTED, ACCENT = "#e6edf3", "#7d8a99", "#00b4d8"
COL_TIPO = {"light": "#3fb950", "medium": "#e3b341", "large": "#f85149"}


def apply_theme(root):
    root.configure(bg=BG)
    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(".", background=BG, foreground=FG, fieldbackground=PANEL2,
                bordercolor=PANEL2, lightcolor=PANEL2, darkcolor=PANEL2,
                troughcolor=PANEL, font=("Segoe UI", 10))
    s.configure("TFrame", background=BG)
    s.configure("TLabel", background=BG, foreground=FG)
    s.configure("Muted.TLabel", foreground=MUTED)
    s.configure("Title.TLabel", font=("Segoe UI", 11, "bold"), foreground=ACCENT)
    s.configure("TLabelframe", background=BG, bordercolor=PANEL2, relief="solid")
    s.configure("TLabelframe.Label", background=BG, foreground=ACCENT,
                font=("Segoe UI", 10, "bold"))
    s.configure("TButton", background=PANEL2, foreground=FG, padding=6,
                borderwidth=0, focusthickness=0)
    s.map("TButton", background=[("active", "#2a3646"), ("pressed", ACCENT)])
    s.configure("Accent.TButton", background=ACCENT, foreground="#001018",
                font=("Segoe UI", 10, "bold"))
    s.map("Accent.TButton", background=[("active", "#33c6e6")])
    s.configure("TCheckbutton", background=BG, foreground=FG)
    s.map("TCheckbutton", background=[("active", BG)])
    s.configure("TCombobox", arrowcolor=ACCENT, padding=4, foreground=FG)
    s.map("TCombobox", fieldbackground=[("readonly", PANEL2)],
          foreground=[("readonly", FG)])
    s.configure("TEntry", padding=4, insertcolor=FG, foreground=FG)
    s.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=FG,
                rowheight=26, borderwidth=0)
    s.map("Treeview", background=[("selected", "#12394a")],
          foreground=[("selected", FG)])
    s.configure("Treeview.Heading", background=PANEL2, foreground=ACCENT,
                font=("Segoe UI", 10, "bold"), relief="flat")
    s.map("Treeview.Heading", background=[("active", "#2a3646")])
    s.configure("Vertical.TScrollbar", background=PANEL2, arrowcolor=FG)
    root.option_add("*TCombobox*Listbox.background", PANEL2)
    root.option_add("*TCombobox*Listbox.foreground", FG)
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
    root.option_add("*TCombobox*Listbox.selectForeground", "#001018")


def jp(*sistemi):
    return [f"Jump Point → {s}" for s in sistemi]


# ----------------------------------------------------------------------------
# SISTEMI E LUOGHI  (modificabili: aggiungi pure righe, le liste sono semplici)
# Sistemi giocabili: Stanton, Pyro, Nyx. I menù sono anche scrivibili a mano
# per qualsiasi luogo mancante.
# ----------------------------------------------------------------------------
LUOGHI = {
    "Stanton": [
        "Spazio aperto / Quantum",
        "Hurston", "Lorville", "Everus Harbor", "Aberdeen", "Arial", "Ita", "Magda",
        "Crusader", "Orison", "Seraphim Station", "Cellin", "Daymar", "Yela",
        "Grim HEX", "Security Post Kareah",
        "ArcCorp", "Area18", "Baijini Point", "Lyria", "Wala",
        "microTech", "New Babbage", "Port Tressler", "Calliope", "Clio", "Euterpe",
        "Aaron Halo", "Pyro Gateway", "Nyx Gateway", "Magnus Gateway", "Terra Gateway",
        *jp("Pyro", "Nyx", "Magnus", "Terra"),
    ],
    "Pyro": [
        "Spazio aperto / Quantum",
        "Pyro I", "Monox", "Bloom", "Pyro IV", "Terminus",
        "Adir", "Fairo", "Fuego", "Vuur", "Ignis", "Vatra",
        "Ruin Station", "Checkmate", "Orbituary", "Patchwork", "Starlight Service Station",
        "Rod's Fuel 'N Supplies", "Endgame", "Gaslight", "Rat's Nest",
        "Cintura di asteroidi (Akiro Cluster)",
        *jp("Stanton", "Nyx", "Castra", "Cano", "Hadrian", "Oso", "Terra"),
    ],
    "Nyx": [
        "Spazio aperto / Quantum",
        "Delamar", "Levski", "Nyx I", "Nyx III", "Glaciem Ring", "Keeger Belt",
        *jp("Stanton", "Pyro", "Bremen", "Castra"),
    ],
}


# ----------------------------------------------------------------------------
class App:
    def __init__(self, root):
        self.root = root
        root.title("SC Kill Tracker")
        root.geometry("880x620")
        apply_theme(root)
        self.data = self.load()
        self.handles = {}
        self.key_buttons = {}

        self.build_ui()
        for t in TIPI:
            self.register(t)
        self.refresh()

    # ---------- dati ----------
    def load(self):
        base = {"hotkeys": dict(DEFAULT_KEYS), "kills": [], "sistema": "Stanton",
                "luogo": "", "suono": True}
        if DATA_FILE.exists():
            try:
                base.update(json.loads(DATA_FILE.read_text(encoding="utf-8")))
            except Exception:
                pass
        for t, k in DEFAULT_KEYS.items():
            base["hotkeys"].setdefault(t, k)
        for k in base["kills"]:  # compatibilità con dati vecchi
            k.setdefault("nave", "")
            k.setdefault("pilota", "")
            k.setdefault("missione", 1)
        return base

    def save(self):
        DATA_FILE.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")

    def pending(self):
        """Indici delle kill della missione in corso (non ancora chiusa col debriefing)."""
        return [i for i, k in enumerate(self.data["kills"]) if k.get("missione") is None]

    def next_mission(self):
        nums = [k["missione"] for k in self.data["kills"] if k.get("missione")]
        return (max(nums) if nums else 0) + 1

    # ---------- interfaccia ----------
    def build_ui(self):
        r = self.root
        top = ttk.LabelFrame(r, text="Posizione attuale")
        top.pack(fill="x", padx=10, pady=8)

        ttk.Label(top, text="Sistema").grid(row=0, column=0, padx=6, pady=6, sticky="w")
        self.sys_var = tk.StringVar(value=self.data["sistema"])
        self.sys_cb = ttk.Combobox(top, textvariable=self.sys_var, values=list(LUOGHI), width=18)
        self.sys_cb.grid(row=0, column=1, padx=6)
        self.sys_cb.bind("<<ComboboxSelected>>", self.on_system)

        ttk.Label(top, text="Luogo").grid(row=0, column=2, padx=6, sticky="w")
        self.loc_var = tk.StringVar(value=self.data["luogo"])
        self.loc_cb = ttk.Combobox(top, textvariable=self.loc_var, width=34)
        self.loc_cb.grid(row=0, column=3, padx=6)
        self.loc_cb.bind("<<ComboboxSelected>>", lambda e: self.store_pos())
        self.loc_cb.bind("<FocusOut>", lambda e: self.store_pos())
        self.update_locations()

        keys = ttk.LabelFrame(r, text="Tasti rapidi (globali) - clicca per riassegnare")
        keys.pack(fill="x", padx=10, pady=4)
        self.count_labels = {}
        for i, (t, nome) in enumerate(TIPI.items()):
            f = ttk.Frame(keys)
            f.grid(row=0, column=i, padx=14, pady=8)
            ttk.Label(f, text=nome, font=("Segoe UI", 10, "bold")).pack()
            self.count_labels[t] = tk.Label(f, text="0", font=("Segoe UI", 30, "bold"),
                                            bg=BG, fg=COL_TIPO[t])
            self.count_labels[t].pack()
            b = ttk.Button(f, text=self.data["hotkeys"][t],
                           command=lambda t=t: self.assegna(t), width=18)
            b.pack(pady=2)
            self.key_buttons[t] = b
            ttk.Button(f, text="+ Aggiungi",
                       command=lambda t=t: self.add_kill(t)).pack(pady=2)

        self.total = ttk.Label(r, text="", font=("Segoe UI", 11, "bold"))
        self.total.pack(pady=2)

        cols = ("miss", "ora", "tipo", "sistema", "luogo", "nave", "pilota")
        titoli = ("Miss.", "Ora", "Tipo", "Sistema", "Luogo", "Nave", "Pilota")
        larg = (45, 135, 105, 75, 170, 150, 120)
        self.tree = ttk.Treeview(r, columns=cols, show="headings", height=10)
        for c, t, w in zip(cols, titoli, larg):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w)
        self.tree.pack(fill="both", expand=True, padx=10, pady=4)
        for t, c in COL_TIPO.items():
            self.tree.tag_configure(t, foreground=c)
        self.tree.bind("<Double-1>", self.on_double)

        bar = ttk.Frame(r)
        bar.pack(fill="x", padx=10, pady=6)
        ttk.Button(bar, text="Fine missione / Debriefing", style="Accent.TButton",
                   command=self.fine_missione).pack(side="left")
        ttk.Button(bar, text="Elimina selezionata", command=self.delete_selected).pack(side="left", padx=6)
        ttk.Button(bar, text="Annulla ultima", command=self.undo).pack(side="left")
        ttk.Button(bar, text="Esporta CSV", command=self.export_csv).pack(side="left", padx=6)

        self.top_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text="Sempre in primo piano", variable=self.top_var,
                        command=lambda: r.attributes("-topmost", self.top_var.get())).pack(side="right")
        self.sound_var = tk.BooleanVar(value=self.data.get("suono", True))
        ttk.Checkbutton(bar, text="Suono", variable=self.sound_var,
                        command=self.toggle_sound).pack(side="right", padx=8)

        ttk.Label(r, text="Doppio clic su una kill per modificare nave e pilota",
                  style="Muted.TLabel").pack(pady=(0, 8))

    def update_locations(self):
        self.loc_cb["values"] = LUOGHI.get(self.sys_var.get(), [])

    def on_system(self, _=None):
        self.update_locations()
        self.loc_var.set("")
        self.store_pos()

    def store_pos(self):
        self.data["sistema"] = self.sys_var.get()
        self.data["luogo"] = self.loc_var.get()
        self.save()

    def toggle_sound(self):
        self.data["suono"] = self.sound_var.get()
        self.save()

    # ---------- suono ----------
    def beep(self, tipo):
        if not self.data.get("suono", True) or winsound is None:
            return

        def _b():
            try:
                winsound.Beep(FREQ_SUONO[tipo], 150)
            except Exception:
                pass

        threading.Thread(target=_b, daemon=True).start()

    # ---------- kill ----------
    def add_kill(self, tipo):
        self.store_pos()
        self.data["kills"].append({
            "ora": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "tipo": tipo,
            "sistema": self.data["sistema"],
            "luogo": self.data["luogo"] or "-",
            "nave": "",
            "pilota": "",
            "missione": None,  # None = missione in corso
        })
        self.save()
        self.refresh()
        self.beep(tipo)

    def undo(self):
        if self.data["kills"]:
            self.data["kills"].pop()
            self.save()
            self.refresh()

    def delete_selected(self):
        sel = self.tree.selection()
        if not sel:
            return
        for i in sorted((int(i) for i in sel), reverse=True):
            del self.data["kills"][i]
        self.save()
        self.refresh()

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for i, k in enumerate(self.data["kills"]):
            miss = k.get("missione")
            self.tree.insert("", 0, iid=str(i), values=(
                miss if miss else "in corso", k["ora"], TIPI[k["tipo"]],
                k["sistema"], k["luogo"], k.get("nave", ""), k.get("pilota", "")),
                tags=(k["tipo"],))
        counts = {t: 0 for t in TIPI}
        for k in self.data["kills"]:
            counts[k["tipo"]] += 1
        for t, lab in self.count_labels.items():
            lab.config(text=str(counts[t]))
        self.total.config(text=f"Totale kill: {len(self.data['kills'])}   "
                               f"(missione in corso: {len(self.pending())})")

    def export_csv(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")],
                                            initialfile="kills_star_citizen.csv")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["Missione", "Ora", "Tipo", "Sistema", "Luogo", "Nave", "Pilota"])
            for k in self.data["kills"]:
                w.writerow([k.get("missione") or "in corso", k["ora"], TIPI[k["tipo"]],
                            k["sistema"], k["luogo"], k.get("nave", ""), k.get("pilota", "")])

    # ---------- debriefing ----------
    def fine_missione(self):
        self.debrief(self.pending(), chiudi_missione=True)

    def on_double(self, event):
        iid = self.tree.identify_row(event.y)
        if iid:
            self.debrief([int(iid)], chiudi_missione=False)

    def debrief(self, indices, chiudi_missione):
        if not indices:
            messagebox.showinfo("Debriefing", "Nessuna kill nella missione in corso.")
            return

        win = tk.Toplevel(self.root)
        win.title("Debriefing missione" if chiudi_missione else "Modifica kill")
        win.geometry("720x460")
        win.configure(bg=BG)
        win.transient(self.root)
        win.grab_set()

        if chiudi_missione:
            titolo = (f"Debriefing missione {self.next_mission()} - "
                      f"{len(indices)} kill: inserisci modello di nave e pilota")
        else:
            titolo = "Modifica modello di nave e pilota"
        ttk.Label(win, text=titolo, style="Title.TLabel").pack(pady=10)

        outer = ttk.Frame(win)
        outer.pack(fill="both", expand=True, padx=10)
        canvas = tk.Canvas(outer, highlightthickness=0, bg=BG)
        sb = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas)
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        win.bind("<MouseWheel>", lambda e: canvas.yview_scroll(int(-e.delta / 120), "units"))

        for col, txt in enumerate(("Kill", "Modello di nave", "Nome pilota")):
            ttk.Label(inner, text=txt, font=("Segoe UI", 9, "bold")).grid(
                row=0, column=col, padx=6, pady=4, sticky="w")

        righe = []
        for r, i in enumerate(indices, start=1):
            k = self.data["kills"][i]
            desc = f"{k['ora'][11:]}  {TIPI[k['tipo']]}  ({k['luogo']})"
            ttk.Label(inner, text=desc).grid(row=r, column=0, padx=6, pady=3, sticky="w")
            nave = tk.StringVar(value=k.get("nave", ""))
            pil = tk.StringVar(value=k.get("pilota", ""))
            ttk.Entry(inner, textvariable=nave, width=26).grid(row=r, column=1, padx=6)
            ttk.Entry(inner, textvariable=pil, width=26).grid(row=r, column=2, padx=6)
            righe.append((i, nave, pil))

        def salva():
            n = self.next_mission() if chiudi_missione else None
            for i, nave, pil in righe:
                k = self.data["kills"][i]
                k["nave"] = nave.get().strip()
                k["pilota"] = pil.get().strip()
                if chiudi_missione:
                    k["missione"] = n
            self.save()
            self.refresh()
            win.destroy()

        bar = ttk.Frame(win)
        bar.pack(pady=8)
        ttk.Button(bar, text="Salva", style="Accent.TButton", command=salva).pack(side="left", padx=6)
        ttk.Button(bar, text="Annulla", command=win.destroy).pack(side="left", padx=6)

    # ---------- tasti globali ----------
    def register(self, tipo):
        combo = self.data["hotkeys"][tipo]
        try:
            self.handles[tipo] = keyboard.add_hotkey(
                combo, lambda t=tipo: self.root.after(0, self.add_kill, t))
        except Exception as e:
            messagebox.showerror("Tasto non valido", f"{combo}: {e}")

    def unregister(self, tipo):
        h = self.handles.pop(tipo, None)
        if h is not None:
            try:
                keyboard.remove_hotkey(h)
            except Exception:
                pass

    def assegna(self, tipo):
        self.unregister(tipo)
        self.key_buttons[tipo].config(text="Premi il tasto...")

        def worker():
            try:
                combo = keyboard.read_hotkey(suppress=False)
            except Exception:
                combo = None
            self.root.after(0, lambda: self.applica(tipo, combo))

        threading.Thread(target=worker, daemon=True).start()

    def applica(self, tipo, combo):
        if combo:
            self.data["hotkeys"][tipo] = combo
            self.save()
        self.key_buttons[tipo].config(text=self.data["hotkeys"][tipo])
        self.register(tipo)


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
