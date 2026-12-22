"""Prepares a release: puts the version number everywhere it has to be and writes update_config.json.
py -3 tools/release.py 1.0.1 [github-user/Repo-Name]"""
import glob, json, os, re, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."); os.chdir(ROOT)
def put(f, s):
    with open(f, "w", encoding="utf8", newline="\n") as h: h.write(s)
def get(f):
    with open(f, encoding="utf8") as h: return h.read()
v = sys.argv[1]; assert re.fullmatch(r"\d+\.\d+\.\d+", v), "a version looks like 1.0.1"
old = json.loads(get("update_config.json")) if os.path.exists("update_config.json") else {}; m = re.match(r"https://raw\.githubusercontent\.com/([^/]+/[^/]+)/main/", old.get("version_url", "")); repo = sys.argv[2] if len(sys.argv) > 2 else m[1] if m else "YOUR_USERNAME/YOUR_REPO"
for f in ("ballast.py", "game/shared.py"): put(f, re.sub(r'^VERSION = "[^"]+"', f'VERSION = "{v}"', get(f), count=1, flags=re.M))
files = sorted(f.replace("\\", "/") for f in glob.glob("game/*.py"))
for f in files: s = get(f); put(f, f"# Ballast {v}\n" + re.sub(r"\A# Ballast [\d.]+\n", "", s))
put("version.txt", v + "\n"); url = f"https://raw.githubusercontent.com/{repo}/main/"
# sounds, textures and fonts are not in the list: 340 downloads at every update would take minutes, and they rarely change
extra = files + sorted(f.replace("\\", "/") for p in ("assets/models/*.npz", "assets/music/*.ogg") for f in glob.glob(p))
put("update_config.json", json.dumps(dict(game_file="ballast.py", version_url=url + "version.txt", game_url=url + "ballast.py", required_marker="BALLAST", min_size_bytes=2000, extra_files=[dict(path=f, url=url + f, min_size_bytes=max(10, os.path.getsize(f) // 2)) for f in extra]), indent=2) + "\n"); print(v, repo, len(extra), "files listed")
