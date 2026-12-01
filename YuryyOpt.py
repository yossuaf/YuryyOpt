"""
Yuryy Opt - PC optimizer (Windows)

Install:   pip install customtkinter psutil requests pillow
Run:       python YuryyOpt.py          (asks for Administrator)
Build exe: pip install pyinstaller
           pyinstaller --noconsole --onefile --uac-admin YuryyOpt.py

Discord link setup (one time, discord.com/developers/applications):
  1. Open your bot's application -> copy "Application ID"  -> put it in DISCORD_CLIENT_ID below.
  2. OAuth2 -> Redirects -> add:  http://127.0.0.1:53682/callback
  3. OAuth2 -> turn ON "Public Client".
When someone links, their avatar and banner (GIF too) show inside the app.
"""
import os, sys, io, json, time, ctypes, subprocess, threading, shutil, webbrowser, tempfile
import base64, hashlib, secrets, urllib.parse, winreg
from http.server import BaseHTTPRequestHandler, HTTPServer
import psutil, requests
import customtkinter as ctk
from PIL import Image, ImageSequence, ImageDraw, ImageOps

# ================= SETTINGS =================
APP_NAME = "Yuryy Opt"
DISCORD_INVITE = "https://discord.gg/UH9RAbPZQj"      # your server invite
DISCORD_CLIENT_ID = "1577391416953540648"               # Application ID of your bot
REDIRECT_PORT = 53682
REDIRECT_URI = f"http://127.0.0.1:{REDIRECT_PORT}/callback"
# ============================================

BLACK, PANEL, PANEL2 = "#0A0A0A", "#141414", "#1C1C1C"
WHITE, MUTED, LINE = "#F2F2F2", "#8A8A8A", "#2A2A2A"
FONT = "Bahnschrift"          # built into Windows 10/11, clean and techy

PROFILE_FILE = os.path.join(os.environ.get("APPDATA", "."), "YuryyOpt", "profile.json")

PROTECTED = {
    "system", "system idle process", "registry", "smss.exe", "csrss.exe", "wininit.exe",
    "winlogon.exe", "services.exe", "lsass.exe", "svchost.exe", "dwm.exe", "explorer.exe",
    "fontdrvhost.exe", "sihost.exe", "taskhostw.exe", "ctfmon.exe", "runtimebroker.exe",
    "searchhost.exe", "startmenuexperiencehost.exe", "shellexperiencehost.exe",
    "audiodg.exe", "spoolsv.exe", "python.exe", "pythonw.exe", "yuryyopt.exe",
    "msmpeng.exe", "securityhealthservice.exe", "nvcontainer.exe", "nvdisplay.container.exe",
    "discord.exe", "conhost.exe", "cmd.exe", "powershell.exe",
}


# ---------------- system helpers ----------------
def is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin() != 0
    except Exception:
        return False


def run(cmd):
    try:
        subprocess.run(cmd, shell=True, capture_output=True, creationflags=0x08000000)
    except Exception:
        pass


def set_reg(root, path, name, value, kind=winreg.REG_DWORD):
    try:
        key = winreg.CreateKeyEx(root, path, 0, winreg.KEY_SET_VALUE)
        winreg.SetValueEx(key, name, 0, kind, value)
        winreg.CloseKey(key)
    except Exception:
        pass


def folder_size(path):
    total = 0
    for dp, _, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(dp, f))
            except Exception:
                pass
    return total


def clean_folder(path):
    freed = 0
    if not os.path.isdir(path):
        return 0
    for item in os.listdir(path):
        p = os.path.join(path, item)
        try:
            if os.path.isfile(p) or os.path.islink(p):
                freed += os.path.getsize(p)
                os.remove(p)
            elif os.path.isdir(p):
                freed += folder_size(p)
                shutil.rmtree(p, ignore_errors=True)
        except Exception:
            pass
    return freed


def visible_window_pids():
    pids = set()
    user32 = ctypes.windll.user32
    Enum = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) > 0:
            pid = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            pids.add(pid.value)
        return True

    user32.EnumWindows(Enum(cb), 0)
    return pids


