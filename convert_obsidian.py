#!/usr/bin/env python3
"""Konversi catatan bughost (.txt/.csv) menjadi note Markdown format Obsidian."""
import os
import re
import shutil
from collections import OrderedDict

SRC = "/workspace"
OUT = "/workspace/ObsidianVault"
VAULT = OUT

# Kategori: (nama folder, regex pencocokan nama file kecil)
CATEGORIES = OrderedDict([
    ("Operator - Telkomsel", r"(tsel|telkomsel)"),
    ("Operator - XL & Axis", r"^xl|xl[-_]|[-_]xl|^axis|axis[-_]|xlnet|axisnet"),
    ("Operator - Smartfren & Tri", r"smartfren|^tri\.|tril|three"),
    ("Operator - Luar Negeri", r"airtel|jio|ooredoo|celcom|digi-malay|malay|grameenphone|zain|telkomyet|byu|bangladesh|michatgb"),
    ("Media Sosial", r"^(fb|facebook)|fbcdn|fbmail|instagram|sub_ig|twitter|tiktok|ttcl|kwai|line$|^line|sub_line|wa[0-9]?\.|whatsapp|tele\.|telegram|hago|skype|discord|sosmed|sosmet|chatting|bbm|tinder|grab|indihomo|mikocok|umeetme|snackvideo|korona|corona|onelink"),
    ("Streaming & Video", r"netflix|nflx|viu|vidio|vision|vixion|maxstream|maxtream|newmaxsteram|sub_maxstream|iflix|hbo|hbomax|zaltv|mncnow|myorbit|orbit|opramini|opera|genflix|carton|catchplay|liveon|live\.|loop|hooq|beinsport|soccer|ninmedia|playercdn|akamai|sushiroll|tv_malay|primevideo|ngentube|tube"),
    ("Musik & Audio", r"musik|music|spotify|deezer|soundcloud|smule|noice|resso|jox|kakaogames"),
    ("Game", r"game|ml\.|mobilelegends|aov|ff\.|freefire|cod\.|pubg|sg1\.|netmarble|hero_unli|blackdesertm|secretlab|vg\.|tree-games|sub_game|all-game|gaming"),
    ("Edukasi", r"edu|akademi|academia|udemy|zenius|ruangguru|aya|ayoblajar|belajarpedia|sekolahmu|kemdikbud|quipper|binus|binadarma|itb|ugm|^um\.|unj|unnes|unpad|unsoed|untan|unud|uny|ubaya|ub\.|langit|cakap|bahaso|skyline|kuota pelajar"),
    ("Cloud & CDN", r"cloudflare|cloudfront|google|gstatic|googleapis|usercontent|s3\.|scdn|linode|verizon|optimizely|twimg|ytimg|maps|meet|zoom|nasa|microsoft|microsoft"),
    ("E-commerce & Fintech", r"tokopedia|shopee|lazada|blibli|ovo|gojek|kredivo|waze|halodoc|workfromhome|kerja|kominfo|im3"),
])

CATEGORY_OF = {}
for cat, pattern in CATEGORIES.items():
    CATEGORY_OF[cat] = re.compile(pattern)


def categorize(name):
    low = name.lower()
    for cat, rx in CATEGORY_OF.items():
        if rx.search(low):
            return cat
    return "Lainnya"


DOMAIN_RE = re.compile(r"^(?=.{1,253}$)(?!-)[a-z0-9\u00c0-\u024f_-](?:[a-z0-9\u00c0-\u024f_@+.-]*[a-z0-9_-])?"
                       r"\.[a-z]{2,24}(\.?[a-z]{0,6})$", re.I)
IPV4_RE = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")


WS_TOKEN_RE = re.compile(r"^[A-Za-z0-9_@+.-]{4,253}$")


def extract_domains_flexible(line):
    """Ambil token domain saka baris sing ana spasi (format dnsdumpster lsp.)."""
    out = []
    for tok in line.split():
        tok = tok.strip().strip("[]{}()\"',;")
        if not tok or len(tok) > 253:
            continue
        if IPV4_RE.match(tok) or tok.upper() in ("TRUE", "FALSE", "CNAME", "A", "AAAA"):
            continue
        if WS_TOKEN_RE.match(tok) and DOMAIN_RE.match(tok):
            out.append(tok)
    return out


def is_domain(line):
    line = line.strip().strip("[]{}()\"',;")
    if not line or " " in line or "/" in line or "*" in line:
        return False
    # allow host:port? no, keep simple domains only
    return bool(DOMAIN_RE.match(line))


