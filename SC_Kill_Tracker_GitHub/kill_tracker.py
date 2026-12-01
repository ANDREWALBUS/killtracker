"""
Star Citizen Kill Tracker
- Tasti globali (funzionano anche con il gioco in primo piano)
- Nome operazione, sistema e luogo (menu oppure scritto a mano)
- Light / Medium / Heavy Fighter e Large Ship, con timestamp e suono di conferma
- Debriefing a fine missione (nave + pilota per ogni kill) con export in JPEG
- Dati salvati in kill_tracker_data.json accanto al programma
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

TIPI = {
    "light": "Light Fighter",
    "medium": "Medium Fighter",
    "heavy": "Heavy Fighter",
    "large": "Large Ship",
}
DEFAULT_KEYS = {
    "light": "ctrl+alt+1",
    "medium": "ctrl+alt+2",
    "heavy": "ctrl+alt+3",
    "large": "ctrl+alt+4",
}
FREQ_SUONO = {"light": 1200, "medium": 950, "heavy": 750, "large": 600}  # Hz

# ----------------------------------------------------------------------------
# TEMA GRAFICO (colori modificabili)
# ----------------------------------------------------------------------------
BG, PANEL, PANEL2 = "#0b0f14", "#141a22", "#1c2430"
FG, MUTED, ACCENT = "#e6edf3", "#7d8a99", "#00b4d8"
COL_TIPO = {"light": "#3fb950", "medium": "#e3b341", "heavy": "#f0883e", "large": "#f85149"}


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
# Oltre al menu puoi scrivere qualsiasi luogo nel campo "Altro luogo".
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


def combo_libera(hk, preferita):
    """Evita che due tipi di kill abbiano lo stesso tasto."""
    if preferita not in hk.values():
        return preferita
    for n in range(1, 10):
        c = f"ctrl+alt+{n}"
        if c not in hk.values():
            return c
    return preferita


# ----------------------------------------------------------------------------
class App:
    def __init__(self, root):
        self.root = root
        root.title("SC Kill Tracker")
        root.geometry("980x680")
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
        base = {"hotkeys": {}, "kills": [], "sistema": "Stanton", "luogo": "",
                "luogo_libero": "", "operazione": "", "suono": True}
        if DATA_FILE.exists():
            try:
                base.update(json.loads(DATA_FILE.read_text(encoding="utf-8")))
            except Exception:
                pass
        for t, combo in DEFAULT_KEYS.items():
            if t not in base["hotkeys"]:
                base["hotkeys"][t] = combo_libera(base["hotkeys"], combo)
        for k in base["kills"]:  # compatibilità con dati vecchi
            k.setdefault("nave", "")
            k.setdefault("pilota", "")
            k.setdefault("missione", 1)
            k.setdefault("operazione", "")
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
        top = ttk.LabelFrame(r, text="Operazione e posizione")
        top.pack(fill="x", padx=10, pady=8)
        top.columnconfigure(3, weight=1)

        ttk.Label(top, text="Operazione").grid(row=0, column=0, padx=6, pady=(6, 3), sticky="w")
        self.op_var = tk.StringVar(value=self.data.get("operazione", ""))
        op = ttk.Entry(top, textvariable=self.op_var)
        op.grid(row=0, column=1, columnspan=3, padx=6, pady=(6, 3), sticky="we")
        op.bind("<FocusOut>", lambda e: self.store_pos())

        ttk.Label(top, text="Sistema").grid(row=1, column=0, padx=6, pady=3, sticky="w")
        self.sys_var = tk.StringVar(value=self.data["sistema"])
        self.sys_cb = ttk.Combobox(top, textvariable=self.sys_var, values=list(LUOGHI),
                                   width=18, state="readonly")
        self.sys_cb.grid(row=1, column=1, padx=6, sticky="w")
        self.sys_cb.bind("<<ComboboxSelected>>", self.on_system)

        ttk.Label(top, text="Luogo").grid(row=1, column=2, padx=6, sticky="w")
        self.loc_var = tk.StringVar(value=self.data["luogo"])
        self.loc_cb = ttk.Combobox(top, textvariable=self.loc_var, width=36, state="readonly")
        self.loc_cb.grid(row=1, column=3, padx=6, sticky="w")
        self.loc_cb.bind("<<ComboboxSelected>>", self.on_menu_luogo)
        self.update_locations()

        ttk.Label(top, text="Altro luogo").grid(row=2, column=0, padx=6, pady=(3, 6), sticky="w")
        self.free_var = tk.StringVar(value=self.data.get("luogo_libero", ""))
        free = ttk.Entry(top, textvariable=self.free_var)
        free.grid(row=2, column=1, columnspan=2, padx=6, pady=(3, 6), sticky="we")
        free.bind("<FocusOut>", lambda e: self.store_pos())
        ttk.Label(top, text="se compilato ha la precedenza sul menu",
                  style="Muted.TLabel").grid(row=2, column=3, padx=6, sticky="w")

        keys = ttk.LabelFrame(r, text="Tasti rapidi (globali) - clicca per riassegnare")
        keys.pack(fill="x", padx=10, pady=4)
        self.count_labels = {}
        for i, (t, nome) in enumerate(TIPI.items()):
            f = ttk.Frame(keys)
            f.grid(row=0, column=i, padx=12, pady=8)
            ttk.Label(f, text=nome, font=("Segoe UI", 10, "bold")).pack()
            self.count_labels[t] = tk.Label(f, text="0", font=("Segoe UI", 30, "bold"),
                                            bg=BG, fg=COL_TIPO[t])
            self.count_labels[t].pack()
            b = ttk.Button(f, text=self.data["hotkeys"][t],
                           command=lambda t=t: self.assegna(t), width=16)
            b.pack(pady=2)
            self.key_buttons[t] = b
            ttk.Button(f, text="+ Aggiungi",
                       command=lambda t=t: self.add_kill(t)).pack(pady=2)

        self.total = ttk.Label(r, text="", font=("Segoe UI", 11, "bold"))
        self.total.pack(pady=2)

        cols = ("miss", "op", "ora", "tipo", "sistema", "luogo", "nave", "pilota")
        titoli = ("Miss.", "Operazione", "Ora", "Tipo", "Sistema", "Luogo", "Nave", "Pilota")
        larg = (55, 120, 135, 110, 70, 150, 130, 110)
        self.tree = ttk.Treeview(r, columns=cols, show="headings", height=9)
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
        ttk.Button(bar, text="Esporta debrief JPEG",
                   command=self.esporta_jpeg_scelta).pack(side="left", padx=6)
        ttk.Button(bar, text="Elimina selezionata", command=self.delete_selected).pack(side="left")
        ttk.Button(bar, text="Annulla ultima", command=self.undo).pack(side="left", padx=6)
        ttk.Button(bar, text="Esporta CSV", command=self.export_csv).pack(side="left")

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
        self.free_var.set("")
        self.store_pos()

    def on_menu_luogo(self, _=None):
        self.free_var.set("")  # scegliendo dal menu si annulla il luogo scritto a mano
        self.store_pos()

    def store_pos(self):
        self.data["operazione"] = self.op_var.get().strip()
        self.data["sistema"] = self.sys_var.get()
        self.data["luogo"] = self.loc_var.get()
        self.data["luogo_libero"] = self.free_var.get().strip()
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
            "operazione": self.data["operazione"],
            "sistema": self.data["sistema"],
            "luogo": self.data["luogo_libero"] or self.data["luogo"] or "-",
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
                miss if miss else "in corso", k.get("operazione", ""), k["ora"],
                TIPI[k["tipo"]], k["sistema"], k["luogo"],
                k.get("nave", ""), k.get("pilota", "")),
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
            w.writerow(["Missione", "Operazione", "Ora", "Tipo", "Sistema", "Luogo", "Nave", "Pilota"])
            for k in self.data["kills"]:
                w.writerow([k.get("missione") or "in corso", k.get("operazione", ""), k["ora"],
                            TIPI[k["tipo"]], k["sistema"], k["luogo"],
                            k.get("nave", ""), k.get("pilota", "")])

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
        win.geometry("760x500")
        win.configure(bg=BG)
        win.transient(self.root)
        win.grab_set()

        if chiudi_missione:
            nome = next((self.data["kills"][i].get("operazione") for i in indices
                         if self.data["kills"][i].get("operazione")), "")
            titolo = (f"Debriefing missione {self.next_mission()}"
                      + (f" - {nome}" if nome else "")
                      + f" ({len(indices)} kill): inserisci modello di nave e pilota")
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

        def salva(esporta=False):
            n = self.next_mission() if chiudi_missione else None
            for i, nave, pil in righe:
                k = self.data["kills"][i]
                k["nave"] = nave.get().strip()
                k["pilota"] = pil.get().strip()
                if chiudi_missione:
                    k["missione"] = n
            if chiudi_missione:  # per la prossima operazione si parte da un nome vuoto
                self.op_var.set("")
                self.data["operazione"] = ""
            self.save()
            self.refresh()
            win.destroy()
            if esporta and chiudi_missione:
                self.esporta_jpeg(n)

        bar = ttk.Frame(win)
        bar.pack(pady=8)
        ttk.Button(bar, text="Salva", style="Accent.TButton",
                   command=salva).pack(side="left", padx=6)
        if chiudi_missione:
            ttk.Button(bar, text="Salva ed esporta JPEG",
                       command=lambda: salva(True)).pack(side="left", padx=6)
        ttk.Button(bar, text="Annulla", command=win.destroy).pack(side="left", padx=6)

    # ---------- export JPEG ----------
    def esporta_jpeg_scelta(self):
        """Esporta la missione della kill selezionata, altrimenti l'ultima missione chiusa."""
        miss = None
        sel = self.tree.selection()
        if sel:
            miss = self.data["kills"][int(sel[0])].get("missione")
        if not miss:
            chiuse = [k["missione"] for k in self.data["kills"] if k.get("missione")]
            miss = max(chiuse) if chiuse else None
        if not miss:
            messagebox.showinfo("Esporta JPEG",
                                "Nessuna missione chiusa: fai prima il debriefing.")
            return
        self.esporta_jpeg(miss)

    def esporta_jpeg(self, missione):
        try:
            from PIL import Image, ImageDraw, ImageFont
        except ImportError:
            messagebox.showerror("Esporta JPEG", "Libreria Pillow non disponibile.")
            return

        kills = [k for k in self.data["kills"] if k.get("missione") == missione]
        if not kills:
            messagebox.showinfo("Esporta JPEG", "Nessuna kill in questa missione.")
            return
        nome = next((k["operazione"] for k in kills if k.get("operazione")), "Senza nome")

        path = filedialog.asksaveasfilename(
            defaultextension=".jpg", filetypes=[("JPEG", "*.jpg")],
            initialfile=f"debrief_missione_{missione}.jpg")
        if not path:
            return

        def font(size, bold=False):
            for nome_f in (("segoeuib.ttf" if bold else "segoeui.ttf"),
                           ("arialbd.ttf" if bold else "arial.ttf")):
                try:
                    return ImageFont.truetype(nome_f, size)
                except Exception:
                    pass
            return ImageFont.load_default()

        def fit(d, testo, f, larghezza):
            if d.textlength(testo, font=f) <= larghezza:
                return testo
            while testo and d.textlength(testo + "…", font=f) > larghezza:
                testo = testo[:-1]
            return testo + "…"

        W, PAD, ROW = 1240, 40, 40
        colonne = [("Ora", 110), ("Tipo", 190), ("Luogo", 340), ("Nave", 270), ("Pilota", 250)]
        H = 250 + ROW * (len(kills) + 1) + 70
        img = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(img)

        d.text((PAD, 28), f"DEBRIEFING - {nome}", font=font(42, True), fill=ACCENT)
        d.text((PAD, 90), f"Missione {missione}   |   {kills[0]['ora']}  ->  {kills[-1]['ora']}",
               font=font(24), fill=MUTED)

        x = PAD
        for t, etichetta in TIPI.items():
            n = sum(1 for k in kills if k["tipo"] == t)
            testo = f"{etichetta}: {n}"
            d.text((x, 140), testo, font=font(28, True), fill=COL_TIPO[t])
            x += d.textlength(testo, font=font(28, True)) + 40
        d.text((PAD, 185), f"Totale kill: {len(kills)}", font=font(26, True), fill=FG)

        y = 235
        d.rectangle([PAD - 10, y, W - PAD + 10, y + ROW], fill=PANEL2)
        x = PAD
        for titolo, w in colonne:
            d.text((x, y + 7), titolo, font=font(22, True), fill=ACCENT)
            x += w
        y += ROW

        f_riga = font(21)
        for i, k in enumerate(kills):
            d.rectangle([PAD - 10, y, W - PAD + 10, y + ROW], fill=PANEL if i % 2 == 0 else BG)
            valori = [k["ora"][11:], TIPI[k["tipo"]], f"{k['sistema']} / {k['luogo']}",
                      k.get("nave") or "-", k.get("pilota") or "-"]
            x = PAD
            for j, ((_, w), v) in enumerate(zip(colonne, valori)):
                colore = COL_TIPO[k["tipo"]] if j == 1 else FG
                v = v.replace("→", "->")
                d.text((x, y + 8), fit(d, v, f_riga, w - 15), font=f_riga, fill=colore)
                x += w
            y += ROW

        d.text((PAD, H - 50), f"Generato il {datetime.now().strftime('%Y-%m-%d %H:%M')}"
                              "  -  SC Kill Tracker", font=font(18), fill=MUTED)
        try:
            img.save(path, "JPEG", quality=92)
            messagebox.showinfo("Esporta JPEG", "Debrief salvato.")
        except Exception as e:
            messagebox.showerror("Esporta JPEG", str(e))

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