# ---------------- discord helpers ----------------
def discord_login():
    """OAuth2 (PKCE, scope=identify). Returns the user's Discord profile dict."""
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)
    got = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            if u.path != "/callback":
                self.send_response(404); self.end_headers(); return
            q = urllib.parse.parse_qs(u.query)
            got["code"] = q.get("code", [None])[0]
            got["state"] = q.get("state", [None])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"<body style='background:#0A0A0A;color:#F2F2F2;font-family:sans-serif;"
                             b"text-align:center;padding-top:20vh'><h2>Discord linked</h2>"
                             b"<p>You can close this tab and go back to Yuryy Opt.</p></body>")

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", REDIRECT_PORT), Handler)
    srv.timeout = 5
    url = "https://discord.com/oauth2/authorize?" + urllib.parse.urlencode({
        "client_id": DISCORD_CLIENT_ID, "response_type": "code", "redirect_uri": REDIRECT_URI,
        "scope": "identify", "state": state, "code_challenge": challenge,
        "code_challenge_method": "S256", "prompt": "consent"})
    webbrowser.open(url)
    deadline = time.time() + 180
    while "code" not in got and time.time() < deadline:
        srv.handle_request()
    srv.server_close()
    if not got.get("code") or got.get("state") != state:
        raise RuntimeError("Discord login cancelled or timed out")
    tok = requests.post("https://discord.com/api/oauth2/token", timeout=15, data={
        "client_id": DISCORD_CLIENT_ID, "grant_type": "authorization_code",
        "code": got["code"], "redirect_uri": REDIRECT_URI, "code_verifier": verifier})
    tok.raise_for_status()
    me = requests.get("https://discord.com/api/users/@me", timeout=15,
                      headers={"Authorization": "Bearer " + tok.json()["access_token"]})
    me.raise_for_status()
    return me.json()


def avatar_url(p):
    if p.get("avatar"):
        ext = "gif" if p["avatar"].startswith("a_") else "png"
        return f"https://cdn.discordapp.com/avatars/{p['id']}/{p['avatar']}.{ext}?size=128"
    return f"https://cdn.discordapp.com/embed/avatars/{(int(p['id']) >> 22) % 6}.png"


def banner_url(p):
    if p.get("banner"):
        ext = "gif" if p["banner"].startswith("a_") else "png"
        return f"https://cdn.discordapp.com/banners/{p['id']}/{p['banner']}.{ext}?size=600"
    return None


def fetch_frames(url, size, round_=False, max_frames=60):
    r = requests.get(url, timeout=15, headers={"User-Agent": "YuryyOpt/1.0"})
    r.raise_for_status()
    im = Image.open(io.BytesIO(r.content))
    frames, delays = [], []
    for i, fr in enumerate(ImageSequence.Iterator(im)):
        if i >= max_frames:
            break
        f = ImageOps.fit(fr.convert("RGBA"), size, Image.LANCZOS)
        if round_:
            mask = Image.new("L", size, 0)
            ImageDraw.Draw(mask).ellipse((0, 0, size[0] - 1, size[1] - 1), fill=255)
            f.putalpha(mask)
        frames.append(f)
        delays.append(max(int(fr.info.get("duration", 80)), 40))
    return frames, delays


class Anim:
    """Plays a (possibly animated GIF) image on a label."""
    def __init__(self, label, frames, delays, size):
        self.label, self.d, self.i = label, delays, 0
        self.imgs = [ctk.CTkImage(light_image=f, dark_image=f, size=size) for f in frames]
        self.tick()

    def tick(self):
        try:
            self.label.configure(image=self.imgs[self.i])
        except Exception:
            return
        n = len(self.imgs)
        delay = self.d[self.i]
        self.i = (self.i + 1) % n
        if n > 1:
            self.label.after(delay, self.tick)