def clean_title(fname):
    t = os.path.splitext(os.path.basename(fname))[0]
    t = t.replace("_", " ").replace("-", " ")
    t = re.sub(r"\s+", " ", t).strip()
    return t


def extract_header(lines):
    """Ambik baris teks bebas (non-domain) paling awal minangka header/catetan."""
    notes = []
    idx = 0
    for i, l in enumerate(lines[:15]):
        s = l.strip()
        if not s:
            continue
        if is_domain(s) or "," in s:
            break
        notes.append(s)
        idx = i + 1
    return notes


def parse_csv(lines):
    rows = []
    for l in lines:
        parts = [p.strip() for p in l.split(",")]
        if not parts or not IPV4_RE.match(parts[0]):
            continue
        if len(parts) >= 5:
            ip, code, kind, host, extra = parts[0], parts[1], parts[2], parts[3], parts[4]
        elif len(parts) == 4:
            ip, code, kind, host, extra = parts[0], parts[1], parts[2], parts[3], ""
        elif len(parts) == 3:
            # format: ip, host, http_code
            ip, host, code, kind, extra = parts[0], parts[1], parts[2], "host", ""
        else:
            continue
        if is_domain(host) or IPV4_RE.match(host):
            rows.append((ip, code, kind, host, extra))
    return rows


def slug(s):
    return re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()


