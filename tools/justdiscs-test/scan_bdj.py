#!/usr/bin/env python3
"""List what the Java (BD-J) code on Blu-ray discs needs from the player, and
check it against a Java runtime plus the libbluray jars. See README.md."""

import argparse
import collections
import gzip
import io
import json
import os
import re
import struct
import sys
import zipfile

SECTOR = 2048

# Packages that only the player can provide.
PLATFORM = re.compile(r"(java|javax|jdk|sun|com/sun|org/(havi|dvb|davic|bluray|blurayx|ocap|w3c|xml|cablelabs"
                      r"|videolan)|com/aacsla)/")
IMAGES = ((b"\xff\xd8\xff", "JPEG"), (b"\x89PNG", "PNG"), (b"GIF8", "GIF"))
# libbluray marks code that it hasn't implemented.
STUBS = {"org/videolan/Logger.unimplemented"}


# --- Disc access -----------------------------------------------------------

class Udf:
    """Read-only UDF up to 2.60, including the metadata partition of BD-ROMs."""

    def __init__(self, path):
        self.f = open(path, "rb")
        self.partitions, self.maps, self.fsd = {}, [], None
        length, start = struct.unpack("<II", self.sector(256)[16:24])
        for n in range(start, start + length // SECTOR):
            d = self.sector(n)
            tag = struct.unpack("<H", d[:2])[0]
            if tag == 5:
                number, = struct.unpack("<H", d[22:24])
                self.partitions[number], = struct.unpack("<I", d[188:192])
            elif tag == 6:
                self.volume(d)
            elif tag == 8:
                break
        if self.fsd is None:
            raise ValueError("no UDF volume")
        for i, m in enumerate(self.maps):
            if m[0] == "metadata":
                try:
                    self.maps[i] = ("extents", self.icb(m[1], m[2], extents=True))
                except ValueError:
                    self.maps[i] = ("extents", self.icb(m[1], m[3], extents=True))
        d = self.block(*self.fsd)
        if struct.unpack("<H", d[:2])[0] != 256:
            raise ValueError("no UDF file set")
        self.root = self.long_ad(d[400:416])[1:]

    def sector(self, n):
        self.f.seek(n * SECTOR)
        return self.f.read(SECTOR)

    def volume(self, d):
        self.fsd = self.long_ad(d[248:264])[1:]
        self.maps, pos = [], 440
        for _ in range(struct.unpack("<I", d[268:272])[0]):
            kind, size = d[pos], d[pos + 1]
            m = d[pos:pos + size]
            if kind == 1:
                self.maps.append(("plain", struct.unpack("<H", m[4:6])[0]))
            elif b"*UDF Metadata Partition" in m[4:36]:
                number, main, mirror = struct.unpack("<HII", m[38:48])
                plain = self.maps.index(("plain", number))
                self.maps.append(("metadata", plain, main, mirror))
            else:
                raise ValueError("unsupported UDF partition map")
            pos += size

    @staticmethod
    def long_ad(d):
        length, block, part = struct.unpack("<IIH", d[:10])
        return length & 0x3FFFFFFF, part, block

    def absolute(self, part, block):
        """Sector number, and how many blocks follow it without a break."""
        kind, value = self.maps[part]
        if kind == "plain":
            return self.partitions[value] + block, 1 << 32
        for size, p, start in value:
            blocks = (size + SECTOR - 1) // SECTOR
            if block < blocks:
                return self.absolute(p, start + block)[0], blocks - block
            block -= blocks
        raise ValueError("block outside the metadata partition")

    def block(self, part, block):
        return self.sector(self.absolute(part, block)[0])

    def icb(self, part, block, extents=False):
        """Contents of a file entry, or its (length, partition, block) list."""
        d = self.block(part, block)
        tag = struct.unpack("<H", d[:2])[0]
        if tag not in (261, 266):
            raise ValueError("bad UDF file entry")
        size, = struct.unpack("<Q", d[56:64])
        head = 176 if tag == 261 else 216
        ea, ad = struct.unpack("<II", d[head - 8:head])
        ads = d[head + ea:head + ea + ad]
        form = struct.unpack("<H", d[34:36])[0] & 7
        if form == 3:
            return ads[:size]
        out = []
        step = 8 if form == 0 else 16
        while len(ads) >= step:
            raw, = struct.unpack("<I", ads[:4])
            length, kind = raw & 0x3FFFFFFF, raw >> 30
            p, b = (part, struct.unpack("<I", ads[4:8])[0]) if form == 0 else self.long_ad(ads)[1:]
            ads = ads[step:]
            if not length:
                break
            if kind == 3:
                ads = self.continuation(p, b)
            else:
                out.append((length, p, b) if kind == 0 else (length, None, 0))
        if extents:
            return out
        data = bytearray()
        for length, p, b in out:
            if p is None:
                data += bytes(length)
            while p is not None and length > 0:
                sector, run = self.absolute(p, b)
                n = min(length, run * SECTOR)
                self.f.seek(sector * SECTOR)
                data += self.f.read(n)
                length -= n
                b += run
        return bytes(data[:size])

    def continuation(self, part, block):
        d = self.block(part, block)
        return d[24:24 + struct.unpack("<I", d[20:24])[0]]

    def listdir(self, node):
        d, pos, out = self.icb(*node), 0, {}
        while pos + 38 <= len(d):
            flags, name_len = d[pos + 18], d[pos + 19]
            node = self.long_ad(d[pos + 20:pos + 36])[1:]
            extra, = struct.unpack("<H", d[pos + 36:pos + 38])
            raw = d[pos + 38 + extra:pos + 38 + extra + name_len]
            if raw and not flags & 0x0C:
                name = raw[1:].decode("utf-16-be" if raw[0] == 16 else "latin-1", "replace")
                out[name] = (node, bool(flags & 2))
            pos += (38 + extra + name_len + 3) & ~3
        return out

    def walk(self, *path):
        node = self.root
        for part in path:
            found = {k.upper(): v for k, v in self.listdir(node).items()}.get(part)
            if not found:
                return
            node = found[0]
        todo = [("/".join(path), node)]
        while todo:
            base, node = todo.pop()
            for name, (child, is_dir) in sorted(self.listdir(node).items()):
                if is_dir:
                    todo.append((f"{base}/{name}", child))
                else:
                    yield f"{base}/{name}", lambda c=child: self.icb(*c)


def disc_files(path):
    """(name, read function) of everything under BDMV/JAR."""
    if os.path.isfile(path):
        yield from Udf(path).walk("BDMV", "JAR")
        return
    for base, _, names in os.walk(os.path.join(path, "BDMV", "JAR")):
        for name in sorted(names):
            full = os.path.join(base, name)
            yield os.path.relpath(full, path), lambda f=full: open(f, "rb").read()


# --- Class files -----------------------------------------------------------

# Operand bytes of each opcode; tableswitch, lookupswitch and wide are special.
OPERANDS = [0] * 256
for _op in [16, 18, *range(21, 26), *range(54, 59), 169, 188]:
    OPERANDS[_op] = 1
for _op in [17, 19, 20, 132, *range(153, 169), *range(178, 185), 187, 189, 192, 193, 198, 199]:
    OPERANDS[_op] = 2
OPERANDS[197] = 3
for _op in [185, 186, 200, 201]:
    OPERANDS[_op] = 4


def parse_class(data, code=False):
    """Class as a dict. With code, each method also lists what its body uses."""
    if data[:4] != b"\xca\xfe\xba\xbe":
        raise ValueError("not a class file")
    count, = struct.unpack(">H", data[8:10])
    pool, pos, i = [None] * count, 10, 1
    while i < count:
        tag = data[pos]
        if tag == 1:
            n, = struct.unpack(">H", data[pos + 1:pos + 3])
            pool[i] = (1, data[pos + 3:pos + 3 + n].decode("utf-8", "replace"))
            pos += 3 + n
        elif tag in (3, 4):
            pos += 5
        elif tag in (5, 6):
            pos += 9
            i += 1
        elif tag in (7, 8, 16, 19, 20):
            pool[i] = (tag, struct.unpack(">H", data[pos + 1:pos + 3])[0])
            pos += 3
        elif tag in (9, 10, 11, 12, 17, 18):
            pool[i] = (tag, *struct.unpack(">HH", data[pos + 1:pos + 5]))
            pos += 5
        elif tag == 15:
            pool[i] = (tag, data[pos + 1], struct.unpack(">H", data[pos + 2:pos + 4])[0])
            pos += 4
        else:
            raise ValueError("bad constant pool")
        i += 1

    def text(i):
        return pool[i][1]

    def class_name(i):
        return text(pool[i][1]) if i else None

    def member(i):
        _, owner, nat = pool[i]
        _, name, desc = pool[nat]
        return class_name(owner), text(name), text(desc)

    def u2():
        nonlocal pos
        pos += 2
        return struct.unpack(">H", data[pos - 2:pos])[0]

    flags, this, sup = u2(), u2(), u2()
    out = {"name": class_name(this), "super": class_name(sup),
           "interfaces": [class_name(u2()) for _ in range(u2())], "fields": [], "methods": {}}

    def body(start):
        length, = struct.unpack(">I", data[start + 4:start + 8])
        p = base = start + 8
        end, uses = base + length, set()
        while p < end:
            op = data[p]
            if op in (170, 171):
                q = base + ((p - base) // 4 + 1) * 4
                if op == 170:
                    low, high = struct.unpack(">ii", data[q + 4:q + 12])
                    p = q + 12 + 4 * (high - low + 1)
                else:
                    p = q + 8 + 8 * struct.unpack(">i", data[q + 4:q + 8])[0]
                continue
            if op == 196:
                p += 6 if data[p + 1] == 132 else 4
                continue
            if 178 <= op <= 185 or op == 187:
                ref, = struct.unpack(">H", data[p + 1:p + 3])
                if op == 187:
                    uses.add(("new", class_name(ref)))
                elif op <= 179:
                    uses.add(("static", member(ref)[0]))
                elif op >= 182:
                    kind = "virtual" if op in (182, 185) else "direct"
                    owner, name, desc = member(ref)
                    uses.add((kind, owner, name + desc))
            elif op == 186:
                uses.add(("lambda", out["name"]))
            p += 1 + OPERANDS[op]
        return sorted(uses)

    for kind in ("fields", "methods"):
        for _ in range(u2()):
            access, name, desc, uses = u2(), text(u2()), text(u2()), []
            for _ in range(u2()):
                attr, size = text(u2()), struct.unpack(">I", data[pos:pos + 4])[0]
                pos += 4
                if attr == "Code" and code:
                    uses = body(pos)
                pos += size
            if kind == "fields":
                out[kind].append(name + desc)
            else:
                out[kind][name + desc] = [bool(access & 0x100), uses]
    out["handles"] = [("direct", o, n + d) for o, n, d in
                      (member(e[2]) for e in pool if e and e[0] == 15 and e[1] >= 5)]
    out["refs"] = [(e[0], *member(i)) for i, e in enumerate(pool) if e and e[0] in (9, 10, 11)]
    out["classes"] = [text(e[1]) for e in pool if e and e[0] == 7]
    out["strings"] = [text(e[1]) for e in pool if e and e[0] == 8]
    return out


# --- Runtime profile -------------------------------------------------------

def build_profile(classes_dir, jars, modules):
    """Every class of the runtime. The jars override the modules, as in libbluray."""
    profile = {}

    def add(data, module):
        c = parse_class(data, code=True)
        if c["name"].endswith("module-info"):
            return
        profile[c["name"]] = {"module": module, "super": c["super"], "interfaces": c["interfaces"],
                              "fields": c["fields"], "methods": c["methods"], "handles": c["handles"]}

    for module in modules or sorted(os.listdir(classes_dir)):
        for base, _, names in os.walk(os.path.join(classes_dir, module)):
            for name in names:
                if name.endswith(".class"):
                    with open(os.path.join(base, name), "rb") as f:
                        add(f.read(), module)
    for jar in jars:
        with zipfile.ZipFile(jar) as z:
            for name in z.namelist():
                if name.endswith(".class"):
                    add(z.read(name), "libbluray")
    return profile


class Runtime:
    def __init__(self, classes):
        self.classes = classes
        self.base = None

    def parents(self, name):
        c = self.classes.get(name)
        return [p for p in [c["super"], *c["interfaces"]] if p] if c else []

    def find(self, owner, key, kind="methods"):
        """The class that declares a member, looking up the hierarchy."""
        todo = [owner]
        while todo:
            name = todo.pop(0)
            c = self.classes.get(name)
            if c and key in c[kind]:
                return name
            todo += self.parents(name)
        return None

    def is_stub(self, owner, key):
        return any(len(u) == 3 and f"{u[1]}.{u[2].split('(')[0]}" in STUBS
                   for u in self.classes[owner]["methods"][key][1])

    def base_natives(self):
        if self.base is None:
            self.base = self.natives((), ())
        return self.base

    def natives(self, calls, news):
        """Native methods that the calls can reach, outside java.base.

        Follows every call, and sends a virtual call to each class that the
        reached code creates. Reflection is not followed."""
        seen, reached, touched = set(), {}, set()
        created, pending = collections.defaultdict(set), collections.defaultdict(set)
        todo = collections.deque()

        def visit(owner, key):
            found = self.find(owner, key)
            if found and (found, key) not in seen:
                seen.add((found, key))
                todo.append((found, key))

        def touch(name):
            while name and name in self.classes and name not in touched:
                touched.add(name)
                if "<clinit>()V" in self.classes[name]["methods"]:
                    visit(name, "<clinit>()V")
                name = self.classes[name]["super"]

        def create(name):
            touch(name)
            supers = [name]
            while supers:
                s = supers.pop()
                if name in created[s]:
                    continue
                created[s].add(name)
                for key in pending[s]:
                    visit(name, key)
                supers += self.parents(s)

        def use(u):
            if u[0] == "new":
                create(u[1])
            elif u[0] == "static":
                touch(u[1])
            elif u[0] == "lambda":
                for h in self.classes[u[1]]["handles"]:
                    visit(h[1], h[2])
            else:
                kind, owner, key = u
                if owner.startswith("["):
                    return
                touch(owner)
                visit(owner, key)
                if kind == "virtual" and key not in pending[owner]:
                    pending[owner].add(key)
                    for c in list(created[owner]):
                        visit(c, key)

        # What the player does for any disc: libbluray's entry points and the
        # classes that it names to Java as system properties.
        for name in ("java/awt/BDToolkit", "java/awt/BDGraphicsEnvironment"):
            if name in self.classes:
                create(name)
                visit(name, "<init>()V")
        entry = "org/videolan/Libbluray"
        for key in self.classes.get(entry, {"methods": ()})["methods"]:
            visit(entry, key)
        for n in news:
            create(n)
        for c in calls:
            use(c)
        while todo:
            owner, key = todo.popleft()
            native, uses = self.classes[owner]["methods"][key]
            if native and self.classes[owner]["module"] not in ("java.base", "libbluray"):
                reached[f"{owner}.{key.split('(')[0]}"] = True
            for u in uses:
                use(u)
        return sorted(reached)


# --- Scan ------------------------------------------------------------------

def scan(path, runtime):
    jars, images, errors, classes_seen = [], collections.Counter(), [], 0
    for name, read in disc_files(path):
        if not name.lower().endswith(".jar"):
            continue
        data = read()
        jar = {}
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                for entry in z.namelist():
                    body = z.read(entry)
                    if entry.endswith(".class"):
                        c = parse_class(body, code=True)
                        jar[c["name"]] = c
                    for magic, label in IMAGES:
                        if body.startswith(magic):
                            images[label] += 1
        except (ValueError, IndexError, TypeError, struct.error, zipfile.BadZipFile,
                NotImplementedError, RuntimeError, zipfile.zlib.error) as e:
            errors.append(f"{name}: {e}")
        jars.append(jar)
        classes_seen += len(jar)

    report = {"disc": os.path.basename(os.path.normpath(path)), "jars": len(jars), "classes": classes_seen,
              "images": dict(images), "errors": errors, "platform_calls": 0}
    missing, absent, stubs, reflection = (collections.defaultdict(set) for _ in range(4))
    calls, news, used = set(), set(), set()

    # Obfuscators reuse names like "a", so each jar looks in itself first.
    def lookup(jar, name):
        for j in (jar, *jars):
            if name in j:
                return j[name]
        return None

    def resolve(jar, owner, key, kind):
        """("disc", ..), ("runtime", class), ("missing", ..) or ("lost", class)."""
        todo, lost = [owner], None
        while todo:
            name = todo.pop(0)
            c = lookup(jar, name)
            if c:
                if key in c[kind]:
                    return "disc", name
                todo += [p for p in [c["super"], *c["interfaces"]] if p]
            elif name in runtime.classes:
                found = runtime.find(name, key, kind)
                if found:
                    return "runtime", found
            else:
                lost = name
        return ("lost", lost) if lost else ("missing", owner)

    for jar in jars:
        for c in jar.values():
            for name in c["classes"]:
                name = name.lstrip("[")
                if name.endswith(";"):
                    name = name[1:-1]
                if len(name) > 1 and not lookup(jar, name) and name not in runtime.classes:
                    (missing if PLATFORM.match(name) else absent)[name].add(c["name"])
            for tag, owner, name, desc in c["refs"]:
                if owner.startswith("["):
                    owner = "java/lang/Object"
                kind = "fields" if tag == 9 else "methods"
                where, found = resolve(jar, owner, name + desc, kind)
                if where == "missing":
                    missing[f"{owner}.{name}{'' if tag == 9 else desc}"].add(c["name"])
                elif where == "runtime":
                    used.add((found, name + desc))
                    if tag != 9 and runtime.is_stub(found, name + desc):
                        stubs[f"{found}.{name}{desc}"].add(c["name"])
            for s in c["strings"]:
                name = s.replace(".", "/")
                if ("." in s and re.fullmatch(r"[\w$]+(/[\w$]+)+", name) and PLATFORM.match(name)
                        and re.search(r"/[A-Z][\w$]*$", name) and name not in runtime.classes):
                    reflection[s].add(c["name"])
            for _, uses in c["methods"].values():
                for u in uses:
                    if u[0] == "new":
                        news.add(u[1])
                    elif u[0] == "lambda":
                        continue
                    elif not lookup(jar, u[1]):
                        calls.add(u)
                    elif u[0] != "static":
                        where, found = resolve(jar, u[1], u[2], "methods")
                        if where == "runtime":
                            calls.add((u[0], found, u[2]))
            # The player calls these classes back through the types they extend.
            for p in [c["super"], *c["interfaces"]]:
                if p in runtime.classes:
                    news.add(p)

    report["platform_calls"] = len(used)
    for key, value in (("missing", missing), ("not_implemented", stubs),
                       ("missing_by_name", reflection), ("not_on_disc", absent)):
        report[key] = {k: sorted(v)[:5] for k, v in sorted(value.items())}
    if used:
        base = runtime.base_natives()
        report["natives"] = sorted(set(runtime.natives(calls, news)) - set(base))
    return report


def show(r):
    print(f"\n{r['disc']}: {r['jars']} jars, {r['classes']} classes, "
          f"{r['platform_calls']} different player functions and fields used")
    if not r["classes"] and not r["errors"]:
        print("  no Java on this disc")
        return
    if r["images"]:
        print("  images: " + ", ".join(f"{n} {k}" for k, n in sorted(r["images"].items())))
    for key, title in (("errors", "could not be read"), ("missing", "MISSING from our Java"),
                       ("missing_by_name", "named in text only, and missing (may be optional)"),
                       ("not_implemented", "not fully implemented in libbluray"),
                       ("not_on_disc", "the disc's own classes, not found on it")):
        if r[key]:
            print(f"  {title}: {len(r[key])}")
            for item in r[key]:
                print(f"    {item}")
    if "natives" not in r:
        return
    print(f"  extra native functions this disc could reach: {len(r['natives'])}")
    for item in r["natives"]:
        print(f"    {item}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("discs", nargs="*", help="Blu-ray ISOs, or folders that hold BDMV")
    p.add_argument("--profile", required=True, help="runtime description (.json.gz)")
    p.add_argument("--build", metavar="CLASSES", help="create --profile from the output of 'jimage extract'")
    p.add_argument("--modules", default="", help="with --build: comma-separated modules (default: all)")
    p.add_argument("--jar", action="append", default=[], help="with --build: a libbluray jar")
    p.add_argument("--json", help="also write the full reports here")
    args = p.parse_args()

    if args.build:
        profile = build_profile(args.build, args.jar, [m for m in args.modules.split(",") if m])
        with gzip.open(args.profile, "wt") as f:
            json.dump(profile, f, separators=(",", ":"))
        print(f"{len(profile)} classes in {args.profile}")
    else:
        with gzip.open(args.profile, "rt") as f:
            profile = json.load(f)
    runtime = Runtime(profile)
    print(f"The player itself can reach {len(runtime.base_natives())} native functions outside java.base")
    reports, failed = [], False
    for disc in args.discs:
        try:
            reports.append(scan(disc, runtime))
        except (OSError, ValueError, IndexError, struct.error, RecursionError) as e:
            print(f"\n{disc}: {e}", file=sys.stderr)
            failed = True
            continue
        show(reports[-1])
    if len(reports) > 1:
        total = collections.Counter(k for r in reports for k in {**r["missing"], **r.get("not_implemented", {})})
        print("\nGaps by number of discs:")
        for item, n in total.most_common():
            print(f"  {n:4} {item}")
    if args.json:
        with open(args.json, "w") as f:
            json.dump(reports, f, indent=1)
    return 1 if failed or any(r["missing"] for r in reports) else 0


if __name__ == "__main__":
    sys.exit(main())