# ---------------- app ----------------
class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.title(f"{APP_NAME} - PC Optimizer")
        self.geometry("1020x680")
        self.minsize(940, 620)
        self.configure(fg_color=BLACK)
        self.busy = False
        self.anims = []
        self.nav_buttons = {}
        self.pages = {}

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.build_sidebar()
        self.build_content()
        self.show_page("Dashboard")
        self.say("Ready. " + ("Admin: OK" if is_admin() else "WARNING: run as Administrator!"))
        self.load_saved_profile()
        self.refresh()

    # ----- sidebar -----
    def build_sidebar(self):
        sb = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=0, width=230)
        sb.grid(row=0, column=0, sticky="ns")
        sb.grid_propagate(False)
        logo = ctk.CTkFrame(sb, fg_color=PANEL)
        logo.pack(fill="x", padx=20, pady=(24, 18))
        ctk.CTkLabel(logo, text="YURYY", font=(FONT, 26, "bold"), text_color=WHITE).pack(side="left")
        ctk.CTkLabel(logo, text=" OPT", font=(FONT, 26), text_color=MUTED).pack(side="left")

        for name in ("Dashboard", "Cleaner", "Memory", "Gaming", "Network"):
            b = ctk.CTkButton(sb, text=name, anchor="w", height=42, corner_radius=10,
                              fg_color=PANEL, hover_color=PANEL2, text_color=WHITE,
                              font=(FONT, 15), command=lambda n=name: self.show_page(n))
            b.pack(fill="x", padx=14, pady=2)
            self.nav_buttons[name] = b

        bottom = ctk.CTkFrame(sb, fg_color=PANEL)
        bottom.pack(side="bottom", fill="x", padx=14, pady=16)
        ctk.CTkButton(bottom, text="Join Discord", height=40, corner_radius=10,
                      fg_color=PANEL2, hover_color="#2A2A2A", text_color=WHITE,
                      border_width=1, border_color=LINE, font=(FONT, 14),
                      command=lambda: webbrowser.open(DISCORD_INVITE)).pack(fill="x", pady=(8, 0))
        self.link_btn = ctk.CTkButton(bottom, text="Link Discord account", height=40, corner_radius=10,
                                      fg_color=WHITE, hover_color="#CFCFCF", text_color=BLACK,
                                      font=(FONT, 14, "bold"), command=self.link_discord)
        self.link_btn.pack(fill="x", pady=(8, 0))
        self.profile_box = ctk.CTkFrame(bottom, fg_color=PANEL2, corner_radius=12)

    # ----- content -----
    def build_content(self):
        self.content = ctk.CTkFrame(self, fg_color=BLACK, corner_radius=0)
        self.content.grid(row=0, column=1, sticky="nsew", padx=22, pady=18)
        self.content.grid_rowconfigure(0, weight=1)
        self.content.grid_columnconfigure(0, weight=1)
        self.page_host = ctk.CTkFrame(self.content, fg_color=BLACK)
        self.page_host.grid(row=0, column=0, sticky="nsew")
        self.log = ctk.CTkTextbox(self.content, fg_color=PANEL, text_color=WHITE, corner_radius=12,
                                  font=("Consolas", 12), height=150)
        self.log.grid(row=1, column=0, sticky="ew", pady=(12, 0))

        self.build_dashboard()
        self.build_category("Cleaner", "Remove junk and free disk space.", [
            ("Clean junk files", "Temp files, prefetch, caches, crash dumps and the recycle bin.", "junk")])
        self.build_category("Memory", "Free RAM and stop what you're not using.", [
            ("Boost RAM", "Trims the working set of every running process.", "ram"),
            ("Close background apps", "Stops apps with no window. System and Discord are kept.", "bg")])
        self.build_category("Gaming", "Windows settings tuned for performance.", [
            ("Apply gaming tweaks", "High Performance power plan, Game Mode, no animations or transparency, "
                                    "background apps off, SysMain off.", "tweaks")])
        self.build_category("Network", "Lower latency and a cleaner connection.", [
            ("Tune network", "Flushes DNS and optimizes TCP settings.", "net")])

    def page_title(self, parent, title, sub):
        ctk.CTkLabel(parent, text=title, font=(FONT, 28, "bold"), text_color=WHITE, anchor="w").pack(fill="x")
        ctk.CTkLabel(parent, text=sub, font=(FONT, 13), text_color=MUTED, anchor="w").pack(fill="x", pady=(0, 14))

    def build_dashboard(self):
        pg = ctk.CTkFrame(self.page_host, fg_color=BLACK)
        self.pages["Dashboard"] = pg
        self.page_title(pg, "Dashboard", "One click to optimize everything.")
        body = ctk.CTkFrame(pg, fg_color=BLACK)
        body.pack(fill="both", expand=True)
        self.gauge = ctk.CTkCanvas(body, width=260, height=260, bg=BLACK, highlightthickness=0, cursor="hand2")
        self.gauge.pack(side="left", padx=(0, 24))
        self.gauge.bind("<Button-1>", lambda e: self.go("all"))
        right = ctk.CTkFrame(body, fg_color=BLACK)
        right.pack(side="left", fill="both", expand=True)
        self.stat_labels = {}
        grid = ctk.CTkFrame(right, fg_color=BLACK)
        grid.pack(fill="x")
        for i, name in enumerate(("CPU", "RAM", "Disk", "Processes")):
            c = ctk.CTkFrame(grid, fg_color=PANEL, corner_radius=12)
            c.grid(row=i // 2, column=i % 2, sticky="ew", padx=5, pady=5)
            ctk.CTkLabel(c, text=name, text_color=MUTED, font=(FONT, 12)).pack(anchor="w", padx=14, pady=(10, 0))
            l = ctk.CTkLabel(c, text="--", text_color=WHITE, font=(FONT, 24, "bold"))
            l.pack(anchor="w", padx=14, pady=(0, 10))
            self.stat_labels[name] = l
        grid.grid_columnconfigure((0, 1), weight=1)
        ctk.CTkButton(right, text="Optimize everything", height=54, corner_radius=12,
                      fg_color=WHITE, hover_color="#CFCFCF", text_color=BLACK,
                      font=(FONT, 17, "bold"), command=lambda: self.go("all")).pack(fill="x", padx=5, pady=(14, 0))

    def build_category(self, name, sub, items):
        pg = ctk.CTkFrame(self.page_host, fg_color=BLACK)
        self.pages[name] = pg
        self.page_title(pg, name, sub)
        for title, desc, key in items:
            card = ctk.CTkFrame(pg, fg_color=PANEL, corner_radius=14)
            card.pack(fill="x", pady=6)
            txt = ctk.CTkFrame(card, fg_color=PANEL)
            txt.pack(side="left", fill="x", expand=True, padx=18, pady=14)
            ctk.CTkLabel(txt, text=title, font=(FONT, 17, "bold"), text_color=WHITE, anchor="w").pack(fill="x")
            ctk.CTkLabel(txt, text=desc, font=(FONT, 12), text_color=MUTED, anchor="w",
                         justify="left", wraplength=440).pack(fill="x", pady=(2, 0))
            ctk.CTkButton(card, text="Run", width=100, height=40, corner_radius=10,
                          fg_color=WHITE, hover_color="#CFCFCF", text_color=BLACK, font=(FONT, 14, "bold"),
                          command=lambda k=key: self.go(k)).pack(side="right", padx=18)

    def show_page(self, name):
        for p in self.pages.values():
            p.pack_forget()
        self.pages[name].pack(fill="both", expand=True)
        for n, b in self.nav_buttons.items():
            on = n == name
            b.configure(fg_color=WHITE if on else PANEL, text_color=BLACK if on else WHITE,
                        hover_color="#CFCFCF" if on else PANEL2)

    # ----- stats -----
    def draw_gauge(self, pct):
        c = self.gauge
        c.delete("all")
        c.create_oval(20, 20, 240, 240, outline=PANEL2, width=14)
        c.create_arc(20, 20, 240, 240, start=90, extent=-min(3.59 * pct, 359.9),
                     style="arc", outline=WHITE, width=14)
        c.create_text(130, 112, text=f"{pct:.0f}%", fill=WHITE, font=(FONT, 40, "bold"))
        c.create_text(130, 152, text="RAM in use", fill=MUTED, font=(FONT, 12))
        c.create_text(130, 182, text="Click to boost", fill=WHITE, font=(FONT, 12, "bold"))

    def refresh(self):
        ram = psutil.virtual_memory().percent
        self.draw_gauge(ram)
        self.stat_labels["CPU"].configure(text=f"{psutil.cpu_percent():.0f}%")
        self.stat_labels["RAM"].configure(text=f"{ram:.0f}%")
        self.stat_labels["Disk"].configure(text=f"{psutil.disk_usage('C:\\').percent:.0f}%")
        self.stat_labels["Processes"].configure(text=str(len(psutil.pids())))
        self.after(2000, self.refresh)

    def say(self, msg):
        self.after(0, lambda: (self.log.insert("end", "› " + msg + "\n"), self.log.see("end")))

    # ----- discord profile -----
    def link_discord(self):
        if DISCORD_CLIENT_ID.startswith("YOUR_"):
            self.say("Set DISCORD_CLIENT_ID at the top of the file first.")
            return
        self.link_btn.configure(state="disabled", text="Waiting for browser...")
        self.say("Opening Discord login in your browser...")

        def work():
            try:
                p = discord_login()
                os.makedirs(os.path.dirname(PROFILE_FILE), exist_ok=True)
                keep = {k: p.get(k) for k in ("id", "username", "global_name", "avatar", "banner", "accent_color")}
                with open(PROFILE_FILE, "w", encoding="utf-8") as f:
                    json.dump(keep, f)
                self.say(f"Linked as {keep.get('global_name') or keep['username']}")
                self.load_profile_images(keep)
            except Exception as e:
                self.say(f"Discord link failed: {e}")
                self.after(0, lambda: self.link_btn.configure(state="normal", text="Link Discord account"))
        threading.Thread(target=work, daemon=True).start()

    def load_saved_profile(self):
        try:
            with open(PROFILE_FILE, encoding="utf-8") as f:
                p = json.load(f)
            threading.Thread(target=self.load_profile_images, args=(p,), daemon=True).start()
        except Exception:
            pass

    def load_profile_images(self, p):
        try:
            av = fetch_frames(avatar_url(p), (64, 64), round_=True)
        except Exception:
            av = None
        bn = None
        if banner_url(p):
            try:
                bn = fetch_frames(banner_url(p), (198, 80))
            except Exception:
                bn = None
        self.after(0, lambda: self.render_profile(p, av, bn))

    def render_profile(self, p, av, bn):
        self.link_btn.pack_forget()
        self.anims.clear()
        for w in self.profile_box.winfo_children():
            w.destroy()
        self.profile_box.pack(fill="x", pady=(0, 0), before=self.profile_box.master.winfo_children()[0])

        color = "#2A2A2A"
        if p.get("accent_color"):
            color = "#{:06x}".format(p["accent_color"])
        banner = ctk.CTkLabel(self.profile_box, text="", fg_color=color, width=198, height=80, corner_radius=8)
        banner.pack(padx=6, pady=(6, 0))
        if bn:
            self.anims.append(Anim(banner, bn[0], bn[1], (198, 80)))
        avatar = ctk.CTkLabel(self.profile_box, text="", width=64, height=64, fg_color="transparent")
        avatar.place(x=16, y=52)
        if av:
            self.anims.append(Anim(avatar, av[0], av[1], (64, 64)))
        ctk.CTkLabel(self.profile_box, text=p.get("global_name") or p["username"], font=(FONT, 14, "bold"),
                     text_color=WHITE, anchor="w").pack(fill="x", padx=14, pady=(34, 0))
        ctk.CTkLabel(self.profile_box, text="@" + p["username"], font=(FONT, 11), text_color=MUTED,
                     anchor="w").pack(fill="x", padx=14)
        ctk.CTkButton(self.profile_box, text="Unlink", height=26, corner_radius=8, fg_color=PANEL,
                      hover_color="#2A2A2A", text_color=WHITE, font=(FONT, 11),
                      command=self.unlink).pack(fill="x", padx=14, pady=(8, 10))

    def unlink(self):
        try:
            os.remove(PROFILE_FILE)
        except Exception:
            pass
        self.anims.clear()
        self.profile_box.pack_forget()
        self.link_btn.configure(state="normal", text="Link Discord account")
        self.link_btn.pack(fill="x", pady=(8, 0))
        self.say("Discord unlinked")

    # ----- work -----
    def go(self, what):
        if self.busy:
            return
        self.busy = True
        threading.Thread(target=self._work, args=(what,), daemon=True).start()

    def _work(self, what):
        try:
            if what in ("all", "junk"): self.junk()
            if what in ("all", "bg"): self.background()
            if what in ("all", "ram"): self.ram()
            if what in ("all", "tweaks"): self.tweaks()
            if what in ("all", "net"): self.net()
            self.say("Done. Restart your PC to apply everything.")
        finally:
            self.busy = False

    def junk(self):
        self.say("Cleaning junk files...")
        freed = 0
        for p in (tempfile.gettempdir(), r"C:\Windows\Temp", r"C:\Windows\Prefetch",
                  os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Windows\INetCache"),
                  os.path.expandvars(r"%LOCALAPPDATA%\D3DSCache"),
                  os.path.expandvars(r"%LOCALAPPDATA%\CrashDumps")):
            freed += clean_folder(p)
        run("PowerShell -Command Clear-RecycleBin -Force -ErrorAction SilentlyContinue")
        self.say(f"Freed {freed / 1024 / 1024:.0f} MB")

    def background(self):
        self.say("Closing background apps...")
        me, visible = os.getpid(), visible_window_pids()
        try:
            user = psutil.Process().username()
        except Exception:
            user = None
        killed = 0
        for p in psutil.process_iter(["pid", "name", "username"]):
            try:
                n = (p.info["name"] or "").lower()
                if p.info["pid"] in (me, 0, 4) or n in PROTECTED:
                    continue
                if user and p.info["username"] != user:
                    continue
                if p.info["pid"] in visible:
                    continue
                p.kill()
                killed += 1
            except Exception:
                pass
        self.say(f"Closed {killed} background processes")

    def ram(self):
        self.say("Trimming RAM...")
        k32, psapi = ctypes.windll.kernel32, ctypes.windll.psapi
        for p in psutil.process_iter(["pid"]):
            try:
                h = k32.OpenProcess(0x0500, False, p.info["pid"])
                if h:
                    psapi.EmptyWorkingSet(h)
                    k32.CloseHandle(h)
            except Exception:
                pass
        self.say(f"RAM usage now {psutil.virtual_memory().percent:.0f}%")

    def tweaks(self):
        self.say("Applying gaming tweaks...")
        run("powercfg /setactive SCHEME_MIN")
        U, M = winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE
        set_reg(U, r"Software\Microsoft\GameBar", "AutoGameModeEnabled", 1)
        set_reg(U, r"System\GameConfigStore", "GameDVR_Enabled", 0)
        set_reg(M, r"SOFTWARE\Policies\Microsoft\Windows\GameDVR", "AllowGameDVR", 0)
        set_reg(U, r"Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects", "VisualFXSetting", 2)
        set_reg(U, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "EnableTransparency", 0)
        set_reg(U, r"Control Panel\Desktop\WindowMetrics", "MinAnimate", "0", winreg.REG_SZ)
        set_reg(U, r"Control Panel\Desktop", "MenuShowDelay", "0", winreg.REG_SZ)
        set_reg(U, r"Software\Microsoft\Windows\CurrentVersion\BackgroundAccessApplications",
                "GlobalUserDisabled", 1)
        set_reg(M, r"SYSTEM\CurrentControlSet\Control\PriorityControl", "Win32PrioritySeparation", 38)
        set_reg(M, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile",
                "SystemResponsiveness", 0)
        run("sc config SysMain start= disabled")
        run("sc stop SysMain")
        self.say("High Performance plan, Game Mode, no animations, SysMain off")

    def net(self):
        self.say("Tuning network...")
        run("ipconfig /flushdns")
        run("netsh int tcp set global autotuninglevel=normal")
        run("netsh int tcp set global ecncapability=disabled")
        self.say("DNS flushed, TCP tuned")


if __name__ == "__main__":
    if os.name != "nt":
        print("Yuryy Opt works on Windows only.")
        sys.exit()
    if not is_admin():
        ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, " ".join(sys.argv), None, 1)
        sys.exit()
    App().mainloop()
