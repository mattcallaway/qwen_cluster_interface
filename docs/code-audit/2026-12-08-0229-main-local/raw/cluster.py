import xml.etree.ElementTree as ET, collections, re, sys, json
t = ET.parse(sys.argv[1] + "/junit.xml").getroot()
suite = t if t.tag == "testsuite" else t.find("testsuite")
print({k: suite.attrib[k] for k in ("tests","failures","errors","skipped","time")})
clusters = collections.defaultdict(list)
for tc in suite.iter("testcase"):
    for f in list(tc.findall("failure")) + list(tc.findall("error")):
        msg = (f.attrib.get("message") or "")[:200].replace("\n", " ")
        text = f.text or ""
        # last exception line in traceback
        lines = [l for l in text.splitlines() if re.match(r"^E\s+\S", l)]
        key = (lines[0].strip()[:150] if lines else msg[:150])
        clusters[re.sub(r"[0-9a-f]{8,}|\d+", "N", key)].append(tc.attrib["classname"].split(".")[-1] + "::" + tc.attrib["name"])
for k, v in sorted(clusters.items(), key=lambda kv: -len(kv[1])):
    print(f"\n[{len(v)}] {k}")
    for n in v[:4]: print("    ", n)
json.dump({k: v for k, v in clusters.items()}, open(sys.argv[1] + "/failure_clusters.json", "w"), indent=1)