def main():
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    os.makedirs(VAULT)

    files = sorted(f for f in os.listdir(SRC)
                   if f.lower().endswith((".txt", ".csv")) and f != "README.md")

    index_rows = []
    stats = {"total": 0, "domain": 0, "unique": 0}

    for fname in files:
        path = os.path.join(SRC, fname)
        try:
            raw = open(path, encoding="utf-8", errors="ignore").read()
        except Exception as e:
            print("skip", fname, e)
            continue
        lines = raw.splitlines()
        title = clean_title(fname)
        cat = categorize(fname)

        header_notes = extract_header(lines)
        csv_rows = parse_csv(lines) if fname.lower().endswith(".csv") else []

        # domain (utuh) lan subdomain (label pisanan wae kanggo tag)
        domains = []
        for l in lines:
            s = l.strip()
            if not s:
                continue
            if is_domain(s):
                domains.append(s)
            elif " " in s or "\t" in s:
                domains.extend(extract_domains_flexible(s))
        for r in csv_rows:
            if is_domain(r[3]):
                domains.append(r[3])
        uniq = sorted(set(d.lower() for d in domains), key=lambda x: (x.count("."), x))
        root_domains = sorted({(".".join(d.split(".")[-2:])) for d in uniq})
        first_labels = sorted({d.split(".")[0] for d in uniq if d.count(".") >= 2})

        rel_dir = os.path.join(cat, )
        out_dir = os.path.join(VAULT, cat)
        os.makedirs(out_dir, exist_ok=True)
        safe_title = re.sub(r'[\\/:*?"<>|#+^~\[\]]', " ", title).strip()
        disp_title = title[:1].upper() + title[1:] if title else title
        out_file = os.path.join(out_dir, safe_title + ".md")
        n = 1
        while os.path.exists(out_file):
            out_file = os.path.join(out_dir, f"{safe_title}-{n}.md")
            n += 1
        rel_path = os.path.relpath(out_file, VAULT).replace("\\", "/")

        tags = ["bughost", slug(cat).replace("-", "/")]
        for r in root_domains[:12]:
            tags.append(slug(r))

        md = []
        md.append("---")
        md.append(f"title: \"{title}\"")
        md.append(f"sumber: \"{fname}\"")
        md.append(f"kategori: {cat}")
        md.append(f"jumlah-host: {len(uniq)}")
        md.append("tags:")
        for t in tags:
            md.append(f"  - {t}")
        md.append("---")
        md.append("")
        md.append(f"# {disp_title}")
        md.append("")
        md.append(f"> [!info] Kategori: [[_Index|{cat}]] · Total host unik: **{len(uniq)}**")
        md.append("")

        if header_notes:
            md.append("## 📌 Catatan Asli")
            md.append("")
            for h in header_notes:
                md.append(f"- {h}")
            md.append("")

        if csv_rows:
            md.append("## 🧾 Hasil Scan (CSV)")
            md.append("")
            md.append("| IP | Kode | Tipe | Host | Label |")
            md.append("|----|------|------|------|-------|")
            for ip, code, kind, host, extra in csv_rows:
                md.append(f"| `{ip}` | {code} | {kind} | `{host}` | {extra} |")
            md.append("")

        if uniq:
            md.append("## 🐛 Daftar BugHost")
            md.append("")
            grouped = OrderedDict()
            for d in uniq:
                root = ".".join(d.split(".")[-2:])
                grouped.setdefault(root, []).append(d)
            for root, hosts in grouped.items():
                anchor = slug(root)
                md.append(f"### <a id=\"{anchor}\"></a>`{root}` ({len(hosts)})")
                md.append("")
                for h in hosts:
                    md.append(f"- `{h}`")
                md.append("")
            if first_labels:
                preview = ", ".join(first_labels[:40])
                more = f" …(+{len(first_labels)-40})" if len(first_labels) > 40 else ""
                md.append(f"> [!tip] Subdomain populer: `{preview}{more}`")
                md.append("")

        md.append("## 🔙 Kembali")
        md.append("")
        md.append("- [[_Index|⬑ Indeks Lengkap]]")
        md.append("")

        open(out_file, "w", encoding="utf-8").write("\n".join(md))

        short = os.path.splitext(os.path.basename(out_file))[0]
        index_rows.append((cat, title, short, len(uniq)))
        stats["total"] += 1
        stats["domain"] += len(domains)
        stats["unique"] += len(uniq)
        print(f"OK  {rel_path}  ({len(uniq)} host)")

    # Index note per kategori + indeks utama
    by_cat = OrderedDict((c, []) for c in list(CATEGORIES) + ["Lainnya"])
    for cat, title, short, cnt in index_rows:
        by_cat[cat].append((title, short, cnt))

    for cat, items in by_cat.items():
        if not items:
            continue
        lines_md = [f"# 📁 {cat}", "", "| Catatan | Jumlah Host |", "|---|---|"]
        for title, short, cnt in sorted(items, key=lambda x: x[0].lower()):
            disp = title[:1].upper() + title[1:] if title else title
            lines_md.append(f"| [[{short}\\|{disp}]] | {cnt} |")
        lines_md += ["", "- [[_Index|⬑ Indeks Utama]]", ""]
        open(os.path.join(VAULT, cat, "_Index.md"), "w", encoding="utf-8").write("\n".join(lines_md))

    lines_md = ["# 🗂️ Indeks Vault BugHost", ""]
    lines_md.append("> [!abstract] Diubah otomatis saka koleksi `.txt` / `.csv` menyang format Obsidian.")
    lines_md.append("")
    lines_md.append("## Kategori")
    lines_md.append("")
    for cat, items in by_cat.items():
        if not items:
            continue
        total = sum(c for _, _, c in items)
        lines_md.append(f"- [[{cat}/_Index|📁 {cat}]] — {len(items)} catatan, {total} host")
    lines_md += ["", "---", "",
                 f"**Total:** {stats['total']} catatan · {stats['unique']} host unik", "",
                 "Dicetak dening skrip konversi. Regard: Boychongzen aka Xroot", ""]
    open(os.path.join(VAULT, "_Index.md"), "w", encoding="utf-8").write("\n".join(lines_md))

    # .obsidian welcome
    obs = os.path.join(OUT, ".obsidian")
    os.makedirs(obs, exist_ok=True)
    open(os.path.join(obs, "app.json"), "w").write(
        '{\n  "alwaysUpdateLinks": true,\n  "attachmentFolderPath": "./",\n  "newLinkFormat": "shortest",\n  "useMarkdownLinks": false\n}')
    open(os.path.join(obs, "workspace.json"), "w").write('{\n  "main": {\n    "id": "workspace"\n  }\n}')
    readme = os.path.join(OUT, "README-CARA-IMPORT.md")
    open(readme, "w", encoding="utf-8").write(
        "# Cara Import ke Obsidian (PC)\n\n"
        "1. Copy folder **ObsidianVault** ke PC kamu.\n"
        "2. Buka Obsidian → **Open folder as vault** → pilih folder `ObsidianVault`.\n"
        "3. Setelah vault terbuka, klik note **`_Index`** (di root vault) sebagai halaman awal.\n"
        "4. Semua note sudah pakai frontmatter YAML, tags, tabel, callout, dan internal link `[[...]]`.\n\n"
        "Struktur:\n\n"
        "```\nObsidianVault/\n├── .obsidian/   (pengaturan default)\n└── Vault/\n"
        "    ├── _Index.md            <- mulai dari sini\n"
        "    ├── Kategori .../\n"
        "    │   ├── _Index.md        <- daftar isi per kategori\n"
        "    │   └── *.md             <- note bughost\n"
        "``` \n")
    print("\nSELESAI:", stats)


if __name__ == "__main__":
    main()
