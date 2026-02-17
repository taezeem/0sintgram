#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════════════╗
║         OsintGram Free  –  Powered by Instaloader (MIT)             ║
║         No paid API. No HikerAPI. Just real Instagram sessions.      ║
║         For authorised security research & OSINT only.               ║
╚══════════════════════════════════════════════════════════════════════╝

Quick start (3 steps):
  1.  pip install instaloader colorama
  2.  python main.py --setup          ← save your IG login once
  3.  python main.py <target>         ← start the shell

OR import session straight from your browser (most reliable, avoids 429):
      python main.py --import-cookies-firefox
      python main.py --import-cookies-chrome

Single-command mode:
      python main.py <target> -c info
      python main.py <target> -c followers -f -j
"""

import os, sys, json, signal, argparse, configparser, re, time, getpass
from pathlib import Path
from typing  import Optional

# ── dep check ─────────────────────────────────────────────────────────────────
try:
    import instaloader
    from instaloader import Instaloader, Profile, exceptions as ILEx
except ImportError:
    sys.exit("\n[!] Missing dep – run:  pip install instaloader colorama\n")

try:
    from colorama import Fore, Style, init as _ci
    _ci(autoreset=True)
    RED=Fore.RED; GREEN=Fore.GREEN; YELLOW=Fore.YELLOW
    CYAN=Fore.CYAN; WHITE=Fore.WHITE; MAGENTA=Fore.MAGENTA; BLUE=Fore.BLUE
    def _c(t,col=""): return f"{col}{t}{Style.RESET_ALL}"
except ImportError:
    RED=GREEN=YELLOW=CYAN=WHITE=MAGENTA=BLUE=""
    def _c(t,col=""): return t

try:
    import gnureadline as _rl
except ImportError:
    try: import readline as _rl
    except ImportError: _rl = None

# ── paths ─────────────────────────────────────────────────────────────────────
APP_DIR      = Path.home() / ".osintgram_free"
CRED_FILE    = APP_DIR / "credentials.ini"
SESSION_FILE = APP_DIR / "session"           # single shared session file

def _mkdirs(): APP_DIR.mkdir(parents=True, exist_ok=True)

# ── print helpers ──────────────────────────────────────────────────────────────
def _ok(m):    print(_c(f"  [✓] {m}", GREEN))
def _info(m):  print(_c(f"  [i] {m}", CYAN))
def _warn(m):  print(_c(f"  [!] {m}", YELLOW))
def _err(m):   print(_c(f"  [✗] {m}", RED))
def _sep(n=62):print(_c("─"*n, BLUE))
def _hdr(t):   _sep(); print(_c(f"  {t}", MAGENTA)); _sep()

def _table(rows):
    if not rows: _warn("No data."); return
    w = max(len(str(r[0])) for r in rows)+2
    for k,v in rows:
        print(_c(f"  {str(k):<{w}}", CYAN) + str(v))

def _list(items, label="item"):
    if not items: _warn(f"No {label}s found."); return
    for i,x in enumerate(items,1):
        print(_c(f"  {i:>4}. ",CYAN)+str(x))
    _ok(f"Total: {len(items)} {label}(s)")

# ── ascii art ──────────────────────────────────────────────────────────────────
BANNER = _c(r"""
  ___  ____ ___ _   _ _____ ____ ____      _    __  __
 / _ \/ ___|_ _| \ | |_   _/ ___|  _ \    / \  |  \/  |
| | | \___ \| ||  \| | | || |  _| |_) |  / _ \ | |\/| |
| |_| |___) | || |\  | | || |_| |  _ <  / ___ \| |  | |
 \___/|____/___|_| \_| |_| \____|_| \_\/_/   \_\_|  |_|

         FREE EDITION  ·  Powered by Instaloader (MIT)
         For authorised security research & OSINT only.
