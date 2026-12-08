import xml.etree.ElementTree as ET, sys
t = ET.parse(sys.argv[1] + "/junit.xml").getroot()
ids = []
for tc in t.iter("testcase"):
    if tc.find("failure") is not None:
        cls = tc.attrib["classname"].split(".")
        mod = "/".join(c for c in cls if c.startswith("test_") or c == "tests") 
        parts = tc.attrib["classname"].split(".")
        # tests.test_x[.Class]
        f = "tests/" + parts[1] + ".py"
        ids.append(f + "::" + ("::".join(parts[2:] + [tc.attrib["name"]])))
open(sys.argv[1] + "/failed_ids.txt", "w").write("\n".join(ids))
print(len(ids))
