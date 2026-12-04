# -*- coding: utf-8 -*-
"""Publish the RE4R hair physics article to CSDN using the local Edge login.
Adds local image upload (signature -> Huawei OBS direct upload -> csdnimg.cn URL)."""
import os, json, binascii, sqlite3, uuid, hmac, hashlib, base64, re, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
import requests
import windows, windows.crypto, windows.generated_def as gdef
from contextlib import contextmanager
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import markdown

MD_PATH = r"E:\mod_make\RE4_Aha\run\csdn_hair_article.md"
IMG_DIR = r"E:\code\ts-assistant\public\modref"
COOKIE_DB = os.path.join(os.environ["TEMP"], "edge_shadow_cookies", "Cookies")
LOCAL_STATE = r"C:\Users\Administrator\AppData\Local\Microsoft\Edge\User Data\Local State"
CA_KEY = "203803574"
CA_SECRET = b"9znpamsyl2c7cdrr9sas0le9vbc3r6ba"
TAGS = "生化危机4重制版,RE4R,Mod制作,物理骨骼,游戏开发"

@contextmanager
def impersonate_lsass():
    original_token = windows.current_thread.token
    try:
        windows.current_process.token.enable_privilege("SeDebugPrivilege")
        proc = next(p for p in windows.system.processes if p.name == "lsass.exe")
        token = proc.token.duplicate(
            type=gdef.TokenImpersonation,
            impersonation_level=gdef.SecurityImpersonation,
        )
        windows.current_thread.token = token
        yield
    finally:
        windows.current_thread.token = original_token

def edge_master_key():
    state = json.load(open(LOCAL_STATE, encoding="utf-8"))
    enc = binascii.a2b_base64(state["os_crypt"]["app_bound_encrypted_key"])[4:]
    with impersonate_lsass():
        system_dec = windows.crypto.dpapi.unprotect(enc)
    user_dec = windows.crypto.dpapi.unprotect(system_dec)
    return user_dec[-32:]

def decrypt_cookie(key, encrypted):
    if encrypted[:3] != b"v20":
        return None
    plain = AESGCM(key).decrypt(encrypted[3:15], encrypted[15:], None)
    return plain[32:].decode("utf-8", "replace")

def load_cookies():
    key = edge_master_key()
    con = sqlite3.connect(COOKIE_DB)
    rows = con.execute(
        "select host_key,name,encrypted_value from cookies where host_key like '%csdn%'"
    ).fetchall()
    con.close()
    cookies = {}
    for host, name, encrypted in rows:
        try:
            value = decrypt_cookie(key, encrypted)
            if value is not None:
                cookies[name] = value
        except Exception:
            pass
    return cookies

def sign(method, path, content_type=""):
    nonce = str(uuid.uuid4())
    string_to_sign = (
        f"{method}\n*/*\n\n{content_type}\n\n"
        f"x-ca-key:{CA_KEY}\nx-ca-nonce:{nonce}\n{path}"
    )
    signature = base64.b64encode(
        hmac.new(CA_SECRET, string_to_sign.encode(), hashlib.sha256).digest()
    ).decode()
    return {
        "x-ca-key": CA_KEY,
        "x-ca-nonce": nonce,
        "x-ca-signature": signature,
        "x-ca-signature-headers": "x-ca-key,x-ca-nonce",
        "Accept": "*/*",
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/143.0.0.0 Safari/537.36",
        "Referer": "https://editor.csdn.net/",
        "Origin": "https://editor.csdn.net",
    }