""", YELLOW)

# ─────────────────────────────────────────────────────────────────────────────
#  Credentials + session helpers
# ─────────────────────────────────────────────────────────────────────────────
def _load_creds() -> tuple[str,str]:
    if not CRED_FILE.exists(): return "",""
    c=configparser.ConfigParser(); c.read(CRED_FILE)
    return c.get("ig","username",fallback=""), c.get("ig","password",fallback="")

def _save_creds(u,p):
    _mkdirs()
    c=configparser.ConfigParser(); c["ig"]={"username":u,"password":p}
    CRED_FILE.write_text("")                   # truncate first
    with open(CRED_FILE,"w") as f: c.write(f)
    os.chmod(CRED_FILE, 0o600)
    _ok(f"Credentials saved → {CRED_FILE}  (chmod 600)")

def interactive_setup():
    print(_c("\n── OsintGram Free · First-time setup ──\n", CYAN))
    print("Your credentials are stored ONLY on this machine at:")
    print(_c(f"  {CRED_FILE}", YELLOW))
    print("They are used to log in to Instagram and create a session cookie.\n")
    u = input("Instagram username: ").strip()
    p = getpass.getpass("Instagram password (hidden): ")
    _save_creds(u, p)
    # attempt login immediately so the session is ready
    _do_fresh_login(u, p)
    print(_c("\n[✓] Setup complete – run:  python main.py <target>\n", GREEN))
    sys.exit(0)


def _do_fresh_login(username: str, password: str) -> Optional[Instaloader]:
    """Try username+password login, handle 2FA, save session. Returns loader or None."""
    _mkdirs()
    L = _make_loader()
    try:
        _info(f"Logging in as @{username}…")
        L.login(username, password)
        L.save_session_to_file(str(SESSION_FILE))
        _ok(f"Logged in as @{username}  – session saved → {SESSION_FILE}")
        return L
    except ILEx.BadCredentialsException:
        _err("Wrong username/password. Re-run:  python main.py --setup")
        return None
    except ILEx.TwoFactorAuthRequiredException:
        _warn("2FA is enabled on this account.")
        code = input(_c("  Enter your authenticator code: ", YELLOW)).strip()
        try:
            L.two_factor_login(code)
            L.save_session_to_file(str(SESSION_FILE))
            _ok("2FA login successful – session saved.")
            return L
        except Exception as e:
            _err(f"2FA failed: {e}")
            return None
    except ILEx.ConnectionException as e:
        if "429" in str(e) or "Too Many Requests" in str(e):
            _err("Instagram is rate-limiting this IP (429).")
            _warn("Options:")
            print("  1. Wait ~30 min then retry")
            print("  2. Import a browser session instead:")
            print("     python main.py --import-cookies-firefox")
            print("     python main.py --import-cookies-chrome")
        else:
            _err(f"Connection error: {e}")
        return None
    except Exception as e:
        _err(f"Login failed: {e}")
        return None


def _load_session(L: Instaloader) -> bool:
    """Try loading a saved session file. Returns True on success."""
    if not SESSION_FILE.exists():
        return False
    try:
        # instaloader.load_session_from_file needs the username; read it from creds
        username, _ = _load_creds()
        if not username:
            return False
        L.load_session_from_file(username, str(SESSION_FILE))
        _ok(f"Session loaded for @{username}")
        return True
    except Exception as e:
        _warn(f"Saved session invalid or expired: {e}")
        SESSION_FILE.unlink(missing_ok=True)
        return False


# ── browser cookie import ─────────────────────────────────────────────────────
def import_browser_cookies(browser: str):
    """
    Import Instagram session cookies from Firefox or Chrome and save as a
    valid instaloader session file. This is the most reliable way to avoid
    429s because it reuses an existing human-verified session.

    Requires:  pip install browser-cookie3
    """
    try:
        import browser_cookie3
    except ImportError:
        _err("browser-cookie3 not installed.")
        print(_c("  Run:  pip install browser-cookie3\n", YELLOW))
        sys.exit(1)

    _info(f"Reading Instagram cookies from {browser}…")
    _warn("Make sure Instagram.com is open and you are logged in to the browser.")
    _warn("Also close ALL other browser windows/tabs first for best results.\n")

    try:
        if browser == "firefox":
            jar = browser_cookie3.firefox(domain_name=".instagram.com")
        elif browser == "chrome":
            jar = browser_cookie3.chrome(domain_name=".instagram.com")
        else:
            _err(f"Unsupported browser: {browser}"); sys.exit(1)
    except Exception as e:
        _err(f"Could not read cookies: {e}")
        sys.exit(1)

    cookies = {c.name: c.value for c in jar}
    if "sessionid" not in cookies:
        _err("No 'sessionid' cookie found – are you logged in to Instagram in that browser?")
        sys.exit(1)

    # Build an instaloader session from the cookie jar
    _mkdirs()
    L = _make_loader()
    # Inject cookies into the requests session
    for k, v in cookies.items():
        L.context._session.cookies.set(k, v, domain=".instagram.com")

    # Resolve username from the cookie
    try:
        username = cookies.get("ds_user_id", "unknown")
        # Try to resolve actual username
        import requests
        resp = L.context._session.get(
            "https://www.instagram.com/accounts/edit/",
            headers={"User-Agent": "Mozilla/5.0"},
            allow_redirects=False,
            timeout=10,
        )
        # fallback: try to get it from the logged-in profile
        me = Profile.from_id(L.context, int(cookies["ds_user_id"]))
        username = me.username
    except Exception:
        pass

    _save_creds(username, "")     # save username (no password needed with cookie auth)
    L.save_session_to_file(str(SESSION_FILE))
    _ok(f"Cookies imported for @{username}  – session saved → {SESSION_FILE}")
    print(_c(f"\n  You can now run:  python main.py <target>\n", GREEN))
    sys.exit(0)


# ─────────────────────────────────────────────────────────────────────────────
#  Instaloader factory
# ─────────────────────────────────────────────────────────────────────────────
def _make_loader(**kw) -> Instaloader:
    defaults = dict(
        quiet                    = True,
        download_pictures        = False,
        download_videos          = False,
        download_video_thumbnails= False,
        download_geotags         = False,
        download_comments        = False,
        save_metadata            = False,
        compress_json            = False,
        request_timeout          = 20.0,
        # Slower, but much safer from rate-limit bans
        max_connection_attempts  = 3,
    )
    defaults.update(kw)
    return Instaloader(**defaults)


# ─────────────────────────────────────────────────────────────────────────────
#  Smart 429-aware profile fetch
# ─────────────────────────────────────────────────────────────────────────────
def _fetch_profile(L: Instaloader, username: str, retries=2) -> Optional[Profile]:
    for attempt in range(retries+1):
        try:
            return Profile.from_username(L.context, username)
        except ILEx.ProfileNotExistsException:
            _err(f"Profile @{username} does not exist.")
            return None
        except ILEx.LoginRequiredException:
            _err("This profile requires login to view.")
            _warn("Run:  python main.py --setup  (or --import-cookies-firefox)")
            return None
        except ILEx.ConnectionException as e:
            if "429" in str(e) or "Too Many Requests" in str(e):
                if attempt < retries:
                    wait = 90 * (attempt+1)
                    _warn(f"Rate limited (429). Waiting {wait}s before retry {attempt+1}/{retries}…")
                    _warn("Tip: Ctrl-C to abort, then run --import-cookies-firefox for instant fix.")
                    try:
                        time.sleep(wait)
                    except KeyboardInterrupt:
                        _warn("Aborted by user.")
                        return None
                else:
                    _err("Still rate-limited after retries.")
                    _warn("Best fix → import a browser session:")
                    print(_c("     python main.py --import-cookies-firefox", YELLOW))
                    print(_c("     python main.py --import-cookies-chrome", YELLOW))
                    return None
            else:
                _err(f"Connection error: {e}")
                return None
        except Exception as e:
            _err(f"Unexpected error loading profile: {e}")
            return None
    return None


# ─────────────────────────────────────────────────────────────────────────────
#  Core OSINT engine
# ─────────────────────────────────────────────────────────────────────────────
class OsintgramFree:
    MAX_POSTS = 50

    def __init__(self, target, write_file=False, json_dump=False,
                 output_dir="output", no_login=False):
        self.target     = target
        self.write_file = write_file
        self.json_dump  = json_dump
        self.out        = Path(output_dir)
        self.no_login   = no_login
        self._L         = None
        self._profile   = None
        self._pcache    = None
        self._init()

    # ── startup ───────────────────────────────────────────────────────────────
    def _init(self):
        self._L = _make_loader()
        if not self.no_login:
            if _load_session(self._L):
                pass   # great, session cookie active
            else:
                # no session – try password login
                u, p = _load_creds()
                if u and p:
                    loader = _do_fresh_login(u, p)
                    if loader:
                        self._L = loader
                    else:
                        _warn("Continuing without authentication (very limited).")
                else:
                    _warn("No credentials found.")
                    print(_c("  Run:  python main.py --setup  (recommended)", YELLOW))
                    print(_c("  Or:   python main.py --import-cookies-firefox\n", YELLOW))
        p = _fetch_profile(self._L, self.target)
        if p is None:
            sys.exit(1)
        self._profile = p
        _ok(f"Target loaded: @{self.target} ({p.followers:,} followers)"); _sep()

    # ── output ────────────────────────────────────────────────────────────────
    def _save(self, cmd, data, as_json=False):
        self.out.mkdir(parents=True, exist_ok=True)
        ext  = "json" if as_json else "txt"
        path = self.out / f"{self.target}_{cmd}.{ext}"
        with open(path,"w",encoding="utf-8") as f:
            if as_json:
                json.dump(data, f, indent=2, default=str, ensure_ascii=False)
            elif isinstance(data, list):
                f.write("\n".join(str(x) for x in data))
            else:
                f.write(str(data))
        _ok(f"Saved → {path}")

    def _finish(self, cmd, result):
        if self.write_file: self._save(cmd, result, as_json=False)
        if self.json_dump:  self._save(cmd, result, as_json=True)

    # ── post cache ────────────────────────────────────────────────────────────
    def _posts(self):
        if self._pcache is not None: return self._pcache
        _info(f"Fetching posts (cap={self.MAX_POSTS})…")
        acc=[]
        try:
            for p in self._profile.get_posts():
                acc.append(p)
                if len(acc)>=self.MAX_POSTS: break
        except ILEx.LoginRequiredException:
            _err("Posts require login. Run --setup or --import-cookies-firefox")
        except Exception as e:
            _warn(f"Posts fetch error: {e}")
        self._pcache = acc
        return acc

    # ── commands ──────────────────────────────────────────────────────────────
    def get_user_info(self):
        p = self._profile
        rows=[
            ("Username",    p.username),
            ("Full name",   p.full_name),
            ("Bio",         (p.biography or "").replace("\n"," ")),
            ("Followers",   f"{p.followers:,}"),
            ("Following",   f"{p.followees:,}"),
            ("Posts",       f"{p.mediacount:,}"),
            ("Private",     p.is_private),
            ("Verified",    p.is_verified),
            ("Business",    p.is_business_account),
            ("Ext. URL",    p.external_url or "—"),
            ("User ID",     p.userid),
        ]
        _hdr("Profile Info"); _table(rows); _sep()
        self._finish("info", {k:str(v) for k,v in rows})

    def get_followers(self):
        _info("Fetching followers…")
        try:
            fl=[u.username for u in self._profile.get_followers()]
            _list(fl,"follower"); self._finish("followers",fl)
        except ILEx.LoginRequiredException: _err("Login required.")

    def get_followings(self):
        _info("Fetching followings…")
        try:
            fl=[u.username for u in self._profile.get_followees()]
            _list(fl,"following"); self._finish("followings",fl)
        except ILEx.LoginRequiredException: _err("Login required.")

    def get_total_likes(self):
        posts=self._posts()
        if not posts: return
        total=sum(p.likes for p in posts)
        avg=total/len(posts)
        best=max(posts,key=lambda p:p.likes)
        _hdr("Likes Analysis")
        _table([
            ("Posts analysed", len(posts)),
            ("Total likes",    f"{total:,}"),
            ("Average/post",   f"{avg:,.1f}"),
            ("Top post",       f"{best.likes:,} likes → {best.shortcode}"),
        ]); _sep()
        self._finish("likes",{"total":total,"average":avg,"posts":len(posts)})

    def get_total_comments(self):
        posts=self._posts()
        if not posts: return
        total=sum(p.comments for p in posts)
        avg=total/len(posts)
        _hdr("Comments Analysis")
        _table([
            ("Posts analysed", len(posts)),
            ("Total comments", f"{total:,}"),
            ("Average/post",   f"{avg:,.1f}"),
        ]); _sep()
        self._finish("comments",{"total":total,"average":avg})

    def get_captions(self):
        posts=self._posts(); data=[]
        _hdr("Post Captions")
        for i,p in enumerate(posts,1):
            cap=(p.caption or "").strip()
            date=p.date_utc.strftime("%Y-%m-%d")
            preview=cap[:110]+"…" if len(cap)>110 else cap
            print(_c(f"  [{i:>2}] ",CYAN)+_c(date,YELLOW)+" "+preview)
            data.append({"date":date,"caption":cap,"shortcode":p.shortcode})
        _ok(f"{len(data)} caption(s)"); self._finish("captions",data)

    def get_hashtags(self):
        posts=self._posts(); freq={}
        for p in posts:
            for t in (p.caption_hashtags or []):
                freq[t]=freq.get(t,0)+1
        if not freq: _warn("No hashtags found."); return
        ranked=sorted(freq.items(),key=lambda x:-x[1])
        _hdr("Hashtag Usage")
        for tag,n in ranked:
            bar="█"*min(n*3,42)
            print(_c(f"  #{tag:<32}",CYAN)+_c(f"{bar} {n}",YELLOW))
        _sep(); self._finish("hashtags",{f"#{k}":v for k,v in ranked})

    def get_photo_description(self):
        posts=self._posts(); data=[]
        _hdr("Photo Descriptions (Accessibility Captions)")
        for i,p in enumerate(posts,1):
            d=getattr(p,"accessibility_caption","") or "—"
            date=p.date_utc.strftime("%Y-%m-%d")
            print(_c(f"  [{i:>2}] {date}  ",CYAN)+d[:110])
            data.append({"date":date,"description":d,"shortcode":p.shortcode})
        self._finish("photodes",data)

    def get_media_type(self):
        posts=self._posts(); tc={}
        for p in posts:
            t="video" if p.is_video else "photo"
            tc[t]=tc.get(t,0)+1
        _hdr("Media Type Breakdown"); _table(list(tc.items())); _sep()
        self._finish("mediatype",tc)

    def get_addrs(self):
        posts=self._posts(); locs=[]
        _hdr("Geolocations")
        for p in posts:
            if p.location:
                l=p.location
                e={
                    "date":    p.date_utc.strftime("%Y-%m-%d"),
                    "name":    getattr(l,"name","?"),
                    "city":    getattr(l,"city",""),
                    "country": getattr(l,"country_code",""),
                    "lat":     getattr(l,"lat",""),
                    "lng":     getattr(l,"lng",""),
                }
                line=_c(f"  {e['date']}  ",CYAN)+_c(e['name'],YELLOW)
                if e['city']: line+=f"  ({e['city']}, {e['country']})"
                print(line); locs.append(e)
        if not locs: _warn("No geolocation data in recent posts.")
        else: _ok(f"{len(locs)} location(s) found.")
        self._finish("addrs",locs)

    def get_people_who_commented(self):
        posts=self._posts(); commenters=set()
        _info("Scanning comments on last 10 posts (slow)…")
        for p in posts[:10]:
            try:
                for c in p.get_comments(): commenters.add(c.owner.username)
            except Exception: pass
        _list(sorted(commenters),"commenter")
        self._finish("wcommented",sorted(commenters))

    def get_comment_data(self):
        posts=self._posts(); data=[]
        _info("Fetching comment data for last 5 posts…")
        for p in posts[:5]:
            try:
                for c in p.get_comments():
                    e={"post":p.shortcode,"date":p.date_utc.strftime("%Y-%m-%d"),
                       "author":c.owner.username,"text":c.text,
                       "ts":str(c.created_at_utc)}
                    print(_c(f"  @{c.owner.username:<22}",CYAN)+c.text[:80])
                    data.append(e)
            except Exception: pass
        _ok(f"{len(data)} comments collected.")
        self._finish("commentdata",data)

    def get_people_tagged_by_user(self):
        posts=self._posts(); tagged=set()
        for p in posts:
            for m in (p.caption_mentions or []): tagged.add(m)
        _hdr("Tagged by Target"); _list(sorted(tagged),"mention")
        self._finish("tagged",sorted(tagged))

    def get_people_who_tagged(self):
        _info("Fetching posts where target is tagged…")
        taggers=set()
        try:
            for p in self._profile.get_tagged_posts():
                taggers.add(p.owner_username)
        except Exception as e: _warn(str(e))
        _hdr("Users Who Tagged Target"); _list(sorted(taggers),"tagger")
        self._finish("wtagged",sorted(taggers))

    def _bio_scan(self, gen, cmd, kind, label, cap=200):
        pat = re.compile(
            r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+"
            if kind=="email" else r"(\+?\d[\d\s\-().]{7,}\d)"
        )
        results=[]; _info(f"Scanning bios of up to {cap} {label}s…")
        try:
            for i,u in enumerate(gen()):
                if i>=cap: break
                for m in pat.findall(u.biography or ""):
                    val = m if isinstance(m,str) else m[0]
                    results.append({"username":u.username, kind:val.strip()})
                    print(_c(f"  @{u.username:<26}",CYAN)+_c(val.strip(),YELLOW))
        except ILEx.LoginRequiredException: _err("Login required.")
        if not results: _warn(f"No {kind}s found.")
        else: _ok(f"{len(results)} {kind}(s) found.")
        self._finish(cmd, results)

    def get_fwersemail(self):
        self._bio_scan(self._profile.get_followers,"fwersemail","email","follower")
    def get_fwingsemail(self):
        self._bio_scan(self._profile.get_followees,"fwingsemail","email","following")
    def get_fwersnumber(self):
        self._bio_scan(self._profile.get_followers,"fwersnumber","phone","follower")
    def get_fwingsnumber(self):
        self._bio_scan(self._profile.get_followees,"fwingsnumber","phone","following")

    def get_user_photo(self):
        dest=self.out/self.target; dest.mkdir(parents=True,exist_ok=True)
        _info(f"Downloading photos → {dest}/")
        L=_make_loader(quiet=False,download_pictures=True,download_videos=True,
                       download_video_thumbnails=True,save_metadata=True,
                       dirname_pattern=str(dest),
                       filename_pattern="{date_utc}_UTC_{shortcode}")
        try:
            u,_ = _load_creds()
            if u and SESSION_FILE.exists():
                L.load_session_from_file(u, str(SESSION_FILE))
        except Exception: pass
        try:
            L.download_profile(self.target, profile_pic_only=False)
            _ok("Download complete.")
        except Exception as e: _err(str(e))

    def get_user_propic(self):
        dest=self.out/self.target; dest.mkdir(parents=True,exist_ok=True)
        _info(f"Downloading profile picture → {dest}/")
        try:
            self._L.dirname_pattern = str(dest)
            self._L.download_profilepic(self._profile)
            _ok("Profile picture saved.")
        except Exception as e: _err(str(e))

    def get_user_stories(self):
        dest=self.out/self.target/"stories"; dest.mkdir(parents=True,exist_ok=True)
        _info(f"Downloading stories → {dest}/")
        L=_make_loader(quiet=False, dirname_pattern=str(dest))
        try:
            u,_ = _load_creds()
            if u and SESSION_FILE.exists():
                L.load_session_from_file(u, str(SESSION_FILE))
        except Exception: pass
        try:
            for story in L.get_stories(userids=[self._profile.userid]):
                for item in story.get_items():
                    L.download_storyitem(item, str(dest))
            _ok("Stories downloaded.")
        except ILEx.LoginRequiredException: _err("Login required for stories.")
        except Exception as e: _warn(str(e))

    def change_target(self):
        nt=input(_c("  New target username: ",YELLOW)).strip()
        if not nt: return
        self.target=nt; self._profile=None; self._pcache=None
        p=_fetch_profile(self._L, nt)
        if p: self._profile=p; _ok(f"Target changed to @{nt}"); _sep()

    def clear_cache(self):
        self._pcache=None; _ok("Post cache cleared.")

    def set_write_file(self,v): self.write_file=v; _ok(f"TXT output: {'on' if v else 'off'}")
    def set_json_dump(self,v):  self.json_dump=v;  _ok(f"JSON output: {'on' if v else 'off'}")


# ─────────────────────────────────────────────────────────────────────────────
#  Command registry + help
# ─────────────────────────────────────────────────────────────────────────────
HELP = [
    ("info",         "Full profile card",                              "No"),
    ("followers",    "List all followers",                             "Yes"),
    ("followings",   "List all followings",                            "Yes"),
    ("likes",        "Total & average likes on recent posts",          "No"),
    ("comments",     "Total & average comments on recent posts",       "No"),
    ("captions",     "All post captions",                              "No"),
    ("hashtags",     "Ranked hashtag usage bar chart",                 "No"),
    ("photodes",     "Accessibility descriptions of posts",            "No"),
    ("mediatype",    "Photo vs video breakdown",                       "No"),
    ("addrs",        "Geolocations from post metadata",                "No"),
    ("wcommented",   "Unique commenters (last 10 posts)",              "Yes"),
    ("commentdata",  "Full comment text+author (last 5 posts)",        "Yes"),
    ("tagged",       "Users mentioned/tagged by target",               "No"),
    ("wtagged",      "Users who tagged the target",                    "No"),
    ("fwersemail",   "Emails in follower bios",                        "Yes"),
    ("fwingsemail",  "Emails in following bios",                       "Yes"),
    ("fwersnumber",  "Phone numbers in follower bios",                 "Yes"),
    ("fwingsnumber", "Phone numbers in following bios",                "Yes"),
    ("photos",       "Download all posts to output/",                  "No"),
    ("propic",       "Download profile picture",                       "No"),
    ("stories",      "Download active stories",                        "Yes"),
    ("target",       "Switch to a different username",                 "—"),
    ("cache",        "Clear cached posts",                             "—"),
    ("FILE=y/n",     "Enable / disable .txt file output",             "—"),
    ("JSON=y/n",     "Enable / disable .json file output",            "—"),
    ("list/help",    "Show this help table",                           "—"),
    ("quit/exit",    "Exit",                                           "—"),
]

def print_help():
    _hdr("Available Commands")
    print(_c(f"  {'COMMAND':<18}{'DESCRIPTION':<42}{'LOGIN?'}", MAGENTA))
    _sep()
    for cmd,desc,login in HELP:
        lc = _c(login, RED if login=="Yes" else (GREEN if login=="No" else CYAN))
        print(_c(f"  {cmd:<18}",CYAN)+f"{desc:<42}"+lc)
    _sep()

def _setup_readline(cmds):
    if not _rl: return
    def comp(text,state):
        opts=[c for c in cmds if c.startswith(text)]
        return opts[state] if state<len(opts) else None
    _rl.parse_and_bind("tab: complete")
    _rl.set_completer(comp)

def _sig(sig,frame): print(_c("\n  Goodbye!\n",RED)); sys.exit(0)


# ─────────────────────────────────────────────────────────────────────────────
#  Entry point
# ─────────────────────────────────────────────────────────────────────────────
def main():
    signal.signal(signal.SIGINT, _sig)
    ap = argparse.ArgumentParser(
        description="OsintGram Free – Instagram OSINT via Instaloader"
    )
    ap.add_argument("id",  nargs="?", help="Target Instagram username")
    ap.add_argument("--setup",                   action="store_true",
                    help="Save your IG credentials (run once)")
    ap.add_argument("--import-cookies-firefox",  action="store_true",
                    help="Import session from Firefox (pip install browser-cookie3)")
    ap.add_argument("--import-cookies-chrome",   action="store_true",
                    help="Import session from Chrome  (pip install browser-cookie3)")
    ap.add_argument("--clear-session",           action="store_true",
                    help="Delete saved session file")
    ap.add_argument("-c","--command", help="Run single command and exit")
    ap.add_argument("-f","--file",    action="store_true",
                    help="Save output to .txt file")
    ap.add_argument("-j","--json",    action="store_true",
                    help="Save output to .json file")
    ap.add_argument("-o","--output",  default="output",
                    help="Output folder (default: ./output)")
    ap.add_argument("--no-login",     action="store_true",
                    help="Skip login (public profiles only – may 429)")
    args = ap.parse_args()

    if args.setup:                       interactive_setup()
    if args.import_cookies_firefox:      import_browser_cookies("firefox")
    if args.import_cookies_chrome:       import_browser_cookies("chrome")
    if args.clear_session:
        if SESSION_FILE.exists():
            SESSION_FILE.unlink(); _ok(f"Session deleted: {SESSION_FILE}")
        else: _warn("No session file found.")
        sys.exit(0)

    if not args.id:
        ap.print_help()
        print(_c("\n  TIP: First run   python main.py --setup\n", YELLOW))
        sys.exit(1)

    api = OsintgramFree(
        target     = args.id,
        write_file = args.file,
        json_dump  = args.json,
        output_dir = args.output,
        no_login   = args.no_login,
    )

    cmds = {
        "list":        print_help,          "help":        print_help,
        "quit":        lambda:sys.exit(0),  "exit":        lambda:sys.exit(0),
        "info":        api.get_user_info,
        "followers":   api.get_followers,   "followings":  api.get_followings,
        "likes":       api.get_total_likes, "comments":    api.get_total_comments,
        "captions":    api.get_captions,    "hashtags":    api.get_hashtags,
        "photodes":    api.get_photo_description,
        "mediatype":   api.get_media_type,  "addrs":       api.get_addrs,
        "wcommented":  api.get_people_who_commented,
        "commentdata": api.get_comment_data,
        "tagged":      api.get_people_tagged_by_user,
        "wtagged":     api.get_people_who_tagged,
        "fwersemail":  api.get_fwersemail,  "fwingsemail": api.get_fwingsemail,
        "fwersnumber": api.get_fwersnumber, "fwingsnumber":api.get_fwingsnumber,
        "photos":      api.get_user_photo,  "propic":      api.get_user_propic,
        "stories":     api.get_user_stories,"target":      api.change_target,
        "cache":       api.clear_cache,
    }

    _setup_readline(cmds)

    # ── single-command mode ────────────────────────────────────────────────────
    if args.command:
        fn = cmds.get(args.command)
        if fn: fn()
        else: _err(f"Unknown command: {args.command}")
        return

    # ── interactive shell ──────────────────────────────────────────────────────
    print(BANNER)
    print(_c("  Tab-complete enabled  |  Type 'list' for all commands\n",CYAN))

    while True:
        signal.signal(signal.SIGINT, _sig)
        try:
            print(_c("  Command",YELLOW)+_c(" ❯ ",CYAN),end="",flush=True)
            raw=input().strip()
        except EOFError: sys.exit(0)
        if not raw: continue
        if   raw in cmds:    cmds[raw]()
        elif raw=="FILE=y":  api.set_write_file(True)
        elif raw=="FILE=n":  api.set_write_file(False)
        elif raw=="JSON=y":  api.set_json_dump(True)
        elif raw=="JSON=n":  api.set_json_dump(False)
        else: _err(f"Unknown command '{raw}'  (type 'list')")


if __name__ == "__main__":
    main()
