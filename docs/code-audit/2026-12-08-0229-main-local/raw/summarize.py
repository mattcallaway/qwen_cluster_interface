import json, collections, sys
r = json.load(open(sys.argv[1] + "/ruff.json", encoding="utf-8-sig"))
for x in r:
    if x["code"] in ("F821","F811","F601","F841"):
        print(x["code"], x["filename"].split("qwen-collective\\")[-1], x["location"]["row"], x["message"][:100])
print("--- ruff select counts by code (non-F)")
c = collections.Counter(x["code"] for x in r if not x["code"].startswith("F"))
print(c.most_common(25))
b = json.load(open(sys.argv[1] + "/bandit.json", encoding="utf-8-sig"))
print("--- bandit", b["metrics"]["_totals"])
bc = collections.Counter((i["issue_severity"], i["test_id"], i["test_name"]) for i in b["results"])
for k,v in sorted(bc.items(), key=lambda kv:(kv[0][0]!="HIGH", kv[0][0]!="MEDIUM", -kv[1]))[:20]: print(v, k)
for i in b["results"]:
    if i["issue_severity"] in ("HIGH",): print("HIGH", i["filename"].split("qwen-collective\\")[-1], i["line_number"], i["test_id"], i["issue_text"][:90])