def upload_image(cookies, filepath):
    """signature -> OBS direct upload -> public csdnimg URL"""
    ext = filepath.rsplit(".", 1)[-1].lower()
    if ext == "jpg":
        ext = "jpeg"
    blob = open(filepath, "rb").read()
    sig_path = "/resource-api/v1/image/direct/upload/signature"
    hdrs = sign("POST", sig_path, "application/json")
    r = requests.post(
        "https://bizapi.csdn.net" + sig_path,
        cookies=cookies, headers=hdrs,
        json={"imageTemplate": "", "appName": "direct_blog_markdown", "imageSuffix": ext},
        timeout=30,
    )
    sd = r.json()
    if sd.get("code") != 200 or not sd.get("data"):
        raise RuntimeError(f"signature failed ({sd.get('code')}): {str(sd.get('message'))[:120]}")
    info = sd["data"]
    cp = info.get("customParam") or {}
    form = {
        "key": info["filePath"], "policy": info["policy"], "signature": info["signature"],
        "callbackBody": info["callbackBody"], "callbackBodyType": info["callbackBodyType"],
        "callbackUrl": info["callbackUrl"], "AccessKeyId": info["accessId"],
        "x:rtype": str(cp.get("rtype", "")), "x:filePath": str(cp.get("filePath", "")),
        "x:isAudit": str(cp.get("isAudit", 0)), "x:x-image-app": str(cp.get("x-image-app", "")),
        "x:type": str(cp.get("type", "")), "x:x-image-suffix": str(cp.get("x-image-suffix", "")),
        "x:username": str(cp.get("username", "")),
    }
    files = {"file": (f"image.{ext}", blob, f"image/{ext}")}
    r2 = requests.post(info["host"], data=form, files=files,
                       headers={"User-Agent": hdrs["User-Agent"]}, timeout=60)
    od = r2.json()
    if od.get("code") == 200 and (od.get("data") or {}).get("imageUrl"):
        return od["data"]["imageUrl"]
    raise RuntimeError(f"OBS upload failed: {str(od)[:200]}")

def main():
    test_only = "--test" in sys.argv
    md = open(MD_PATH, encoding="utf-8").read()
    cookies = load_cookies()
    auth_keys = sorted(k for k in cookies if k in ("UserToken", "UserInfo", "UserName"))
    print("csdn auth cookies present:", auth_keys)
    if "UserToken" not in cookies:
        print("!! no UserToken -- not logged in"); sys.exit(1)

    # upload local images and rewrite refs (cache avoids duplicate uploads)
    cache_path = os.path.join(os.path.dirname(MD_PATH), "csdn_img_cache.json")
    cache = {}
    if os.path.isfile(cache_path):
        cache = json.load(open(cache_path, encoding="utf-8"))
    def repl(m):
        alt, fname = m.group(1), m.group(2)
        fp = os.path.join(IMG_DIR, fname)
        if not os.path.isfile(fp):
            print("!! missing image", fp); return m.group(0)
        url = cache.get(fname)
        if not url:
            last = None
            for attempt in range(4):
                try:
                    url = upload_image(cookies, fp)
                    break
                except Exception as e:
                    last = e
                    print("[img] retry", fname, attempt, str(e)[:80])
                    import time; time.sleep(3)
            if not url:
                print("!! upload failed", fname, last); return m.group(0)
            cache[fname] = url
            json.dump(cache, open(cache_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("[img]", fname, "->", url)
        return f"![{alt}]({url})"
    md = re.sub(r"!\[([^\]]*)\]\(LOCALIMG:([^)\s]+)\)", repl, md)
    n_left = md.count("LOCALIMG")
    print("images unresolved:", n_left)
    if test_only:
        print("TEST MODE stop before publish"); return
    if n_left:
        print("!! aborting, some images failed"); sys.exit(1)

    first = md.splitlines()[0].strip()
    title = re.sub(r"^#\s*", "", first)
    html = markdown.markdown(md, extensions=["tables", "fenced_code"])
    plain = re.sub(r"[#*`>\-\|\[\]()]+", "", md)
    plain = re.sub(r"\s+", " ", plain).strip()

    path = "/blog-console-api/v3/mdeditor/saveArticle"
    body = {
        "title": title,
        "markdowncontent": md,
        "content": html,
        "readType": "public",
        "status": 0,
        "categories": "",
        "tags": TAGS,
        "type": "original",
        "original_link": "",
        "authorized_status": False,
        "Description": plain[:200],
        "not_auto_saved": "1",
        "source": "pc_mdeditor",
        "cover_images": [],
        "cover_type": 0,
        "is_new": 1,
        "vote_id": 0,
        "pubStatus": "publish",
        "creation_statement": 1,
    }
    response = requests.post(
        "https://bizapi.csdn.net" + path,
        cookies=cookies,
        headers=sign("POST", path, "application/json"),
        json=body,
        timeout=40,
    )
    print("http", response.status_code)
    print(ascii(response.text[:1600]))
    try:
        data = response.json().get("data") or {}
        if data.get("url"):
            print("ARTICLE_URL", data["url"])
    except Exception:
        pass

if __name__ == "__main__":
    main()
